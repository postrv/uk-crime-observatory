"""Build the reproducible v0.4 aggregate downloads and coverage audit."""
from collections import Counter
from pathlib import Path
import csv
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "data/historical"
SITE = ROOT / "site/data"
OUT = ROOT / "site/downloads"


def read(path):
    return json.loads(path.read_bytes())


def write(name, data):
    path = SITE / f"{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")


def reconcile():
    archive = read(HIST / "police_uk_monthly_coverage_2017_2026.json")
    health = read(SITE / "health_bundle.json")["police_uk"]
    status = {(f["id"], m): v["s"] for f in health["force_rows"] for m, v in f["by_month"].items()}
    partial = {(w["force_id"], w["month"]): w for w in archive["partial_upload_warnings"]}
    quarantined = {(w["force_id"], w["month"]): w for w in archive["quarantined_corrupt_stubs"]}
    months, conflicts = [], []
    for fid, force in archive["forces"].items():
        for month in archive["months"]:
            raw = force["monthly_totals"].get(month)
            key = (fid, month)
            state = "present" if raw is not None else "missing"
            if key in quarantined:
                state = "quarantined"
                assert raw is None
            if key in partial:
                state = "partial"
                assert partial[key]["raw_rows"] == raw
            within = status.get(key)
            differs = within is not None and (within == "missing") != (raw is None)
            item = dict(force_id=fid, month=month, archive_status=state,
                        archive_reports=raw, feed_status=within, disagrees=differs,
                        use_for_trend=state == "present" and not differs)
            months.append(item)
            if differs:
                conflicts.append(item)
    def totals(name):
        counts = Counter()
        with (HIST / name).open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["force"] != "British Transport Police" and row["offence_category"] == "All recorded crime (excl. fraud)":
                    counts[row["quarter_end"], row["force"]] += int(row["recorded"])
        return counts
    district = totals("csp_quarterly_2015_2026.csv")
    force = totals("pfa_quarterly_2012_2026.csv")
    assert len(district) == 1935 and district.keys() <= force.keys()
    exceptions = [dict(quarter_end=q, force=f, districts=district[q,f], force_total=force[q,f],
                       difference=district[q,f]-force[q,f])
                  for q,f in sorted(district) if district[q,f] != force[q,f]]
    assert len(months) == 4860 and len(exceptions) == 7 and len(conflicts) == 5
    summary = dict(schema_version="0.4.0", provider_months=len(months),
                   status_counts=dict(Counter(i["archive_status"] for i in months)),
                   unavailable=sum(i["archive_reports"] is None for i in months),
                   overlapping_provider_months=len(status), feed_checked_at=health["checked_at"],
                   differences=conflicts, partial=list(partial.values()), quarantined=list(quarantined.values()),
                   quarters_checked=len(district), exceptions=exceptions)
    return summary, months


def benchmarks(d):
    def walk(obj, path=()):
        if not isinstance(obj, dict):
            return
        if "methods" not in obj:
            for k, v in obj.items():
                yield from walk(v, (*path,k))
            return
        for method, numbers in obj["methods"].items():
            for budget in d["design"]["budgets"]:
                r = numbers[f"top_{budget}"]
                assert 0 <= r["recovered"] <= obj["n_trials"]
                lo, hi = r["ci95"] or (None,None)
                dl, dh = r["delta_vs_count_ci95"] or (None,None)
                yield dict(group="/".join(path), areas=obj["n_areas"], trials=obj["n_trials"],
                           method=method, budget=budget, reviews=r["n_reviews"], recovered=r["recovered"],
                           recovery=r["recall"], low=lo, high=hi, precision=r["precision"],
                           average_precision=numbers["ap"], difference_vs_count=r["delta_vs_count"],
                           difference_low=dl, difference_high=dh)
    return list(walk(d))


def publish():
    summary, months = reconcile()
    write("coverage_audit", summary)
    seasonal = read(ROOT / "results/seasonal_benchmark.json")
    write("seasonal_benchmark", seasonal)
    events = read(ROOT / "results/prospective_events_v4.json")
    register = ROOT / "data/prospective_events_v4.json"
    assert hashlib.sha256(register.read_bytes()).hexdigest() == events["register_sha256"]
    write("prospective_events_v4", events)
    files = []
    sources = [
        ("review_benchmark", benchmarks(seasonal), "results/seasonal_benchmark.json"),
        ("provider_coverage", months, "data/historical/police_uk_monthly_coverage_2017_2026.json"),
        ("district_reconciliation", summary["exceptions"], "data/historical/csp_quarterly_2015_2026.csv"),
        ("prospective_register", read(register), "data/prospective_events_v4.json"),
    ]
    for name, rows, source in sources:
        if name == "prospective_register":
            path = OUT / f"{name}.json"
            path.write_bytes(register.read_bytes())
            n = len(events["studies"])
        else:
            path = OUT / f"{name}.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            n = len(rows)
        files.append(dict(url="/downloads/"+path.name, rows=n, bytes=path.stat().st_size, source=source,
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    return files


if __name__ == "__main__":
    print(publish())
