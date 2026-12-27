"""Direct standardisation to a shared mix of three burglary categories."""

import csv, json
from pathlib import Path

BASE = Path(__file__).resolve().parent
data = json.loads((BASE / "outcomes.json").read_text())
with (BASE / "mix.csv").open("w", newline="") as out:
    writer = csv.writer(out)
    writer.writerow(
        [
            "year_ending",
            "force",
            "outcome",
            "current_code_total",
            "raw_percent",
            "same_mix_percent",
            "pooled_percent",
            "home_weight",
            "outbuilding_weight",
            "business_weight",
        ]
    )
    for period, categories in data.items():
        groups = [
            categories[c]
            for c in (
                "Home burglary",
                "Burglary of an unconnected building",
                "Business and community burglary",
            )
        ]
        forces = sorted(
            set(groups[0]) - {"Humberside"}
        )  # all five quarters have a negative pending cell in 28K
        volumes = [sum(g[f][0] for f in forces) for g in groups]
        den = sum(volumes)
        weights = [v / den for v in volumes]
        assert min(g[f][0] for g in groups for f in forces) > 0
        for k, metric in [(2, "no_suspect"), (3, "charge"), (1, "pending")]:
            pooled = 100 * sum(g[f][k] for g in groups for f in forces) / den
            for f in forces:
                total = sum(g[f][0] for g in groups)
                raw = 100 * sum(g[f][k] for g in groups) / total
                std = 100 * sum(w * g[f][k] / g[f][0] for w, g in zip(weights, groups))
                writer.writerow(
                    [
                        period,
                        f,
                        metric,
                        total,
                        *[round(x, 6) for x in [raw, std, pooled, *weights]],
                    ]
                )
                if f == "Dorset":
                    print(period, metric, volumes, total, raw, std, pooled)
