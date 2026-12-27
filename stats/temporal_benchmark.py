#!/usr/bin/env python3
"""Historical sham dates and injected changes on disjoint district panels.

Inference is descriptive. The separate forward-looking register is never opened.
"""
from __future__ import annotations

import argparse
import calendar
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats.prospective_events import (  # noqa: E402
    CATEGORIES, DISTRICTS, FORCES, Panel, digest, load_panel, months,
)

OUTPUT = ROOT / "results" / "temporal_benchmark.json"
OFFENCES = sorted(CATEGORIES - {"anti-social-behaviour"})
VOLUMES = ("sparse", "regular")
METHODS = ("seasonal", "pooled")
TIMELINE = months(2026, 10, 108)
BLOCKS = {"early": TIMELINE[:54], "late": TIMELINE[54:]}
N_PEERS, PRIOR, MIN_CAL, LOW_VOLUME = 8, 120, 30, 20
SCENARIOS = {"short_up": (3, 1), "short_down": (3, -1),
             "persistent_up": (9, 1), "persistent_down": (9, -1),
             "reporting_delay": (4, 0)}
REPLICATES = 8


def force_split(ids):
    """One block per primary force. Freeze membership independently of outcomes."""
    ordered = sorted(set(ids), key=lambda x: sha256(("v5-block-" + x).encode()).hexdigest())
    return {"early": ordered[::2], "late": ordered[1::2]}


def days(dates):
    return np.array([calendar.monthrange(int(s[:4]), int(s[5:]))[1] for s in dates])


def clean(history, force_history, baseline=None):
    """Require complete dates and all force totals. Missing district cells stay missing."""
    reference = force_history if baseline is None else baseline
    med = np.median(reference, axis=1)
    return (np.isfinite(history).all(axis=1) & (history >= 0).all(axis=1)
            & np.isfinite(force_history).all(axis=1) & (med > 0)
            & (force_history >= .35 * med[:, None]).all(axis=1)
            & (force_history <= 2.5 * med[:, None]).all(axis=1))


def comparators(volume, forces):
    """Pick similar volumes, at most one district from each other primary force."""
    if len(set(forces)) <= N_PEERS:
        raise ValueError("Insufficient independent comparator forces")
    log_volume = np.log(np.asarray(volume) + .5)
    # Stable input order is alphabetical. Round only the matching key for portable ties.
    distance = np.abs(log_volume[:, None] - log_volume).round(11)
    picked = np.empty((len(volume), N_PEERS), int)
    for i, indices in enumerate(np.argsort(distance, axis=1, kind="stable")):
        used = {forces[i]}
        for j in indices:
            if forces[j] not in used:
                picked[i, len(used)-1] = j
                used.add(forces[j])
            if len(used) > N_PEERS:
                break
    return picked


def forecast(history, forces, exposure, *, influence=False):
    """Forecast a fixed horizon from the preceding 30 months, plus known calendar days.

    For season j, shrink the share of district reports in season j towards an
    equal-weight empirical mixture of peer compositions using a Dirichlet prior.
    Exposure corrects both the uneven calendar composition of the 30 months
    and differences in the number of days in each month.
    """
    if (history.shape != (len(forces), 30) or len(exposure) != 42 or
            not np.isfinite(history).all() or np.any(history < 0)):
        raise ValueError("Need exactly 30 complete training counts and a 42-month calendar")
    totals = history.sum(axis=1, keepdims=True)
    if (totals <= 0).any():
        raise ValueError("No volume for estimating a composition")
    exposure = np.asarray(exposure)
    phase = np.arange(-30, 0) % 12
    groups = [phase == j for j in range(12)]
    counts = np.column_stack([history[:, g].sum(axis=1) for g in groups])
    ratio = exposure[30:] / np.array([exposure[:30][g].sum() for g in groups])
    peer_index = comparators(totals[:, 0], forces)
    peers = (counts / totals)[peer_index]
    means = peers.mean(axis=1)
    scale = ratio * (totals / (totals + PRIOR))
    forecasts = {"seasonal": counts * ratio, "pooled": (counts + PRIOR * means) * scale}
    if influence:
        leave_out = (means[:, None, :] * N_PEERS - peers) / (N_PEERS - 1)
        forecasts["omissions"] = (counts[:, None, :] + PRIOR * leave_out) * scale[:, None, :]
    return forecasts


def residuals(y, mu, window=1):
    """Signed variance-scaled discrepancies. Thresholds come from earlier years."""
    def roll(x):
        return np.lib.stride_tricks.sliding_window_view(x, window, axis=-1).sum(axis=-1)
    if window == 1:
        return (y-mu) / np.sqrt(mu+.5)
    return roll(y-mu) / np.sqrt(roll(mu)+.5)


