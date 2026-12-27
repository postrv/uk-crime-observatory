#!/usr/bin/env python3
"""Paired single-series replay on common pre-period spatial support."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import monthly_replay as monthly

PROTOCOL = "a33685324b7dac48377cacf1093c7a04c4bb64cd068927bc014f8e38fec6d24d"
SOURCE = "a823398fd9bad53f97599a2109e7f09e85360ab180102f8a8fc63bbea9355259"
SCORER = "565c61a8be90ed4dde39c1aa08d0db826593fe01ea22a48e6ca0d0f5e43ba70f"
SOURCE_PATH = HERE.parents[2] / "data/historical/validation_fresh.json"
PARTITIONS = (1, 2, 4)
SIZES = (4, 8)
REPEATS = 4
RADIUS_M = 450


def verify():
    monthly.lock()
    if (monthly.digest(HERE / "PROTOCOL.md") != PROTOCOL
            or (HERE / "PROTOCOL.sha256").read_text().split() != [PROTOCOL, "PROTOCOL.md"]
            or monthly.digest(SOURCE_PATH) != SOURCE
            or monthly.digest(Path(monthly.__file__)) != SCORER):
        raise ValueError("Frozen protocol, input or upstream scorer changed")


def distance(a, b):
    lat, lon = a
    y, x = b
    h = (math.sin(math.radians(y - lat) / 2) ** 2 +
         math.cos(math.radians(lat)) * math.cos(math.radians(y)) *
         math.sin(math.radians(x - lon) / 2) ** 2)
    return round(12_742_000 * math.asin(math.sqrt(h)), 3)


def support(panel, streets):
    """Index coordinates for historical points only. Future reports play no role."""
    seen = set().union(*(row.keys() for row in panel.observations[:24]))
    reps = {}
    tie = lambda p: monthly.seed("dispersion-v1", "coordinate", panel.name, p)
    for point in sorted(seen, key=lambda p: (tie(p), p)):
        pos = streets[point.removeprefix("actual:")]
        reps.setdefault((pos["lat"], pos["lng"]), point)
    groups = []
    for coord, anchor in reps.items():
        neighbours = []
        for other, point in reps.items():
            if other == coord or abs(other[0] - coord[0]) > RADIUS_M / 110_000:
                continue
            d = distance(coord, other)
            if d <= RADIUS_M:
                neighbours.append((d, tie(point), point))
        if len(neighbours) >= 3:
            groups.append((anchor, *(p for _, _, p in sorted(neighbours)[:3])))
    return groups, {"historical_points": len(seen), "historical_coordinates": len(reps),
                    "supported_coordinates": len(groups), "panels": 1, "supported_panels": int(bool(groups))}


def draw(name, groups, size, start, rep):
    rng = random.Random(monthly.seed("dispersion-v1", name, size, start, rep))
    points = rng.choice(groups)
    records = [(start + rng.randrange(3), rng.random() < .8) for _ in range(size)]
    rng.shuffle(records)
    return points, records


def partition(points, records, k):
    plant = {p: [0] * 12 for p in points[:k]}
    for i, (t, kept) in enumerate(records):
        if kept:
            plant[points[i % k]][t] += 1
    return plant


def measure(queues, plant, start, method):
    direct = False
    seen = set()
    for t in range(start, start + 3):
        for p in queues[t][method, 1]:
            if p not in plant:
                continue
            values = plant[p]
            direct |= monthly.eligible(values, t)
            for u in range(max(0, t - 1), t + 1):
                if values[u]:
                    seen.add((p, u))
    exposures = sum(plant[p][t] for p, t in seen)
    return {"direct": direct, "two_visible": exposures >= 2, "two_points": len({p for p, _ in seen}) >= 2}


def trial(panel, groups, size, start, rep):
    points, records = draw(panel.name, groups, size, start, rep)
    row = {"area": panel.area, "size": size, "retained": sum(keep for _, keep in records)}
    for k in PARTITIONS:
        plant = partition(points, records, k)
        queues = monthly.replay(panel, plant)
        row[k] = {"occupied": sum(any(vals) for vals in plant.values()),
                  "possible": any(monthly.eligible(vals, t) for vals in plant.values()
                                  for t in range(start, start + 3)),
                  **{m: measure(queues, plant, start, m) for m in monthly.METHODS}}
    return row


def contrast(rows, method, k):
    gains = sum(r[k][method]["direct"] and not r[1][method]["direct"] for r in rows)
    losses = sum(r[1][method]["direct"] and not r[k][method]["direct"] for r in rows)
    return {"paired_gains": gains, "paired_losses": losses,
            "change_vs_one_pp": round(100 * (gains - losses) / len(rows), 5)}


def summarise(rows):
    n = len(rows)
    result = {"trials_per_partition": n, "retained_reports_per_partition": sum(r["retained"] for r in rows),
              "at_least_two_retained": sum(r["retained"] >= 2 for r in rows)}
    for k in PARTITIONS:
        methods = {}
        possible = sum(r[k]["possible"] for r in rows)
        for m in monthly.METHODS:
            totals = {f: sum(r[k][m][f] for r in rows) for f in ("direct", "two_visible", "two_points")}
            methods[m] = {**totals, **contrast(rows, m, k),
                          "direct_rate": monthly.frac(totals["direct"], n),
                          "two_visible_rate": monthly.frac(totals["two_visible"], n),
                          "two_points_rate": monthly.frac(totals["two_points"], n)}
        result[str(k)] = {"structurally_possible": possible, "possible_rate": monthly.frac(possible, n),
                          "occupied_points": dict(Counter(r[k]["occupied"] for r in rows)), "methods": methods}
    return result


def build():
    verify()
    panels, doc = monthly.load(SOURCE_PATH)
    areas = {a["footprint_id"]: a for a in doc["footprints"]}
    rows, coverage = [], {}
    for panel in panels:
        area = areas[panel.area]
        groups, info = support(panel, area["streets"])
        for key in ("all", area["setting"]):
            coverage.setdefault(key, Counter()).update(info)
        if groups:
            rows.extend(trial(panel, groups, size, start, rep) for size in SIZES
                        for start in range(10) for rep in range(REPEATS))
    if not rows:
        raise ValueError("No eligible historical support")
    for v in coverage.values():
        v["supported_fraction"] = monthly.frac(v["supported_coordinates"], v["historical_coordinates"])
        v["excluded_panels"] = v["panels"] - v["supported_panels"]
    left = [[r for r in rows if r["area"] != area] for area in sorted({r["area"] for r in rows})]
    ranges = {}
    for m in monthly.METHODS:
        gaps = [contrast(rest, m, 4)["change_vs_one_pp"] for rest in left if rest]
        ranges[m] = [min(gaps), max(gaps)] if gaps else None
    return {"protocol_sha256": PROTOCOL, "input_sha256": SOURCE, "monthly_scorer_sha256": SCORER,
            "runner_sha256": monthly.digest(Path(__file__)), "seed": monthly.SEED,
            "replicates": REPEATS, "radius_m": RADIUS_M, "areas": len(areas), "supported_areas": len(left),
            "coverage": coverage, "pooled": summarise(rows),
            "by_nominal_size": {str(s): summarise([r for r in rows if r["size"] == s]) for s in SIZES},
            "leave_one_area_out_four_minus_one_pp": ranges,
            "scope": "Synthetic stress test. Two visible reports across packets do not establish any linkage."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    aggregate = build()
    payload = (json.dumps(aggregate, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    path = HERE / "aggregate.json"
    if opts.check:
        if path.read_bytes() != payload:
            raise SystemExit("Aggregate changed")
    else:
        path.write_bytes(payload)
    print("Verified" if opts.check else "Wrote", path.name, aggregate["pooled"]["trials_per_partition"],
          "paired trials per arm")


if __name__ == "__main__":
    main()
