#!/usr/bin/env python3
"""Frozen annual district comparisons and rolling historical replays.

Only aggregate Police.uk panel rows are accepted. No network requests or
independent scoring of interim outcomes. See docs/PROSPECTIVE_EVENTS.md.
"""
from __future__ import annotations

import argparse
import calendar
import csv
from decimal import Decimal
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "data" / "historical"
REGISTER = ROOT / "data" / "prospective_events_v4.json"
OUTPUT = ROOT / "results" / "prospective_events_v4.json"
DISTRICTS = HIST / "police_uk_district_monthly_2017_2026.csv"
FORCES = HIST / "police_uk_monthly_2017_2026.csv"
V3 = ROOT / "results" / "causal_intervention_results.json"
CARDS = ROOT / "results" / "intervention_scorecards.csv"
PFA = HIST / "pfa_quarterly_2012_2026.csv"
INPUTS = [DISTRICTS, FORCES, V3, CARDS, PFA, ROOT / "stats" / "causal_intervention_engine.py"]
REGISTER_SHA256 = "f797fe39fbad634b5154f6aaf4b425b9ebcff73c5bb0b4024013a94fd86294d6"
DISTRICT_COLUMNS = ["month", "district_harmonised", "primary_force_id", "primary_force_name",
                    "boundary_harmonised", "category", "count"]
