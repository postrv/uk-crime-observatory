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

try:
    import duckdb  # type: ignore
except ImportError:
    duckdb = None
    import pyarrow as pa
    import pyarrow.csv as pacsv
    import pyarrow.parquet as papq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats.prospective_register import canonical_json_bytes, verify_hash_chain

DATA = ROOT / "data"
HO = DATA / "home_office_outcomes"
ALL_CRIME = DATA / "all_crime_outcomes"
SITE = ROOT / "site"
OUT = SITE / "downloads"
RESULTS = ROOT / "results" / "national_observatory_results.json"
SC = ROOT / "results" / "force_scorecards_ye_jun2026.csv"
ALL_CRIME_SC = ROOT / "results" / "all_crime_scorecards_ye_jun2026.csv"
PRED_V2 = DATA / "prospective_predictions_v2.json"
PIN = "2026-10-22"

# Frozen v0.1.0 pilot release tables (always preserved unchanged)
TABLES = {
    "outcomes": (HO / "outcomes.csv", 602),
    "scorecards": (SC, 301),
    "by_code": (HO / "by_code.csv", 6450),
    "peers": (HO / "peers.csv", 328),
    "mix": (HO / "mix.csv", 252),
    "pending": (HO / "pending.csv", 672),
    "stability": (HO / "stability.csv", 1008),
}

# Additive v0.2.0 national all-indictable-crime tables
V2_TABLES = {
    "all_crime_outcomes": (ALL_CRIME / "all_crime_outcomes.csv", 4816),
    "all_crime_quarterly": (ALL_CRIME / "all_crime_quarterly.csv", 10836),
    "btp_outcomes": (ALL_CRIME / "btp_outcomes.csv", 112),
    "all_crime_scorecards": (ALL_CRIME_SC, 1204),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(p: Path):
    return json.loads(
        p.read_text("utf-8"),
        parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)),
    )


def run(script: Path) -> None:
    subprocess.run([sys.executable, str(script)], cwd=ROOT, check=True)


def verify_register_chain(register: dict, expected_min_n: int = 8) -> None:
    chain = register["chain_integrity"]
    seed = chain["genesis_seed"]
    assert (
        hashlib.sha256(canonical_json_bytes(seed)).hexdigest() == chain["genesis_hash"]
    )
    assert verify_hash_chain(register)
    assert len(register["predictions"]) == chain["n_predictions"] >= expected_min_n


def verify() -> None:
    if not __debug__:
        raise RuntimeError(
            "Run without -O. Integrity checks require Python assertions."
        )
    # 1. Frozen v0.1.0 pilot verification (must remain 100% untouched)
    run(HO / "verify.py")
    # This prediction register is a dated commitment. A fresh model or health
    # probe must NEVER replace its inputs or rewrite the published register.
    register = load(DATA / "prospective_predictions.json")
    verify_register_chain(register, expected_min_n=10)
    assert len(register["predictions"]) == 10
    seed = register["chain_integrity"]["genesis_seed"]
    assert (
        sha(RESULTS) == seed["anchored_inputs"]["national_observatory_results_sha256"]
    )
    assert (
        sha(DATA / "police_uk_health.json")
        == seed["anchored_inputs"]["police_uk_health_sha256"]
    )

    # 2. Additive v0.2.0 all-crime verification (602/602 parity + 15,764 sum checks)
    run(ALL_CRIME / "verify_all_crime.py")
    reg_v2 = load(PRED_V2)
    verify_register_chain(reg_v2, expected_min_n=10)
    v2_anchors = reg_v2["chain_integrity"]["genesis_seed"].get("anchored_inputs", {})
    assert (
        sha(ROOT / "results" / "all_crime_observatory_results.json")
        == v2_anchors["all_crime_observatory_results_sha256"]
    )
    assert (
        sha(DATA / "police_uk_health.json") == v2_anchors["police_uk_health_sha256"]
    )

    # 3. v0.2.0 FOI campaign links (10 campaigns CAMP-01..CAMP-10, 375 links, NCA excluded)
    links = load(DATA / "foi_campaign_links.json")["links"]
    assert len({x["slot_key"] for x in links}) == len(links) == 375
    for link in links:
        assert link["wdtk_slug"] != "nca", "NCA is FOIA-exempt and must never have a launch link"
        assert link["launch_url"].startswith(
            "https://www.whatdotheyknow.com/new/" + link["wdtk_slug"] + "?"
        )

    # 4. D1 schema integrity & release pin
    with sqlite3.connect(":memory:") as db:
        db.executescript((ROOT / "infra" / "d1_schema.sql").read_text(encoding="utf-8"))
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert load(RESULTS)["metadata"]["source_release"]["release_date"] == PIN
    print(
        "Register chains, source digests, all-crime parity, 375 FOI targets and local schema verified."
    )


