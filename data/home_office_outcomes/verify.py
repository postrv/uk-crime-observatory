"""Offline consistency checks on every published cell and the Dorset findings."""

import csv, json
from pathlib import Path

D = Path(__file__).resolve().parent


def rows(name):
    with (D / name).open() as inp:
        return list(csv.DictReader(inp))


agg = rows("outcomes.csv")
codes = rows("by_code.csv")
assert (len(agg), len(codes)) == (602, 6450)
assert sum(int(x["pending"]) < 0 for x in codes) == 5
data = json.loads((D / "outcomes.json").read_text())
for x in agg:
    v = data[x["year_ending"]][x["offence"]][x["force"]]
    assert v == [float(k) if k else None for k in list(x.values())[3:13]]
    n, p, u, c, m, a, b = v[:7]
    assert 0 <= p < n and 0 <= u + c <= n - p and 0 <= a + b <= m and m > 0
    assert (v[7] is not None) == (x["qa"] == "OK")
d = data["June 2026"]
ds = d["All burglary"]["Dorset"]
assert ds[:7] == [2333, 163, 1736, 123, 2438, 1830, 199]
assert [
    round(100 * a / b, 1) for a, b in [(1736, 2333), (1736, 2170), (1830, 2438)]
] == [74.4, 80, 75.1]
assert d["Burglary of an unconnected building"]["Dorset"][:4] == [598, 17, 552, 5]
assert len(rows("stability.csv")) == 1008
mix = rows("mix.csv")
assert len(mix) == 252
assert (
    sum(
        int(x["current_code_total"])
        for x in mix
        if x["year_ending"] == "June 2026" and x["outcome"] == "charge"
    )
    == 217482
)
for x in mix:
    assert (
        abs(
            sum(
                float(x[a])
                for a in ["home_weight", "outbuilding_weight", "business_weight"]
            )
            - 1
        )
        < 0.000002
    )
    if (x["force"], x["year_ending"], x["outcome"]) == (
        "Dorset",
        "June 2026",
        "no_suspect",
    ):
        assert (
            round(float(x["same_mix_percent"]), 1) == 71.3
            and round(float(x["pooled_percent"]), 1) == 71.9
        )
for name, expected in [("pending.csv", 672), ("peers.csv", 328)]:
    table = rows(name)
    assert len(table) == expected
    for x in table:
        if x.get("qa", "OK") != "OK":
            assert not x["gap_pp"]
            continue
        assert (
            float(x["min_gap_pp"])
            <= float(x.get("gap_pp", x.get("as_published_gap_pp")))
            <= float(x["max_gap_pp"])
        )
        if (x["force"], x["category"], x["metric"]) == (
            "Dorset",
            "Unconnected",
            "no_suspect",
        ):
            assert float(x["min_gap_pp"]) > 1.7
            if name == "peers.csv":
                assert round(float(x["peer_pct"]), 2) == 85.03
print("All offline checks passed.")
