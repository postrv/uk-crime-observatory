"""Build the reviewed public snapshot from local aggregates. No network or cloud key required."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats.prospective_register import canonical_json_bytes, verify_hash_chain

DATA = ROOT / "data"
HO = DATA / "home_office_outcomes"
SITE = ROOT / "site"
OUT = SITE / "downloads"
RESULTS = ROOT / "results" / "national_observatory_results.json"
SC = ROOT / "results" / "force_scorecards_ye_jun2026.csv"
PIN = "2026-10-22"
TABLES = {
    "outcomes": (HO / "outcomes.csv", 602),
    "scorecards": (SC, 301),
    "by_code": (HO / "by_code.csv", 6450),
    "peers": (HO / "peers.csv", 328),
    "mix": (HO / "mix.csv", 252),
    "pending": (HO / "pending.csv", 672),
    "stability": (HO / "stability.csv", 1008),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(p):
    return json.loads(
        p.read_text("utf-8"),
        parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)),
    )


def run(script):
    subprocess.run([sys.executable, str(script)], cwd=ROOT, check=True)


def verify():
    if not __debug__:
        raise RuntimeError(
            "Run without -O. Integrity checks require Python assertions."
        )
    run(HO / "verify.py")
    # This prediction register is a dated commitment. A fresh model or health
    # probe must NEVER replace its inputs or rewrite the published register.
    register = load(DATA / "prospective_predictions.json")
    chain = register["chain_integrity"]
    seed = chain["genesis_seed"]
    assert (
        hashlib.sha256(canonical_json_bytes(seed)).hexdigest() == chain["genesis_hash"]
    )
    assert (
        verify_hash_chain(register)
        and len(register["predictions"]) == chain["n_predictions"] == 10
    )
    assert (
        sha(RESULTS) == seed["anchored_inputs"]["national_observatory_results_sha256"]
    )
    assert (
        sha(DATA / "police_uk_health.json")
        == seed["anchored_inputs"]["police_uk_health_sha256"]
    )
    links = load(DATA / "foi_campaign_links.json")["links"]
    assert len({x["slot_key"] for x in links}) == len(links) == 193
    for link in links:
        assert link["launch_url"].startswith(
            "https://www.whatdotheyknow.com/new/" + link["wdtk_slug"] + "?"
        )
    with sqlite3.connect(":memory:") as db:
        db.executescript((ROOT / "infra" / "d1_schema.sql").read_text())
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert load(RESULTS)["metadata"]["source_release"]["release_date"] == PIN
    print("Register chain, source digests, FOI targets and local schema verified.")


def model_check():
    # Run the actual model, isolated from reviewed files. Compare stable outputs
    # only as elapsed times and floating point backends differ across hosts.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        script = base / "stats" / "national_observatory_model.py"
        script.parent.mkdir()
        shutil.copyfile(ROOT / "stats" / script.name, script)
        shutil.copytree(HO, base / "data" / HO.name)
        run(script)
        fresh = load(base / "results" / RESULTS.name)
        v = fresh["verification"]
        assert v["csv_export_rows"] == 301
        assert v["recomputed_peer_max_abs_err_pp"] < 0.001
        assert v["recomputed_pending_max_abs_err_pp"] < 0.001
        assert all(x["parity_pass"] for x in v["mcmc_cross_validation"].values())

        def rows(p):
            with p.open(encoding="utf-8", newline="") as source:
                return {(x["force"], x["offence"]): x for x in csv.DictReader(source)}

        published = rows(SC)
        rerun = rows(base / "results" / SC.name)
        assert len(rerun) == 301 and rerun.keys() == published.keys()
        for key, row in published.items():
            for name in (
                "recorded",
                "pending",
                "no_suspect_count",
                "charge_count",
                "qa_status",
            ):
                assert rerun[key][name] == row[name], (key, name)
            for name in ("no_suspect_shrunken_pct", "charge_shrunken_pct"):
                a, b = rerun[key][name], row[name]
                assert a == b or abs(float(a) - float(b)) < 0.01, (key, name, a, b)


def export():
    OUT.mkdir(parents=True, exist_ok=True)
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    for source in (HO / "outcomes.json", DATA / "prospective_predictions.json"):
        shutil.copyfile(source, SITE / "data" / source.name)
    files = []
    with duckdb.connect(":memory:") as conn:
        conn.execute("SET threads=1")
        for name, (src, expected) in TABLES.items():
            dst = OUT / (name + ".parquet")
            # Preserve identifiers (including mixed historic offence codes) as text.
            source = conn.read_csv(
                str(src), header=True, sample_size=-1, date_format="%Y-%m-%d"
            )
            assert source.count("*").fetchone()[0] == expected, name
            source.to_parquet(str(dst), compression="zstd")
            parquet = conn.read_parquet(str(dst))
            assert parquet.columns == source.columns and parquet.types == source.types
            assert parquet.fetchall() == source.fetchall(), name
            public_csv = OUT / (name + ".csv")
            shutil.copyfile(src, public_csv)
            for file in (public_csv, dst):
                files.append(
                    dict(
                        url="/downloads/" + file.name,
                        rows=expected,
                        bytes=file.stat().st_size,
                        source=src.relative_to(ROOT).as_posix(),
                        sha256=sha(file),
                    )
                )
    manifest = {
        "schema_version": 1,
        "home_office_release_date": PIN,
        "source": "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables",
        "attribution": "Contains public sector information licensed under the Open Government Licence v3.0.",
        "licence_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "methodology": "https://github.com/postrv/uk-crime-observatory/blob/main/docs/STATISTICAL_METHODOLOGY.md",
        "files": files,
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Published {len(TABLES)} verified CSV / Parquet pairs and manifest under site/downloads."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        action="store_true",
        help="Also recompute and compare all scorecards.",
    )
    opts = parser.parse_args()
    verify()
    if opts.model:
        model_check()
    run(SITE / "build_site_data.py")
    for key in ("health", "foi", "accountability", "cost", "outcomes"):
        bundle = load(SITE / "data" / f"{key}_bundle.json")
        assert bundle
    periods = bundle["periods"]
    assert len(periods) == 2
    assert (
        sum(len(rows) for period in periods.values() for rows in period.values()) == 602
    )
    export()


if __name__ == "__main__":
    main()
