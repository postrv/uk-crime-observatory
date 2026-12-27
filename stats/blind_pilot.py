#!/usr/bin/env python3
"""Offline paired review pilot. See docs/BLIND_PILOT.md before preparing data."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

QUEUES = ("count", "recurrence", "seasonal")
FRAME = ["window_id", "block_id", *(q + "_rank" for q in QUEUES)]
PACKETS = ["packet_id", "disposition", "series_id", "new_at_lock", "analyst_minutes"]
MIN_BLOCKS = 20
DRAWS = 2000


def require(test, message):
    if not test:
        raise ValueError(message)


def read_rows(path, header):
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src, strict=True)
        require(next(rows, None) == header, "Unexpected CSV columns or order.")
        for i, row in enumerate(rows, 2):
            require(len(row) == len(header), f"Wrong number of fields on row {i}.")
            yield row


def allocate(frame, budget, audit, seed, primary, minimum):
    """Treat each block as one paired comparison, with a fixed budget per queue."""
    require(type(budget) is int and type(audit) is int and min(budget, audit) > 0,
            "Budget and audit sample per block must be positive integers.")
    require(type(seed) is int and 0 <= seed < 2**64, "Use an unsigned 64-bit seed.")
    require(primary in QUEUES[1:], "Preselect recurrence or seasonal against count.")
    require(type(minimum) in (int, float) and 0 < minimum and math.isfinite(minimum),
            "Set a positive minimum worthwhile difference per 100 hours.")
    require(isinstance(frame, list) and frame, "Empty frame.")
    blocks = defaultdict(list)
    seen = set()
    for i, row in enumerate(frame, 2):
        require(isinstance(row, list) and len(row) == len(FRAME) and all(isinstance(x, str) for x in row),
                "Invalid frame structure.")
        window, block, *ranks = row
        require(re.fullmatch(r"W[0-9a-f]{12}", window) and re.fullmatch(r"B[0-9a-f]{8}", block)
                and all(re.fullmatch(r"[1-9][0-9]{0,6}", x) for x in ranks),
                f"Invalid blinded frame codes or ranks on row {i}.")
        require(window not in seen, "A window occurs more than once.")
        seen.add(window)
        blocks[block].append((window, list(map(int, ranks))))

    # Draw independently from each complement. Masked packet order uses a
    # separate stream so it cannot disclose which rows were audit selections.
    sampler = random.Random(seed)
    # Bind labels to the protocol so stale returns from another frame or
    # threshold cannot silently match when a seed is accidentally reused.
    label_key = digest(["packet-order-v1", sorted(frame), seed, budget, audit, primary, float(minimum)])
    selected = {}
    populations = {}
    for block, candidates in sorted(blocks.items()):
        n = len(candidates)
        require(budget <= n, "A block has fewer candidates than the fixed budget.")
        for j in range(len(QUEUES)):
            require(sorted(r[j] for _, r in candidates) == list(range(1, n + 1)),
                    "Each ranking must be a permutation of 1 through block size.")
        arms = {w: [q for q, pos in zip(QUEUES, ranks) if pos <= budget] for w, ranks in candidates}
        outside = sorted(w for w in arms if not arms[w])
        sampled = set(sampler.sample(outside, min(audit, len(outside))))
        populations[block] = {"eligible": n, "outside": len(outside), "audit": len(sampled)}
        for w in sorted(arms):
            if not arms[w] and w not in sampled:
                continue
            token = "P" + digest([label_key, w])[:16]
            require(token not in selected, "Packet collision. Restart with a different seed.")
            selected[token] = {
                "window_id": w, "block_id": block, "queues": arms[w],
                "inclusion_probability": 1.0 if arms[w] else len(sampled) / len(outside),
            }
    return {
        "version": 1, "frame": sorted(frame), "budget": budget, "audit": audit,
        "seed": seed, "primary": primary, "minimum": minimum,
        "populations": populations, "allocation": dict(sorted(selected.items())),
    }


def digest(plan):
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def write_plan(plan, directory):
    # Never overwrite a prior draw, its masked packet list or completed reviews.
    path = Path(directory)
    path.mkdir(mode=0o700, exist_ok=False)
    private = path / "private"
    private.mkdir(mode=0o700)
    record = {"plan_sha256": digest(plan), "plan": plan}
    with (private / "allocation.json").open("x", encoding="utf-8") as dst:
        json.dump(record, dst, indent=2, allow_nan=False)
    with (path / "packets.csv").open("x", encoding="utf-8", newline="") as dst:
        writer = csv.writer(dst)
        writer.writerow(PACKETS)
        writer.writerows([p, "", "", "", ""] for p in plan["allocation"])
    return {"plan_sha256": record["plan_sha256"], "packets": len(plan["allocation"]),
            "instruction": "Freeze this digest independently. Only the blank packets.csv goes to blinded reviewers."}


def load_plan(path):
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    plan = record["plan"]
    args = ("frame", "budget", "audit", "seed", "primary", "minimum")
    require(digest(plan) == record["plan_sha256"] and plan == allocate(*(plan[k] for k in args)),
            "Allocation changed. Compare with the locked plan.")
    return plan


def read_reviews(path, allocation):
    reviews, known, seen = {}, {}, set()
    for i, (packet, status, series, novel, minutes) in enumerate(read_rows(path, PACKETS), 2):
        require(packet in allocation and packet not in seen, f"Unknown or duplicate packet on row {i}.")
        seen.add(packet)
        if not any([status, series, novel, minutes]):
            continue  # Blank return, distinct from an investigated but unresolved window.
        require(status in ("confirmed", "rejected", "unresolved") and re.fullmatch(r"[1-9][0-9]{0,4}", minutes),
                f"Invalid disposition or review time on row {i}.")
        if status == "confirmed":
            require(re.fullmatch(r"S[0-9a-f]{12}", series) and novel in ("0", "1"),
                    f"A confirmed packet needs an opaque series key and novelty flag on row {i}.")
            require(known.setdefault(series, novel) == novel, "Inconsistent novelty across a series.")
        else:
            require(not series and not novel, f"Unconfirmed packet cannot identify a series on row {i}.")
        reviews[packet] = (status, series, novel == "1", int(minutes))
    return reviews


def summary(reviews):
    series = [s for _, s, new, _ in reviews if new]
    ids = set(series)
    statuses = Counter(r[0] for r in reviews)
    return {
        "windows": len(reviews), "minutes": sum(r[3] for r in reviews),
        "confirmed": statuses["confirmed"], "rejected": statuses["rejected"],
        "unresolved": statuses["unresolved"], "already_known_windows": statuses["confirmed"] - len(series),
        "new_series": len(ids), "duplicate_new_windows": len(series) - len(ids),
    }


def joined_blocks(allocation, reviews):
    """Merge any blocks sharing an adjudicated series before paired resampling."""
    parent = {a["block_id"]: a["block_id"] for a in allocation.values()}
    def root(b):
        while parent[b] != b:
            parent[b] = parent[parent[b]]
            b = parent[b]
        return b
    owner = {}
    for packet, (_, series, _, _) in reviews.items():
        if series:
            b = allocation[packet]["block_id"]
            parent[root(b)] = root(owner.setdefault(series, b))
    merged = defaultdict(list)
    for p, a in allocation.items():
        merged[root(a["block_id"])].append(p)
    return list(merged.values())


def estimates(stats):
    """Return observed rate difference and unresolved-case extreme differences."""
    a, b = stats
    def rate(s, optimistic=False):
        return 6000 * (s["new_series"] + (s["unresolved"] if optimistic else 0)) / s["minutes"]
    return rate(a) - rate(b), rate(a) - rate(b, True), rate(a, True) - rate(b)


def resample(paired, seed):
    rng = random.Random(f"paired-v1-{seed}")
    n = len(paired)
    draws = []
    # Each resampled unit is a whole joined block, repeated copies included.
    for _ in range(DRAWS):
        sample = rng.choices(paired, k=n)
        totals = [{k: sum(pair[i][k] for pair in sample) for k in ("minutes", "new_series", "unresolved")}
                  for i in (0, 1)]
        draws.append(estimates(totals))
    ordered = [sorted(x) for x in zip(*draws)]
    lo, hi = int(.025 * DRAWS), int(.975 * DRAWS) - 1
    return {
        "draws": DRAWS,
        "paired_percentile_95": [ordered[0][lo], ordered[0][hi]],
        "unresolved_sensitivity_95": [ordered[1][lo], ordered[2][hi]],
    }


def score(plan, reviews):
    allocation = plan["allocation"]
    missing = len(allocation) - len(reviews)
    out = {
        "plan_sha256": digest(plan),
        "primary": plan["primary"], "comparator": "count",
        "minimum_extra_series_per_100_hours": plan["minimum"],
        "assigned": len(allocation), "missing": missing,
        "actual_reviews": summary(list(reviews.values())),
        "notice": "Offline review only. Replicate positive results independently. No automatic use.",
    }
    if missing:
        # Missing time has no defensible bound. Avoid comparing completers.
        return dict(out, decision="withheld_incomplete", comparisons=None, unflagged=None)

    packets = {q: {p for p, a in allocation.items() if q in a["queues"]} for q in QUEUES}
    audit = {p for p, a in allocation.items() if not a["queues"]}
    blocks = joined_blocks(allocation, reviews)
    def stats(keys):
        return summary([reviews[k] for k in keys])
    def discovered(keys):
        return {reviews[p][1] for p in keys if reviews[p][2]}

    queues = {}
    for q in QUEUES:
        s = stats(packets[q])
        s["series_per_100_hours"] = 6000 * s["new_series"] / s["minutes"]
        queues[q] = s

    selected = set(allocation) - audit
    selected_series = discovered(selected)
    outside = sum(b["outside"] for b in plan["populations"].values())
    unflagged = stats(audit)
    # Inverse-probability weights apply to windows. Series can span multiple
    # audited windows with unknown joint inclusion probabilities.
    missed = [p for p in sorted(audit) if reviews[p][2] and reviews[p][1] not in selected_series]
    unknown = [p for p in sorted(audit) if reviews[p][0] == "unresolved"]
    def expanded(keys):
        return sum(1 / allocation[p]["inclusion_probability"] for p in keys)
    unflagged.update({
        "eligible": outside,
        "additional_distinct_series_observed": len(discovered(audit) - selected_series),
        "ht_missed_positive_windows": expanded(missed),
        "ht_if_all_unresolved_positive": expanded(missed + unknown),
        "possible_missed_windows_including_unsampled": [len(missed), len(missed) + len(unknown) + outside - len(audit)],
    })
    out.update({
        "queues": queues, "unflagged": unflagged, "comparisons": {},
        "paired_blocks": len(blocks), "original_blocks": len(plan["populations"]),
        "queue_union": stats(selected), "shared_by_all_three": len(set.intersection(*packets.values())),
        "decision": "withheld_few_blocks" if len(blocks) < MIN_BLOCKS else "inconclusive",
    })
    baseline = packets["count"]
    for q in QUEUES[1:]:
        current = packets[q]
        diff, lower, upper = estimates([queues[q], queues["count"]])
        result = {
            "primary": q == plan["primary"], "shared_windows": len(current & baseline),
            "shared_new_series": len(discovered(current) & discovered(baseline)),
            "candidate_only_new_series": len(discovered(current) - discovered(baseline)),
            "count_only_new_series": len(discovered(baseline) - discovered(current)),
            "extra_series_per_100_hours": diff,
            "unresolved_bounds": [lower, upper], "bootstrap": None,
        }
        out["comparisons"][q] = result
        if len(blocks) < MIN_BLOCKS:
            continue
        paired = [(stats(current.intersection(block)), stats(baseline.intersection(block))) for block in blocks]
        boot = resample(paired, plan["seed"])
        result["bootstrap"] = boot
        if result["primary"]:
            lo, hi = boot["unresolved_sensitivity_95"]
            a, b = boot["paired_percentile_95"]
            if a == b:
                out["decision"] = "withheld_degenerate"
            elif lo > plan["minimum"] and lower > plan["minimum"]:
                out["decision"] = "replication_warranted"
            elif hi < plan["minimum"] and upper < plan["minimum"]:
                out["decision"] = "below_minimum"
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    draw = commands.add_parser("allocate", allow_abbrev=False)
    draw.add_argument("frame")
    draw.add_argument("directory")
    for key, kind in (("budget", int), ("audit", int), ("seed", int), ("minimum", float)):
        draw.add_argument("--" + key, required=True, type=kind)
    draw.add_argument("--primary", choices=QUEUES[1:], required=True)
    analyse = commands.add_parser("score", allow_abbrev=False)
    analyse.add_argument("allocation")
    analyse.add_argument("returns")
    args = parser.parse_args(argv)
    try:
        if args.command == "allocate":
            frame = list(read_rows(args.frame, FRAME))
            plan = allocate(frame, args.budget, args.audit, args.seed, args.primary, args.minimum)
            report = write_plan(plan, args.directory)
        else:
            plan = load_plan(args.allocation)
            reviews = read_reviews(args.returns, plan["allocation"])
            report = score(plan, reviews)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    except FileExistsError:
        parser.error("Output already exists. No files overwritten.")
    except (OSError, UnicodeError, csv.Error, KeyError, TypeError, OverflowError, json.JSONDecodeError):
        parser.error("Unable to read or write the pilot files. Check paths and schema.")
    except ValueError as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