def model_check() -> None:
    # Run the actual v0.1.0 model, isolated from reviewed files. Compare stable outputs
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

        def rows(p: Path) -> dict:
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


        # Replay the current national model in the same disposable tree. Both
        # prediction snapshots remain pinned independently of later corrections.
        national = script.parent / "all_crime_observatory_model.py"
        shutil.copyfile(ROOT / "stats" / national.name, national)
        shutil.copytree(ALL_CRIME, base / "data" / ALL_CRIME.name)
        run(national)
        updated = load(base / "results" / "all_crime_revised.json")
        archived = load(ROOT / "results" / "all_crime_revised.json")
        assert updated["verification"]["all_mcmc_pass"]
        assert updated["metadata"]["n_outcome_panels"] == 336
        assert updated["metadata"]["n_hierarchical_models_fitted"] == 330
        assert updated["metadata"]["n_tests_by_period"] == archived["metadata"]["n_tests_by_period"]
        published = rows(ALL_CRIME_SC)
        rerun = rows(base / "results" / ALL_CRIME_SC.name)
        assert len(rerun) == 1204 and rerun.keys() == published.keys()
        for key, row in published.items():
            other = rerun[key]
            for name in ("recorded", "qa_status", "stratum_mode", "n_fallback", "pending_pct"):
                assert row[name] == other[name], (key, name)
            for metric in ("charge", "no_suspect", "victim_attrition", "evidential_suspect_id"):
                for suffix in ("model_status", "persistence_tier", "pend_min_pp", "pend_max_pp"):
                    field = f"{metric}_{suffix}"
                    assert row[field] == other[field], (key, field)
                for suffix in ("shrunk_pct", "ci95_low", "ci95_high", "fdr_q_family"):
                    field = f"{metric}_{suffix}"
                    a, b = other[field], row[field]
                    assert a == b or (a and b and abs(float(a) - float(b)) < 0.01), (key, field, a, b)
        print("Reproduced national statistics and 1,204 scorecards in isolation.")


