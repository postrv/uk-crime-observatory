#!/usr/bin/env python3
"""One monthly release at a time. All public results are aggregate counts."""
import argparse
from collections import Counter, deque
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import random
from statistics import median

BASE = Path(__file__).resolve().parent
LOCK = "514bebbf639c10af8b34ec7476f001bc9a3a89d71cec53f56dfc674bd9cbe73d"
SEED = 20261227
METHODS = ("count", "recurrence", "seasonal", "current_count")
CATEGORIES = {"burglary", "vehicle-crime"}
BUDGET = 3


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock():
    if digest(BASE / "PROTOCOL.md") != LOCK or (BASE / "PROTOCOL.sha256").read_text().split() != [LOCK, "PROTOCOL.md"]:
        raise ValueError("Design lock mismatch")


@lru_cache(maxsize=120000)
def seed(*parts):
    b = json.dumps([SEED, *parts], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(b).digest()[:8], "big")


@dataclass
class Panel:
    area: str
    category: str
    calendar: tuple
    observations: list

    @property
    def name(self):
        return self.area, self.category


def load(path):
    doc = json.loads(path.read_bytes())
    dates = tuple(doc["window_months"])
    if len(dates) != 36 or dates != tuple(f"{i//12:04d}-{i%12+1:02d}" for i in range(2023*12+10, 2026*12+10)):
        raise ValueError("Expected November 2023 to October 2026")
    index = {month: i for i, month in enumerate(dates)}
    if len(doc["footprints"]) != 6 or len({a["footprint_id"] for a in doc["footprints"]}) != 6:
        raise ValueError("Expected six distinct footprints")
    panels = []
    for a in doc["footprints"]:
        if (a["months_present"] != 36 or set(a["categories"]) != CATEGORIES
                or a["incidents_count"] != len(a["incidents"])):
            raise ValueError("Incomplete footprint")
        observed = {cat: [Counter() for _ in dates] for cat in CATEGORIES}
        for m, cat, point in a["incidents"]:
            if m not in index or cat not in observed or point not in a["streets"]:
                raise ValueError("Invalid aggregate input")
            observed[cat][index[m]]["actual:" + str(point)] += 1
        for category, rows in observed.items():
            panels.append(Panel(a["footprint_id"], category, dates, rows))
    return sorted(panels, key=lambda p: p.name), doc


def pairs(n):
    return n * (n-1) // 2


def historical(history):
    """Compute v0.4 calendar dispersion from sparse prior-month dictionaries."""
    if len(history) != 24:
        raise ValueError("Exactly 24 prior releases required")
    counts, sq, xy = Counter(), 0, 0
    for i, row in enumerate(history):
        counts.update(row)
        sq += sum(x*(x-1) for x in row.values())
        if i >= 12:
            previous = history[i-12]
            xy += 2 * sum(x * previous.get(s, 0) for s, x in row.items())
    total = sum(counts.values())
    share = (1 + sum(history[0].values()) + sum(history[12].values())) / (total + 12)
    return counts, total, share, max(0, sq - xy) / xy if xy else 0.


def seasonal_score(x, n, same, share, dispersion):
    mu = (n + .5) / 2 * (same + 24*share) / (n + 24)
    shape = 1 / (dispersion + 1 / (n + .5))
    dev = x * math.log(x / mu) - (x + shape) * math.log1p((x - mu) / (mu + shape))
    return round(math.copysign(max(0., dev), x - mu), 11)


