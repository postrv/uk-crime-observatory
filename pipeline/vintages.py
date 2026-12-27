#!/usr/bin/env python3
"""Compare matched public monthly histories with the later archive, offline."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import vintage_capture as vc
from stats.replay import monthly_replay as m

DIR = ROOT / "data/historical/vintages"
OUT = ROOT / "results/vintages.json"
REFERENCE = "2026-10"
SCORER = "565c61a8be90ed4dde39c1aa08d0db826593fe01ea22a48e6ca0d0f5e43ba70f"
AREAS = vc.inputs()
FIELDS = ("provider_months_compared", "provider_months_revised", "missing_provider_months",
          "panels_compared", "panels_withheld", "original_reports", "revised_reports",
          "provider_rows_original", "provider_rows_revised", "panels_counts_changed",
          "panels_distribution_changed", "history_panels_changed",
          "members_compared", "members_bytes_changed", "members_counts_changed")
MEASURES = ("slots_original", "slots_revised", "removed", "added", "queues_changed",
            "queues_changed_reverse_ties")


def check_snapshot(snapshot, month, width):
    meta = snapshot["source"]
    target = vc.ARCHIVE+month+".zip"
    if (snapshot["schema"] != 1 or meta["month"] != month or meta["url"] != target or
            meta["resolved_url"] not in [target, vc.STORAGE+month+".zip"] or
            not re.fullmatch("[0-9a-f]{64}", meta["directory_tail_sha256"]) or
            not meta["etag"] or set(snapshot["providers"]) != set(AREAS) or
            snapshot["footprint_source_sha256"] != vc.sha(vc.FRESH.read_bytes())):
        raise ValueError("Unexpected archive or footprint definition")
    datetime.strptime(meta["object_modified_utc"], "%Y-%m-%dT%H:%M:%SZ")
    for force, series in snapshot["providers"].items():
        if len(series) not in {width, 36} or sorted(series) != vc.months(month, len(series)):
            raise ValueError(f"Unexpected {force} member list for {month}")
        for cell in series.values():
            if cell is None:
                continue
            if (type(cell["rows"]) is not int or cell["rows"] < 0 or
                    not re.fullmatch("[0-9a-f]{64}", cell["csv_sha256"]) or
                    set(cell["counts"]) != m.CATEGORIES):
                raise ValueError("Unexpected member data")
            total = 0
            for counts in cell["counts"].values():
                for k, v in counts.items():
                    if not re.fullmatch("[0-9a-f]{24}", k) or type(v) is not int or v < 1:
                        raise ValueError("Unexpected point frequency")
                    total += v
            if total > cell["rows"]:
                raise ValueError("Footprint cannot exceed provider count")


def reconcile(reference):
    """Match all 216 provider volumes and all 36-month location profiles to pinned sources."""
    coverage = json.loads((DIR.parent/"police_uk_monthly_coverage_2017_2026.json").read_bytes())
    panels, _ = m.load(vc.FRESH)
    for force, a in AREAS.items():
        series = reference["providers"][force]
        for month, cell in series.items():
            if cell is None or cell["rows"] != coverage["forces"][force]["monthly_totals"][month]:
                raise ValueError(f"Provider count disagrees for {force} {month}")
        # Original point labels are archive row positions. Compare full histories
        # up to a permutation of point labels, pooling both categories together.
        def profiles(rows):
            return Counter(tuple(row.get(k, 0) for row in rows)
                           for k in set().union(*(row.keys() for row in rows)))
        expected = [x for p in panels if p.area == a["footprint_id"] for x in p.observations]
        got = [series[mo]["counts"][cat] for cat in sorted(m.CATEGORIES) for mo in sorted(series)]
        if profiles(expected) != profiles(got):
            raise ValueError(f"Point profiles disagree for {force}")


def withheld(rows):
    """Flag absences and provider uploads below 15% of the observed 25-month median."""
    present = [r["rows"] for r in rows if r and r["rows"]]
    threshold = .15 * median(present) if present else 1
    return [i for i, row in enumerate(rows) if row is None or row["rows"] < threshold]


def empty():
    return {**dict.fromkeys(FIELDS, 0),
            "methods": {k: dict.fromkeys(MEASURES, 0) for k in m.METHODS}}


def merge(total, row):
    for key in FIELDS:
        total[key] += row[key]
    for k in m.METHODS:
        for field in MEASURES:
            total["methods"][k][field] += row["methods"][k][field]


def compare_queues(old, new):
    out = {}
    for k in m.METHODS:
        a, b = old[k, 1], new[k, 1]
        out[k] = dict(slots_original=len(a), slots_revised=len(b), removed=len(a-b),
                      added=len(b-a), queues_changed=int(a != b),
                      queues_changed_reverse_ties=int(old[k, -1] != new[k, -1]))
    return out


def pair(force, month, original, reference):
    months = vc.months(month)
    a, b = ([snapshot["providers"][force][t] for t in months]
            for snapshot in (original, reference))
    old_bad, new_bad = withheld(a), withheld(b)
    details = dict(force=force, original_rows=a[-1]["rows"] if a[-1] is not None else None,
                   revised_rows=b[-1]["rows"] if b[-1] is not None else None,
                   unavailable_original=[months[i] for i in old_bad],
                   unavailable_revised=[months[i] for i in new_bad])
    result = empty()
    # Provider totals compare the target month even if a prior history is incomplete.
    if 24 in old_bad or 24 in new_bad:
        result["missing_provider_months"] = 1
    else:
        result["provider_months_compared"] = 1
        result["provider_rows_original"] = a[-1]["rows"]
        result["provider_rows_revised"] = b[-1]["rows"]
        result["provider_months_revised"] = int(a[-1]["rows"] != b[-1]["rows"])
    for i, (x, y) in enumerate(zip(a, b)):
        if i not in old_bad and i not in new_bad:
            result["members_compared"] += 1
            result["members_bytes_changed"] += int(x["csv_sha256"] != y["csv_sha256"])
            result["members_counts_changed"] += int(x["rows"] != y["rows"])
    if old_bad or new_bad:
        result["panels_withheld"] = len(m.CATEGORIES)
        return details, result
    for category in sorted(m.CATEGORIES):
        name = (AREAS[force]["footprint_id"], category)
        x, y = [[Counter(row["counts"][category]) for row in data] for data in (a, b)]
        old, new = (m.decide(seq[:-1], seq[-1], name, month) for seq in (x, y))
        result["panels_compared"] += 1
        result["original_reports"] += x[-1].total()
        result["revised_reports"] += y[-1].total()
        result["panels_counts_changed"] += int(x[-1].total() != y[-1].total())
        result["panels_distribution_changed"] += int(x[-1] != y[-1])
        result["history_panels_changed"] += int(x[:-1] != y[:-1])
        for k, metrics in compare_queues(old, new).items():
            for field, value in metrics.items():
                result["methods"][k][field] += value
    return details, result


def make(folder=DIR, reference_month=REFERENCE):
    def read(month, width):
        path = folder / f"{month}.json"
        raw = path.read_bytes()
        snap = json.loads(raw)
        check_snapshot(snap, month, width)
        return snap, vc.sha(raw)
    m.lock()
    if m.digest(Path(m.__file__)) != SCORER or m.BUDGET != 3:
        raise ValueError("Unexpected monthly scorer")
    ref, digest = read(reference_month, 36)
    if reference_month == REFERENCE:
        reconcile(ref)
    out = empty()
    tests = vc.months(reference_month, 12)[:-1]
    out.update(schema_version="1.0.0", reference_month=reference_month,
               reference_source=ref["source"], reference_snapshot_sha256=digest,
               scorer_sha256=SCORER, capture_sha256=m.digest(Path(vc.__file__)),
               replay_sha256=m.digest(Path(__file__)), releases_expected=len(tests),
               releases_available=0, missing_releases=[], releases=[],
               licence=ref["licence"], provider_count=len(AREAS),
               note="Month-labelled archive snapshots retrieved retrospectively. Object modification "
                    "times do not establish first publication. Missing histories withhold comparisons.")
    for month in tests:
        row = dict(month=month, status="missing", object_modified_utc=None)
        if not (folder/f"{month}.json").exists():
            out["missing_releases"].append(month)
        else:
            original, digest = read(month, 25)
            meta = original["source"]
            row.update(empty())
            row.update(snapshot_sha256=digest, url=meta["url"], object_modified_utc=meta["object_modified_utc"],
                       providers=[])
            if row["object_modified_utc"] >= ref["source"]["object_modified_utc"]:
                raise ValueError(f"Snapshot {month} does not predate reference object")
            for force in sorted(AREAS):
                detail, result = pair(force, month, original, ref)
                row["providers"].append(detail)
                merge(row, result)
            merge(out, row)
            row["status"] = "partial" if row["panels_withheld"] else "available"
            out["releases_available"] += 1
        out["releases"].append(row)
    out["panels_unavailable_release"] = len(out["missing_releases"])*len(AREAS)*len(m.CATEGORIES)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--snapshots", type=Path, default=DIR)
    ap.add_argument("--reference", default=REFERENCE)
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()
    if args.reference != REFERENCE and args.output == OUT:
        ap.error("Use --output for a different reference")
    result = make(args.snapshots, args.reference)
    content = (json.dumps(result, sort_keys=True, indent=2)+"\n").encode()
    if args.check:
        if args.output.read_bytes() != content:
            raise SystemExit("Release-vintage results differ")
    else:
        args.output.write_bytes(content)
    print(result["releases_available"], "archive comparisons,", result["panels_compared"], "matched panels")
