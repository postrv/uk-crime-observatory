#!/usr/bin/env python3
"""Offline authorised-partner retrospective validation harness for recurrence screening.

Implements the exact validation protocol specified in docs/PATTERN_REVIEW.md:
  - Strict opaque-token aggregate schema (rejects extra columns, malformed dates, PII).
  - Whole-series-grouped temporal and cross-force holdout (never splits a linked series).
  - Bit-exact Python implementation of site/recurrence.js (Mulberry32 month-label shuffle,
    preserving category x site x month margins, B=999 draws, Holm step-down across same & adjacent).
  - Head-to-head comparison against Simple Busy-Location Baseline and exact Hypergeometric
    Workload-Matched Random Sampling at matched analyst review budget.
  - Stratified unflagged audit (--audit-unflagged-frac) with Horvitz-Thompson missed estimate.
  - Operational metrics: confirmed series recovered (recall), missed series, false leads,
    unresolved cases, precision/FLR, tie-averaged AUPRC, lift, analyst minutes per
    corroborated discovery, and Vickers-Elkin decision-curve net benefit per 100 analyst-hours.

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
from collections import defaultdict
from pathlib import Path
from typing import Any

# Ensure sibling stats/review_ledger.py imports cleanly whether invoked from repo root or extracted kit.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

import review_ledger as rl  # noqa: E402

DRAWS = 999
MULBERRY32_SEED = 0x5E1734AD
MASK32 = 0xFFFFFFFF

REQUIRED_HEADER = [
    "incident_id",
    "site_id",
    "month",
    "category",
    "series_id",
    "confirmation_status",
]
OPTIONAL_FORCE_HEADER = REQUIRED_HEADER + ["force_id"]

CONFIRMATION_STATUSES = frozenset({"confirmed", "possible", "rejected", "unresolved"})
POLICE_UK_CATEGORIES = frozenset(
    {
        "anti-social-behaviour",
        "bicycle-theft",
        "burglary",
        "criminal-damage-arson",
        "drugs",
        "other-crime",
        "other-theft",
        "possession-of-weapons",
        "public-order",
        "robbery",
        "shoplifting",
        "theft-from-the-person",
        "vehicle-crime",
        "violent-crime",
    }
)

# Strict opaque-token regexes reject spaces, names, emails, postcodes, addresses and narratives.
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
SITE_RE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
MONTH_RE = re.compile(r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")
SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")

NOTICE = (
    "Authorised offline retrospective validation on anonymised aggregate ground-truth tables only. "
    "No personal data, offender identities or case narratives may enter this tool. "
    "Whole linked series are kept intact across temporal and cross-force holdouts."
)


def _choose2(n: int) -> int:
    return n * (n - 1) // 2


def _month_serial(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:7])


def _imul32(a: int, b: int) -> int:
    return (a * b) & MASK32


def mulberry32(seed: int = MULBERRY32_SEED):
    """Exact bit-for-bit replica of site/recurrence.js Mulberry32 PRNG."""
    state = seed & MASK32

    def rand() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & MASK32
        x = _imul32(state ^ (state >> 15), 1 | state)
        x = (x ^ ((x + _imul32(x ^ (x >> 7), 61 | x)) & MASK32)) & MASK32
        return ((x ^ (x >> 14)) & MASK32) / 4294967296.0

    return rand


def recurrence_screen(
    incidents: list[dict[str, Any]],
    months: list[str],
    *,
    draws: int = DRAWS,
    seed: int = MULBERRY32_SEED,
    restrict_police_uk_categories: bool = False,
    max_incidents: int = 15000,
) -> dict[str, Any]:
    """Exact Python implementation of site/recurrence.js permutation screen.

    Preserves exact category x site x month margins, unordered same-month & adjacent-month
    pairs, non-consecutive month gap barrier, Mulberry32 partial Fisher-Yates shuffles,
    Holm step-down over the 2 prespecified tests, and exact leave-one-site-out sensitivity.
    Also returns per-window and per-site-window excess scores for offline validation.
    """
    n_input = len(incidents)

    def withhold(reason: str, used: int = 0) -> dict[str, Any]:
        return {
            "ok": False,
            "reason": reason,
            "used": used,
            "excluded": n_input - used,
            "permutations": 0,
            "tests": [],
            "windows": [],
            "all_period_windows": [],
            "site_windows": [],
        }

    if n_input > max_incidents:
        return withhold(f"More than {max_incidents:,} reports. Choose a smaller area or single category.")
    if not months or len(months) > 60 or not all(isinstance(m, str) and MONTH_RE.fullmatch(m) for m in months):
        return withhold("Use a valid list of audited months, up to 60 months.")

    sorted_months = sorted(set(months))
    month_idx = {m: i for i, m in enumerate(sorted_months)}

    # Deduplicate by (month, incident_id) and discard conflicting duplicates (matching recurrence.js)
    reports: dict[Any, tuple[str, Any, int] | None] = {}
    anon_seq = 0
    for inc in incidents:
        if not isinstance(inc, dict):
            continue
        m_val = inc.get("month")
        cat = inc.get("category")
        if m_val not in month_idx or not isinstance(cat, str):
            continue
        if restrict_police_uk_categories and cat not in POLICE_UK_CATEGORIES:
            continue
        raw_site = inc.get("site_id")
        if raw_site is None:
            raw_site = inc.get("street_id")
        if raw_site is None and isinstance(inc.get("location"), dict):
            raw_site = (inc["location"].get("street") or {}).get("id")
        if isinstance(raw_site, int) and not isinstance(raw_site, bool):
            if raw_site <= 0:
                continue
            site: Any = raw_site
        elif isinstance(raw_site, str) and raw_site.strip():
            s_clean = raw_site.strip()
            if s_clean.isdigit():
                s_num = int(s_clean)
                if s_num <= 0:
                    continue
                site = s_num
            elif SITE_RE.fullmatch(s_clean):
                site = s_clean
            else:
                continue
        else:
            continue

        mi = month_idx[m_val]
        pid = inc.get("persistent_id")
        iid = inc.get("incident_id", inc.get("id"))
        if isinstance(pid, str) and pid.strip():
            key: Any = f"{mi}:pid:{pid.strip()}"
        elif iid is not None and str(iid).strip():
            key = f"{mi}:id:{str(iid).strip()}"
        else:
            anon_seq += 1
            key = ("anon", anon_seq)

        rec = (cat, site, mi)
        if key not in reports:
            reports[key] = rec
        else:
            old = reports[key]
            if old is not None and (old[1] != site or old[0] != cat):
                reports[key] = None

    # Group counts: category -> site -> counts[len(months)]
    groups: dict[str, dict[Any, list[int]]] = {}
    populated: dict[int, Any] = {}
    sites: dict[Any, dict[str, Any]] = {}
    used = 0
    n_months = len(sorted_months)

    for rec in reports.values():
        if rec is None:
            continue
        cat, site, mi = rec
        cat_rows = groups.setdefault(cat, {})
        if site not in cat_rows:
            cat_rows[site] = [0] * n_months
        cat_rows[site][mi] += 1
        if site not in sites:
            sites[site] = {"n": 0, "soleMonths": 0, "observed": [0, 0], "removedExpected": [0.0, 0.0]}
        sites[site]["n"] += 1
        if mi not in populated:
            populated[mi] = site
        elif populated[mi] != site:
            populated[mi] = None
        used += 1

    for sole_site in populated.values():
        if sole_site is not None:
            sites[sole_site]["soleMonths"] += 1

    if used < 20 or len(sites) < 3 or len(populated) < 3:
        return withhold(
            "At least 20 usable reports, three populated months and three distinct locations are needed.",
            used,
        )

    slots = [1]
    for i in range(1, n_months):
        step = 1 if _month_serial(sorted_months[i]) == _month_serial(sorted_months[i - 1]) + 1 else 2
        slots.append(slots[-1] + step)

    tests: list[dict[str, Any]] = [
        {"key": "same", "observed": 0, "expected": 0.0},
        {"key": "adjacent", "observed": 0, "expected": 0.0},
    ]
    display_windows: list[dict[str, Any]] = []
    all_period_windows: list[dict[str, Any]] = []
    site_windows: list[dict[str, Any]] = []
    strata: list[tuple[list[int], list[int]]] = []

    for cat in sorted(groups.keys()):
        rows = groups[cat]
        totals = [0] * n_months
        sizes: list[int] = []
        cells = []
        for i in range(n_months):
            cells.append({"i": i, "j": i, "left": 0, "right": 0, "pairs": 0, "sites": 0, "max_site": 0})
            if i + 1 < n_months and slots[i + 1] == slots[i] + 1:
                cells.append({"i": i, "j": i + 1, "left": 0, "right": 0, "pairs": 0, "sites": 0, "max_site": 0})

        all_n = 0
        street_pairs = 0
        site_totals: dict[Any, int] = {}
        for site_key, counts in rows.items():
            sz = sum(counts)
            site_totals[site_key] = sz
            for i in range(n_months):
                totals[i] += counts[i]
            all_n += sz
            if sz >= 2:
                sizes.append(sz)
                street_pairs += _choose2(sz)
            for cell in cells:
                i, j = cell["i"], cell["j"]
                w_cnt = counts[i] if i == j else (counts[i] + counts[j])
                if w_cnt > cell["max_site"]:
                    cell["max_site"] = w_cnt
                pairs = _choose2(counts[i]) if i == j else counts[i] * counts[j]
                if pairs == 0:
                    continue
                cell["sites"] += 1
                cell["pairs"] += pairs
                cell["left"] += counts[i]
                if i != j:
                    cell["right"] += counts[j]

        if street_pairs == 0:
            continue

        denom_all = _choose2(all_n)
        for cell in cells:
            i, j = cell["i"], cell["j"]
            month_pairs = _choose2(totals[i]) if i == j else totals[i] * totals[j]
            expected = street_pairs * (month_pairs / denom_all)
            t_idx = 0 if i == j else 1
            tests[t_idx]["observed"] += cell["pairs"]
            tests[t_idx]["expected"] += expected
            public_ok = (
                cell["sites"] >= 3
                and cell["left"] >= 5
                and (i == j or cell["right"] >= 5)
                and cell["pairs"] > expected + 1e-8
            )
            w_obj = {
                "category": cat,
                "from": sorted_months[i],
                "to": sorted_months[j],
                "timing": "same" if i == j else "adjacent",
                "reports": cell["left"] + cell["right"],
                "total_window_reports": totals[i] if i == j else totals[i] + totals[j],
                "max_site_reports": cell["max_site"],
                "pairs": cell["pairs"],
                "expected": expected,
                "excess": cell["pairs"] - expected,
                "sites": cell["sites"],
                "public_display_eligible": public_ok,
            }
            all_period_windows.append(w_obj)
            if public_ok:
                display_windows.append(
                    {
                        "category": cat,
                        "from": sorted_months[i],
                        "to": sorted_months[j],
                        "reports": cell["left"] + cell["right"],
                        "pairs": cell["pairs"],
                        "expected": expected,
                        "sites": cell["sites"],
                    }
                )

            # Site-window decomposition: exact margin-conditioned pair excess per (site, window)
            # Note: sum_s O_{s,i,j} == cell["pairs"] and sum_s E_{s,i,j} == expected exactly!
            prob_cell = month_pairs / denom_all
            for site_key, counts in rows.items():
                w_count = counts[i] if i == j else (counts[i] + counts[j])
                if w_count == 0:
                    continue
                s_tot = site_totals[site_key]
                obs_s = _choose2(counts[i]) if i == j else counts[i] * counts[j]
                exp_s = _choose2(s_tot) * prob_cell
                site_windows.append(
                    {
                        "category": cat,
                        "site_id": site_key,
                        "from": sorted_months[i],
                        "to": sorted_months[j],
                        "timing": "same" if i == j else "adjacent",
                        "window_reports": w_count,
                        "site_total_reports": s_tot,
                        "pairs": obs_s,
                        "expected": exp_s,
                        "excess": obs_s - exp_s,
                    }
                )

        # Exact leave-one-site-out margin adjustments (matches recurrence.js lines 118-131)
        for site_key, counts in rows.items():
            d = sites[site_key]
            n_s = site_totals[site_key]
            after = 0.0 if (all_n - n_s) < 2 else (street_pairs - _choose2(n_s)) / _choose2(all_n - n_s)
            for cell in cells:
                i, j = cell["i"], cell["j"]
                k = 0 if i == j else 1
                a_rem = totals[i] - counts[i]
                b_rem = totals[j] - counts[j]
                d["observed"][k] += _choose2(counts[i]) if i == j else counts[i] * counts[j]
                before_p = _choose2(totals[i]) if i == j else totals[i] * totals[j]
                after_p = _choose2(a_rem) if i == j else a_rem * b_rem
                d["removedExpected"][k] += street_pairs * (before_p / denom_all) - after * after_p

        labels: list[int] = []
        for i in range(n_months):
            labels.extend([slots[i]] * totals[i])
        sizes.sort(reverse=True)
        strata.append((labels, sizes))

    if not strata:
        return withhold("No location has multiple reports in the same category.", used)

    # Monte Carlo partial Fisher-Yates permutation test (exact match to recurrence.js simulate())
    # Note: bind local variables + inline mulberry32 state for fast pure-Python execution (bit-exact).
    buf_len = slots[-1] + 2
    zero_buf = [0] * buf_len
    exceed0 = 0
    exceed1 = 0
    varied0 = False
    varied1 = False
    obs0 = tests[0]["observed"]
    obs1 = tests[1]["observed"]
    s_state = seed & MASK32
    inv_2_32 = 1.0 / 4294967296.0
    _int = int

    for _ in range(draws):
        same = 0
        adjacent = 0
        for labels, sizes in strata:
            k = 0
            n_lab = len(labels)
            for sz in sizes:
                counts = zero_buf[:]
                end = k + sz
                while k < end:
                    s_state = (s_state + 0x6D2B79F5) & 0xFFFFFFFF
                    x = ((s_state ^ (s_state >> 15)) * (1 | s_state)) & 0xFFFFFFFF
                    x = (x ^ ((x + (((x ^ (x >> 7)) * (61 | x)) & 0xFFFFFFFF)) & 0xFFFFFFFF)) & 0xFFFFFFFF
                    u = ((x ^ (x >> 14)) & 0xFFFFFFFF) * inv_2_32
                    j = k + _int(u * (n_lab - k))
                    t = labels[j]
                    labels[j] = labels[k]
                    labels[k] = t
                    k += 1
                    c_t = counts[t]
                    same += c_t
                    counts[t] = c_t + 1
                    adjacent += counts[t - 1] + counts[t + 1]
        if same >= obs0:
            exceed0 += 1
        if same != obs0:
            varied0 = True
        if adjacent >= obs1:
            exceed1 += 1
        if adjacent != obs1:
            varied1 = True
    exceed = [exceed0, exceed1]
    varied = [varied0, varied1]

    for i, test in enumerate(tests):
        test["ratio"] = (test["observed"] / test["expected"]) if test["expected"] > 0 else None
        test["p"] = ((exceed[i] + 1) / (draws + 1)) if varied[i] else None
        test["adjusted"] = None
        test["flagged"] = False

    if all(t["p"] is None for t in tests):
        return withhold("Neither pair count varied when months were shuffled within categories.", used)

    # Holm step-down across the 2 prespecified tests
    ordered = sorted(tests, key=lambda t: 1.0 if t["p"] is None else t["p"])
    prev_adj = 0.0
    for idx, test in enumerate(ordered):
        if test["p"] is None:
            continue
        prev_adj = min(1.0, max(prev_adj, (2 - idx) * test["p"]))
        test["adjusted"] = prev_adj
        test["flagged"] = bool(prev_adj <= 0.05 and test["observed"] > test["expected"])

    # Leave-one-site-out descriptive sensitivity
    for k, test in enumerate(tests):
        if len(sites) < 4 or test["p"] is None:
            test["leaveOneOut"] = None
            continue
        lo, hi = math.inf, -math.inf
        valid = True
        for d in sites.values():
            exp_rem = test["expected"] - d["removedExpected"][k]
            if used - d["n"] < 20 or len(populated) - d["soleMonths"] < 3 or exp_rem < 1e-8:
                valid = False
                break
            ratio = (test["observed"] - d["observed"][k]) / exp_rem
            lo = min(lo, ratio)
            hi = max(hi, ratio)
        test["leaveOneOut"] = [lo, hi] if valid else None

    display_windows.sort(key=lambda w: w["pairs"] - w["expected"], reverse=True)
    return {
        "ok": True,
        "reason": None,
        "used": used,
        "excluded": n_input - used,
        "permutations": draws,
        "tests": tests,
        "windows": display_windows[:5],
        "all_period_windows": all_period_windows,
        "site_windows": site_windows,
    }


def read_partner_series(stream) -> tuple[list[dict[str, Any]], bool]:
    """Strictly validate anonymised partner ground-truth CSV. Never echoes raw invalid fields."""
    reader = csv.reader(stream, strict=True)
    header = next(reader, None)
    if header not in (REQUIRED_HEADER, OPTIONAL_FORCE_HEADER):
        raise ValueError(
            "Expected exact columns: incident_id,site_id,month,category,series_id,confirmation_status "
            "(with optional 7th column force_id)."
        )
    has_force = len(header) == len(OPTIONAL_FORCE_HEADER)
    expected_len = len(header)

    rows: list[dict[str, Any]] = []
    seen_incidents: set[str] = set()
    series_status: dict[str, str] = {}

    for line_no, fields in enumerate(reader, start=2):
        if len(fields) != expected_len:
            raise ValueError(f"Row {line_no} has an unexpected number of columns.")
        iid, site_raw, month, category, series_id, status = fields[:6]
        force_id = fields[6] if has_force else "default_force"

        if not ID_RE.fullmatch(iid) or iid in seen_incidents:
            raise ValueError(f"Row {line_no} has an invalid or duplicate opaque incident_id.")
        if not SITE_RE.fullmatch(site_raw):
            raise ValueError(f"Row {line_no} has an invalid opaque site_id.")
        if not MONTH_RE.fullmatch(month):
            raise ValueError(f"Row {line_no} requires YYYY-MM month format.")
        if not SLUG_RE.fullmatch(category):
            raise ValueError(f"Row {line_no} requires a clean lowercase offence category slug.")
        if series_id != "" and not ID_RE.fullmatch(series_id):
            raise ValueError(f"Row {line_no} has an invalid opaque series_id.")
        if has_force and not SLUG_RE.fullmatch(force_id):
            raise ValueError(f"Row {line_no} has an invalid force_id slug.")

        if series_id == "":
            if status == "":
                status = "unresolved"
            elif status not in CONFIRMATION_STATUSES:
                raise ValueError(
                    f"Row {line_no} has invalid confirmation_status (use confirmed|possible|rejected|unresolved)."
                )
            elif status in ("confirmed", "possible"):
                raise ValueError(
                    f"Row {line_no} has confirmed/possible status with an empty series_id."
                )
        else:
            if status not in CONFIRMATION_STATUSES:
                raise ValueError(
                    f"Row {line_no} requires confirmation_status in confirmed|possible|rejected|unresolved."
                )
            if series_id in series_status and series_status[series_id] != status:
                raise ValueError(
                    f"Row {line_no} assigns conflicting confirmation_status to the same series_id."
                )
            series_status[series_id] = status

        seen_incidents.add(iid)
        rows.append(
            {
                "incident_id": iid,
                "site_id": int(site_raw) if site_raw.isdigit() and int(site_raw) > 0 else site_raw,
                "month": month,
                "category": category,
                "series_id": series_id,
                "confirmation_status": status,
                "force_id": force_id,
            }
        )

    if not rows:
        raise ValueError("No incident rows found.")
    return rows, has_force


def split_whole_series_holdout(
    rows: list[dict[str, Any]],
    *,
    mode: str = "temporal",
    holdout_frac: float = 0.40,
    cutoff_month: str | None = None,
    holdout_forces: list[str] | None = None,
) -> dict[str, Any]:
    """Enforce whole-series-grouped temporal and/or cross-force holdout with zero leakage.

    Any linked series spanning the train/test temporal cutoff or force boundary is quarantined
    from BOTH train and test so no series is ever split across splits and no test month loses
    its background incidents.
    """
    if mode not in ("temporal", "cross-force", "both", "none"):
        raise ValueError("holdout mode must be temporal, cross-force, both, or none.")

    all_months = sorted({r["month"] for r in rows})
    all_forces = sorted({r["force_id"] for r in rows})

    if mode == "none":
        test_series = sorted({r["series_id"] for r in rows if r["series_id"]})
        return {
            "mode": "none",
            "cutoff_month": all_months[0],
            "holdout_forces": all_forces,
            "train_rows": [],
            "test_rows": list(rows),
            "quarantined_rows": [],
            "train_series_ids": [],
            "test_series_ids": test_series,
            "quarantined_boundary_series": [],
            "leakage_detected": False,
        }

    # Determine temporal cutoff
    chosen_cutoff: str | None = None
    if mode in ("temporal", "both"):
        if cutoff_month is not None:
            if not MONTH_RE.fullmatch(cutoff_month):
                raise ValueError("--cutoff-month must use YYYY-MM format.")
            chosen_cutoff = cutoff_month
        else:
            if len(all_months) < 6:
                raise ValueError(
                    "Temporal holdout requires at least 6 distinct months (at least 3 train and 3 test)."
                )
            n_test = max(3, min(len(all_months) - 3, math.ceil(len(all_months) * holdout_frac)))
            chosen_cutoff = all_months[-n_test]

    # Determine held-out forces
    chosen_forces: set[str] | None = None
    if mode in ("cross-force", "both"):
        if holdout_forces:
            missing_f = [f for f in holdout_forces if f not in all_forces]
            if missing_f:
                raise ValueError("Requested holdout force is absent from the input CSV.")
            chosen_forces = set(holdout_forces)
        else:
            if len(all_forces) < 2:
                raise ValueError("Cross-force holdout requires at least 2 distinct force_id values.")
            n_hf = max(1, math.ceil(len(all_forces) * holdout_frac))
            n_hf = min(n_hf, len(all_forces) - 1)
            chosen_forces = set(all_forces[-n_hf:])

    def in_test_region(r: dict[str, Any]) -> bool:
        t_ok = True if chosen_cutoff is None else (r["month"] >= chosen_cutoff)
        f_ok = True if chosen_forces is None else (r["force_id"] in chosen_forces)
        return t_ok and f_ok

    def in_train_region(r: dict[str, Any]) -> bool:
        if mode == "temporal":
            return r["month"] < chosen_cutoff  # type: ignore[operator]
        if mode == "cross-force":
            return r["force_id"] not in chosen_forces  # type: ignore[operator]
        # mode == "both": train strictly precedes cutoff AND lies in non-holdout forces
        return (r["month"] < chosen_cutoff) and (r["force_id"] not in chosen_forces)  # type: ignore[operator]

    # Group all non-empty series_id records to detect boundary straddlers
    series_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["series_id"]:
            series_groups[r["series_id"]].append(r)

    series_assignment: dict[str, str] = {}
    quarantined_series: list[str] = []
    for sid, grp in sorted(series_groups.items()):
        all_in_test = all(in_test_region(r) for r in grp)
        all_in_train = all(in_train_region(r) for r in grp)
        if all_in_test:
            series_assignment[sid] = "test"
        elif all_in_train:
            series_assignment[sid] = "train"
        else:
            series_assignment[sid] = "quarantined"
            quarantined_series.append(sid)

    train_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    quarantined_rows: list[dict[str, Any]] = []

    for r in rows:
        sid = r["series_id"]
        if sid:
            dest = series_assignment[sid]
            if dest == "test":
                test_rows.append(r)
            elif dest == "train":
                train_rows.append(r)
            else:
                quarantined_rows.append(r)
        else:
            if in_test_region(r):
                test_rows.append(r)
            elif in_train_region(r):
                train_rows.append(r)
            else:
                quarantined_rows.append(r)

    train_sids = sorted({r["series_id"] for r in train_rows if r["series_id"]})
    test_sids = sorted({r["series_id"] for r in test_rows if r["series_id"]})
    leakage = not set(train_sids).isdisjoint(set(test_sids))
    if leakage:
        raise RuntimeError("Internal invariant failure: series split across train and test.")

    return {
        "mode": mode,
        "cutoff_month": chosen_cutoff,
        "holdout_forces": sorted(chosen_forces) if chosen_forces is not None else all_forces,
        "train_rows": train_rows,
        "test_rows": test_rows,
        "quarantined_rows": quarantined_rows,
        "train_series_ids": train_sids,
        "test_series_ids": test_sids,
        "quarantined_boundary_series": quarantined_series,
        "leakage_detected": leakage,
    }


def compute_auprc(scores: list[float], labels: list[int]) -> float | None:
    """Exact tie-averaged Area Under Precision-Recall Curve (Average Precision)."""
    n_pos = sum(labels)
    if n_pos == 0 or len(scores) == 0:
        return None
    # Group tied scores so arbitrary tie ordering never distorts AUPRC
    by_score: dict[float, list[int]] = defaultdict(list)
    for sc, lb in zip(scores, labels):
        by_score[sc].append(lb)

    tp_cum = 0.0
    total_cum = 0.0
    ap = 0.0
    for sc in sorted(by_score.keys(), reverse=True):
        grp = by_score[sc]
        m = len(grp)
        g_pos = sum(grp)
        if g_pos > 0:
            # Expected precision across all uniform tie permutations inside the block
            frac = g_pos / m
            prec_sum = 0.0
            for k in range(1, m + 1):
                prec_sum += (tp_cum + k * frac) / (total_cum + k)
            avg_prec_block = prec_sum / m
            ap += (g_pos / n_pos) * avg_prec_block
        tp_cum += g_pos
        total_cum += m
    return ap


def _hypergeometric_expected_series_recall(
    series_window_counts: dict[str, int],
    total_windows: int,
    budget_k: int,
) -> float:
    """Exact expected number of distinct confirmed series recovered by sampling K of M windows uniformly."""
    if total_windows <= 0 or budget_k <= 0 or not series_window_counts:
        return 0.0
    k = min(budget_k, total_windows)
    denom = math.comb(total_windows, k)
    expected = 0.0
    for m_g in series_window_counts.values():
        if m_g <= 0:
            continue
        if total_windows - m_g < k:
            expected += 1.0
        else:
            expected += 1.0 - (math.comb(total_windows - m_g, k) / denom)
    return expected


def _monte_carlo_random_series_recall_ci(
    window_confirmed_sets: list[set[str]],
    budget_k: int,
    draws: int = 500,
    seed: int = 20261227,
) -> list[float]:
    """Deterministic Monte Carlo 95% interval for workload-matched random sampling."""
    m = len(window_confirmed_sets)
    if m == 0 or budget_k <= 0:
        return [0.0, 0.0]
    k = min(budget_k, m)
    rng = random.Random(seed)
    idx_all = list(range(m))
    recovered: list[int] = []
    for _ in range(draws):
        chosen = rng.sample(idx_all, k)
        found: set[str] = set()
        for idx in chosen:
            found.update(window_confirmed_sets[idx])
        recovered.append(len(found))
    recovered.sort()
    return [float(recovered[int(0.025 * (draws - 1))]), float(recovered[int(0.975 * (draws - 1))])]


def _evaluate_candidate_pool(
    candidates: list[dict[str, Any]],
    confirmed_series_ids: set[str],
    *,
    budget_k: int | None,
    minutes_per_window: float,
    audit_unflagged_frac: float,
    decision_threshold: float,
    seed: int,
) -> dict[str, Any]:
    """Head-to-head evaluation of Recurrence Screen vs Busy-Location vs Random on a candidate pool."""
    total_windows = len(candidates)
    total_confirmed_series = len(confirmed_series_ids)
    if total_windows == 0:
        return {
            "total_windows": 0,
            "total_confirmed_series": total_confirmed_series,
            "warnings": ["EMPTY_CANDIDATE_POOL: Holdout split yielded zero candidate windows."],
        }

    # Rank deterministically by Recurrence score and by Busy-Location score
    rec_ranked = sorted(
        candidates,
        key=lambda c: (
            1 if c["screen_flagged"] else 0,
            c["recurrence_score"],
            c["pairs"],
            c["window_key"],
        ),
        reverse=True,
    )
    busy_ranked = sorted(
        candidates,
        key=lambda c: (
            c["busy_primary_score"],
            c["busy_secondary_score"],
            c["window_key"],
        ),
        reverse=True,
    )

    # Determine review budget K: either explicit --review-budget or count of recurrence-flagged windows
    flagged_windows = [c for c in rec_ranked if c["screen_flagged"]]
    if budget_k is not None:
        k_use = min(max(1, budget_k), total_windows)
        screen_selected = rec_ranked[:k_use]
        budget_source = f"fixed_top_{k_use}"
    else:
        k_use = len(flagged_windows)
        screen_selected = flagged_windows
        budget_source = "holm_flagged"

    busy_selected = busy_ranked[:k_use] if k_use > 0 else []

    def summarize_arm(selected: list[dict[str, Any]], all_ranked: list[dict[str, Any]], score_key: str) -> dict[str, Any]:
        rec_series: set[str] = set()
        tp_w = fp_w = unres_w = poss_w = rej_w = 0
        for w in selected:
            if w["disposition"] == "corroborated":
                tp_w += 1
                rec_series.update(w["confirmed_series"])
            elif w["disposition"] == "false_lead":
                fp_w += 1
                if w["has_rejected"]:
                    rej_w += 1
            else:
                unres_w += 1
                if w["has_possible"]:
                    poss_w += 1

        n_rev = len(selected)
        tot_mins = n_rev * minutes_per_window
        n_rec = len(rec_series)
        n_missed = total_confirmed_series - n_rec
        recall = (n_rec / total_confirmed_series) if total_confirmed_series > 0 else None
        resolved_w = tp_w + fp_w
        prec_res = (tp_w / resolved_w) if resolved_w > 0 else None
        prec_cons = (tp_w / n_rev) if n_rev > 0 else None
        flr_res = (fp_w / resolved_w) if resolved_w > 0 else None
        mins_per_series = (tot_mins / n_rec) if n_rec > 0 else None
        mins_per_window_tp = (tot_mins / tp_w) if tp_w > 0 else None

        auprc = compute_auprc(
            [float(w[score_key]) for w in all_ranked],
            [1 if w["disposition"] == "corroborated" else 0 for w in all_ranked],
        )
        return {
            "windows_reviewed": n_rev,
            "confirmed_series_recovered": n_rec,
            "missed_series": n_missed,
            "series_recall": recall,
            "corroborated_windows": tp_w,
            "false_leads": fp_w,
            "rejected_series_windows": rej_w,
            "unresolved_windows": unres_w,
            "possible_series_windows": poss_w,
            "precision_resolved": prec_res,
            "precision_conservative": prec_cons,
            "false_lead_rate_resolved": flr_res,
            "auprc": auprc,
            "total_analyst_minutes": tot_mins,
            "minutes_per_corroborated_series": mins_per_series,
            "minutes_per_corroborated_window": mins_per_window_tp,
            "recovered_series_ids": sorted(rec_series),
        }

    screen_arm = summarize_arm(screen_selected, rec_ranked, "recurrence_score")
    busy_arm = summarize_arm(busy_selected, busy_ranked, "busy_primary_score")

    # Exact hypergeometric workload-matched random sampling baseline
    series_win_counts: dict[str, int] = {sid: 0 for sid in confirmed_series_ids}
    pos_windows_total = 0
    fl_windows_total = 0
    for w in candidates:
        if w["disposition"] == "corroborated":
            pos_windows_total += 1
        elif w["disposition"] == "false_lead":
            fl_windows_total += 1
        for sid in w["confirmed_series"]:
            if sid in series_win_counts:
                series_win_counts[sid] += 1

    exp_rand_series = _hypergeometric_expected_series_recall(series_win_counts, total_windows, k_use)
    rand_ci = _monte_carlo_random_series_recall_ci(
        [w["confirmed_series"] for w in candidates],
        k_use,
        draws=500,
        seed=seed,
    )
    rand_prec = pos_windows_total / total_windows
    exp_rand_tp_w = k_use * rand_prec
    rand_recall = (exp_rand_series / total_confirmed_series) if total_confirmed_series > 0 else None
    rand_mins_per_series = (
        (k_use * minutes_per_window) / exp_rand_series if exp_rand_series > 0 else None
    )
    random_arm = {
        "windows_reviewed": k_use,
        "expected_confirmed_series_recovered": exp_rand_series,
        "mc95_confirmed_series_recovered": rand_ci,
        "expected_series_recall": rand_recall,
        "expected_corroborated_windows": exp_rand_tp_w,
        "expected_precision": rand_prec,
        "auprc_baseline": rand_prec,
        "expected_minutes_per_corroborated_series": rand_mins_per_series,
    }

    def safe_ratio(num: float | None, den: float | None) -> float | None:
        if num is None or den is None or den <= 0:
            return None
        return num / den

    lifts = {
        "recall_lift_vs_busy": safe_ratio(screen_arm["series_recall"], busy_arm["series_recall"]),
        "precision_lift_vs_busy": safe_ratio(
            screen_arm["precision_conservative"], busy_arm["precision_conservative"]
        ),
        "auprc_lift_vs_busy": safe_ratio(screen_arm["auprc"], busy_arm["auprc"]),
        "recall_lift_vs_random": safe_ratio(screen_arm["series_recall"], random_arm["expected_series_recall"]),
        "precision_lift_vs_random": safe_ratio(
            screen_arm["precision_conservative"], random_arm["expected_precision"]
        ),
        "auprc_lift_vs_random": safe_ratio(screen_arm["auprc"], random_arm["auprc_baseline"]),
    }

    # Stratified audit of unflagged windows (--audit-unflagged-frac)
    selected_keys = {w["window_key"] for w in screen_selected}
    unflagged = [w for w in candidates if w["window_key"] not in selected_keys]
    by_stratum: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for w in unflagged:
        by_stratum[w["stratum"]].append(w)

    rng = random.Random(seed)
    strata_spec: list[dict[str, Any]] = []
    audited_missed_series: set[str] = set()
    for st in sorted(by_stratum.keys()):
        pool = sorted(by_stratum[st], key=lambda w: w["window_key"])
        n_u = len(pool)
        if audit_unflagged_frac <= 0 or n_u == 0:
            n_s = 0
        else:
            n_s = min(n_u, max(1, int(round(n_u * audit_unflagged_frac))))
        sampled = rng.sample(pool, n_s) if n_s > 0 else []
        a_corr = sum(1 for w in sampled if w["disposition"] == "corroborated")
        a_fp = sum(1 for w in sampled if w["disposition"] == "false_lead")
        a_unres = sum(1 for w in sampled if w["disposition"] == "unresolved")
        for w in sampled:
            for sid in w["confirmed_series"]:
                if sid not in screen_arm["recovered_series_ids"]:
                    audited_missed_series.add(sid)
        strata_spec.append(
            {
                "stratum": st,
                "totalUnflagged": n_u,
                "auditedUnflagged": n_s,
                "auditedCorroborated": a_corr,
                "auditedFalseLead": a_fp,
                "auditedUnresolved": a_unres,
            }
        )

    audit = rl.horvitz_thompson_missed(strata_spec, bootstrap_draws=1000, seed=seed)
    audit["missed_series_found_in_audit"] = len(audited_missed_series)
    audit["true_unflagged_corroborated_windows"] = sum(
        1 for w in unflagged if w["disposition"] == "corroborated"
    )

    # Decision-curve net benefit comparing Recurrence vs Busy-Location vs Review-All vs Review-None
    dca = rl.decision_curve(
        total_windows=float(total_windows),
        strategies=[
            {
                "id": "recurrence_screen",
                "label": "Recurrence Screen",
                "tp": float(screen_arm["corroborated_windows"]),
                "fp": float(screen_arm["false_leads"]),
                "unresolved": float(screen_arm["unresolved_windows"]),
            },
            {
                "id": "busy_baseline",
                "label": "Busy-Location Baseline",
                "tp": float(busy_arm["corroborated_windows"]),
                "fp": float(busy_arm["false_leads"]),
                "unresolved": float(busy_arm["unresolved_windows"]),
            },
        ],
        minutes_per_window=minutes_per_window,
        prevalence=pos_windows_total / total_windows,
        false_lead_prevalence=fl_windows_total / total_windows,
    )

    breakeven = None
    neg_total = total_windows - pos_windows_total
    if pos_windows_total > 0 and neg_total > 0:
        breakeven = rl.breakeven_false_lead_tolerance(
            sensitivity=screen_arm["corroborated_windows"] / pos_windows_total,
            fpr=screen_arm["false_leads"] / neg_total,
            threshold=decision_threshold,
            minutes_per_window=minutes_per_window,
        )

    return {
        "total_windows": total_windows,
        "total_confirmed_series": total_confirmed_series,
        "positive_windows_in_pool": pos_windows_total,
        "budget_k": k_use,
        "budget_source": budget_source,
        "recurrence_screen": screen_arm,
        "busy_location_baseline": busy_arm,
        "random_baseline": random_arm,
        "lifts": lifts,
        "unflagged_audit": audit,
        "decision_curve": dca,
        "breakeven": breakeven,
        "warnings": list(audit["warnings"]),
    }


def validate_partner_dataset(
    rows: list[dict[str, Any]],
    *,
    holdout_mode: str = "temporal",
    holdout_frac: float = 0.40,
    cutoff_month: str | None = None,
    holdout_forces: list[str] | None = None,
    review_budget: int | None = None,
    minutes_per_window: float = 45.0,
    audit_unflagged_frac: float = 0.25,
    min_series_incidents_in_window: int = 2,
    decision_threshold: float = 0.20,
    draws: int = DRAWS,
    seed: int = 20261227,
) -> dict[str, Any]:
    """Run full retrospective validation with whole-series holdout and head-to-head baselines."""
    if minutes_per_window <= 0:
        raise ValueError("--minutes-per-window must be strictly positive.")
    if not (0.0 <= audit_unflagged_frac <= 1.0):
        raise ValueError("--audit-unflagged-frac must lie in [0, 1].")
    if min_series_incidents_in_window < 1:
        raise ValueError("--min-series-incidents must be >= 1.")

    split = split_whole_series_holdout(
        rows,
        mode=holdout_mode,
        holdout_frac=holdout_frac,
        cutoff_month=cutoff_month,
        holdout_forces=holdout_forces,
    )
    test_rows = split["test_rows"]
    if not test_rows:
        raise ValueError("Holdout test split is empty.")

    # Confirmed series strictly inside the held-out test set
    test_confirmed_series = {
        r["series_id"]
        for r in test_rows
        if r["series_id"] and r["confirmation_status"] == "confirmed"
    }
    test_possible_series = {
        r["series_id"]
        for r in test_rows
        if r["series_id"] and r["confirmation_status"] == "possible"
    }
    test_rejected_series = {
        r["series_id"]
        for r in test_rows
        if r["series_id"] and r["confirmation_status"] == "rejected"
    }

    # Group held-out test incidents by (force_id, category) to run exact recurrence_screen()
    by_stratum: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    months_by_force: dict[str, set[str]] = defaultdict(set)
    for r in test_rows:
        by_stratum[(r["force_id"], r["category"])].append(r)
        months_by_force[r["force_id"]].add(r["month"])

    stratum_screens: list[dict[str, Any]] = []
    period_candidates: list[dict[str, Any]] = []
    site_candidates: list[dict[str, Any]] = []

    for (force_id, category), grp in sorted(by_stratum.items()):
        audited_months = sorted(months_by_force[force_id])
        scr = recurrence_screen(grp, audited_months, draws=draws)
        same_flagged = bool(scr["ok"] and scr["tests"][0]["flagged"])
        adj_flagged = bool(scr["ok"] and scr["tests"][1]["flagged"])
        stratum_screens.append(
            {
                "force_id": force_id,
                "category": category,
                "incidents": len(grp),
                "months": audited_months,
                "ok": scr["ok"],
                "reason": scr["reason"],
                "tests": scr["tests"],
                "public_display_windows_count": len(scr["windows"]),
            }
        )
        if not scr["ok"]:
            continue

        # Index incidents by (month) and (site_id, month) for exact ground-truth attribution
        inc_by_month: dict[str, list[dict[str, Any]]] = defaultdict(list)
        inc_by_site_month: dict[tuple[Any, str], list[dict[str, Any]]] = defaultdict(list)
        for r in grp:
            inc_by_month[r["month"]].append(r)
            inc_by_site_month[(r["site_id"], r["month"])].append(r)

        def label_window(win_incidents: list[dict[str, Any]]) -> tuple[str, set[str], bool, bool]:
            conf_counts: dict[str, int] = defaultdict(int)
            poss_counts: dict[str, int] = defaultdict(int)
            rej_counts: dict[str, int] = defaultdict(int)
            unres_series_counts: dict[str, int] = defaultdict(int)
            for inc in win_incidents:
                sid = inc["series_id"]
                if not sid:
                    continue
                st = inc["confirmation_status"]
                if st == "confirmed":
                    conf_counts[sid] += 1
                elif st == "possible":
                    poss_counts[sid] += 1
                elif st == "rejected":
                    rej_counts[sid] += 1
                else:
                    unres_series_counts[sid] += 1

            hit_conf = {sid for sid, cnt in conf_counts.items() if cnt >= min_series_incidents_in_window}
            has_poss = any(cnt >= min_series_incidents_in_window for cnt in poss_counts.values())
            has_unres = any(cnt >= min_series_incidents_in_window for cnt in unres_series_counts.values())
            has_rej = any(cnt >= min_series_incidents_in_window for cnt in rej_counts.values())
            if hit_conf:
                return "corroborated", hit_conf, has_poss, has_rej
            if has_poss or has_unres:
                return "unresolved", set(), has_poss, has_rej
            return "false_lead", set(), False, has_rej

        stratum_tag = f"{force_id}:{category}"
        # 1. Period-window candidates (exact recurrence.js calendar windows)
        for pw in scr["all_period_windows"]:
            if pw["from"] == pw["to"]:
                win_inc = inc_by_month[pw["from"]]
                timing_flagged = same_flagged
            else:
                win_inc = inc_by_month[pw["from"]] + inc_by_month[pw["to"]]
                timing_flagged = adj_flagged
            disp, hit_conf, has_poss, has_rej = label_window(win_inc)
            period_candidates.append(
                {
                    "window_key": f"P|{force_id}|{category}|{pw['from']}|{pw['to']}",
                    "stratum": stratum_tag,
                    "force_id": force_id,
                    "category": category,
                    "from": pw["from"],
                    "to": pw["to"],
                    "timing": pw["timing"],
                    "pairs": pw["pairs"],
                    "expected": pw["expected"],
                    "recurrence_score": pw["excess"],
                    "screen_flagged": bool(timing_flagged and pw["excess"] > 1e-8 and pw["pairs"] > 0),
                    "public_display_eligible": pw["public_display_eligible"],
                    "busy_primary_score": pw["max_site_reports"],
                    "busy_secondary_score": pw["total_window_reports"],
                    "disposition": disp,
                    "confirmed_series": hit_conf,
                    "has_possible": has_poss,
                    "has_rejected": has_rej,
                }
            )

        # 2. Site-window candidates (authorised offline site-level triage vs top busy sites)
        for sw in scr["site_windows"]:
            if sw["from"] == sw["to"]:
                win_inc = inc_by_site_month[(sw["site_id"], sw["from"])]
                timing_flagged = same_flagged
            else:
                win_inc = (
                    inc_by_site_month[(sw["site_id"], sw["from"])]
                    + inc_by_site_month[(sw["site_id"], sw["to"])]
                )
                timing_flagged = adj_flagged
            disp, hit_conf, has_poss, has_rej = label_window(win_inc)
            site_candidates.append(
                {
                    "window_key": f"S|{force_id}|{category}|{sw['site_id']}|{sw['from']}|{sw['to']}",
                    "stratum": stratum_tag,
                    "force_id": force_id,
                    "category": category,
                    "site_id": sw["site_id"],
                    "from": sw["from"],
                    "to": sw["to"],
                    "timing": sw["timing"],
                    "pairs": sw["pairs"],
                    "expected": sw["expected"],
                    "recurrence_score": sw["excess"],
                    "screen_flagged": bool(timing_flagged and sw["excess"] > 1e-8 and sw["pairs"] > 0),
                    "busy_primary_score": sw["site_total_reports"],
                    "busy_secondary_score": sw["window_reports"],
                    "disposition": disp,
                    "confirmed_series": hit_conf,
                    "has_possible": has_poss,
                    "has_rejected": has_rej,
                }
            )

    site_eval = _evaluate_candidate_pool(
        site_candidates,
        test_confirmed_series,
        budget_k=review_budget,
        minutes_per_window=minutes_per_window,
        audit_unflagged_frac=audit_unflagged_frac,
        decision_threshold=decision_threshold,
        seed=seed,
    )
    period_eval = _evaluate_candidate_pool(
        period_candidates,
        test_confirmed_series,
        budget_k=review_budget,
        minutes_per_window=minutes_per_window,
        audit_unflagged_frac=audit_unflagged_frac,
        decision_threshold=decision_threshold,
        seed=seed + 1,
    )

    return {
        "notice": NOTICE,
        "holdout": {
            "mode": split["mode"],
            "cutoff_month": split["cutoff_month"],
            "holdout_forces": split["holdout_forces"],
            "train_incidents": len(split["train_rows"]),
            "test_incidents": len(split["test_rows"]),
            "quarantined_incidents": len(split["quarantined_rows"]),
            "train_series_count": len(split["train_series_ids"]),
            "test_series_count": len(split["test_series_ids"]),
            "test_confirmed_series_count": len(test_confirmed_series),
            "test_possible_series_count": len(test_possible_series),
            "test_rejected_series_count": len(test_rejected_series),
            "quarantined_boundary_series": split["quarantined_boundary_series"],
            "leakage_detected": split["leakage_detected"],
        },
        "parameters": {
            "permutations": draws,
            "minutes_per_window": minutes_per_window,
            "audit_unflagged_frac": audit_unflagged_frac,
            "min_series_incidents_in_window": min_series_incidents_in_window,
            "decision_threshold": decision_threshold,
            "review_budget": review_budget,
            "seed": seed,
        },
        "stratum_screens": stratum_screens,
        "site_window_evaluation": site_eval,
        "period_window_evaluation": period_eval,
    }


def _fmt_pct(v: float | None) -> str:
    return "n/a" if v is None else f"{100.0 * v:.1f}%"


def _fmt_num(v: float | None, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def render_markdown(report: dict[str, Any]) -> str:
    h = report["holdout"]
    se = report["site_window_evaluation"]
    pe = report["period_window_evaluation"]

    lines = [
        "# Retrospective Partner Validation Report",
        "",
        f"> {report['notice']}",
        "",
        "## Whole-Series Holdout Integrity",
        f"- Holdout mode: **{h['mode']}** (cutoff month: `{h['cutoff_month']}`, "
        f"held-out forces: `{', '.join(h['holdout_forces'])}`)",
        f"- Incidents — Train: **{h['train_incidents']}**, Test: **{h['test_incidents']}**, "
        f"Quarantined boundary: **{h['quarantined_incidents']}**",
        f"- Linked series in held-out test split: **{h['test_confirmed_series_count']} confirmed**, "
        f"**{h['test_possible_series_count']} possible**, **{h['test_rejected_series_count']} rejected**",
        f"- Quarantined straddling series (kept whole, never split): **{len(h['quarantined_boundary_series'])}**",
        f"- Train/test series leakage detected: **{'YES (ERROR)' if h['leakage_detected'] else 'NO (0 shared series)'}**",
    ]

    for title, ev in (
        ("Site-Window Evaluation (Authorised Offline Triage vs Top Busy Sites)", se),
        ("Period-Window Evaluation (Exact recurrence.js Calendar Windows)", pe),
    ):
        lines.extend(["", f"## {title}"])
        if ev.get("total_windows", 0) == 0:
            lines.append("- No eligible candidate windows in held-out split.")
            continue
        r = ev["recurrence_screen"]
        b = ev["busy_location_baseline"]
        rnd = ev["random_baseline"]
        lf = ev["lifts"]
        aud = ev["unflagged_audit"]

        lines.extend(
            [
                f"- Candidate windows: **{ev['total_windows']}** | Review budget K: **{ev['budget_k']}** (`{ev['budget_source']}`)",
                "",
                "| Metric | Recurrence Screen | Busy-Location Baseline | Random (Exact Hypergeometric) |",
                "| --- | ---: | ---: | ---: |",
                f"| Confirmed series recovered (Recall) | {r['confirmed_series_recovered']}/{ev['total_confirmed_series']} ({_fmt_pct(r['series_recall'])}) | {b['confirmed_series_recovered']}/{ev['total_confirmed_series']} ({_fmt_pct(b['series_recall'])}) | {_fmt_num(rnd['expected_confirmed_series_recovered'], 2)}/{ev['total_confirmed_series']} ({_fmt_pct(rnd['expected_series_recall'])}) |",
                f"| Missed confirmed series | {r['missed_series']} | {b['missed_series']} | {_fmt_num(ev['total_confirmed_series'] - rnd['expected_confirmed_series_recovered'], 2)} |",
                f"| Corroborated windows | {r['corroborated_windows']} | {b['corroborated_windows']} | {_fmt_num(rnd['expected_corroborated_windows'], 2)} |",
                f"| False leads | {r['false_leads']} | {b['false_leads']} | n/a |",
                f"| Unresolved / possible windows | {r['unresolved_windows']} | {b['unresolved_windows']} | n/a |",
                f"| Precision (resolved) | {_fmt_pct(r['precision_resolved'])} | {_fmt_pct(b['precision_resolved'])} | {_fmt_pct(rnd['expected_precision'])} |",
                f"| False-lead rate (resolved) | {_fmt_pct(r['false_lead_rate_resolved'])} | {_fmt_pct(b['false_lead_rate_resolved'])} | n/a |",
                f"| AUPRC (tie-averaged) | {_fmt_num(r['auprc'], 3)} | {_fmt_num(b['auprc'], 3)} | {_fmt_num(rnd['auprc_baseline'], 3)} |",
                f"| Analyst minutes / corroborated series | {_fmt_num(r['minutes_per_corroborated_series'], 1)} min | {_fmt_num(b['minutes_per_corroborated_series'], 1)} min | {_fmt_num(rnd['expected_minutes_per_corroborated_series'], 1)} min |",
                "",
                f"- **Lift vs Busy-Location Baseline:** Recall {_fmt_num(lf['recall_lift_vs_busy'], 2)}×, "
                f"Precision {_fmt_num(lf['precision_lift_vs_busy'], 2)}×, AUPRC {_fmt_num(lf['auprc_lift_vs_busy'], 2)}×",
                f"- **Lift vs Workload-Matched Random:** Recall {_fmt_num(lf['recall_lift_vs_random'], 2)}×, "
                f"Precision {_fmt_num(lf['precision_lift_vs_random'], 2)}×, AUPRC {_fmt_num(lf['auprc_lift_vs_random'], 2)}×",
                f"- **Unflagged Stratified Audit:** sampled **{aud['auditedUnflagged']}/{aud['totalUnflagged']}** unflagged windows; "
                f"Horvitz–Thompson missed-window estimate = **{_fmt_num(aud['estimatedMissed'], 2)}** "
                f"(actual unflagged corroborated windows = {aud['true_unflagged_corroborated_windows']}).",
            ]
        )
        for w in ev.get("warnings", []):
            lines.append(f"- **WARNING:** {w}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("csv", type=Path, help="Local anonymised partner ground-truth CSV")
    parser.add_argument(
        "--holdout-split",
        choices=("temporal", "cross-force", "both", "none"),
        default="temporal",
        help="Whole-series-grouped holdout strategy (default: temporal)",
    )
    parser.add_argument("--cutoff-month", type=str, default=None, help="Temporal holdout start month (YYYY-MM)")
    parser.add_argument("--holdout-frac", type=float, default=0.40, help="Default holdout fraction (default: 0.40)")
    parser.add_argument("--holdout-forces", nargs="+", default=None, help="Force IDs held out for cross-force validation")
    parser.add_argument("--review-budget", type=int, default=None, help="Matched review budget K windows (default: Holm-flagged count)")
    parser.add_argument("--minutes-per-window", type=float, default=45.0, help="Analyst review minutes per window (default: 45)")
    parser.add_argument("--audit-unflagged-frac", type=float, default=0.25, help="Stratified fraction of unflagged windows to audit (default: 0.25)")
    parser.add_argument("--min-series-incidents", type=int, default=2, help="Min incidents of a series in a window to count as recovered (default: 2)")
    parser.add_argument("--decision-threshold", type=float, default=0.20, help="Decision-curve operating threshold p_t (default: 0.20)")
    parser.add_argument("--seed", type=int, default=20261227, help="Deterministic RNG seed")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON report")
    args = parser.parse_args(argv)

    try:
        with args.csv.open("r", encoding="utf-8-sig", newline="") as fh:
            rows, _ = read_partner_series(fh)
        report = validate_partner_dataset(
            rows,
            holdout_mode=args.holdout_split,
            holdout_frac=args.holdout_frac,
            cutoff_month=args.cutoff_month,
            holdout_forces=args.holdout_forces,
            review_budget=args.review_budget,
            minutes_per_window=args.minutes_per_window,
            audit_unflagged_frac=args.audit_unflagged_frac,
            min_series_incidents_in_window=args.min_series_incidents,
            decision_threshold=args.decision_threshold,
            seed=args.seed,
        )
    except (OSError, UnicodeError, csv.Error):
        parser.error("Could not read a valid UTF-8 partner series CSV.")
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