def decide(history, current, name, month):
    """No full panel, later calendar, injection labels or point inventory supplied."""
    counts, total, share, dispersion = historical(history)
    prev, X = history[-1], sum(current.values())
    denominator = pairs(total + X)
    numerator = pairs(X) + X*sum(prev.values())
    candidates = []
    for point, x in current.items():
        if x <= 0:
            continue
        y, n = prev.get(point, 0), counts.get(point, 0)
        obs = pairs(x) + x*y
        # Multiplying by the common denominator gives an exact integer order.
        excess = obs*denominator - pairs(n + x)*numerator if denominator else 0
        same = history[0].get(point, 0) + history[12].get(point, 0)
        seas = seasonal_score(x, n, same, share, dispersion)
        scores = ((x+y,), (excess, obs), (seas, x), (x,))
        candidates.append((scores, seed("tie", name, month, point), point))
    out = {}
    for i, method in enumerate(METHODS):
        for sign in (1, -1):
            order = sorted(candidates, key=lambda c: (c[0][i], sign*c[1]), reverse=True)
            out[method, sign] = frozenset(c[2] for c in order[:BUDGET])
    return out


def replay(panel, injections):
    """A release is scored before it is appended to history. Only past queues persist."""
    h = deque(panel.observations[:24], maxlen=24)
    decisions = []
    for t in range(12):
        current = panel.observations[24+t].copy()
        for point, counts in injections.items():
            if counts[t]:
                current[point] += counts[t]
        decisions.append(decide(h, current, panel.name, panel.calendar[t+24]))
        h.append(current)
    return decisions


def plant(panel, placement, size, start, load):
    anchors = sorted(set().union(*(row.keys() for row in panel.observations[:24])))
    if len(anchors) < 3:
        raise ValueError("Fewer than three historical anchors")
    rng = random.Random(seed("injection", panel.name, placement, size, start))
    warm = rng.sample(anchors, 3)
    targets = warm if placement == "warm" else ["cold:"+str(i) for i in range(3)]
    added = {}
    for target in targets[:load]:
        months = [0]*12
        for _ in range(size):
            m = start + rng.randrange(3)
            if rng.random() < .8:
                months[m] += 1
        added[target] = months
    return added


def eligible(row, t):
    return row[t] > 0 and row[t] + (row[t-1] if t else 0) >= 2


def first_hit(queues, target, counts, start, method, sign=1):
    for t in range(start, start + 3):
        if eligible(counts, t) and target in queues[t][method, sign]:
            return t - start
    return None


def trial(panel, clean, placement="none", size=0, start=0, load=0):
    added = plant(panel, placement, size, start, load) if load else {}
    qs = replay(panel, added) if added else clean
    result = {"area": panel.area, "category": panel.category, "placement": placement,
              "size": size, "load": load, "retained": sum(sum(x) for x in added.values()),
              "recoverable": sum(any(eligible(x, t) for t in range(12)) for x in added.values())}
    paired = Counter()
    for point, values in added.items():
        c = first_hit(qs, point, values, start, "count") is not None
        r = first_hit(qs, point, values, start, "recurrence") is not None
        paired["both" if r and c else "count_only" if c else "recurrence_only" if r else "neither"] += 1
    result["paired"] = paired
    for m in METHODS:
        picks = [q[m, 1] for q in qs]
        delays = [first_hit(qs, p, row, start, m) for p, row in added.items()]
        rev = [first_hit(qs, p, row, start, m, -1) for p, row in added.items()]
        result[m] = {
            "reviews": sum(map(len, picks)),
            "distinct": len(set().union(*picks)),
            "retained_consecutive": sum(len(a & b) for a, b in zip(picks, picks[1:])),
            "slots_after_first": sum(map(len, picks[1:])),
            "tie_replacements": sum(len(a - q[m, -1]) for a, q in zip(picks, qs)),
            "different_from_clean": sum(len(a - q[m, 1]) for a, q in zip(picks, clean)),
            "delays": [d for d in delays if d is not None],
            "reverse_hits": sum(v is not None for v in rev),
            "tie_switched_hits": sum((v is None) != (w is None) for v, w in zip(delays, rev)),
        }
    return result


def run(panel):
    clean = replay(panel, {})
    yield trial(panel, clean)
    for start in range(10):
        for placement in ("warm", "cold"):
            for size in (4, 8):
                for load in (1, 3):
                    yield trial(panel, clean, placement, size, start, load)


