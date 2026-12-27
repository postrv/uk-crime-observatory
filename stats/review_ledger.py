#!/usr/bin/env python3
"""Offline operational review ledger for police pattern-review teams.

Reads a local aggregate CSV of reviewed and unreviewed windows, keeps corroborated,
false-lead and unresolved dispositions strictly distinct, estimates missed series in
unflagged windows via Horvitz-Thompson / stratified auditing, and computes Vickers-Elkin
decision-curve net benefit per 100 analyst-hours plus breakeven false-lead tolerance.

Pure Python standard library only. Zero network calls. Never echoes invalid input values.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any

Z95 = 1.959963984540054
DEFAULT_MINUTES_PER_WINDOW = 45.0
MIN_AUDIT_SAMPLE = 20
DEFAULT_THRESHOLDS = [round((i + 1) * 0.02, 2) for i in range(25)]
DEFAULT_BASE_RATES = [0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]

REQUIRED_HEADER = [
    "window_id",
    "flagged_by_screen",
    "sampled_unflagged_audit",
    "disposition",
    "analyst_minutes",
    "baseline_rank_busy",
]
OPTIONAL_STRATUM_HEADER = REQUIRED_HEADER + ["stratum"]
REVIEWED_DISPOSITIONS = frozenset({"corroborated", "false_lead", "unresolved"})
UNREVIEWED_DISPOSITIONS = frozenset({"", "not_reviewed"})

# Strict opaque token patterns prevent free text, names, postcodes or emails entering the CLI.
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
BOOL_RE = re.compile(r"^[01]$")
MINUTES_RE = re.compile(r"^(0|[1-9][0-9]{0,3}|10000)$")
RANK_RE = re.compile(r"^[1-9][0-9]{0,6}$")

NOTICE = (
    "Operational triage ledger on aggregate window outcomes only. Keep operational "
    "case files, identities and reports inside authorised police environments. "
    "Unresolved dispositions are never counted as corroborated or silently discarded."
)


def wilson_interval(k: float, n: float, z: float = Z95) -> dict[str, float | None]:
    """Wilson score 95% confidence interval for k / n (exact parity with investigative_value.js)."""
    if k < 0 or n < 0 or k > n + 1e-12 or z <= 0:
        raise ValueError("Invalid parameters for Wilson interval.")
    if n == 0:
        return {"rate": None, "low": None, "high": None}
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt(max(0.0, (p * (1.0 - p) + z2 / (4.0 * n)) / n))) / denom
    return {
        "rate": p,
        "low": 0.0 if k == 0 else max(0.0, center - half),
        "high": 1.0 if abs(k - n) < 1e-12 else min(1.0, center + half),
    }


def net_benefit_at_threshold(
    tp: float,
    fp: float,
    n: float,
    threshold: float,
    minutes_per_window: float = DEFAULT_MINUTES_PER_WINDOW,
) -> dict[str, float]:
    """Vickers-Elkin net benefit per candidate window and per 100 analyst-hours."""
    if tp < 0 or fp < 0 or n <= 0 or minutes_per_window <= 0:
        raise ValueError("Invalid non-negative / positive arguments.")
    if not (0.0 < threshold < 1.0):
        raise ValueError("Threshold must lie strictly in (0, 1).")
    if tp + fp > n + 1e-9:
        raise ValueError("tp + fp cannot exceed total cohort size n.")
    odds = threshold / (1.0 - threshold)
    nb = (tp / n) - (fp / n) * odds
    windows_per_100h = 6000.0 / minutes_per_window
    return {
        "threshold": threshold,
        "odds": odds,
        "netBenefit": nb,
        "netBenefitPer100h": nb * windows_per_100h,
    }


def analyst_time_metrics(
    tp: float,
    fp: float,
    unresolved: float = 0.0,
    total_minutes: float | None = None,
    minutes_per_window: float = DEFAULT_MINUTES_PER_WINDOW,
) -> dict[str, float | None]:
    """Operational analyst-time metrics keeping corroborated, false_lead and unresolved distinct."""
    if tp < 0 or fp < 0 or unresolved < 0 or minutes_per_window <= 0:
        raise ValueError("Invalid counts or minutes_per_window.")
    reviewed = tp + fp + unresolved
    resolved = tp + fp
    minutes = reviewed * minutes_per_window if total_minutes is None else total_minutes
    if minutes < 0:
        raise ValueError("total_minutes must be non-negative.")
    hours = minutes / 60.0
    avg_minutes = minutes / reviewed if reviewed > 0 else minutes_per_window
    return {
        "reviewed": reviewed,
        "resolved": resolved,
        "corroborated": tp,
        "falseLeads": fp,
        "unresolved": unresolved,
        "totalMinutes": minutes,
        "totalHours": hours,
        "meanMinutesPerWindow": avg_minutes,
        "precisionResolved": tp / resolved if resolved > 0 else None,
        "precisionConservative": tp / reviewed if reviewed > 0 else None,
        "falseLeadRateResolved": fp / resolved if resolved > 0 else None,
        "falseLeadPlusUnresolvedRate": (fp + unresolved) / reviewed if reviewed > 0 else None,
        "unresolvedShare": unresolved / reviewed if reviewed > 0 else None,
        "minutesPerCorroborated": minutes / tp if tp > 0 else None,
        "hoursPerCorroborated": hours / tp if tp > 0 else None,
        "yieldPer100SpentHours": (tp / hours) * 100.0 if hours > 0 else None,
        "falseLeadsPerCorroborated": fp / tp if tp > 0 else None,
        "falseLeadsPlusUnresolvedPerCorroborated": (fp + unresolved) / tp if tp > 0 else None,
    }


def workload_matched_lift(
    screen_tp: float,
    screen_reviewed: float,
    baseline_tp: float,
    baseline_reviewed: float,
    total_positive: float | None = None,
    total_windows: float | None = None,
) -> dict[str, float | None]:
    """Workload-matched lift over busy-location baseline and exact hypergeometric random sampling."""
    if (
        screen_tp < 0
        or screen_reviewed < 0
        or baseline_tp < 0
        or baseline_reviewed < 0
        or screen_tp > screen_reviewed + 1e-9
        or baseline_tp > baseline_reviewed + 1e-9
    ):
        raise ValueError("Invalid counts for workload-matched lift.")

    s_prec = screen_tp / screen_reviewed if screen_reviewed > 0 else None
    b_prec = baseline_tp / baseline_reviewed if baseline_reviewed > 0 else None
    prec_lift = (
        s_prec / b_prec
        if (s_prec is not None and b_prec is not None and b_prec > 0)
        else None
    )

    s_rec = b_rec = rec_lift = None
    if total_positive is not None and total_positive > 0:
        s_rec = screen_tp / total_positive
        b_rec = baseline_tp / total_positive
        rec_lift = s_rec / b_rec if b_rec > 0 else None

    exp_rand = rand_prec = lift_rand = None
    if total_positive is not None and total_windows is not None and total_windows > 0:
        rand_prec = total_positive / total_windows
        exp_rand = screen_reviewed * rand_prec
        lift_rand = screen_tp / exp_rand if exp_rand > 0 else None

    delta_100 = 100.0 * (s_prec - b_prec) if (s_prec is not None and b_prec is not None) else None
    return {
        "screenPrecision": s_prec,
        "baselinePrecision": b_prec,
        "precisionLiftVsBaseline": prec_lift,
        "screenRecall": s_rec,
        "baselineRecall": b_rec,
        "recallLiftVsBaseline": rec_lift,
        "expectedRandomTp": exp_rand,
        "randomPrecision": rand_prec,
        "liftVsRandom": lift_rand,
        "deltaTpPer100Reviews": delta_100,
    }


def decision_curve(
    total_windows: float,
    strategies: list[dict[str, Any]],
    thresholds: list[float] | None = None,
    minutes_per_window: float = DEFAULT_MINUTES_PER_WINDOW,
    prevalence: float | None = None,
    false_lead_prevalence: float | None = None,
) -> dict[str, Any]:
    """Vickers-Elkin decision curve (exact parity with site/investigative_value.js)."""
    if total_windows <= 0 or minutes_per_window <= 0:
        raise ValueError("total_windows and minutes_per_window must be positive.")
    pts = list(DEFAULT_THRESHOLDS if thresholds is None else thresholds)
    if not pts or any(not (0.0 < t < 1.0) for t in pts):
        raise ValueError("thresholds must be non-empty probabilities strictly in (0, 1).")
    for i in range(1, len(pts)):
        if pts[i] <= pts[i - 1]:
            raise ValueError("thresholds must be strictly increasing.")

    windows_per_100h = 6000.0 / minutes_per_window
    curves: dict[str, Any] = {
        "review_none": {
            "id": "review_none",
            "label": "Review None",
            "netBenefit": [0.0] * len(pts),
            "netBenefitPer100h": [0.0] * len(pts),
            "netBenefitConservative": [0.0] * len(pts),
            "netBenefitPer100hConservative": [0.0] * len(pts),
        }
    }

    has_all = prevalence is not None
    if has_all:
        assert prevalence is not None
        if not (0.0 <= prevalence <= 1.0):
            raise ValueError("prevalence must lie in [0, 1].")
        fl_prev = (1.0 - prevalence) if false_lead_prevalence is None else false_lead_prevalence
        if not (0.0 <= fl_prev <= 1.0) or prevalence + fl_prev > 1.0 + 1e-9:
            raise ValueError("Invalid false_lead_prevalence.")
        unres_prev = max(0.0, 1.0 - prevalence - fl_prev)
        nb_a, nb100_a, nbc_a, nb100c_a = [], [], [], []
        for pt in pts:
            odds = pt / (1.0 - pt)
            v = prevalence - fl_prev * odds
            vc = prevalence - (fl_prev + unres_prev) * odds
            nb_a.append(v)
            nb100_a.append(v * windows_per_100h)
            nbc_a.append(vc)
            nb100c_a.append(vc * windows_per_100h)
        curves["review_all"] = {
            "id": "review_all",
            "label": "Review All",
            "prevalence": prevalence,
            "falseLeadPrevalence": fl_prev,
            "unresolvedPrevalence": unres_prev,
            "netBenefit": nb_a,
            "netBenefitPer100h": nb100_a,
            "netBenefitConservative": nbc_a,
            "netBenefitPer100hConservative": nb100c_a,
        }

    summary: dict[str, Any] = {}
    for strat in strategies:
        sid = strat["id"]
        tp = float(strat["tp"])
        fp = float(strat["fp"])
        unres = float(strat.get("unresolved", 0.0))
        if tp < 0 or fp < 0 or unres < 0 or tp + fp + unres > total_windows + 1e-9:
            raise ValueError(f"Invalid counts for strategy {sid}.")

        nb, nb100, nbc, nb100c = [], [], [], []
        avoided, hours_saved = [], []
        pos_pts, beats_all_pts, beats_both_pts = [], [], []
        for idx, pt in enumerate(pts):
            odds = pt / (1.0 - pt)
            v = (tp / total_windows) - (fp / total_windows) * odds
            vc = (tp / total_windows) - ((fp + unres) / total_windows) * odds
            nb.append(v)
            nb100.append(v * windows_per_100h)
            nbc.append(vc)
            nb100c.append(vc * windows_per_100h)
            if v > 1e-12:
                pos_pts.append(pt)
            if has_all:
                v_all = curves["review_all"]["netBenefit"][idx]
                net_av = 100.0 * (v - v_all) / odds
                avoided.append(net_av)
                hours_saved.append(net_av * (minutes_per_window / 60.0))
                if v > v_all + 1e-12:
                    beats_all_pts.append(pt)
                if v > max(0.0, v_all) + 1e-12:
                    beats_both_pts.append(pt)

        pos_area = 0.0
        for idx in range(1, len(pts)):
            dx = pts[idx] - pts[idx - 1]
            pos_area += 0.5 * (max(0.0, nb[idx - 1]) + max(0.0, nb[idx])) * dx

        curves[sid] = {
            "id": sid,
            "label": strat.get("label", sid),
            "tp": tp,
            "fp": fp,
            "unresolved": unres,
            "netBenefit": nb,
            "netBenefitPer100h": nb100,
            "netBenefitConservative": nbc,
            "netBenefitPer100hConservative": nb100c,
            "netReviewsAvoidedPer100": avoided if has_all else None,
            "analystHoursSavedPer100Windows": hours_saved if has_all else None,
        }
        summary[sid] = {
            "positiveThresholdRange": [pos_pts[0], pos_pts[-1]] if pos_pts else None,
            "beatsReviewAllRange": [beats_all_pts[0], beats_all_pts[-1]] if beats_all_pts else None,
            "beatsBothDefaultsRange": [beats_both_pts[0], beats_both_pts[-1]] if beats_both_pts else None,
            "areaUnderPositiveNetBenefit": pos_area,
        }

    return {
        "totalWindows": total_windows,
        "minutesPerWindow": minutes_per_window,
        "windowsPer100Hours": windows_per_100h,
        "thresholds": pts,
        "curves": curves,
        "summary": summary,
    }


def breakeven_false_lead_tolerance(
    sensitivity: float,
    fpr: float,
    threshold: float = 0.20,
    minutes_per_window: float = DEFAULT_MINUTES_PER_WINDOW,
    max_minutes_per_finding: float | None = None,
    base_rates: list[float] | None = None,
) -> dict[str, Any]:
    """Exact base-rate / review-cost frontier (exact parity with site/investigative_value.js)."""
    if not (0.0 <= sensitivity <= 1.0) or not (0.0 <= fpr <= 1.0):
        raise ValueError("sensitivity and fpr must lie in [0, 1].")
    if not (0.0 < threshold < 1.0) or minutes_per_window <= 0:
        raise ValueError("threshold must lie in (0, 1) and minutes_per_window > 0.")

    specificity = 1.0 - fpr
    odds = threshold / (1.0 - threshold)
    max_fl = (1.0 - threshold) / threshold
    lr_pos = sensitivity / fpr if fpr > 0 else None
    lr_neg = (1.0 - sensitivity) / specificity if specificity > 0 else None

    denom_min = threshold * fpr + (1.0 - threshold) * sensitivity
    min_pi = (threshold * fpr) / denom_min if denom_min > 0 else None

    denom_max = threshold * specificity + (1.0 - threshold) * (1.0 - sensitivity)
    max_pi = (threshold * specificity) / denom_max if denom_max > 0 else None

    has_skill = sensitivity > fpr + 1e-12
    band = [min_pi, max_pi] if (has_skill and min_pi is not None and max_pi is not None and min_pi < max_pi) else None

    windows_per_100h = 6000.0 / minutes_per_window
    rates = DEFAULT_BASE_RATES if base_rates is None else base_rates
    frontier = []
    for pi in rates:
        if not (0.0 < pi < 1.0):
            raise ValueError("Each base_rate must lie strictly in (0, 1).")
        flagged_rate = pi * sensitivity + (1.0 - pi) * fpr
        ppv = (pi * sensitivity) / flagged_rate if flagged_rate > 0 else None
        flr = (1.0 - ppv) if ppv is not None else None
        fl_per_tp = ((1.0 - ppv) / ppv) if (ppv is not None and ppv > 0) else None
        min_per_tp = (minutes_per_window / ppv) if (ppv is not None and ppv > 0) else None
        max_min_win = (
            max_minutes_per_finding * ppv
            if (max_minutes_per_finding is not None and ppv is not None)
            else None
        )
        nb_s = pi * sensitivity - (1.0 - pi) * fpr * odds
        nb_a = pi - (1.0 - pi) * odds
        frontier.append(
            {
                "baseRate": pi,
                "flaggedShare": flagged_rate,
                "ppv": ppv,
                "falseLeadRate": flr,
                "falseLeadsPerFinding": fl_per_tp,
                "minutesPerFinding": min_per_tp,
                "maxMinutesPerWindowForCap": max_min_win,
                "netBenefitScreen": nb_s,
                "netBenefitAll": nb_a,
                "netBenefitPer100hScreen": nb_s * windows_per_100h,
                "netBenefitPer100hAll": nb_a * windows_per_100h,
                "worthwhileVsNone": nb_s > 1e-12,
                "savesAnalystTime": nb_s > max(0.0, nb_a) + 1e-12,
            }
        )

    return {
        "sensitivity": sensitivity,
        "specificity": specificity,
        "fpr": fpr,
        "threshold": threshold,
        "minutesPerWindow": minutes_per_window,
        "maxMinutesPerFinding": max_minutes_per_finding,
        "likelihoodRatioPos": lr_pos,
        "likelihoodRatioNeg": lr_neg,
        "hasDiscriminativeSkill": has_skill,
        "maxTolerableFalseLeadsPerFinding": max_fl,
        "minBaseRateBeatsNone": min_pi,
        "maxBaseRateBeatsAll": max_pi,
        "operatingBaseRateBand": band,
        "frontier": frontier,
    }


def read_ledger(stream) -> list[dict[str, Any]]:
    """Strictly validate every field of the offline review ledger without echoing raw input values."""
    reader = csv.reader(stream, strict=True)
    header = next(reader, None)
    if header not in (REQUIRED_HEADER, OPTIONAL_STRATUM_HEADER):
        raise ValueError(
            "Expected exact columns: window_id,flagged_by_screen,sampled_unflagged_audit,"
            "disposition,analyst_minutes,baseline_rank_busy (with optional 7th column stratum)."
        )
    has_stratum = len(header) == len(OPTIONAL_STRATUM_HEADER)
    expected_len = len(header)
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for line_no, fields in enumerate(reader, start=2):
        if len(fields) != expected_len:
            raise ValueError(f"Row {line_no} has an unexpected number of columns.")
        wid = fields[0]
        flagged_raw = fields[1]
        audit_raw = fields[2]
        disp = fields[3]
        mins_raw = fields[4]
        rank_raw = fields[5]
        stratum = fields[6] if has_stratum else "all"

        if not TOKEN_RE.fullmatch(wid) or wid in seen_ids:
            raise ValueError(f"Row {line_no} has an invalid or duplicate opaque window_id.")
        if has_stratum and not TOKEN_RE.fullmatch(stratum):
            raise ValueError(f"Row {line_no} has an invalid stratum token.")
        if not BOOL_RE.fullmatch(flagged_raw) or not BOOL_RE.fullmatch(audit_raw):
            raise ValueError(f"Row {line_no} requires binary 0/1 flags for flagged_by_screen and sampled_unflagged_audit.")
        flagged = int(flagged_raw)
        audited = int(audit_raw)
        if flagged == 1 and audited == 1:
            raise ValueError(f"Row {line_no} cannot be both flagged_by_screen=1 and sampled_unflagged_audit=1.")

        reviewed = (flagged == 1) or (audited == 1)
        if reviewed:
            if disp not in REVIEWED_DISPOSITIONS:
                raise ValueError(f"Row {line_no} requires disposition in corroborated|false_lead|unresolved for reviewed windows.")
        else:
            if disp not in UNREVIEWED_DISPOSITIONS:
                raise ValueError(f"Row {line_no} is unreviewed and must have empty or not_reviewed disposition.")
            disp = "not_reviewed"

        if not MINUTES_RE.fullmatch(mins_raw):
            raise ValueError(f"Row {line_no} requires an integer analyst_minutes between 0 and 10000.")
        mins = int(mins_raw)
        if not reviewed and mins != 0:
            raise ValueError(f"Row {line_no} is unreviewed and must have analyst_minutes=0.")

        rank: int | None
        if rank_raw == "":
            rank = None
        elif RANK_RE.fullmatch(rank_raw):
            rank = int(rank_raw)
        else:
            raise ValueError(f"Row {line_no} requires a positive integer baseline_rank_busy or blank.")

        seen_ids.add(wid)
        rows.append(
            {
                "window_id": wid,
                "flagged_by_screen": flagged,
                "sampled_unflagged_audit": audited,
                "disposition": disp,
                "analyst_minutes": mins,
                "baseline_rank_busy": rank,
                "stratum": stratum,
            }
        )

    if not rows:
        raise ValueError("No ledger rows found.")
    return rows


def _stratified_bootstrap_missed(
    strata_spec: list[dict[str, int]],
    draws: int = 2000,
    seed: int = 20261227,
) -> list[float] | None:
    """Deterministic stratified bootstrap 95% CI for Horvitz-Thompson missed count."""
    if draws <= 0 or not strata_spec:
        return None
    if all(s["auditedUnflagged"] == 0 for s in strata_spec):
        return None
    rng = random.Random(seed)
    estimates: list[float] = []
    # Prebuild binary outcome vectors per sampled stratum
    vectors: list[tuple[int, int, list[int]]] = []
    for s in strata_spec:
        n_a = s["auditedUnflagged"]
        if n_a <= 0:
            continue
        n_u = s["totalUnflagged"]
        y_a = s["auditedCorroborated"]
        vectors.append((n_u, n_a, [1] * y_a + [0] * (n_a - y_a)))
    if not vectors:
        return None
    for _ in range(draws):
        tot = 0.0
        for n_u, n_a, vec in vectors:
            hits = sum(vec[rng.randrange(n_a)] for _ in range(n_a))
            tot += (n_u / n_a) * hits
        estimates.append(tot)
    estimates.sort()
    lo_idx = int(0.025 * (draws - 1))
    hi_idx = int(0.975 * (draws - 1))
    return [estimates[lo_idx], estimates[hi_idx]]


def horvitz_thompson_missed(
    strata_spec: list[dict[str, int]],
    bootstrap_draws: int = 2000,
    seed: int = 20261227,
) -> dict[str, Any]:
    """Horvitz-Thompson / stratified unflagged missed-series estimator with Wilson & bootstrap 95% CIs."""
    pop_total = sum(s["totalUnflagged"] for s in strata_spec)
    aud_total = sum(s["auditedUnflagged"] for s in strata_spec)
    corr_total = sum(s["auditedCorroborated"] for s in strata_spec)
    unres_total = sum(s["auditedUnresolved"] for s in strata_spec)
    warnings: list[str] = []

    if pop_total == 0:
        return {
            "totalUnflagged": 0,
            "auditedUnflagged": 0,
            "auditedCorroborated": 0,
            "auditedUnresolved": 0,
            "samplingFraction": 1.0,
            "estimatedMissed": 0.0,
            "estimatedMissedUpperUnresolved": 0.0,
            "wilsonRate": {"rate": 0.0, "low": 0.0, "high": 0.0},
            "ci95Wilson": [0.0, 0.0],
            "ci95Bootstrap": [0.0, 0.0],
            "fpcStandardError": 0.0,
            "strata": strata_spec,
            "warnings": [],
        }

    if aud_total == 0:
        warnings.append(
            "NO_UNFLAGGED_AUDIT: Zero unflagged windows were audited; missed-series counts, "
            "total prevalence and Review-All net benefit cannot be estimated without verification bias."
        )
        return {
            "totalUnflagged": pop_total,
            "auditedUnflagged": 0,
            "auditedCorroborated": 0,
            "auditedUnresolved": 0,
            "samplingFraction": 0.0,
            "estimatedMissed": None,
            "estimatedMissedUpperUnresolved": None,
            "wilsonRate": {"rate": None, "low": None, "high": None},
            "ci95Wilson": None,
            "ci95Bootstrap": None,
            "fpcStandardError": None,
            "strata": strata_spec,
            "warnings": warnings,
        }

    ht_missed = 0.0
    ht_upper = 0.0
    ht_var = 0.0
    has_unsampled = False
    for s in strata_spec:
        n_u = s["totalUnflagged"]
        n_a = s["auditedUnflagged"]
        y_a = s["auditedCorroborated"]
        u_a = s["auditedUnresolved"]
        if n_u > 0 and n_a == 0:
            has_unsampled = True
            continue
        if n_a > 0:
            w = n_u / n_a
            p_hat = y_a / n_a
            ht_missed += w * y_a
            ht_upper += w * (y_a + u_a)
            if n_a > 1 and n_u > 1:
                fpc = (n_u - n_a) / n_u
                s2 = (n_a * p_hat * (1.0 - p_hat)) / (n_a - 1)
                ht_var += (n_u * n_u) * fpc * (s2 / n_a)

    if has_unsampled:
        warnings.append(
            "UNSAMPLED_STRATUM: At least one non-empty unflagged stratum had zero audited windows; "
            "Estimates cover sampled strata only. Whole-cohort prevalence and review-all benefit withheld."
        )
    if aud_total < MIN_AUDIT_SAMPLE:
        warnings.append(
            f"UNDERPOWERED_UNFLAGGED_AUDIT: Only {aud_total} unflagged windows were audited "
            f"(<{MIN_AUDIT_SAMPLE}); missed-series and net-benefit bounds are wide."
        )

    se = math.sqrt(max(0.0, ht_var))
    if len(strata_spec) == 1:
        w_int = wilson_interval(corr_total, aud_total)
        ci_low = max(float(corr_total), (w_int["low"] or 0.0) * pop_total)
        ci_high = min(float(pop_total), (w_int["high"] or 0.0) * pop_total)
    else:
        eff_p = min(1.0, max(0.0, ht_missed / pop_total)) if pop_total > 0 else 0.0
        w_int = wilson_interval(eff_p * aud_total, aud_total)
        ci_low = max(float(corr_total), min(ht_missed, (w_int["low"] or 0.0) * pop_total))
        ci_high = min(float(pop_total), max(ht_missed + Z95 * se, (w_int["high"] or 0.0) * pop_total))

    boot_ci = _stratified_bootstrap_missed(strata_spec, draws=bootstrap_draws, seed=seed)
    return {
        "totalUnflagged": pop_total,
        "auditedUnflagged": aud_total,
        "auditedCorroborated": corr_total,
        "auditedUnresolved": unres_total,
        "samplingFraction": aud_total / pop_total,
        "estimatedMissed": ht_missed,
        "estimatedMissedUpperUnresolved": ht_upper,
        "wilsonRate": w_int,
        "ci95Wilson": [ci_low, ci_high],
        "ci95Bootstrap": boot_ci,
        "fpcStandardError": se,
        "strata": strata_spec,
        "warnings": warnings,
    }


def evaluate_ledger(
    rows: list[dict[str, Any]],
    total_unflagged_override: int | None = None,
    minutes_per_window_override: float | None = None,
    decision_threshold: float = 0.20,
    bootstrap_draws: int = 2000,
    seed: int = 20261227,
) -> dict[str, Any]:
    """Compute operational metrics, Horvitz-Thompson missed series, lift and decision curves."""
    flagged_rows = [r for r in rows if r["flagged_by_screen"] == 1]
    unflagged_rows = [r for r in rows if r["flagged_by_screen"] == 0]
    audited_rows = [r for r in unflagged_rows if r["sampled_unflagged_audit"] == 1]

    if total_unflagged_override is not None:
        if total_unflagged_override < len(unflagged_rows):
            raise ValueError("--total-unflagged cannot be smaller than unflagged rows present in CSV.")
        total_unflagged = total_unflagged_override
    else:
        total_unflagged = len(unflagged_rows)

    total_windows = len(flagged_rows) + total_unflagged
    if total_windows <= 0:
        raise ValueError("Ledger contains zero windows.")

    reviewed_all = flagged_rows + audited_rows
    observed_mins = [r["analyst_minutes"] for r in reviewed_all if r["analyst_minutes"] > 0]
    if minutes_per_window_override is not None:
        if minutes_per_window_override <= 0:
            raise ValueError("--minutes-per-window must be strictly positive.")
        ref_minutes = float(minutes_per_window_override)
    elif observed_mins:
        ref_minutes = sum(observed_mins) / len(observed_mins)
    else:
        ref_minutes = DEFAULT_MINUTES_PER_WINDOW

    # Screen arm empirical metrics
    s_tp = sum(1 for r in flagged_rows if r["disposition"] == "corroborated")
    s_fp = sum(1 for r in flagged_rows if r["disposition"] == "false_lead")
    s_unres = sum(1 for r in flagged_rows if r["disposition"] == "unresolved")
    s_mins = sum(r["analyst_minutes"] for r in flagged_rows)
    screen_metrics = analyst_time_metrics(
        tp=s_tp,
        fp=s_fp,
        unresolved=s_unres,
        total_minutes=float(s_mins),
        minutes_per_window=ref_minutes,
    )

    # Stratified Horvitz-Thompson unflagged audit
    strata_names = sorted({r["stratum"] for r in rows})
    strata_spec: list[dict[str, Any]] = []
    if len(strata_names) == 1:
        a_corr = sum(1 for r in audited_rows if r["disposition"] == "corroborated")
        a_fp = sum(1 for r in audited_rows if r["disposition"] == "false_lead")
        a_unres = sum(1 for r in audited_rows if r["disposition"] == "unresolved")
        strata_spec.append(
            {
                "stratum": strata_names[0],
                "totalUnflagged": total_unflagged,
                "auditedUnflagged": len(audited_rows),
                "auditedCorroborated": a_corr,
                "auditedFalseLead": a_fp,
                "auditedUnresolved": a_unres,
            }
        )
    else:
        if total_unflagged_override is not None and total_unflagged_override != len(unflagged_rows):
            raise ValueError(
                "--total-unflagged override cannot be used with multiple strata unless "
                "all unflagged rows are listed in the CSV with their stratum."
            )
        for st in strata_names:
            st_u = [r for r in unflagged_rows if r["stratum"] == st]
            st_a = [r for r in st_u if r["sampled_unflagged_audit"] == 1]
            strata_spec.append(
                {
                    "stratum": st,
                    "totalUnflagged": len(st_u),
                    "auditedUnflagged": len(st_a),
                    "auditedCorroborated": sum(1 for r in st_a if r["disposition"] == "corroborated"),
                    "auditedFalseLead": sum(1 for r in st_a if r["disposition"] == "false_lead"),
                    "auditedUnresolved": sum(1 for r in st_a if r["disposition"] == "unresolved"),
                }
            )

    audit = horvitz_thompson_missed(strata_spec, bootstrap_draws=bootstrap_draws, seed=seed)
    warnings = list(audit["warnings"])

    est_total_pos: float | None = None
    est_total_fp: float | None = None
    est_prevalence: float | None = None
    est_fl_prevalence: float | None = None
    # Extrapolating to a stratum with no audit is unidentified.
    complete_audit = all(s["totalUnflagged"] == 0 or s["auditedUnflagged"] > 0 for s in strata_spec)
    if audit["estimatedMissed"] is not None and complete_audit:
        est_total_pos = float(s_tp) + float(audit["estimatedMissed"])
        est_prevalence = min(1.0, est_total_pos / total_windows)
        # Estimate total false leads across cohort using same stratified HT weights
        ht_unflagged_fp = 0.0
        for s in strata_spec:
            if s["auditedUnflagged"] > 0:
                ht_unflagged_fp += (s["totalUnflagged"] / s["auditedUnflagged"]) * s["auditedFalseLead"]
        est_total_fp = float(s_fp) + ht_unflagged_fp
        est_fl_prevalence = min(max(0.0, 1.0 - est_prevalence), est_total_fp / total_windows)

    # Busy-location baseline at matched review workload K = len(flagged_rows)
    k_budget = len(flagged_rows)
    ranked_rows = [r for r in rows if r["baseline_rank_busy"] is not None]
    busy_summary: dict[str, Any] | None = None
    busy_strategy: dict[str, Any] | None = None
    lift: dict[str, Any] | None = None

    if k_budget > 0 and ranked_rows:
        top_k = [r for r in ranked_rows if r["baseline_rank_busy"] <= k_budget]
        # A population-wide audit rate cannot stand in for outcomes at the
        # busiest points. Require every rank, exactly once, with a review.
        complete_ranks = sorted(r["baseline_rank_busy"] for r in top_k) == list(range(1, k_budget + 1))
        if not complete_ranks or any(not (r["flagged_by_screen"] or r["sampled_unflagged_audit"]) for r in top_k):
            warnings.append(
                "BUSY_BASELINE_PARTIAL_VERIFICATION: Busy comparison, lift and curve withheld. "
                "Every top-K rank must occur exactly once and have a review."
            )
        else:
            b_tp = float(sum(r["disposition"] == "corroborated" for r in top_k))
            b_fp = float(sum(r["disposition"] == "false_lead" for r in top_k))
            b_unres = float(sum(r["disposition"] == "unresolved" for r in top_k))
            b_mins = float(sum(r["analyst_minutes"] for r in top_k)) or k_budget * ref_minutes

            busy_metrics = analyst_time_metrics(
                tp=b_tp,
                fp=b_fp,
                unresolved=b_unres,
                total_minutes=b_mins,
                minutes_per_window=ref_minutes,
            )
            busy_summary = {
                **busy_metrics,
                "budgetK": k_budget,
                "verifiedInTopK": k_budget,
                "unverifiedInTopK": 0,
                "partialVerification": False,
            }
            busy_strategy = {
                "id": "busy_baseline",
                "label": "Busy-Location Baseline",
                "tp": b_tp,
                "fp": b_fp,
                "unresolved": b_unres,
            }
            lift = workload_matched_lift(
                screen_tp=float(s_tp),
                screen_reviewed=float(len(flagged_rows)),
                baseline_tp=b_tp,
                baseline_reviewed=float(k_budget),
                total_positive=est_total_pos,
                total_windows=float(total_windows),
            )

    strategies = [
        {
            "id": "recurrence_screen",
            "label": "Recurrence Screen",
            "tp": float(s_tp),
            "fp": float(s_fp),
            "unresolved": float(s_unres),
        }
    ]
    if busy_strategy is not None:
        strategies.append(busy_strategy)

    dca = decision_curve(
        total_windows=float(total_windows),
        strategies=strategies,
        thresholds=DEFAULT_THRESHOLDS,
        minutes_per_window=ref_minutes,
        prevalence=est_prevalence,
        false_lead_prevalence=est_fl_prevalence,
    )

    breakeven: dict[str, Any] | None = None
    if est_total_pos is not None and est_total_pos > 0 and total_windows > est_total_pos:
        se = min(1.0, s_tp / est_total_pos)
        fpr = min(1.0, s_fp / (total_windows - est_total_pos))
        breakeven = breakeven_false_lead_tolerance(
            sensitivity=se,
            fpr=fpr,
            threshold=decision_threshold,
            minutes_per_window=ref_minutes,
        )

    return {
        "notice": NOTICE,
        "cohort": {
            "totalWindows": total_windows,
            "flaggedWindows": len(flagged_rows),
            "unflaggedWindows": total_unflagged,
            "auditedUnflaggedWindows": len(audited_rows),
            "referenceMinutesPerWindow": ref_minutes,
            "estimatedTotalPositive": est_total_pos,
            "estimatedCohortPrevalence": est_prevalence,
        },
        "screen": screen_metrics,
        "unflaggedAudit": audit,
        "busyBaseline": busy_summary,
        "lift": lift,
        "decisionCurve": dca,
        "breakeven": breakeven,
        "warnings": warnings,
    }


def _fmt_pct(v: float | None) -> str:
    return "n/a" if v is None else f"{100.0 * v:.1f}%"


def _fmt_num(v: float | None, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def render_markdown(report: dict[str, Any]) -> str:
    """Render human-readable Markdown operational review report."""
    c = report["cohort"]
    s = report["screen"]
    a = report["unflaggedAudit"]
    b = report["busyBaseline"]
    l = report["lift"]
    dca = report["decisionCurve"]

    lines = [
        "# Operational Review Ledger Report",
        "",
        f"> {report['notice']}",
        "",
        "## Cohort Summary",
        f"- Total candidate windows: **{c['totalWindows']}** "
        f"(Flagged: **{c['flaggedWindows']}**, Unflagged: **{c['unflaggedWindows']}**, "
        f"Audited unflagged: **{c['auditedUnflaggedWindows']}**)",
        f"- Reference analyst time per window: **{_fmt_num(c['referenceMinutesPerWindow'], 1)} min**",
        f"- Estimated total corroborated windows (flagged + HT unflagged): "
        f"**{_fmt_num(c['estimatedTotalPositive'], 2)}** "
        f"(cohort prevalence: **{_fmt_pct(c['estimatedCohortPrevalence'])}**)",
        "",
        "## Recurrence Screen Empirical Outcomes",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Reviewed (flagged) windows | {int(s['reviewed'])} |",
        f"| Corroborated findings | {int(s['corroborated'])} |",
        f"| False leads | {int(s['falseLeads'])} |",
        f"| Unresolved cases (kept distinct) | {int(s['unresolved'])} ({_fmt_pct(s['unresolvedShare'])}) |",
        f"| Precision (among resolved) | {_fmt_pct(s['precisionResolved'])} |",
        f"| Precision (conservative, unresolved as non-corroborated) | {_fmt_pct(s['precisionConservative'])} |",
        f"| False-lead rate (among resolved) | {_fmt_pct(s['falseLeadRateResolved'])} |",
        f"| Analyst minutes per corroborated discovery | {_fmt_num(s['minutesPerCorroborated'], 1)} min |",
        f"| Yield per 100 spent analyst-hours | {_fmt_num(s['yieldPer100SpentHours'], 2)} findings |",
        "",
        "## Unflagged Audit (Horvitz–Thompson estimate of missed windows)",
        f"- Audited unflagged sample: **{a['auditedUnflagged']} / {a['totalUnflagged']}** "
        f"({_fmt_pct(a['samplingFraction'])}); corroborated in audit: **{a['auditedCorroborated']}**, "
        f"unresolved: **{a['auditedUnresolved']}**",
        f"- Estimated missed corroborated windows in unflagged pool: "
        f"**{_fmt_num(a['estimatedMissed'], 2)}**",
    ]
    if a["ci95Wilson"] is not None:
        lines.append(
            f"- 95% Wilson CI (scaled): **[{a['ci95Wilson'][0]:.2f}, {a['ci95Wilson'][1]:.2f}]**"
        )
    if a["ci95Bootstrap"] is not None:
        lines.append(
            f"- 95% Stratified Bootstrap CI: **[{a['ci95Bootstrap'][0]:.2f}, {a['ci95Bootstrap'][1]:.2f}]**"
        )

    if b is not None and l is not None:
        lines.extend(
            [
                "",
                "## Workload-Matched Baseline Comparison",
                f"- Busy-Location Baseline (top-{b['budgetK']}): "
                f"corroborated = **{_fmt_num(b['corroborated'], 2)}**, "
                f"precision (conservative) = **{_fmt_pct(b['precisionConservative'])}**, "
                f"minutes/corroborated = **{_fmt_num(b['minutesPerCorroborated'], 1)} min**",
                f"- Lift vs Busy-Location Baseline: precision **{_fmt_num(l['precisionLiftVsBaseline'], 2)}×**, "
                f"recall **{_fmt_num(l['recallLiftVsBaseline'], 2)}×**, "
                f"Δ findings per 100 reviews = **{_fmt_num(l['deltaTpPer100Reviews'], 1)}**",
                f"- Lift vs Workload-Matched Random Sampling: **{_fmt_num(l['liftVsRandom'], 2)}×** "
                f"(expected random corroborated = {_fmt_num(l['expectedRandomTp'], 2)})",
            ]
        )

    # Decision curve table at selected thresholds
    lines.extend(
        [
            "",
            "## Decision-curve net benefit (scaled to 100 hours of candidate capacity)",
            "| Threshold p_t | Max False Leads / Finding | Recurrence Screen | Busy Baseline | Review All | Review None |",
            "| ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    key_pts = {0.04, 0.10, 0.16, 0.20, 0.30, 0.40, 0.50}
    c_rec = dca["curves"]["recurrence_screen"]["netBenefitPer100h"]
    c_busy = dca["curves"].get("busy_baseline", {}).get("netBenefitPer100h")
    c_all = dca["curves"].get("review_all", {}).get("netBenefitPer100h")
    for idx, pt in enumerate(dca["thresholds"]):
        if round(pt, 2) not in key_pts:
            continue
        max_fl = (1.0 - pt) / pt
        lines.append(
            f"| {pt:.2f} | {max_fl:.1f} | {c_rec[idx]:+.2f} | "
            f"{('n/a' if c_busy is None else f'{c_busy[idx]:+.2f}')} | "
            f"{('n/a' if c_all is None else f'{c_all[idx]:+.2f}')} | 0.00 |"
        )

    if report["warnings"]:
        lines.extend(["", "## Methodological Warnings"])
        for w in report["warnings"]:
            lines.append(f"- **WARNING:** {w}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("csv", type=Path, help="Local aggregate operational review ledger CSV")
    parser.add_argument(
        "--total-unflagged",
        type=int,
        default=None,
        help="Total unflagged candidate windows in cohort (if CSV lists only reviewed/audited windows)",
    )
    parser.add_argument(
        "--minutes-per-window",
        type=float,
        default=None,
        help="Reference analyst minutes per window for net-benefit scaling (default: empirical mean or 45)",
    )
    parser.add_argument(
        "--decision-threshold",
        type=float,
        default=0.20,
        help="Operating threshold probability p_t in (0,1) for breakeven frontier (default: 0.20)",
    )
    parser.add_argument(
        "--bootstrap-draws",
        type=int,
        default=2000,
        help="Deterministic stratified bootstrap draws for unflagged audit CI (default: 2000)",
    )
    parser.add_argument("--seed", type=int, default=20261227, help="Deterministic RNG seed")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON report")
    args = parser.parse_args(argv)

    try:
        with args.csv.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = read_ledger(fh)
        report = evaluate_ledger(
            rows,
            total_unflagged_override=args.total_unflagged,
            minutes_per_window_override=args.minutes_per_window,
            decision_threshold=args.decision_threshold,
            bootstrap_draws=args.bootstrap_draws,
            seed=args.seed,
        )
    except (OSError, UnicodeError, csv.Error):
        parser.error("Could not read a valid UTF-8 aggregate review ledger CSV.")
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