def cutoff(values):
    """Conservative 90th percentile, without independent exchangeability claims."""
    v = np.sort(np.abs(values).ravel())
    if v.size < MIN_CAL or not np.isfinite(v).all():
        raise ValueError("Insufficient calibration information")
    return v[((v.size+1)*9+9)//10 - 1]


def thresholds(y, predictions, sparse):
    """Use historical annual maxima for the 12-month alert, monthly scores for bands."""
    out = {}
    if len(y) < MIN_CAL:
        raise ValueError("Insufficient calibration districts")
    for vol in (True, False):
        mask = sparse == vol
        native = int(mask.sum())
        if native < MIN_CAL:
            mask = np.ones(len(y), dtype=bool)
        out[vol] = {"local_rows": native, "calibration_rows": int(mask.sum())}
        for method in METHODS:
            mu = predictions[method][mask]
            out[vol][method] = (cutoff(residuals(y[mask], mu)),
                                cutoff(np.abs(residuals(y[mask], mu, 3)).max(axis=1)))
    return out


def limits(cal, method, sparse):
    return np.array([cal[v][method] for v in sparse]).T


def inject(y, scenario):
    """Month four is the sham onset, shared across all synthetic interventions."""
    duration, sign = SCENARIOS[scenario]
    z = y.copy()
    if scenario == "reporting_delay":
        moved = y[:, 3] // 2
        z[:, 3] -= moved
        z[:, 4] += moved
    else:
        span = z[:, 3:3+duration]
        span += sign * ((3*span + 5) // 10)
    return z


def first(scores, alarm):
    """Sign and zero-based timing of first threshold crossing. Missing stays missing."""
    if not np.isfinite(scores).all():
        raise ValueError("Incomplete follow-up requires withholding")
    crossed = np.abs(scores) > alarm[:, None] + 1e-10
    j = crossed.argmax(axis=1)
    ix = crossed.any(axis=1)
    return np.where(ix, np.sign(scores[np.arange(len(scores)), j]), 0), np.where(ix, j, -1)


def simulated_null(history, forces, exposure, calibration, seed):
    """Independent month-matched resampling before fitting each sham forecast.

    No step change in this reference world. It destroys serial dependence and
    cannot reconstruct simultaneous recording changes across districts.
    """
    rng = np.random.default_rng(seed)
    alarms = {m: np.zeros((len(forces), REPLICATES), bool) for m in METHODS}
    day_rates = history / exposure[:30]
    for repeat in range(REPLICATES):
        sample = np.zeros((len(forces), 42))
        for j in range(42):
            idx = rng.choice(np.arange(j % 12, 30, 12), size=len(forces))
            sample[:, j] = np.floor(day_rates[np.arange(len(forces)), idx] * exposure[j] + .5)
        train, follow = sample[:, :30], sample[:, 30:]
        forecasts = forecast(train, forces, exposure)
        for m in METHODS:
            _, q = limits(calibration, m, train.mean(axis=1) < LOW_VOLUME)
            direction, _ = first(residuals(follow, forecasts[m], 3), q)
            alarms[m][:, repeat] = direction != 0
    return alarms


@dataclass
class Slice:
    names: list[str]
    providers: list[str]
    train: np.ndarray
    follow: np.ndarray
    valid: np.ndarray


def extract(panel: Panel, candidate_names, cat, dates):
    past, future = dates[:30], dates[30:]
    providers = [panel.area_forces[k] for k in candidate_names]
    d = panel.by_category[cat].reindex(index=candidate_names, columns=past)
    f = panel.forces.reindex(index=providers, columns=past)
    keep = clean(d.to_numpy(float), f.to_numpy(float))
    picked = [name for i, name in enumerate(candidate_names) if keep[i]]
    aligned = [panel.area_forces[k] for k in picked]
    follow = panel.by_category[cat].reindex(index=picked, columns=future).to_numpy(float)
    follow_force = panel.forces.reindex(index=aligned, columns=future).to_numpy(float)
    baseline = f.to_numpy(float)[keep]
    return Slice(picked, aligned, d.to_numpy(float)[keep],
                 follow, clean(follow, follow_force, baseline))


def score(y, mu, band, threshold, null, omissions=None):
    """Calculate vector metrics on complete, paired district outcomes only."""
    base = residuals(y, mu, 3)
    signed, _ = first(base, threshold)
    margins = band[:, None] * np.sqrt(mu+.5)
    lower = np.maximum(0, np.ceil(mu - margins - 1e-10))
    upper = np.floor(mu + margins + 1e-10)
    metrics = {
        "ae": np.abs(y-mu).sum(axis=1),
        "coverage": ((y >= lower) & (y <= upper)).sum(axis=1),
        "width": (upper-lower).sum(axis=1),
        "alert": signed != 0,
        "null": null.sum(axis=1),
        "null_detections": null,
    }
    if omissions is not None:
        altered = np.abs(residuals(y[:, None, :], omissions, 3)).max(axis=2)
        metrics["flip"] = ((altered > threshold[:, None] + 1e-10) != (signed != 0)[:, None]).any(axis=1)
        metrics["max_change"] = np.max(np.abs(omissions-mu[:, None, :]), axis=(1, 2))
    for label, (duration, sign) in SCENARIOS.items():
        # Three-month scores start in month 3, offset 1 corresponds to month 4.
        span = slice(1, duration+1)
        after = residuals(inject(y, label), mu, 3)[:, span]
        trigger, delays = first(after, threshold)
        before, _ = first(base[:, span], threshold)
        metrics[label+"_alert"] = trigger != 0
        metrics[label+"_base"] = before != 0
        metrics[label+"_new"] = (trigger != 0) & (before == 0)
        if sign:
            metrics[label+"_correct"] = trigger == sign
            metrics[label+"_wrong"] = trigger == -sign
            metrics[label+"_additional"] = (trigger == sign) & (before != sign)
            metrics[label+"_delay"] = np.where(trigger == sign, delays, -1)
    return metrics


def evaluate(panel, block, names, category):
    dates = BLOCKS[block]
    prior = extract(panel, names, category, dates[:42])
    fitted = forecast(prior.train, prior.providers, days(dates[:42]))
    usable = prior.valid
    cal = thresholds(prior.follow[usable], {m: v[usable] for m, v in fitted.items()},
                     prior.train[usable].mean(axis=1) < LOW_VOLUME)
    assessment = extract(panel, names, category, dates[12:])
    exposure = days(dates[12:])
    forecasts = forecast(assessment.train, assessment.providers, exposure, influence=True)
    seed = int(sha256(f"v5-placebo-{block}-{category}".encode()).hexdigest()[:8], 16)
    null = simulated_null(assessment.train, assessment.providers, exposure, cal, seed)
    valid = assessment.valid
    y = assessment.follow[valid]
    sparse = assessment.train.mean(axis=1) < LOW_VOLUME
    values = {}
    for m in METHODS:
        b, q = limits(cal, m, sparse[valid])
        omitted = forecasts["omissions"][valid] if m == "pooled" else None
        values[m] = score(y, forecasts[m][valid], b, q, null[m][valid], omitted)
    rows = []
    j = 0
    for i, name in enumerate(assessment.names):
        row = dict(block=block, volume="sparse" if sparse[i] else "regular", category=category, name=name,
                   force=assessment.providers[i])
        if valid[i]:
            row["methods"] = {m: {k: v[j] for k, v in vv.items()} for m, vv in values.items()}
            j += 1
        rows.append(row)
    return rows, {"candidate": len(names), "calibration_training": len(prior.names),
                  "calibration_complete": int(usable.sum()),
                  "eligible": len(rows), "evaluated": int(valid.sum()),
                  "strata": {v: {"in_stratum": x["local_rows"], "used": x["calibration_rows"],
                                  **{m: {"monthly": round(float(x[m][0]), 6),
                                         "year": round(float(x[m][1]), 6)} for m in METHODS}}
                             for v, x in zip(VOLUMES, (cal[True], cal[False]))}}


def summarise(rows):
    completed = [x for x in rows if "methods" in x]
    n = len(completed)
    if not n:
        raise ValueError("No results in subgroup")
    count_districts = len({x["name"] for x in completed})
    summary = dict(eligible=len(rows), evaluated=n, withheld=len(rows)-n, districts=count_districts, methods={})
    for m in METHODS:
        hist = [x["methods"][m] for x in completed]

        def total(k):
            return int(sum(x[k] for x in hist))

        def pct(k, weight=1):
            return round(100 * total(k) / (n*weight), 4)

        districts_flagged = {x["name"] for x in completed if x["methods"][m]["alert"]}
        simulated = {x["name"]: np.zeros(REPLICATES, dtype=bool) for x in completed}
        for x in completed:
            simulated[x["name"]] |= x["methods"][m]["null_detections"]
        a = {
            "mae": round(sum(float(x["ae"]) for x in hist) / (n*12), 4),
            "coverage_pct": pct("coverage", 12),
            "mean_interval_width": round(total("width") / (n*12), 4),
            "false_alerts_per_100": pct("alert"),
            "alerts": total("alert"),
            "districts_flagged_any": len(districts_flagged),
            "any_offence_per_100_districts": round(100*len(districts_flagged)/count_districts, 4),
            "null_alerts_per_100": pct("null", REPLICATES),
            "null_any_offence_per_100_districts": round(
                100 * int(sum(v.sum() for v in simulated.values())) / (count_districts*REPLICATES), 4),
            "scenarios": {},
        }
        if m == "pooled":
            a["comparator_flip_pct"] = pct("flip")
            a["comparator_flips"] = total("flip")
            a["largest_monthly_shift_reports"] = round(float(max(x["max_change"] for x in hist)), 4)
        for label, (_, sign) in SCENARIOS.items():
            result = dict(alert_pct=pct(label+"_alert"), baseline_pct=pct(label+"_base"),
                          new_alert_pct=pct(label+"_new"), correct_pct=None, wrong_pct=None,
                          median_delay_months=None)
            if sign:
                delays = [x[label+"_delay"] for x in hist if x[label+"_delay"] >= 0]
                result.update(correct_pct=pct(label+"_correct"), wrong_pct=pct(label+"_wrong"),
                              additional_correct_pct=pct(label+"_additional"),
                              correct=len(delays), wrong=total(label+"_wrong"),
                              missed=n-total(label+"_alert"),
                              median_delay_months=float(np.median(delays)) if delays else None)
            a["scenarios"][label] = result
        summary["methods"][m] = a
    # Drop whole primary forces when summarising paired differences. This is a
    # descriptive influence diagnostic, not a refit of donors or calibration.
    delta = np.array([(x["methods"]["pooled"]["ae"]-x["methods"]["seasonal"]["ae"])/12
                      for x in completed])
    force = np.array([x["force"] for x in completed])
    unique = np.unique(force)
    removed = [float(delta[force != k].mean()) for k in unique] if len(unique) > 1 else []
    summary["paired_mae"] = {
        "pooled_minus_seasonal": round(float(delta.mean()), 5), "forces": len(unique),
        "force_omission_range": [round(min(removed), 5), round(max(removed), 5)] if removed else None,
        "forces_favouring_pooling": sum(float(delta[force == k].mean()) < -1e-10 for k in unique),
    }
    return summary


def make():
    panel = load_panel()
    split = force_split(panel.area_forces.values())
    records, blocks = [], []
    for label, force_ids in split.items():
        names = sorted(k for k, v in panel.area_forces.items() if v in force_ids)
        dates = BLOCKS[label]
        info = dict(id=label, start=dates[0], calibration_start=dates[30],
                    holdout_start=dates[42], sham_date=dates[45], end=dates[-1],
                    forces=sorted(force_ids), districts=len(names), audit={})
        for cat in OFFENCES:
            results, checks = evaluate(panel, label, names, cat)
            records.extend(results)
            info["audit"][cat] = checks
        blocks.append(info)
    report = {
        "schema_version": "1.0.0",
        "description": "Historical sham dates and controlled shifts in recorded monthly counts.",
        "source": "https://data.police.uk/data/",
        "licence": "Open Government Licence v3.0",
        "inputs": {str(p.relative_to(ROOT)): digest(p) for p in
                   (DISTRICTS, FORCES, ROOT / "stats" / "prospective_events.py")},
        "scorer_sha256": digest(Path(__file__)),
        "districts": len(panel.area_forces), "categories": OFFENCES, "blocks": blocks,
        "candidate_district_offence_years": len(panel.area_forces)*len(OFFENCES),
        "design": {"history_months": 30, "calibration_months": 12, "evaluation_months": 12,
                   "change_pct": 30, "onset_month": 4, "sparse_below_reports_per_month": LOW_VOLUME,
                   "comparators": N_PEERS, "prior_reports": PRIOR, "nominal_coverage_pct": 90,
                   "null_repetitions": REPLICATES, "minimum_calibration_rows": MIN_CAL},
        "notes": [
            "One row per district and offence year. All metrics use complete held-out rows only.",
            "Historical false_alerts_per_100 is a sham-date proxy. Actual causes are unknown.",
            "null_alerts_per_100 uses independent calendar-month resampling without a step change.",
            "A partial primary-force upload or absent district cell can exclude a year. Missing counts are never set to zero.",
            "A missing follow-up month withholds the whole annual comparison.",
            "Simulated changes cannot identify an intervention effect, person, group or location.",
            "Historical panels are revised snapshots. The original publication dates are not replayed."
        ],
        "overall": summarise(records),
    }
    for field, options in [("category", OFFENCES), ("block", BLOCKS), ("volume", VOLUMES)]:
        report["by_"+field] = {key: summarise([x for x in records if x[field] == key]) for key in options}
    return report


def serialise(report):
    return json.dumps(report, sort_keys=True, allow_nan=False, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = make()
    encoded = serialise(report)
    if args.check:
        if args.output.read_bytes() != encoded.encode():
            raise SystemExit("Temporal benchmark differs from the stored result")
    else:
        args.output.write_bytes(encoded.encode())
    group = report["overall"]
    print("Temporal benchmark evaluated", group["evaluated"], "district-offence years.")
    for key, stats in group["methods"].items():
        print(key, stats["coverage_pct"], "% monthly coverage,", stats["alerts"], "historical flags")


if __name__ == "__main__":
    main()