def build_forces_directory() -> dict:
    """Assemble compact force directory (ONS populations + GeoJSON centroids/bboxes + MSF peers + WDTK slugs)."""
    pops_doc = load(ALL_CRIME / "force_populations.json")
    geo_doc = load(DATA / "uk_pfa_boundaries.geojson")
    auth_doc = load(DATA / "wdtk_authorities.json")

    msf_peers: dict[str, list[str]] = {}
    with (HO / "peers.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            f = row["force"]
            if f not in msf_peers and row.get("peers"):
                msf_peers[f] = [p.strip() for p in row["peers"].split("|") if p.strip()]

    geo_by_name = {
        feat["properties"]["force_name"]: feat["properties"]
        for feat in geo_doc.get("features", [])
    }
    wdtk_by_force = {}
    for auth in auth_doc.get("authorities", []):
        ho_name = auth.get("home_office_force_name")
        if ho_name:
            wdtk_by_force[ho_name] = auth["wdtk_slug"]

    entries = []
    # 43 England & Wales territorial forces
    for fname, pdata in sorted(pops_doc.get("forces", {}).items()):
        g = geo_by_name.get(fname, {})
        peers = msf_peers.get(fname, [])
        entries.append(
            {
                "force_name": fname,
                "pfa_code": pdata.get("pfa_code") or g.get("pfa_code"),
                "police_uk_id": pdata.get("police_uk_id") or g.get("police_uk_id"),
                "wdtk_slug": g.get("wdtk_slug") or wdtk_by_force.get(fname),
                "jurisdiction": pdata.get("jurisdiction", "England & Wales"),
                "territorial": True,
                "centroid": g.get("centroid"),
                "bbox": g.get("bbox"),
                "population_mid2025": pdata.get("population_mid2025"),
                "households_2025_proj": pdata.get("households_2025_proj"),
                "suppress_per_capita_default": bool(pdata.get("suppress_per_capita_default")),
                "denominator_caveat": pdata.get("denominator_caveat"),
                "msf_n_peers": len(peers),
                "msf_peers": peers,
            }
        )

    # Devolved national forces (Police Scotland, PSNI) from GeoJSON + British Transport Police
    for fname, default_slug, default_puk, juris in [
        ("Police Scotland", "police_scotland", None, "Scotland"),
        ("Police Service of Northern Ireland", "psni", "northern-ireland", "Northern Ireland"),
    ]:
        g = geo_by_name.get(fname, {})
        entries.append(
            {
                "force_name": fname,
                "pfa_code": g.get("pfa_code"),
                "police_uk_id": g.get("police_uk_id") or default_puk,
                "wdtk_slug": g.get("wdtk_slug") or default_slug,
                "jurisdiction": juris,
                "territorial": True,
                "centroid": g.get("centroid"),
                "bbox": g.get("bbox"),
                "population_mid2025": None,
                "households_2025_proj": None,
                "suppress_per_capita_default": True,
                "denominator_caveat": "Separate statistical jurisdiction and counting rules; do not pool into England & Wales per-capita rankings.",
                "msf_n_peers": 0,
                "msf_peers": [],
            }
        )

    entries.append(
        {
            "force_name": "British Transport Police",
            "pfa_code": None,
            "police_uk_id": "btp",
            "wdtk_slug": "btp",
            "jurisdiction": "Great Britain (Rail Network)",
            "territorial": False,
            "centroid": None,
            "bbox": None,
            "population_mid2025": None,
            "households_2025_proj": None,
            "suppress_per_capita_default": True,
            "denominator_caveat": "Non-territorial rail policing force with no resident population denominator; reported separately in btp_outcomes.csv.",
            "msf_n_peers": 0,
            "msf_peers": [],
        }
    )

    return {
        "schema_version": "1.0.0",
        "release_date": PIN,
        "population_source": pops_doc.get("source", {}),
        "totals": pops_doc.get("totals", {}),
        "notes": pops_doc.get("notes", []),
        "count": len(entries),
        "forces": entries,
    }


def export() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (SITE / "data").mkdir(parents=True, exist_ok=True)

    # Static JSON & GeoJSON assets consumed by Worker /v1/* endpoints and browser map
    static_copies = [
        (HO / "outcomes.json", SITE / "data" / "outcomes.json"),
        (DATA / "prospective_predictions.json", SITE / "data" / "prospective_predictions.json"),
        (ALL_CRIME / "all_crime_outcomes.json", SITE / "data" / "all_crime_outcomes.json"),
        (ALL_CRIME / "offence_taxonomy.json", SITE / "data" / "offence_taxonomy.json"),
        (DATA / "uk_pfa_boundaries.geojson", SITE / "data" / "uk_pfa_boundaries.geojson"),
        (PRED_V2, SITE / "data" / "prospective_predictions_v2.json"),
    ]
    for src, dst in static_copies:
        shutil.copyfile(src, dst)

    forces_dir = build_forces_directory()
    (SITE / "data" / "forces_directory.json").write_text(
        json.dumps(forces_dir, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # Combine frozen v0.1.0 tables (7) + additive v0.2.0 tables (4) = 11 verified pairs
    active_tables = {**TABLES, **V2_TABLES}

    files = []
    if duckdb is not None:
        with duckdb.connect(":memory:") as conn:
            conn.execute("SET threads=1")
            for name, (src, expected) in active_tables.items():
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
    else:
        text_id_cols = {
            "offence_code": pa.string(),
            "quarter_end": pa.string(),
            "offence_id": pa.string(),
        }
        for name, (src, expected) in active_tables.items():
            dst = OUT / (name + ".parquet")
            with src.open(encoding="utf-8", newline="") as fh:
                header = next(csv.reader(fh))
            col_types = {k: v for k, v in text_id_cols.items() if k in header}
            table = pacsv.read_csv(
                str(src),
                read_options=pacsv.ReadOptions(block_size=16 * 1024 * 1024),
                convert_options=pacsv.ConvertOptions(
                    strings_can_be_null=True, column_types=col_types
                ),
            )
            assert table.num_rows == expected, (name, table.num_rows, expected)
            papq.write_table(table, str(dst), compression="zstd")
            reloaded = papq.read_table(str(dst))
            assert reloaded.schema.equals(table.schema), name
            assert reloaded.equals(table), name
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
        "schema_version": 2,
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
        f"Published {len(active_tables)} verified CSV / Parquet pairs, forces_directory.json, and manifest under site/downloads."
    )


def main() -> None:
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
