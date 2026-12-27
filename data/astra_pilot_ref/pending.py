"""Worst-case change from assigning every currently pending offence, keeping all other records fixed."""

from pathlib import Path
import csv

base = Path(__file__).resolve().parent
cohorts = {}
with (base / "stability.csv").open() as inp:
    for row in csv.DictReader(inp):
        key = tuple(row[k] for k in ("year_ending", "category", "force"))
        cohorts.setdefault(key, {})[row["metric"]] = row
with (base / "pending.csv").open("w", newline="") as out:
    w = csv.writer(out)
    w.writerow(
        [
            "year_ending_june",
            "category",
            "force",
            "metric",
            "recorded",
            "min_gap_pp",
            "as_published_gap_pp",
            "max_gap_pp",
        ]
    )
    for key, rows in sorted(cohorts.items()):
        p = rows["pending"]
        for k in ["no_suspect", "charge"]:
            r = rows[k]
            if not r["reference_expected"] or not p["reference_expected"]:
                continue
            n = int(r["recorded"])
            gap = int(r["observed"]) - float(r["reference_expected"])
            span = [
                round(100 * x / n, 4)
                for x in (
                    gap - float(p["reference_expected"]),
                    gap,
                    gap + int(p["observed"]),
                )
            ]
            assert span[0] <= span[1] <= span[2]
            w.writerow([*key, k, n, *span])
            if key[2] == "Dorset" and k == "no_suspect":
                print(key, k, span)