FORCE_COLUMNS = ["month", "force_id", "force_name", "category", "count"]
CATEGORIES = {"anti-social-behaviour", "bicycle-theft", "burglary", "criminal-damage-arson",
              "drugs", "other-crime", "other-theft", "possession-of-weapons", "public-order",
              "robbery", "shoplifting", "theft-from-the-person", "vehicle-crime", "violent-crime"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_hashes() -> dict:
    return {str(p.relative_to(ROOT)): digest(p) for p in INPUTS}


def read_register() -> dict:
    if digest(REGISTER) != REGISTER_SHA256:
        raise ValueError("Frozen register changed. Issue a new protocol instead of retuning this one.")
    reg = json.loads(REGISTER.read_text(encoding="utf8"))
    if input_hashes() != reg["input_sha256"]:
        raise ValueError("Frozen study inputs changed. Restore the release snapshot before scoring.")
    return reg


def holm(values):
    """Family-wise adjustment on unrounded two-sided diagnostics, including ties."""
    if not all(math.isfinite(p) and 0 <= p <= 1 for p in values):
        raise ValueError("Invalid probability")
    out, hi = [None] * len(values), 0.
    for j, idx in enumerate(sorted(range(len(values)), key=values.__getitem__)):
        hi = min(1., max(hi, (len(values) - j) * values[idx]))
        out[idx] = hi
    return out


def months(year, end=12, n=12):
    # The final month is included. Every fold freezes at October of the prior year.
    return [f"{k // 12:04d}-{k % 12 + 1:02d}" for k in range(year * 12 + end - n, year * 12 + end)]


def days(period):
    return sum(calendar.monthrange(int(s[:4]), int(s[-2:]))[1] for s in period)


@dataclass
class Panel:
    by_category: dict[str, pd.DataFrame]
    forces: pd.DataFrame
    area_forces: dict[str, str]

    def window(self, period):
        # A fold's matching code receives pre-period values only.
        return Panel({k: v.reindex(columns=period) for k, v in self.by_category.items()},
                     self.forces.reindex(columns=period), self.area_forces)


def _read(path, columns, key, allowed=None):
    with path.open(encoding="utf8", newline="") as f:
        if next(csv.reader(f), None) != columns:
            raise ValueError("Expected exactly the documented aggregate CSV header")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if not isinstance(df.index, pd.RangeIndex):
        raise ValueError("Unexpected extra CSV fields")
    if df.empty or df.duplicated(["month", key, "category"]).any():
        raise ValueError("Empty panel or duplicate area/category/month")
    if (not df["count"].str.fullmatch(r"[0-9]{1,8}").all()
            or not df["month"].str.fullmatch(r"[0-9]{4}-(0[1-9]|1[012])").all()
            or not df["category"].isin(CATEGORIES).all() or (df[key] == "").any()):
        raise ValueError("Invalid aggregate count, date, category or area")
    if allowed is not None and not set(df.month).issubset(allowed):
        raise ValueError("Future input must contain only the registered calendar year")
    df["count"] = df["count"].astype("int64")
    return df


def load_panel(districts=DISTRICTS, forces=FORCES, *, allowed=None):
    d = _read(districts, DISTRICT_COLUMNS, "district_harmonised", allowed)
    f = _read(forces, FORCE_COLUMNS, "force_id", allowed)
    mapping = d[["district_harmonised", "primary_force_id"]].drop_duplicates()
    if mapping.district_harmonised.duplicated().any():
        raise ValueError("Ambiguous primary force")
    # Force totals include the 13 non-ASB categories. Reject partial category sets.
    q = f[f.category != "anti-social-behaviour"].pivot(index=["force_id", "month"],
                                                       columns="category", values="count")
    totals = q.sum(axis=1, min_count=13).unstack("month")
    by_cat = {cat: group.pivot(index="district_harmonised", columns="month", values="count")
              for cat, group in d.groupby("category")}
    return Panel(by_cat, totals, dict(mapping.values))


def _growth(a, b, n0, n1):
    return np.log((b + .5) / (a + .5) * (n0 / n1))


def pct(log_change):
    return round(100 * math.expm1(float(log_change)), 4)


def contrast(base, follow, n0, n1):
    """First unit vs geometric mean of all others. Rank absolute leave-one-out gaps."""
    if len(base) != len(follow) or len(base) < 3 or not np.isfinite([base, follow]).all():
        raise ValueError("Incomplete comparison panel")
    g = _growth(np.asarray(base, float), np.asarray(follow, float), n0, n1)
    gaps = (len(g) * g - g.sum()) / (len(g) - 1)
    rank = np.count_nonzero(np.abs(gaps) >= abs(gaps[0]) - 1e-12)
    loo = g[0] - (g[1:].sum() - g[1:]) / (len(g) - 2)
    return {"gap_pct": pct(gaps[0]), "p_raw": float(rank / len(g)),
            "loo_min_pct": pct(loo.min()), "loo_max_pct": pct(loo.max()),
            "expected_count": round(max(0., (base[0] + .5) * n1 / n0 * math.exp(g[1:].mean()) - .5), 2)}


def _counts(panel, cat, names, period):
    df = panel.by_category.get(cat)
    if df is None:
        return np.full(len(names), np.nan)
    return df.reindex(index=names, columns=period).to_numpy(float).sum(axis=1)


def _force_totals(panel, ids, period):
    return panel.forces.reindex(index=ids, columns=period).to_numpy(float)


def _report_ok(matrix, reference, rules):
    ratio = matrix / np.maximum(reference[:, None], 1)
    return ((ratio >= rules["force_month_min"]) & (ratio <= rules["force_month_max"])).all(axis=1)


@dataclass
class Design:
    study: dict
    year: int
    names: list
    forces: list
    baseline: dict
    force_medians: np.ndarray
    ring_baseline: np.ndarray
    summary: dict


def prepare(reg, spec, history, year):
    """Select the complete, closest districts before ever receiving holdout counts."""
    rules = reg["rules"]
    months_pre = months(year - 1, 10, 48)
    pre = history.window(months_pre)
    annual = [months_pre[i:i + 12] for i in range(0, 48, 12)]
    area, primary, neg = (spec[k] for k in ("geography", "outcome", "negative_control"))
    excluded = {a for s in reg["studies"] for a in [s["geography"], *s["ring_areas"]]}
    excluded_forces = {pre.area_forces[s["geography"]] for s in reg["studies"]}
    pool = [area] + sorted(a for a, f in pre.area_forces.items()
                           if a not in excluded and f not in excluded_forces)
    force_ids = [pre.area_forces[a] for a in pool]
    volumes = {k: np.column_stack([_counts(pre, k, pool, m) for m in annual])
               for k in (primary, neg)}
    fm = _force_totals(pre, force_ids, months_pre)
    med = np.median(fm, axis=1)
    ok = _report_ok(fm, med, rules)
    for values in volumes.values():
        ok &= np.isfinite(values).all(axis=1) & (values.min(axis=1) >= rules["min_annual_count"])
    if not ok[0]:
        raise ValueError(f"Baseline cannot support {spec['id']} at {year}")
    distance = np.zeros(len(pool))
    for v in volumes.values():
        distance += np.square(np.log((v.sum(axis=1) + .5) / (v[0].sum() + .5)))
    idx = sorted((i for i in range(1, len(pool)) if ok[i]), key=lambda i: (distance[i], pool[i]))
    chosen = [0, *idx[:rules["donors"]]]
    names = [pool[i] for i in chosen]
    if len(names) != 1 + rules["donors"]:
        raise ValueError("Insufficient comparison districts")
    if year == reg["year"] and names[1:] != spec["comparison_areas"]:
        raise ValueError("Comparison areas differ from the frozen list")
    year_rates = np.log((volumes[primary][chosen] + .5) / np.array([days(m) for m in annual]))
    gaps = year_rates[0] - year_rates[1:].mean(axis=0)
    slope = np.dot(gaps, [-1.5, -.5, .5, 1.5]) / 5.
    # Past January starts with the same two-month embargo and 12-month baseline.
    placebos = []
    for y in (year - 3, year - 2):
        b, h = months(y - 1, 10), months(y)
        test = contrast(_counts(pre, primary, names, b), _counts(pre, primary, names, h), days(b), days(h))
        placebos.append({"date": h[0], "gap_pct": test["gap_pct"], "p_raw": test["p_raw"],
                          "flag": test["p_raw"] <= reg["alpha"] and abs(test["gap_pct"]) >= rules["min_gap_pct"]})
    # Both forecasts exclude all follow-up values, including comparator observations.
    rate_change = np.dot(year_rates[0], [-1.5, -.5, .5, 1.5]) / 5.
    persistence = volumes[primary][0, -1] * days(months(year)) / days(annual[-1])
    trend = max(0., (volumes[primary][0, -1] + .5) * days(months(year)) / days(annual[-1])
                * math.exp(rate_change * 14 / 12) - .5)
    summary = {**spec, "persistence_forecast_count": round(float(persistence), 2),
               "trend_forecast_count": round(float(trend), 2), "comparison_areas": names[1:], "baseline_yearly_count": int(volumes[primary][0,-1]),
               "pretrend_pct": pct(slope), "pretrend_pass": abs(pct(slope)) <= rules["max_pretrend_pct"],
               "placebo_dates": [r["date"] for r in placebos], "placebos": placebos,
               "status": "pending", "result": None}
    return Design(spec, year, names, [force_ids[i] for i in chosen],
                  {k: v[chosen, -1] for k, v in volumes.items()}, med[chosen],
                  _counts(pre, primary, spec["ring_areas"], annual[-1]), summary)


def evaluate(reg, plan, future):
    """Evaluate exactly one complete holdout. Never silently replace missing controls."""
    spec, rules = plan.study, reg["rules"]
    cat, neg = spec["outcome"], spec["negative_control"]
    b, h = months(plan.year - 1, 10), months(plan.year)
    n0, n1 = days(b), days(h)
    follow = {k: _counts(future, k, plan.names, h) for k in (cat, neg)}
    fm = _force_totals(future, plan.forces, h)
    qc = _report_ok(fm, plan.force_medians, rules)
    qc &= np.isfinite(list(follow.values())).all(axis=0)
    missing = [name for name, valid in zip(plan.names[1:], qc[1:]) if not valid]
    if not qc[0] or qc[1:].sum() < rules["minimum_reporting_donors"]:
        return {"status": "withheld", "reason": "Missing district cells or incomplete or atypical force uploads",
                "flagged": False}
    primary, control = [contrast(plan.baseline[k][qc], follow[k][qc], n0, n1) for k in (cat, neg)]
    ring_counts = _counts(future, cat, spec["ring_areas"], h)
    ring_gap = None
    ring_ids = [future.area_forces.get(a) for a in spec["ring_areas"]]
    ring_reported = np.isfinite(_force_totals(future, ring_ids, h)).all()
    if ring_reported and np.isfinite([plan.ring_baseline, ring_counts]).all():
        ring_gap = contrast(np.r_[plan.ring_baseline.sum(), plan.baseline[cat][qc][1:]],
                            np.r_[ring_counts.sum(), follow[cat][qc][1:]], n0, n1)["gap_pct"]
    fails = []
    if not plan.summary["pretrend_pass"]:
        fails.append("pretrend")
    if any(c["flag"] for c in plan.summary["placebos"]):
        fails.append("earlier_placebo")
    gap = primary["gap_pct"]
    # Apply the inclusive threshold to the declared decimal gaps. Multiplication
    # in binary floating point can put an exact 60% match just below the veto.
    threshold = Decimal(str(rules["negative_fraction"])) * Decimal(str(abs(gap)))
    if (gap * control["gap_pct"] > 0 and Decimal(str(abs(control["gap_pct"]))) >= threshold
            and control["p_raw"] <= rules["negative_alpha"]):
        fails.append("negative_control")
    minimum = rules["min_gap_pct"]
    if abs(gap) < minimum:
        fails.append("small_gap")
    if primary["loo_min_pct"] < minimum and primary["loo_max_pct"] > -minimum:
        fails.append("leave_one_out")
    return {**primary, "comparison_count": int(qc[1:].sum()), "missing_comparisons": missing,
            "status": "scored", "observed_count": int(follow[cat][0]),
            "baseline_count": int(plan.baseline[cat][0]),
            "trend_forecast_count": plan.summary["trend_forecast_count"],
            "persistence_forecast_count": plan.summary["persistence_forecast_count"],
            "control_gap_pct": control["gap_pct"],
            "control_p": control["p_raw"], "ring_gap_pct": ring_gap,
            "opposing_ring": (gap * ring_gap < 0 and abs(ring_gap) >= minimum) if ring_gap is not None else None,
            "force_monthly_min_ratio": round(float((fm[0] / plan.force_medians[0]).min()), 4),
            "force_monthly_max_ratio": round(float((fm[0] / plan.force_medians[0]).max()), 4),
            "checks_failed": fails}


def score_family(reg, plans, future):
    if [p.study["id"] for p in plans] != [s["id"] for s in reg["studies"]]:
        raise ValueError("All registered hypotheses are required together")
    rows = [evaluate(reg, p, future) for p in plans]
    adjusted = holm([r.get("p_raw", 1.) for r in rows])
    for row, p in zip(rows, adjusted):
        if row["status"] == "scored":
            row["p_holm"] = round(p, 8)
            row["flagged"] = p <= reg["alpha"] and not row["checks_failed"]
    return rows


def backtest(reg, history):
    windows = []
    for year in reg["replay_years"]:
        plans = [prepare(reg, s, history, year) for s in reg["studies"]]
        rows = score_family(reg, plans, history.window(months(year)))
        for plan, row in zip(plans, rows):
            windows.append({"id": plan.study["id"], "year": year,
                            "training_end": f"{year-1}-10", "pretrend_pct": plan.summary["pretrend_pct"],
                            "comparison_sha256": hashlib.sha256(json.dumps(plan.names[1:]).encode()).hexdigest(),
                            **row})
    good = [w for w in windows if w["status"] == "scored"]
    return {"label": "Historical replays with held-out calendar years", "windows": windows,
            "evaluated": len(good), "withheld": len(windows) - len(good),
            "flagged": sum(w["flagged"] for w in good),
            "median_abs_gap_pct": median(abs(w["gap_pct"]) for w in good) if good else None,
            **{f"median_abs_{model}_error_count":
               round(median(abs(w["observed_count"] - w[f"{model}_forecast_count"]) for w in good), 2)
               if good else None for model in ("trend", "persistence")}}


def _level_test(card, panel, national):
    """Rebuild v0.3's 57-quarter design. Reuse only its unrounded HAC estimator."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from stats.causal_intervention_engine import ols_newey_west

    outcome = card["offence"]
    knife = "knife" in outcome
    fit = (panel["knife_18yr_73q"][outcome + " (57q w/ DiD)"] if knife
           else panel["pfa_quarterly_57q"][outcome])
    series = fit["series"]
    y, periods = np.asarray(series["observed"], float), series["periods"]
    if not knife and not np.array_equal(y, national.loc[outcome, periods].to_numpy()):
        raise ValueError("Mismatch in national totals")
    x = np.arange(len(periods), dtype=float)
    t = periods.index(card["effective_period"])
    cols = [np.ones(len(x)), x / 4, *[[p[-2:] == q for p in periods] for q in ("09", "12", "03")],
            ["2020-06" <= p <= "2021-06" for p in periods]]
    if knife:
        cols.append([p >= "2019-06" for p in periods])
    if outcome == "Robbery of business property":
        cols.append([p >= "2025-06" for p in periods])
    design = np.column_stack([*cols, x >= t, np.maximum(x - t, 0.) / 4])
    result = ols_newey_west(design, np.log(np.maximum(1., y)), max_lag=4)
    if pct(result["beta"][-2]) != float(card["estimate"]):
        raise ValueError("Mismatch in national level shift")
    return float(result["p"][-2])


def v3_sensitivity():
    original = json.loads(V3.read_text(encoding="utf8"))
    with CARDS.open(encoding="utf8", newline="") as f:
        cards = list(csv.DictReader(f))
    pfa = pd.read_csv(PFA)
    national = (pfa.loc[pfa.territorial_scope == "territorial_ew"]
                .groupby(["offence_category", "quarter_end"]).recorded.sum().unstack("quarter_end"))
    raw = []
    for card in cards:
        key, cat = card["intervention_id"], card["offence"]
        if card["diagnostic_test"] == "newey_west_level":
            value = _level_test(card, original["national_interrupted_time_series"][key], national)
        elif card["diagnostic_test"] == "placebo_rmspe_ratio":
            branch = ("post_closure_phase" if card["phase"] == "post_closure"
                      else "police_uk_monthly" if card["series"].startswith("Police.uk")
                      else "home_office_csp_quarterly")
            test = original["local_site_synthetic_controls"][key][branch][cat]["in_space_placebo"]
            value = test["rank"] / (1 + test["retained_placebos"])
        elif card["diagnostic_test"] == "cohort_permutation":
            test = original["staggered_cohort_event_study"]["police_uk_monthly_log100"][cat]["overall_post"]
            # One of 400 possible ranks, uniquely recoverable from four decimals.
            n = test["ri_reps"] + 1
            if n != 400:
                raise ValueError("Unexpected cohort permutation count")
            value = round(test["p_value_ri"] * n) / n
        else:
            raise ValueError("Unknown v0.3 diagnostic")
        if round(value, 4) != float(card["diagnostic_p"]):
            raise ValueError("Cannot reproduce frozen v0.3 diagnostic")
        raw.append(value)
    adjusted = holm(raw)
    tests = [{"id": c["intervention_id"], "outcome": c["offence"],
              "estimate_pct": float(c["estimate"]), "p_raw": round(p, 8),
              "p_holm": round(h, 8), "p_bonferroni": round(min(1., p * len(raw)), 8),
              "passes_holm": h <= .05}
             for c, p, h in zip(cards, raw, adjusted) if "SURVIVES_PLACEBO" in c["verdict"]]
    return {"family_size": len(cards), "alpha": .05, "tests": tests,
            "survivors": sum(t["passes_holm"] for t in tests),
            "all_diagnostics_passing_holm": sum(p <= .05 for p in adjusted),
            "note": "Holm sensitivity across exported diagnostics only. Four other rows pass Holm but fail an earlier placebo. Other exploratory models were examined."}


def assemble(reg, history, future=None, provenance=None):
    plans = [prepare(reg, s, history, reg["year"]) for s in reg["studies"]]
    studies = [p.summary for p in plans]
    if future is not None:
        scored = score_family(reg, plans, future)
        for study, row in zip(studies, scored):
            study.update(status=row["status"], result=row)
    return {**{k: reg[k] for k in ("schema_version", "protocol_id", "registered_on", "data_through",
                                    "holdout_start", "holdout_end", "alpha", "decision", "rules")},
            "status": "pending" if future is None else "scored",
            "register_sha256": digest(REGISTER), "scorer_sha256": digest(Path(__file__)),
            "family_size": len(studies), "followup_source": provenance,
            "units": {"baseline_yearly_count": "Police.uk reports, November 2025 to October 2026",
                      "pretrend_pct": "Annual change in the target to comparison daily rate ratio (%)",
                      "gap_pct": "Growth gap in recorded offences per day versus the comparison trend (%)",
                      "p_raw": "Two-sided district rank fraction", "p_holm": "Holm-adjusted rank fraction"},
            "studies": studies, "historical_backtest": backtest(reg, history),
            "v3_sensitivity": v3_sensitivity(),
            "limitations": [
                "Dates document earlier events. Only the 2027 comparison is prospective. District totals cannot identify causes, people or groups.",
                "Differences in policing, recording and reporting can move these counts. Rank tests depend on comparable trends between districts.",
                "Replays reuse revised historical data. Gaps use same-year comparisons. Only trend and persistence forecasts use prior data alone.",
                "A failed pretrend check blocks a flag even when the 2027 comparison is unusual. Neighbouring districts can share exposure."
            ]}


def read_followup(reg, history, district_file, force_file, source):
    url = urlsplit(source)
    if (url.scheme != "https" or url.netloc != "data.police.uk" or url.query or url.fragment
            or not url.path.startswith("/data/")):
        raise ValueError("Use a public https://data.police.uk/ source URL without parameters")
    period = months(reg["year"])
    future = load_panel(district_file, force_file, allowed=period)
    if any(history.area_forces.get(a) != f for a, f in future.area_forces.items()):
        raise ValueError("Unknown area or changed geography. Harmonise to the registered district definitions.")
    if not set(future.forces.index).issubset(history.forces.index):
        raise ValueError("Unexpected force identifiers")
    if set(future.forces.columns) != set(period) or set().union(*(d.columns for d in future.by_category.values())) != set(period):
        raise ValueError("Pending until both official panels cover all twelve holdout months")
    return future, {"source_url": source, "district_sha256": digest(district_file),
                    "force_sha256": digest(force_file)}


def serialise(data):
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Reproduce and compare the frozen pending snapshot")
    parser.add_argument("--districts", type=Path, help="2027-only harmonised Police.uk district CSV")
    parser.add_argument("--forces", type=Path, help="2027-only Police.uk force CSV")
    parser.add_argument("--source", help="Official Police.uk public release URL")
    parser.add_argument("--output", type=Path, help="Write a new result file, refusing overwrites")
    args = parser.parse_args()
    scoring = bool(args.districts or args.forces or args.source)
    if scoring and not all([args.districts, args.forces, args.source, args.output]):
        parser.error("Scoring requires --districts, --forces, --source and a new --output")
    if args.check and args.output:
        parser.error("--check is read-only")
    reg = read_register()
    history = load_panel()
    future = provenance = None
    if scoring:
        if datetime.now(timezone.utc).year <= reg["year"]:
            parser.error("Pending until the entire registered calendar year has ended")
        future, provenance = read_followup(reg, history, args.districts, args.forces, args.source)
    snapshot = serialise(assemble(reg, history, future, provenance))
    if args.check:
        if OUTPUT.read_text(encoding="utf8") != snapshot:
            raise ValueError("Stored snapshot differs from the reproducible result")
        print("Verified frozen register, 12 replay windows and 48 full-precision diagnostics.")
    elif args.output:
        with args.output.open("x", encoding="utf8") as f:
            f.write(snapshot)
    else:
        sys.stdout.write(snapshot)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as e:
        raise SystemExit(str(e)) from e
