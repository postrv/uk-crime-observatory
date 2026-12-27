"""Compare pre-specified, aggregate incident features locally, without case-level data."""

import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys

# Use a fixed vocabulary and a fixed multiplicity family. See docs/REVIEW_FEATURES.md.
FEATURES = (
    "LOCK_DAMAGE", "WINDOW_ENTRY", "VEHICLE_DAMAGE", "PROPERTY_REMOVED",
    "MULTIPLE_ITEMS", "WEAPON_RECORDED", "NIGHT_00_06", "WEEKEND",
)
GROUPS = ("known", "candidate", "background")
HEADER = ["feature"] + [f"{g}_{field}" for g in GROUPS for field in ("yes", "assessed")]
MIN_ASSESSED = 20
TAIL = 0.05 / (2 * len(FEATURES) * len(GROUPS))
NOTICE = (
    "Aggregate descriptions only. A shared feature cannot establish linkage. "
    "Check ascertainment and replicate on an independent sample before interpretation."
)


def read_counts(stream):
    """Validate every field, even on rows that will be withheld. Never echo input values."""
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Expected exactly the seven columns in the example header.")
    data = {}
    for i, fields in enumerate(reader, start=2):
        if len(fields) != len(HEADER) or fields[0] not in FEATURES or fields[0] in data:
            raise ValueError(f"Row {i} has invalid columns, an unknown code or a duplicate code.")
        if not all(re.fullmatch(r"0|[1-9][0-9]{0,6}", v) for v in fields[1:]):
            raise ValueError(f"Row {i} requires six non-negative integers of at most seven digits.")
        counts = list(map(int, fields[1:]))
        pairs = dict(zip(GROUPS, zip(counts[::2], counts[1::2])))
        if any(yes > assessed for yes, assessed in pairs.values()):
            raise ValueError(f"Row {i} has more positive records than assessments.")
        data[fields[0]] = pairs
    if not data:
        raise ValueError("No aggregate rows found.")
    return data


def lower_limit(k, n):
    """Lower Clopper–Pearson limit. Find p with P(Binomial(n,p) >= k) = TAIL."""
    if k == 0:
        return 0.0
    if k == n:
        return TAIL ** (1 / n)
    lo, hi = 0.0, k / n
    log_choose = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    for _ in range(55):
        p = (lo + hi) / 2
        # For p <= k/n the binomial probabilities decrease from k onwards.
        # Terms that underflow at k imply that the tail is well below TAIL.
        term = math.exp(log_choose + k * math.log(p) + (n - k) * math.log1p(-p))
        tail = term
        for j in range(k, n):
            if tail >= TAIL or term < 1e-24:
                break
            term *= (n - j) / (j + 1) * p / (1 - p)
            tail += term
        if tail >= TAIL:
            hi = p
        else:
            lo = p
    return lo


def prevalence(yes, assessed):
    return {
        "yes": yes,
        "assessed": assessed,
        "pct": 100 * yes / assessed,
        "interval_pct": [100 * lower_limit(yes, assessed),
                         100 * (1 - lower_limit(assessed - yes, assessed))],
    }


def compare(data, held_out):
    """Call only on validated aggregates from read_counts."""
    if len(set(held_out)) != len(held_out) or any(code not in data for code in held_out):
        raise ValueError("Every held-out code must occur once in the file and once in the list.")
    rows = []
    for feature in FEATURES:
        if feature not in data:
            continue
        counts = data[feature]
        if feature not in held_out:
            rows.append({"feature": feature, "status": "selection_or_unverified"})
            continue
        if any(n < MIN_ASSESSED for _, n in counts.values()):
            rows.append({"feature": feature, "status": "low_denominator"})
            continue
        groups = {g: prevalence(*counts[g]) for g in GROUPS}
        base = groups["background"]
        # Simultaneous bounds also cover differences by subtracting opposite endpoints.
        for group in (groups["known"], groups["candidate"]):
            group["excess_pp"] = group["pct"] - base["pct"]
            group["interval_pp"] = [
                group["interval_pct"][0] - base["interval_pct"][1],
                group["interval_pct"][1] - base["interval_pct"][0],
            ]
        rows.append({"feature": feature, "status": "descriptive", "groups": groups})
    return {
        "notice": NOTICE,
        "intervals": (
            f"95% simultaneous Clopper–Pearson bounds with Bonferroni correction "
            f"for {len(FEATURES) * len(GROUPS)} prevalences. Assumes independent cases "
            "within each group and feature. Excess is measured in percentage points (pp)."
        ),
        "rows": rows,
    }


def render(report):
    lines = [report["notice"], report["intervals"]]
    for row in report["rows"]:
        lines.append("\n" + row["feature"])
        if row["status"] == "selection_or_unverified":
            lines.append("  Withheld. Feature was used for selection or has no holdout declaration.")
        elif row["status"] == "low_denominator":
            lines.append(f"  Withheld. Fewer than {MIN_ASSESSED} assessed in at least one group.")
        else:
            for name, result in row["groups"].items():
                low, high = result["interval_pct"]
                text = (f"  {name:<10} {result['yes']}/{result['assessed']}  "
                        f"{result['pct']:.2f}% [{low:.2f}, {high:.2f}]")
                if "excess_pp" in result:
                    a, b = result["interval_pp"]
                    text += f"  vs background {result['excess_pp']:+.2f} pp [{a:+.2f}, {b:+.2f}]"
                lines.append(text)
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("csv", type=Path, help="Local aggregate CSV using the example schema")
    parser.add_argument(
        "--held-out", nargs="+", action="extend", default=[], metavar="CODE",
        help="Pre-specified features withheld from group selection and reviewed independently. "
             "All others are suppressed. See docs/REVIEW_FEATURES.md.",
    )
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report")
    args = parser.parse_args(argv)
    try:
        with args.csv.open("r", encoding="utf-8-sig", newline="") as stream:
            data = read_counts(stream)
        result = compare(data, args.held_out)
    except (OSError, UnicodeError, csv.Error):
        parser.error("Could not read a valid UTF-8 aggregate CSV.")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