def frac(a, b):
    return round(a/b, 6) if b else None


def summary(rows):
    n = sum(r["load"] for r in rows)
    paired = sum((r["paired"] for r in rows), Counter())
    slots = len(rows)*12*BUDGET
    stats = {}
    for m in METHODS:
        def total(field):
            return sum(r[m][field] for r in rows)
        delays = [x for r in rows for x in r[m]["delays"]]
        filled, next_slots = total("reviews"), total("slots_after_first")
        stats[m] = {
            "occupied_slots": filled, "unused_slots": slots-filled,
            "repeat_slots": filled-total("distinct"),
            "repeat_share": frac(filled-total("distinct"), filled),
            "churn": frac(next_slots-total("retained_consecutive"), next_slots),
            "changed_slots_reversed_ties": total("tie_replacements"),
            "changed_share_reversed_ties": frac(total("tie_replacements"), filled),
            "new_slots_vs_unchanged": total("different_from_clean")
        }
        if n:
            stats[m].update({
                "detected": len(delays), "missed": n-len(delays), "recovery": frac(len(delays), n),
                "cumulative_detections": [sum(t <= d for t in delays) for d in (0, 1, 2)],
                "median_lag_when_detected": median(delays) if delays else None,
                "detected_reversed_ties": total("reverse_hits"),
                "changed_hit_status_reversed_ties": total("tie_switched_hits")})
    return {"trials": len(rows), "panel_months": 12*len(rows), "series": n,
            "recoverable": sum(r["recoverable"] for r in rows),
            "retained_reports": sum(r["retained"] for r in rows),
            "paired": {k: paired[k] for k in ("both", "count_only", "recurrence_only", "neither")} if n else None,
            "paired_gap_pp": round(100*(paired["recurrence_only"]-paired["count_only"])/n, 5) if n else None,
            "methods": stats}


def make(path):
    lock()
    panels, doc = load(path)
    rows = [r for p in panels for r in run(p)]
    planted = [r for r in rows if r["load"]]
    areas = sorted({p.area for p in panels})
    out = {"protocol_sha256": LOCK, "input_sha256": digest(path), "scorer_sha256": digest(Path(__file__)),
           "seed": SEED, "source": doc.get("source"), "areas": len(areas),
           "forces": len({f["force_id"] for f in doc["footprints"]}), "panels": len(panels),
           "background_reports": sum(sum(r.values()) for p in panels for r in p.observations),
           "evaluation_reports": sum(sum(r.values()) for p in panels for r in p.observations[24:]),
           "first_release": panels[0].calendar[24], "last_release": panels[0].calendar[-1],
           "slots_per_panel_month": BUDGET,
           "unchanged": summary([r for r in rows if not r["load"]]), "planted": summary(planted)}
    for k in ("load", "placement", "category", "size", "area"):
        out["by_"+k] = {str(v): summary([r for r in planted if r[k] == v])
                         for v in sorted({r[k] for r in planted})}
    out["leave_one_area_out_gap_pp"] = {
        a: summary([r for r in planted if r["area"] != a])["paired_gap_pp"] for a in areas}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=BASE / "validation_fresh.json")
    parser.add_argument("--output", type=Path, default=BASE / "monthly_results.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    out = make(args.input)
    payload = (json.dumps(out, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
    if args.check:
        if args.output.read_bytes() != payload:
            raise SystemExit("Aggregate replay differs")
    else:
        if args.output.resolve() in {p.resolve() for p in (args.input, BASE/"PROTOCOL.md", BASE/"PROTOCOL.sha256", Path(__file__))}:
            raise ValueError("Refusing to replace input, scorer or design")
        args.output.write_bytes(payload)
    print("Verified" if args.check else "Wrote", args.output.name, out["planted"]["paired"])


if __name__ == "__main__":
    main()
