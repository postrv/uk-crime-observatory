#!/usr/bin/env python3
"""Rank injected series against fixed, unlabelled Police.uk backgrounds.

All fitting and anchor selection use the first two years. The task is retrospective
review of the final year. No case linkage, individual predictions or site outputs.
See docs/SEASONAL_BENCHMARK.md for the estimands and limitations.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import random
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "data/historical/validation_street_backgrounds.json"
EXTENSION = ROOT / "data/historical/validation_extension.json"
OUTPUT = ROOT / "results/seasonal_benchmark.json"
SEED = 20261228
DRAWS = 2000
BUDGETS = (1, 3, 5)
SIZES = (4, 6, 10, 15)
SCENARIOS = ("compact", "dispersed")
METHODS = ("seasonal", "flat_rate", "recurrence", "busy", "count")
WINDOWS = tuple((i, j) for i in range(12) for j in (i, i + 1) if j < 12)
ZERO = (0,) * 12


def key(*parts) -> int:
    """Stable ordering and independent random streams, including across platforms."""
    payload = json.dumps((SEED, *parts), separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


@dataclass
class Panel:
    area: str
    force: str
    setting: str
    category: str
    split: str
    coords: dict
    train: dict
    test: dict

    @property
    def name(self):
        return (self.area, self.category)


def load_inputs(original: Path, extension: Path | None):
    panels, sources = [], []
    seen_areas, original_forces = set(), set()
    months = None
    for split, path in (("original", original), ("held_out", extension)):
        if path is None:
            continue
        raw = path.read_bytes()
        doc = json.loads(raw)
        calendar = doc["window_months"]
        serial = [int(m[:4]) * 12 + int(m[5:]) for m in calendar]
        if (len(calendar) != 36 or any(len(m) != 7 or m[4] != "-" or
                                      not 1 <= int(m[5:]) <= 12 for m in calendar)
                or serial != list(range(serial[0], serial[0] + 36))
                or (months is not None and months != calendar)):
            raise ValueError("All panels need the same 36 consecutive calendar months")
        months = calendar
        index = {month: i for i, month in enumerate(months)}
        if not doc["footprints"]:
            raise ValueError("Empty benchmark archive")
        sources.append({"split": split, "file": path.name, "sha256": hashlib.sha256(raw).hexdigest()})
        for area in doc["footprints"]:
            aid, force = area["footprint_id"], area["force_id"]
            setting = area.get("setting", "city" if split == "original" else None)
            if aid in seen_areas or setting not in {"city", "suburban", "rural"}:
                raise ValueError(f"{aid}: repeated area or unknown setting")
            if split == "original":
                original_forces.add(force)
            elif force in original_forces:
                raise ValueError(f"{aid}: geographic holdout overlaps original force")
            seen_areas.add(aid)
            if (area.get("months_present", 36) != 36 or
                    area.get("incidents_count", len(area["incidents"])) != len(area["incidents"])):
                raise ValueError(f"{aid}: incomplete archive")
            coords = {s: (p["lat"], p["lng"]) for s, p in area["streets"].items()}
            counts = {cat: defaultdict(lambda: [0] * 36) for cat in area["categories"]}
            for month, cat, site in area["incidents"]:
                if month not in index or cat not in counts or site not in coords:
                    raise ValueError(f"{aid}: invalid compact incident")
                counts[cat][site][index[month]] += 1
            for cat, rows in sorted(counts.items()):
                train = {s: tuple(c[:24]) for s, c in rows.items() if sum(c[:24])}
                test = {s: tuple(c[24:]) for s, c in rows.items() if sum(c[24:])}
                if not train or not test:
                    raise ValueError(f"{aid} {cat}: empty training or evaluation period")
                panels.append(Panel(aid, force, setting, cat, split, coords, train, test))
    return sorted(panels, key=lambda p: p.name), months, sources


class History(NamedTuple):
    shares: tuple
    dispersion: float


def fit_history(train: dict) -> History:
    """Pool matched calendar-month differences within one area and category."""
    totals = [1] * 12
    excess, product = 0, 0
    for row in train.values():
        if len(row) != 24:
            raise ValueError("Expected 24 pre-period months")
        for j in range(12):
            x, y = row[j], row[j + 12]
            totals[j] += x + y
            excess += (x - y) ** 2 - x - y
            product += 2 * x * y
    return History(tuple(z / sum(totals) for z in totals),
                   max(0, excess) / product if product else 0.0)


def forecast(row: tuple, history: History):
    """Calendar-month rates shrunk towards the local profile and a flat ablation."""
    n = sum(row)
    annual = (n + 0.5) / 2
    rates = tuple(annual * (row[m] + row[m + 12] + 24 * p) / (n + 24)
                  for m, p in enumerate(history.shares))
    return rates, (annual / 12,) * 12


def deviance_score(n: int, mu: float, alpha: float) -> float:
    """Signed half deviance with a working NB2 variance. Larger means more excess."""
    if alpha <= 1e-12:
        d = n * math.log(n / mu) - (n - mu)
    else:
        shape = 1 / alpha
        d = n * math.log(n / mu) - (n + shape) * math.log1p((n - mu) / (mu + shape))
    return round(math.copysign(max(0, d), n - mu), 11)


def volume_deciles(train: dict, panel_name: tuple):
    """Equal-rank groups among points with at least one pre-period report."""
    points = sorted(train, key=lambda s: (sum(train[s]), key("volume", panel_name, s)))
    if len(points) < 10:
        raise ValueError(f"{panel_name}: need at least ten pre-period points for deciles")
    bins = [[] for _ in range(10)]
    for i, site in enumerate(points):
        bins[i * 10 // len(points)].append(site)
    return bins


def nearest(panel: Panel, anchor: str):
    lat, lng = panel.coords[anchor]
    def distance(s):
        y, x = panel.coords[s]
        a = (math.sin(math.radians(y - lat) / 2) ** 2 +
             math.cos(math.radians(lat)) * math.cos(math.radians(y)) *
             math.sin(math.radians(x - lng) / 2) ** 2)
        return round(12742000 * math.asin(math.sqrt(a)), 3), s
    return sorted(distance(s) for s in panel.train if s != anchor)[:2]


def inject(panel: Panel, anchor: str, scenario: str, size: int, rng: random.Random):
    """One independent injection per trial, never forcing a surviving pair."""
    targets, weights, long_fallback = [anchor], [1.0], False
    if scenario == "dispersed":
        k = rng.choice((2, 3))
        nearby = nearest(panel, anchor)[:k - 1]
        long_fallback = any(d > 450 for d, _ in nearby)
        targets += [s for _, s in nearby]
        weights = [65, 35] if k == 2 else [55, 28, 17]
        span, retention = rng.choice((2, 3)), 0.8
    elif scenario == "compact":
        span, retention = rng.choice((1, 2)), 1.0
    else:
        raise ValueError("Unknown scenario")
    start = rng.randrange(13 - span)
    added = defaultdict(lambda: [0] * 12)
    for _ in range(size):
        if rng.random() < retention:
            site = rng.choices(targets, weights=weights)[0]
            added[site][start + rng.randrange(span)] += 1
    return dict(added), long_fallback


def pairs(n):
    return n * (n - 1) // 2


class Candidate(NamedTuple):
    site: str
    window: int
    scores: tuple
    tie: int


def candidates(test: dict, history: History, train: dict, panel_name: tuple):
    """Score identical nonempty point-windows without consulting synthetic labels."""
    totals = [sum(col) for col in zip(*test.values())]
    denom = pairs(sum(totals))
    probabilities = [(pairs(totals[i]) if i == j else totals[i] * totals[j]) / denom
                     if denom else 0.0 for i, j in WINDOWS]
    out = []
    for site, counts in test.items():
        row = train.get(site, ZERO + ZERO)
        seasonal, flat = forecast(row, history)
        site_n = sum(counts)
        rate_uncertainty = 1 / (sum(row) + 0.5)
        for w, (i, j) in enumerate(WINDOWS):
            n = counts[i] if i == j else counts[i] + counts[j]
            if not n:
                continue
            obs = pairs(counts[i]) if i == j else counts[i] * counts[j]
            excess = obs - pairs(site_n) * probabilities[w]
            # Use the same working dispersion for both forecasts. Averaging
            # independent equal-rate months halves the extra-Poisson variance term.
            width = j - i + 1
            alpha = history.dispersion / width + rate_uncertainty
            expected = seasonal[i] if width == 1 else seasonal[i] + seasonal[j]
            scores = ((deviance_score(n, expected, alpha), n),
                      (deviance_score(n, flat[i] * width, alpha), n),
                      (round(excess, 11), obs), (site_n, n), (n,))
            out.append(Candidate(site, w, scores, tie_key(panel_name, site, w)))
    return out


@lru_cache(maxsize=100_000)
def tie_key(panel_name, site, w):
    return key("rank", panel_name, site, w)


def labels(added: dict):
    return {(site, w) for site, counts in added.items()
            for w, (i, j) in enumerate(WINDOWS)
            if (counts[i] if i == j else counts[i] + counts[j]) >= 2}


class Result(NamedTuple):
    ap: float
    hits: tuple
    reviews: tuple


def evaluate(order, positives: set, distinct: bool) -> Result:
    """Integrate precision on the actual ranked list, including missed targets."""
    n_relevant = len({s for s, w in positives}) if distinct else len(positives)
    seen = set()
    hit_ranks = []
    reviewed = 0
    for c in order:
        if distinct:
            if c.site in seen:
                continue
            seen.add(c.site)
        reviewed += 1
        if (c.site, c.window) in positives:
            hit_ranks.append(reviewed)
    ap = sum(i / rank for i, rank in enumerate(hit_ranks, 1)) / n_relevant if n_relevant else 0.0
    return Result(ap, tuple(sum(rank <= k for rank in hit_ranks) for k in BUDGETS),
                  tuple(min(reviewed, k) for k in BUDGETS))


def trial(panel, history, added):
    test = panel.test.copy()
    for s, additions in added.items():
        test[s] = tuple(a + b for a, b in zip(test.get(s, ZERO), additions))
    pool = candidates(test, history, panel.train, panel.name)
    positives = labels(added)
    distinct, repeated = {}, {}
    for i, method in enumerate(METHODS):
        order = sorted(pool, key=lambda c: (c.scores[i], c.tie), reverse=True)
        distinct[method] = evaluate(order, positives, True)
        repeated[method] = evaluate(order, positives, False)
    return bool(positives), distinct, repeated


def run_panel(panel: Panel):
    history = fit_history(panel.train)
    for decile, group in enumerate(volume_deciles(panel.train, panel.name), 1):
        for size in SIZES:
            anchor = random.Random(key("anchor", panel.name, decile, size)).choice(group)
            for scenario in SCENARIOS:
                rng = random.Random(key("inject", panel.name, decile, size, scenario))
                added, fallback = inject(panel, anchor, scenario, size, rng)
                recoverable, distinct, repeated = trial(panel, history, added)
                yield dict(area=panel.area, panel=panel.name, setting=panel.setting, split=panel.split,
                           category=panel.category, decile=str(decile), scenario=scenario, size=str(size),
                           recoverable=recoverable, fallback=fallback, observed=sum(map(sum, added.values())),
                           distinct=distinct, repeated=repeated)


@lru_cache(maxsize=None)
def draws(n_areas):
    rng = random.Random(key("cluster-bootstrap", n_areas))
    return tuple(tuple(rng.randrange(n_areas) for _ in range(n_areas)) for _ in range(DRAWS))


def interval(values):
    ordered = sorted(values)
    return [round(ordered[DRAWS // 40 - 1], 6), round(ordered[39 * DRAWS // 40 - 1], 6)]


def groups(trials, field):
    out = defaultdict(list)
    for record in trials:
        out[record[field]].append(record)
    return {k: out[k] for k in sorted(out)}


def summary(trials, mode="distinct"):
    """Resample areas intact, retaining paired methods, categories and injections."""
    areas = list(groups(trials, "area").values())
    n, g = len(trials), len(areas)
    if not n:
        raise ValueError("Empty evaluation group")
    methods = {}
    for name in METHODS:
        methods[name] = {"ap": round(math.fsum(t[mode][name].ap for t in trials) / n, 6)}
    for b, k in enumerate(BUDGETS):
        hit = {m: [sum(t[mode][m].hits[b] > 0 for t in area) for area in areas] for m in METHODS}
        counts = [len(a) for a in areas]
        resampled = {m: [] for m in METHODS}
        if g >= 2:
            for idx in draws(g):
                denom = sum(counts[a] for a in idx)
                for m in METHODS:
                    resampled[m].append(sum(hit[m][a] for a in idx) / denom)
        for m in METHODS:
            recovered = sum(hit[m])
            reviews = sum(t[mode][m].reviews[b] for t in trials)
            positives = sum(t[mode][m].hits[b] for t in trials)
            metric = dict(recovered=recovered, recall=round(recovered / n, 6),
                          ci95=interval(resampled[m]) if g >= 2 else None,
                          precision=round(positives / reviews, 6) if reviews else None,
                          n_reviews=reviews)
            for ref in ("busy", "count", "flat_rate"):
                field = f"delta_vs_{ref}"
                metric[field] = round((recovered - sum(hit[ref])) / n, 6)
                metric[field + "_ci95"] = (interval(x - y for x, y in zip(resampled[m], resampled[ref]))
                                           if g >= 2 else None)
            methods[m][f"top_{k}"] = metric
    return dict(n_trials=n, n_areas=g, n_panels=len({t["panel"] for t in trials}),
                n_recoverable=sum(t["recoverable"] for t in trials),
                n_injected_reports=sum(t["observed"] for t in trials),
                n_neighbour_fallbacks=sum(t["fallback"] for t in trials), methods=methods)


def breakdown(rows, field):
    return {k: summary(group) for k, group in groups(rows, field).items()}


def inventory(p):
    return dict(area=p.area, category=p.category, force=p.force, setting=p.setting, split=p.split,
                n_train_reports=sum(map(sum, p.train.values())), n_test_reports=sum(map(sum, p.test.values())),
                n_train_points=len(p.train), n_test_points=len(p.test),
                n_first_seen_test_points=len(p.test.keys() - p.train.keys()),
                dispersion=round(fit_history(p.train).dispersion, 6))


def build(original=ORIGINAL, extension=EXTENSION):
    panels, months, sources = load_inputs(original, extension)
    metadata = [inventory(p) for p in panels]
    rows = [t for p in panels for t in run_panel(p)]
    supported = {p.name for p, info in zip(panels, metadata) if info["n_train_reports"] >= 50}
    design = dict(seed=SEED, train_months=months[:24], test_months=months[24:], budgets=list(BUDGETS),
                  sizes=list(SIZES), n_reports=sum(p["n_train_reports"] + p["n_test_reports"] for p in metadata),
                  n_forces=len({p.force for p in panels}), n_areas=len({p.area for p in panels}),
                  n_panels=len(panels), n_trials=len(rows), n_excluded_panels=0,
                  n_sparse_panels=len(panels) - len(supported), n_bootstrap_draws=DRAWS,
                  interval_unit="area", sources=sources, panels=metadata)
    result = dict(schema_version="0.4.0", design=design, overall=summary(rows),
                  repeated_windows=summary(rows, "repeated"),
                  interpretation="One simulated series per trial on reused unlabelled backgrounds. "
                                 "Recovery is a synthetic benchmark and cannot establish real case linkage.")
    for field in ("split", "setting", "scenario", "decile", "size", "area", "category"):
        result["by_" + field] = breakdown(rows, field)
    if supported:
        result["at_least_50_train_reports"] = summary([t for t in rows if t["panel"] in supported])
    held_out = [t for t in rows if t["split"] == "held_out"]
    if held_out:
        result["held_out"] = {"by_" + field: breakdown(held_out, field)
                              for field in ("setting", "scenario", "decile", "size", "category")}
        result["held_out"]["repeated_windows"] = summary(held_out, "repeated")
        eligible = [t for t in held_out if t["panel"] in supported]
        if eligible:
            result["held_out"]["at_least_50_train_reports"] = summary(eligible)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare the exact JSON without writing")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    result = build()
    payload = (json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != payload:
            raise SystemExit(f"Seasonal benchmark differs from {args.output}")
    else:
        args.output.write_bytes(payload)
    print("Verified" if args.check else "Wrote", args.output.name, result["overall"]["n_trials"], "trials")
    for split, block in result["by_split"].items():
        print(split, "top three:", {m: block["methods"][m]["top_3"]["recall"] for m in METHODS})


if __name__ == "__main__":
    main()
