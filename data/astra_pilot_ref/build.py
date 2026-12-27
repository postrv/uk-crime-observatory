"""Recreate the open England and Wales outcomes pilot. Python 3.10+ and openpyxl."""

from pathlib import Path
from collections import Counter, defaultdict
from urllib.request import urlretrieve
import csv, hashlib, json, sys
from openpyxl import load_workbook

BASE = Path(__file__).resolve().parent
SOURCES = {
    "https://assets.publishing.service.gov.uk/media/6ad8b6c5b63982f71c3bd411/prc-outcomes-open-data-mar2026-tables-221026.xlsx": "cb8f23484f42bc3d6441f0344d9aa0a0c2c05d8e20190ebca3b0bbb13656cbb5",
    "https://assets.publishing.service.gov.uk/media/6ad2342649ba86d6c953cb0b/prc-outcomes-open-data-jun2026-tables-221026.xlsx": "4e79a0ebe4f12011d320d1390529df9541f8860464a483f7f9f643df3ffcc8ab",
}
HOME = "28I 28J 28K 28L 29B".split()
OUTSIDE = "28M 28N 28O 28P 29C".split()
BUSINESS = "30C 30D 31A".split()
LEGACY = "28 28A 28B 28C 28D 28E 28F 28G 28H 29 29A 30A 30B 31".split()
GROUPS = {
    "All burglary": HOME + OUTSIDE + BUSINESS + LEGACY,
    "Home burglary": HOME,
    "Burglary of an unconnected building": OUTSIDE,
    "Business and community burglary": BUSINESS,
    "Shoplifting": ["46"],
    "Theft from the person": ["39"],
    "Robbery of personal property": ["34B"],
}
CODES = set(sum(GROUPS.values(), []))
SPANS = {"March 2026": [1, 2, 3, 4], "June 2026": [2, 3, 4, 5]}


def read_sources(cache):
    cache.mkdir(exist_ok=True, parents=True)
    counts = defaultdict(Counter)
    for url, expected in SOURCES.items():
        filename = cache / url.split("/")[-1]
        if not filename.exists():
            urlretrieve(url, filename)
        if hashlib.sha256(filename.read_bytes()).hexdigest() != expected:
            raise ValueError(
                f"Unexpected release at {url}. Check the vintage and schema before updating."
            )
        book = load_workbook(filename, read_only=True, data_only=True)
        rows = book.worksheets[-1].values
        assert next(rows)[10:] == (
            "Outcome Type",
            "Outcomes for offences that were recorded in the quarter",
            "Outcomes for investigations closed in the quarter",
        )
        for year, q, force, descr, _, sub, code, _, name, _, kind, a, b in rows:
            if "burglary" in sub.lower():
                assert code in CODES, code
            if force == "British Transport Police" or code not in CODES:
                continue
            t = {"2025/26": 0, "2026/27": 4}[year] + int(q)
            k = int(kind)
            if k == 18:
                assert "no suspect identified" in name.lower()
            if k == 0:
                assert b == "N/A"
            assert isinstance(a, int) and (k == 0 or (isinstance(b, int))), (
                year,
                q,
                force,
                code,
                name,
                a,
                b,
            )
            if a < 0 or (k and b < 0):
                print("Review", year, q, force, code, name, a, b)
            cell = counts[(force, t, code)]
            cell["recorded"] += a
            if k == 0:
                cell["pending"] += a
            else:
                cell["closures"] += b
            if k in (1, 18):
                key = "charge" if k == 1 else "no_suspect"
                cell[key] += a
                cell["closures_" + key] += b
        book.close()
        print("Verified and read", filename, flush=True)
    return counts


def aggregate(counts):
    forces = sorted(set(f for f, _, _ in counts))
    assert len(forces) == 43
    assert len(counts) == 43 * 5 * len(CODES)
    keys = "recorded pending no_suspect charge closures closures_no_suspect closures_charge".split()
    with (BASE / "by_code.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(["force", "quarter_end", "offence_code", *keys])
        for (f, t, c), x in sorted(counts.items()):
            w.writerow(
                [
                    f,
                    ("2025-06", "2025-09", "2025-12", "2026-03", "2026-06")[t - 1],
                    c,
                    *[x[k] for k in keys],
                ]
            )
    # Negative pending cells in the source make a rate invalid. Retain the
    # original extract, flag affected cohorts and keep the cells out of comparisons.
    bad = {(f, t, c) for (f, t, c), x in counts.items() if min(x.values()) < 0}
    assert bad == {("Humberside", t, "28K") for t in range(1, 6)}
    totals = defaultdict(Counter)
    for (f, t, c), x in counts.items():
        if (f, t, c) not in bad:
            totals[t, c].update(x)
    use = {}
    with (BASE / "outcomes.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "year_ending",
                "offence",
                "force",
                *keys,
                "expected_no_suspect",
                "expected_charge",
                "expected_pending",
                "qa",
            ]
        )
        for period, ts in SPANS.items():
            use[period] = {}
            for label, codes in GROUPS.items():
                use[period][label] = {}
                for f in forces:
                    x = Counter()
                    issue = any((f, t, c) in bad for t in ts for c in codes)
                    expected = None if issue else [0.0, 0.0, 0.0]
                    for t in ts:
                        for c in codes:
                            cell = counts[f, t, c]
                            x.update(cell)
                            n = cell["recorded"]
                            if not n:
                                continue
                            ref = totals[t, c]
                            den = ref["recorded"] - n
                            if not den:
                                expected = None
                            if expected is not None:
                                for i, key in enumerate(
                                    ["no_suspect", "charge", "pending"]
                                ):
                                    expected[i] += n * (ref[key] - cell[key]) / den
                    assert x["charge"] + x["no_suspect"] + x["pending"] <= x["recorded"]
                    assert (
                        x["closures_charge"] + x["closures_no_suspect"] <= x["closures"]
                    )
                    values = [x[k] for k in keys] + (
                        [round(v, 4) for v in expected] if expected else [None] * 3
                    )
                    qa = (
                        "Negative source cells, comparison withheld"
                        if issue
                        else ("No comparable stratum" if expected is None else "OK")
                    )
                    w.writerow([period, label, f, *values, qa])
                    use[period][label][f] = values
    d = use["June 2026"]
    assert d["All burglary"]["Dorset"][:4] == [2333, 163, 1736, 123]
    assert d["Home burglary"]["Dorset"][:4] == [879, 88, 549, 70]
    assert d["Shoplifting"]["Dorset"][:4:3] == [4902, 1465]
    assert d["Theft from the person"]["Dorset"][:4:3] == [281, 4]
    assert d["All burglary"]["Dorset"][4:7] == [2438, 1830, 199]
    assert [sum(v[i] for v in d["All burglary"].values()) for i in range(4)] == [
        221968,
        15382,
        159246,
        13721,
    ]
    assert len(use["March 2026"]["All burglary"]) == 43
    assert use["March 2026"]["All burglary"]["Dorset"][:4] == [2374, 81, 1802, 142]
    for period in use:
        for group in use[period]:
            print(period, group, use[period][group]["Dorset"])
    return use


if __name__ == "__main__":
    data = aggregate(
        read_sources(Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "cache")
    )
    (BASE / "outcomes.json").write_text(
        json.dumps(data, separators=(",", ":")), encoding="utf-8"
    )
