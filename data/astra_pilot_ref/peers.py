"""Check an alternative comparator, using the Home Office July 2026 Annex B groups."""

from pathlib import Path
import csv, sys, hashlib, zipfile, xml.etree.ElementTree as ET
from urllib.request import urlretrieve
from collections import defaultdict
from build import BASE, HOME, OUTSIDE, BUSINESS

cache = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "cache"
cache.mkdir(exist_ok=True, parents=True)
path = cache / "msf.ods"
if not path.exists():
    urlretrieve(
        "https://assets.publishing.service.gov.uk/media/6a57a6a4822fbe6b8245ca20/most-similar-forces-annexes.ods",
        path,
    )
assert (
    hashlib.sha256(path.read_bytes()).hexdigest()
    == "ff3fe296347e72fa84ae9219527e7c483d9da3076dab568a737e0d1747639902"
)
table = ET.fromstring(zipfile.ZipFile(path).read("content.xml")).findall(".//{*}table")[
    2
]
peers = defaultdict(list)
for row in table.findall(".//{*}table-row")[3:]:
    cells = [
        "".join(e.itertext()).replace("Devon & Cornwall", "Devon and Cornwall")
        for e in row
        if e.tag.endswith("cell")
    ]
    if len(cells) < 2:
        continue
    if cells[0]:
        f = cells[0]
    peers[f].append(cells[1])
assert len(peers) == 42 and all(
    len(set(p)) == 7 and f not in p for f, p in peers.items()
)
with (BASE / "by_code.csv").open() as inp:
    data = {
        (x["force"], x["quarter_end"], x["offence_code"]): x
        for x in csv.DictReader(inp)
    }
assert set(peers) == set(f for f, t, c in data) - {"London, City of"}
groups = {
    "Home": HOME,
    "Unconnected": OUTSIDE,
    "Business and community": BUSINESS,
    "Shoplifting": ["46"],
}
with (BASE / "peers.csv").open("w", newline="") as out:
    w = csv.writer(out)
    w.writerow(
        [
            "year_ending",
            "force",
            "category",
            "metric",
            "n",
            "pct",
            "peer_pct",
            "gap_pp",
            "min_gap_pp",
            "max_gap_pp",
            "n_peers",
            "peers",
            "qa",
        ]
    )
    for f, raw in peers.items():
        if f == "Humberside":
            continue
        pool = [p for p in raw if p != "Humberside"]
        for label, codes in groups.items():
            idx = [
                (t, c)
                for t in ["2025-09", "2025-12", "2026-03", "2026-06"]
                for c in codes
            ]
            for k in ["no_suspect", "charge"]:
                n = seen = pending = expected = other_pending = 0
                ok = True
                for t, c in idx:
                    r = data[f, t, c]
                    x = int(r["recorded"])
                    if x == 0:
                        continue
                    n += x
                    seen += int(r[k])
                    pending += int(r["pending"])
                    group = [data[p, t, c] for p in pool]
                    d = sum(int(y["recorded"]) for y in group)
                    if not d:
                        ok = False
                        continue
                    expected += x * sum(int(y[k]) for y in group) / d
                    other_pending += x * sum(int(y["pending"]) for y in group) / d
                vals = [
                    expected,
                    seen - expected,
                    seen - expected - other_pending,
                    seen - expected + pending,
                ]
                row = [
                    "June 2026",
                    f,
                    label,
                    k,
                    n,
                    round(seen / n * 100, 4),
                    *([round(x / n * 100, 4) for x in vals] if ok else [None] * 4),
                    len(pool),
                    " | ".join(pool),
                    "OK" if ok else "No comparable stratum",
                ]
                w.writerow(row)
                if f == "Dorset":
                    print(*row[:11], row[-1])
