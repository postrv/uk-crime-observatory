"""Two disjoint recording cohorts. Keep a constant reference panel for this sensitivity check."""

from pathlib import Path
from collections import Counter, defaultdict
from urllib.request import urlretrieve
import csv, hashlib, sys
from openpyxl import load_workbook
from build import BASE, HOME, OUTSIDE, BUSINESS

cache = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "cache"
cache.mkdir(exist_ok=True, parents=True)
url = "https://assets.publishing.service.gov.uk/media/6ad23484e5db84746b479748/prc-outcomes-open-data-mar2025-tables-221026.xlsx"
path = cache / url.split("/")[-1]
if not path.exists():
    urlretrieve(url, path)
assert (
    hashlib.sha256(path.read_bytes()).hexdigest()
    == "5ea797fcb2acf968190babff6a3f4c6f46974e451d75fbf9f46807bf825f06f5"
)
# Restrict to 42 territorial forces throughout. See Humberside note in the 2024/25 workbook.
fields = ["recorded", "charge", "no_suspect", "pending"]
groups = {
    "Home": HOME,
    "Unconnected": OUTSIDE,
    "Business and community": BUSINESS,
    "Shoplifting": ["46"],
}
cells = defaultdict(Counter)
with (BASE / "by_code.csv").open() as inp:
    for x in csv.DictReader(inp):
        if x["force"] == "Humberside":
            continue
        cells[x["force"], x["quarter_end"], x["offence_code"]].update(
            {k: int(x[k]) for k in fields}
        )
book = load_workbook(path, read_only=True, data_only=True)
it = book.worksheets[-1].values
assert next(it)[11] == "Outcomes for offences that were recorded in the quarter"
for year, q, force, desc, _, sub, code, _, name, _, kind, a, b in it:
    if (
        force in ["Humberside", "British Transport Police"]
        or int(q) == 1
        or code not in sum(groups.values(), [])
    ):
        continue
    assert year == "2024/25" and a >= 0, (year, q, force, code, a)
    t = {2: "2024-09", 3: "2024-12", 4: "2025-03"}[q]
    cell = cells[force, t, code]
    cell["recorded"] += a
    if int(kind) in [0, 1, 18]:
        cell[{0: "pending", 1: "charge", 18: "no_suspect"}[int(kind)]] += a
book.close()
forces = sorted({f for f, t, c in cells})
assert len(forces) == 42
with (BASE / "stability.csv").open("w", newline="") as out:
    w = csv.writer(out)
    w.writerow(
        [
            "year_ending",
            "category",
            "force",
            "recorded",
            "metric",
            "observed",
            "reference_expected",
            "observed_pct",
            "reference_pct",
            "gap_percentage_points",
        ]
    )
    for y in (2025, 2026):
        ts = [str(y - 1) + "-09", str(y - 1) + "-12", str(y) + "-03", str(y) + "-06"]
        for label, codes in groups.items():
            indexes = [(t, c) for t in ts for c in codes]
            assert all((f, t, c) in cells for f in forces for t, c in indexes)
            sums = {
                (t, c): sum((cells[f, t, c] for f in forces), Counter())
                for t, c in indexes
            }
            for f in forces:
                n = sum(cells[f, t, c]["recorded"] for t, c in indexes)
                for k in fields[1:]:
                    seen = sum(cells[f, t, c][k] for t, c in indexes)
                    predicted = 0
                    for t, c in indexes:
                        x = cells[f, t, c]
                        ref = sums[t, c]
                        if not x["recorded"]:
                            continue
                        den = ref["recorded"] - x["recorded"]
                        if den == 0:
                            predicted = None
                            break
                        predicted += x["recorded"] * (ref[k] - x[k]) / den
                    row = [
                        y,
                        label,
                        f,
                        n,
                        k,
                        seen,
                        round(predicted, 5) if predicted is not None else None,
                        round(100 * seen / n, 4),
                        (
                            round(100 * predicted / n, 4)
                            if predicted is not None
                            else None
                        ),
                        (
                            round(100 * (seen - predicted) / n, 4)
                            if predicted is not None
                            else None
                        ),
                    ]
                    w.writerow(row)
                    if f == "Dorset":
                        print(*row)
