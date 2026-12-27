"""Post-release sensitivity tests on the original v0.5 panel and seed streams."""
from collections import Counter
from pathlib import Path
import json
from unittest.mock import patch

import numpy as np
from stats import temporal_benchmark as tb

SOURCE = "b55d64f73a06322ad3608ffc48bcbbff5ec8437067e29bad6a0d41fa3a9ce8c4"


def simulated_blocks(length):
    """Preserve calendar phase, donor chronology within each block and real day counts."""
    if length not in (1, 3, 6):
        raise ValueError("Use 1, 3 or 6. Blocks must partition 30 and 42 and align with the calendar.")

    def draw(history, forces, exposure, calibration, seed):
        rng = np.random.default_rng(seed)
        alarms = {m: np.zeros((len(forces), tb.REPLICATES), bool) for m in tb.METHODS}
        day_rates = history / exposure[:30]
        for repeat in range(tb.REPLICATES):
            sample = np.zeros((len(forces), 42))
            for j in range(0, 42, length):
                starts = np.arange(j % 12, 30, 12)
                if starts[-1] + length > 30:
                    raise ValueError("Incomplete source block")
                idx = rng.choice(starts, size=len(forces))
                for k in range(length):
                    sample[:, j+k] = np.floor(day_rates[np.arange(len(forces)), idx+k] * exposure[j+k] + .5)
            train, follow = sample[:, :30], sample[:, 30:]
            forecasts = tb.forecast(train, forces, exposure)
            for m in tb.METHODS:
                _, q = tb.limits(calibration, m, train.mean(axis=1) < tb.LOW_VOLUME)
                direction, _ = tb.first(tb.residuals(follow, forecasts[m], 3), q)
                alarms[m][:, repeat] = direction != 0
        return alarms

    return draw


def other_categories_present(panel):
    """An extreme assumption for sensitivity only, never replace the input files."""
    index = sorted(panel.area_forces)
    tables = {cat: df.reindex(index=index, columns=tb.TIMELINE).fillna(0)
              for cat, df in panel.by_category.items()}
    present = sum(tables.values()) > 0
    return tb.Panel({c: f.where(present) for c, f in tables.items()}, panel.forces, panel.area_forces)


def collect(panel, length, reverse=False):
    split = tb.force_split(panel.area_forces.values())
    rows = []
    with patch.object(tb, "simulated_null", simulated_blocks(length)):
        for block in ("early", "late"):
            key = {"early": "late", "late": "early"}[block] if reverse else block
            names = sorted(n for n, f in panel.area_forces.items() if f in split[key])
            for cat in tb.OFFENCES:
                result, _ = tb.evaluate(panel, block, names, cat)
                rows.extend(result)
    return rows


def summary(rows):
    g = tb.summarise(rows)
    m = g["methods"]["pooled"]
    return {
        "eligible": g["eligible"], "district_offence_years": g["evaluated"],
        "districts": g["districts"], "forces": g["paired_mae"]["forces"],
        "historical_per_100": m["false_alerts_per_100"],
        "historical_any_pct": m["any_offence_per_100_districts"],
        "null_per_100": m["null_alerts_per_100"],
        "null_any_pct": m["null_any_offence_per_100_districts"],
        "mae": m["mae"], "monthly_coverage_pct": m["coverage_pct"],
        "rise_correct_pct": m["scenarios"]["persistent_up"]["correct_pct"],
        "decline_correct_pct": m["scenarios"]["persistent_down"]["correct_pct"],
        "reporting_new_pct": m["scenarios"]["reporting_delay"]["new_alert_pct"],
    }


def build():
    reference = json.loads(tb.OUTPUT.read_bytes())
    if tb.digest(Path(tb.__file__)) != SOURCE or reference["scorer_sha256"] != SOURCE:
        raise ValueError("Expected the v0.5.0 temporal benchmark.")
    for file, digest in reference["inputs"].items():
        if tb.digest(Path(file)) != digest:
            raise ValueError("Historical input differs from release")
    panel = tb.load_panel()
    cases = {}
    extra = {}
    for name, length, reverse, zeros in [
        ("original", 1, False, False),
        ("aligned_three", 3, False, False),
        ("aligned_six", 6, False, False),
        ("reversed_primary_force_assignment", 1, True, False),
        ("zero_if_other_local_reports", 1, False, True),
    ]:
        records = collect(other_categories_present(panel) if zeros else panel, length, reverse)
        counts = Counter(x["name"] for x in records if x.get("methods"))
        complete = {n for n, value in counts.items() if value == len(tb.OFFENCES)}
        cases[name] = dict(months_per_draw=length, all=summary(records),
                           sparse=summary([x for x in records if x["volume"] == "sparse"]),
                           complete_districts=len(complete))
        if name == "original":
            if tb.summarise(records) != reference["overall"]:
                raise ValueError("One-month generator did not replay original release")
            extra["all_categories_observed"] = summary([x for x in records if x["name"] in complete])
            extra["some_categories_missing"] = summary([x for x in records if x["name"] not in complete])
        elif length > 1:
            for field in ("all", "sparse"):
                for metric, value in cases[name][field].items():
                    if not metric.startswith("null_") and value != cases["original"][field][metric]:
                        raise ValueError(f"Historical result changed when varying null draws: {metric}")
    return {
        "status": "Post-release exploratory sensitivity checks on the v0.5.0 partially pooled forecast",
        "scorer_sha256": SOURCE, "reference_sha256": tb.digest(tb.OUTPUT),
        "script_sha256": tb.digest(Path(__file__)),
        "replicates": tb.REPLICATES,
        "assumptions": [
            "Unchanged calendar, exposure, peer refitting, prior, annual cut-offs and random seed rule.",
            "Sample matching calendar phases from 30 historical months with replacement in 1, 3 or 6 month chunks.",
            "Rates are drawn separately for each district and offence, preserving dependence within chunks only.",
            "Each historical_per_100 and null_per_100 uses district-offence years. Any_pct uses distinct districts.",
            "One-month draws with reversed primary-force assignment swap early and late samples and refit each.",
            "The extreme zero scenario imputes absent categories only if another local report exists that month, including ASB. Force gates remain.",
            "Balanced and incomplete rows use the original forecasts without refitting or changing thresholds.",
            "Historical changes can be genuine. Synthetic no-step rates depend on the assumed resampling process.",
        ], "cases": cases, "coverage_influence": extra,
    }
