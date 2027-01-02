"""Build the reviewed public snapshot from local aggregates. No network or cloud key required."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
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
HISTORICAL = DATA / "historical"
JUSTICE = DATA / "justice"
SITE = ROOT / "site"
OUT = SITE / "downloads"
RESULTS = ROOT / "results" / "national_observatory_results.json"
SC = ROOT / "results" / "force_scorecards_ye_jun2026.csv"
ALL_CRIME_SC = ROOT / "results" / "all_crime_scorecards_ye_jun2026.csv"
INTERVENTION_REG = DATA / "intervention_register.json"
INTERVENTION_SC = ROOT / "results" / "intervention_scorecards.csv"
CAUSAL_RES = ROOT / "results" / "causal_intervention_results.json"
RETRO_VAL = ROOT / "results" / "retrospective_validation_results.json"
JUSTICE_RES = ROOT / "results" / "justice_pipeline_results.json"
TOWN_CENTROIDS = DATA / "uk_town_centroids.json"
OPENAPI_SCRIPT = ROOT / "pipeline" / "build_openapi.py"
PRED_V2 = DATA / "prospective_predictions_v2.json"
PIN = "2026-10-22"
RELEASE = "0.10.0"
MAX_SITE_ASSET_BYTES = 24 * 1024 * 1024  # Strictly under Cloudflare's 25 MiB per-file static limit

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

# Additive v0.3.0 historical panels (<6 MB CSV -> export BOTH CSV + ZSTD Parquet)
V3_PAIR_TABLES = {
    "pfa_quarterly_2012_2026": (HISTORICAL / "pfa_quarterly_2012_2026.csv", 72380),
    "knife_quarterly_2009_2026": (HISTORICAL / "knife_quarterly_2009_2026.csv", 25696),
    "police_uk_monthly_2017_2026": (HISTORICAL / "police_uk_monthly_2017_2026.csv", 66037),
}

# Massive v0.3.0 district panels (>24 MB CSV -> ZSTD Parquet ONLY in site/downloads/ to stay <25 MiB)
V3_PARQUET_ONLY_TABLES = {
    "csp_quarterly_2015_2026": (HISTORICAL / "csp_quarterly_2015_2026.csv", 289314),
    "police_uk_district_monthly_2017_2026": (HISTORICAL / "police_uk_district_monthly_2017_2026.csv", 457999),
}

# Additive v0.9.0 whole-system justice pipeline & ONS Crime Severity tables (all CSVs < 700 KB -> BOTH CSV + ZSTD Parquet)
V9_PAIR_TABLES = {
    "force_harm_scorecards": (ROOT / "results" / "force_harm_scorecards.csv", 43),
    "justice_system_timeseries": (ROOT / "results" / "justice_system_timeseries.csv", 43),
    "ons_css_pfa": (JUSTICE / "ons_css_pfa.csv", 8855),
    "moj_crown_court_quarterly": (JUSTICE / "moj_crown_court_quarterly.csv", 43),
    "cps_area_quarterly": (JUSTICE / "cps_area_quarterly.csv", 468),
    "poca_asset_recovery": (JUSTICE / "poca_asset_recovery.csv", 621),
    "fno_returns_quarterly": (JUSTICE / "fno_returns_quarterly.csv", 220),
    "hmpps_prison_capacity": (JUSTICE / "hmpps_prison_capacity.csv", 229),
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

    # 4. v0.3.0 Historical panels & verified UK intervention register
    run(HISTORICAL / "verify_historical.py")
    reg_int = load(INTERVENTION_REG)
    assert reg_int["interventions_count"] == len(reg_int["interventions"]) == 10
    custody = next((x for x in reg_int["interventions"] if x["id"] == "INT-OFFLINE-CUSTODY"), None)
    assert custody is not None and custody["public_data_eligible"] is False

    # 5. v0.9.0 Whole-system justice datasets, harm scorecards, 46 force dossiers & 391 town centroids
    run(JUSTICE / "verify_justice.py")
    j_res = load(JUSTICE_RES)
    assert len(j_res["harm_vs_volume"]["force_scorecards"]) == 43
    assert len(j_res["force_dossiers"]) == 46
    tc = load(TOWN_CENTROIDS)
    assert tc["towns_count"] == len(tc["towns"]) == 391

    # 6. D1 schema integrity & release pin
    with sqlite3.connect(":memory:") as db:
        db.executescript((ROOT / "infra" / "d1_schema.sql").read_text(encoding="utf-8"))
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert load(RESULTS)["metadata"]["source_release"]["release_date"] == PIN
    print(
        "Register chains, source digests, all-crime parity, 9-18yr historical panels, v0.9 justice datasets, 46 dossiers, 10 interventions, 375 FOI targets and local schema verified."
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

        # Recompute the justice model without reading published results. Aggregate
        # source files are immutable. Compare all output rows after JSON rounding.
        justice_script = script.parent / "justice_pipeline_model.py"
        shutil.copyfile(ROOT / "stats" / justice_script.name, justice_script)
        shutil.copytree(JUSTICE, base / "data" / JUSTICE.name)
        for path in [
            "data/police_uk_health.json",
            "data/historical/police_uk_monthly_coverage_2017_2026.json",
            "data/historical/csp_quarterly_2015_2026.csv",
            "data/historical/pfa_quarterly_2012_2026.csv",
            "site/data/code_index.json", "site/data/forces_directory.json",
            "site/data/appeal-sources.json", "site/data/discovery8.json",
            "site/data/nations-annual.json", "site/data/nations-psni.json",
        ]:
            (base / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, base / path)
        run(justice_script)
        reviewed = load(JUSTICE_RES)
        replay = load(base / "results" / JUSTICE_RES.name)
        for section in ("force_dossiers", "harm_vs_volume", "system_timeseries_preview"):
            assert replay[section] == reviewed[section], f"Justice model drift in {section}"
        protocol = "econometric_protocol"
        for name, audit in reviewed["bottleneck_econometrics"].items():
            fresh_audit = replay["bottleneck_econometrics"][name]
            if name == protocol:
                assert fresh_audit["quarterly_contrasts"] == audit["quarterly_contrasts"]
            else:
                assert fresh_audit["verdict"] == audit["verdict"], name
        print("Reproduced 43 severity scorecards, 46 dossiers, the quarterly panel and seven quarterly contrasts.")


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


def build_historical_summary() -> dict:
    """Build compact (<900 KB) 9-to-18 year historical summary for /v1/historical and browser charts."""
    manifest = load(HISTORICAL / "historical_manifest.json")
    cov = load(HISTORICAL / "police_uk_monthly_coverage_2017_2026.json")

    # 1. 14-year Home Office PFA quarterly panel (57 quarters 2012-06..2026-06)
    pfa_quarters_set: set[str] = set()
    pfa_raw: dict[tuple[str, str], dict[str, int]] = {}
    pfa_nat: dict[str, dict[str, int]] = {}
    with (HISTORICAL / "pfa_quarterly_2012_2026.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            q = row["quarter_end"]
            pfa_quarters_set.add(q)
            f = row["force"]
            cat = row["offence_category"]
            rec = int(row["recorded"])
            pfa_raw.setdefault((f, cat), {})[q] = rec
            if row["territorial_scope"] == "territorial_ew":
                pfa_nat.setdefault(cat, {})[q] = pfa_nat.get(cat, {}).get(q, 0) + rec

    pfa_quarters = sorted(pfa_quarters_set)
    pfa_national_ew43 = {
        cat: [qmap.get(q) for q in pfa_quarters]
        for cat, qmap in sorted(pfa_nat.items())
    }
    pfa_forces: dict[str, dict[str, list[int | None]]] = {}
    for (f, cat), qmap in sorted(pfa_raw.items()):
        pfa_forces.setdefault(f, {})[cat] = [qmap.get(q) for q in pfa_quarters]

    # 2. 18.25-year Home Office Knife crime quarterly panel (73 quarters 2008-06..2026-06)
    knife_quarters_set: set[str] = set()
    knife_nat: dict[str, dict[str, int]] = {}
    knife_forces_raw: dict[str, dict[str, int]] = {}
    with (HISTORICAL / "knife_quarterly_2009_2026.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            q = row["quarter_end"]
            knife_quarters_set.add(q)
            desc = row["offence_description"]
            rec = int(row["recorded"])
            if row["territorial_scope"] == "territorial_ew":
                knife_nat.setdefault(desc, {})[q] = knife_nat.get(desc, {}).get(q, 0) + rec
            if desc == "All selected knife or sharp instrument offences":
                knife_forces_raw.setdefault(row["force"], {})[q] = rec

    knife_quarters = sorted(knife_quarters_set)
    knife_national_ew43 = {
        desc: [qmap.get(q) for q in knife_quarters]
        for desc, qmap in sorted(knife_nat.items())
    }
    knife_forces = {
        f: [qmap.get(q) for q in knife_quarters]
        for f, qmap in sorted(knife_forces_raw.items())
    }

    # 3. 9-year Police.uk monthly panel (108 months 2017-11..2026-10; strictly null when missing!)
    puk_months: list[str] = cov["months"]
    puk_nat_cat: dict[str, dict[str, int]] = {}
    puk_force_tot: dict[str, dict[str, int]] = {}
    with (HISTORICAL / "police_uk_monthly_2017_2026.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            m = row["month"]
            cat = row["category"]
            f = row["force_name"]
            c = int(row["count"])
            puk_nat_cat.setdefault(cat, {})[m] = puk_nat_cat.get(cat, {}).get(m, 0) + c
            puk_force_tot.setdefault(f, {})[m] = puk_force_tot.get(f, {}).get(m, 0) + c

    puk_national_sum = {
        cat: [mmap.get(m, 0) for m in puk_months]
        for cat, mmap in sorted(puk_nat_cat.items())
    }
    puk_forces_all_crime = {
        f: [mmap.get(m) for m in puk_months]
        for f, mmap in sorted(puk_force_tot.items())
    }

    cov_forces_compact = [
        {
            "id": f.get("force_id") or f.get("id"),
            "name": f.get("force_name") or f.get("name"),
            "present_months": f["present_months_count"],
            "missing_months_count": f.get("missing_months_count"),
        }
        for f in (cov.get("forces") if isinstance(cov.get("forces"), list) else cov.get("forces", {}).values())
    ]

    assert len(cov_forces_compact) == cov["providers_count"] == 45
    for f in cov_forces_compact:
        assert f["present_months"] + f["missing_months_count"] == len(puk_months) == 108, f["id"]
        values = puk_forces_all_crime[f["name"]]
        assert sum(v is not None for v in values) == f["present_months"], f["id"]
        assert sum(v for v in values if v is not None) == cov["forces"][f["id"]]["total_incidents_108m"]
    assert sum(f["missing_months_count"] for f in cov_forces_compact) == cov["total_missing_provider_months"]

    csp_info = manifest.get("home_office_panels", {}).get("csp_quarterly_2015_2026", {})
    return {
        "schema_version": "1.0.0",
        "generated_at_utc": manifest.get("generated_at_utc"),
        "release_date": PIN,
        "licence": "OGL-v3.0",
        "pfa_quarterly": {
            "quarters": pfa_quarters,
            "national_ew43": pfa_national_ew43,
            "forces": pfa_forces,
        },
        "knife_quarterly": {
            "quarters": knife_quarters,
            "ndqis_methodology_note": "Home Office NDQIS methodology break from 2019/20 onwards; Gloucestershire and BTP remain non-NDQIS aggregate returns.",
            "national_ew43": knife_national_ew43,
            "forces": knife_forces,
        },
        "police_uk_monthly": {
            "months": puk_months,
            "national_reported_sum": puk_national_sum,
            "forces_all_crime": puk_forces_all_crime,
            "coverage": {
                "providers_count": cov.get("providers_count"),
                "total_provider_months": cov.get("total_provider_months"),
                "total_missing_provider_months": cov.get("total_missing_provider_months"),
                "monthly_providers_present": cov.get("monthly_providers_present"),
                "key_structural_blackouts": cov.get("key_structural_blackouts"),
                "quarantined_corrupt_stubs": cov.get("quarantined_corrupt_stubs"),
                "partial_upload_warnings": cov.get("partial_upload_warnings"),
                "forces": cov_forces_compact,
            },
        },
        "csp_panel_meta": {
            "quarters_count": csp_info.get("quarters_count", 45),
            "first_quarter": csp_info.get("first_quarter", "2015-06"),
            "last_quarter": csp_info.get("last_quarter", "2026-06"),
            "territorial_csps_count": csp_info.get("territorial_csps_count", 315),
            "high_unassigned_csp_warnings_fy2025_26": csp_info.get(
                "high_unassigned_csp_warnings_fy2025_26", []
            ),
        },
        "downloads": {
            "pfa_quarterly_parquet": "/downloads/pfa_quarterly_2012_2026.parquet",
            "pfa_quarterly_csv": "/downloads/pfa_quarterly_2012_2026.csv",
            "knife_quarterly_parquet": "/downloads/knife_quarterly_2009_2026.parquet",
            "knife_quarterly_csv": "/downloads/knife_quarterly_2009_2026.csv",
            "police_uk_monthly_parquet": "/downloads/police_uk_monthly_2017_2026.parquet",
            "police_uk_monthly_csv": "/downloads/police_uk_monthly_2017_2026.csv",
            "csp_quarterly_parquet": "/downloads/csp_quarterly_2015_2026.parquet",
            "police_uk_district_monthly_parquet": "/downloads/police_uk_district_monthly_2017_2026.parquet",
        },
    }


def build_justice_and_dossier_bundles() -> tuple[dict, dict]:
    """Split results/justice_pipeline_results.json into compact justice_bundle.json and dossiers_bundle.json."""
    j_res = load(JUSTICE_RES)
    foi_links = load(DATA / "foi_campaign_links.json").get("links", [])
    campaigns_by_wdtk: dict[str, list[str]] = {}
    for link in foi_links:
        slug = link.get("wdtk_slug")
        cid = link.get("campaign_id")
        if slug and cid:
            lst = campaigns_by_wdtk.setdefault(slug, [])
            if cid not in lst:
                lst.append(cid)
    for lst in campaigns_by_wdtk.values():
        lst.sort()

    charter = j_res["metadata"]["unit_separation_charter"]
    justice_bundle = {
        "schema_version": j_res.get("schema_version", "1.0.0"),
        "observatory_version": j_res.get("observatory_version", "0.9.0"),
        "generated_at_utc": j_res.get("generated_at_utc"),
        "seed": j_res.get("seed"),
        "metadata": j_res["metadata"],
        "harm_vs_volume": j_res["harm_vs_volume"],
        "bottleneck_econometrics": j_res["bottleneck_econometrics"],
        "system_timeseries_preview": j_res["system_timeseries_preview"],
        "downloads": {
            f"{name}_csv": f"/downloads/{name}.csv" for name in V9_PAIR_TABLES
        } | {
            f"{name}_parquet": f"/downloads/{name}.parquet" for name in V9_PAIR_TABLES
        },
    }

    directory = []
    dossiers_out: dict[str, dict] = {}
    for slug, dossier in j_res["force_dossiers"].items():
        wdtk = dossier.get("wdtk_slug")
        rec_camps = campaigns_by_wdtk.get(wdtk, []) if wdtk else []
        enriched = {**dossier, "recommended_foi_campaigns": rec_camps}
        dossiers_out[slug] = enriched
        pol = dossier.get("police_outcomes_ye_jun2026") or {}
        css = dossier.get("ons_crime_severity") or {}
        trans = dossier.get("transparency") or {}
        directory.append(
            {
                "slug": slug,
                "force_name": dossier.get("force_name"),
                "jurisdiction": dossier.get("jurisdiction"),
                "territorial": bool(dossier.get("territorial")),
                "wdtk_slug": wdtk,
                "population_mid2025": dossier.get("population_mid2025"),
                "suppress_per_capita_default": bool(dossier.get("suppress_per_capita_default")),
                "transparency_score": trans.get("score_0_100"),
                "transparency_grade": trans.get("grade"),
                "volume_charge_pct": pol.get("volume_charge_pct"),
                "harm_weighted_charge_pct": pol.get("harm_weighted_charge_pct"),
                "quadrant": pol.get("quadrant"),
                "css_fy2024_25": css.get("css_fy2024_25"),
                "recommended_foi_campaigns": rec_camps,
            }
        )

    dossiers_bundle = {
        "schema_version": j_res.get("schema_version", "1.0.0"),
        "observatory_version": j_res.get("observatory_version", "0.9.0"),
        "generated_at_utc": j_res.get("generated_at_utc"),
        "unit_separation_charter": charter,
        "count": len(directory),
        "directory": directory,
        "dossiers": dossiers_out,
    }
    return justice_bundle, dossiers_bundle


def build_search_index(dossiers: dict) -> dict:
    """Names and identifiers for the quick-jump search, without the full bundles."""
    crime = load(SITE / "data" / "all_crime_bundle.json")
    codes = load(SITE / "data" / "code_index.json")
    foi = load(SITE / "data" / "foi_bundle.json")
    register = load(INTERVENTION_REG)
    return {
        "schema_version": 1,
        "forces": [[d["slug"], d["force_name"], d["jurisdiction"], d.get("wdtk_slug") or "",
                    d.get("transparency_grade"), d.get("volume_charge_pct"), d.get("harm_weighted_charge_pct")]
                   for d in dossiers["directory"]],
        "offences": [[t["id"], t["name"], t.get("group") or ""] for t in crime["taxonomy"]],
        "campaigns": [[c["id"], c["title"], c.get("subject_template") or ""] for c in foi["campaigns"]],
        "interventions": [[i["id"], i["title"], bool(i.get("public_data_eligible")), i.get("effective_date"),
                           i.get("treated_units") or []] for i in register["interventions"]],
        "codes": [[c["code"], c["title"]] for c in codes["codes"] if not c["expired"]],
    }


def build_dossier_context(dossiers: dict, history: dict) -> dict:
    """Only the slices of the larger bundles that a single force dossier displays."""
    crime = load(SITE / "data" / "all_crime_bundle.json")
    foi = load(SITE / "data" / "foi_bundle.json")
    period = "June 2026"
    groups = [t for t in crime["taxonomy"] if not t.get("is_composite") and t["id"] in crime["periods"][period]]
    block = crime["periods"][period]
    panel = history["pfa_quarterly"]
    total = "All recorded crime (excl. fraud)"
    slugs = {d["wdtk_slug"] for d in dossiers["directory"] if d.get("wdtk_slug")}
    regimes = {link["authority_slug"]: link["statutory_regime"] for link in foi["links"] if link["authority_slug"] in slugs}
    return {
        "schema_version": 1,
        # Same layout as all_crime_bundle.json, limited to one period and the charge outcome.
        "outcomes": {
            "forces": crime["forces"],
            "taxonomy": [{"id": t["id"], "name": t["name"]} for t in groups],
            "periods": {period: {t["id"]: {
                "b": [[cell[0]] for cell in block[t["id"]]["b"]],
                "charge": [cell[:4] if cell else cell for cell in block[t["id"]]["charge"]],
            } for t in groups}},
        },
        "history": {"pfa_quarterly": {
            "quarters": panel["quarters"],
            "forces": {f: {total: s[total]} for f, s in panel["forces"].items() if total in s},
        }},
        "foi": {
            "campaigns": [{"id": c["id"], "title": c["title"], "why_it_matters": c.get("why_it_matters") or ""}
                          for c in foi["campaigns"]],
            "regimes": dict(sorted(regimes.items())),
        },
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
        (INTERVENTION_REG, SITE / "data" / "intervention_register.json"),
        (CAUSAL_RES, SITE / "data" / "causal_intervention_results.json"),
        (TOWN_CENTROIDS, SITE / "data" / "uk_town_centroids.json"),
    ]
    for src, dst in static_copies:
        shutil.copyfile(src, dst)

    forces_dir = build_forces_directory()
    (SITE / "data" / "forces_directory.json").write_text(
        json.dumps(forces_dir, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    justice_bundle, dossiers_bundle = build_justice_and_dossier_bundles()
    for fname, payload in (
        ("justice_bundle.json", justice_bundle),
        ("dossiers_bundle.json", dossiers_bundle),
    ):
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        sz = len(text.encode("utf-8"))
        assert sz < 1024 * 1024, f"{fname} exceeds 1 MiB budget: {sz} bytes"
        (SITE / "data" / fname).write_text(text, encoding="utf-8")

    # Deterministically regenerate OpenAPI 3.1.0 specification in site/data/openapi.json
    run(OPENAPI_SCRIPT)

    hist_summary = build_historical_summary()
    hist_text = json.dumps(hist_summary, ensure_ascii=False, separators=(",", ":"))
    hist_bytes = len(hist_text.encode("utf-8"))
    assert hist_bytes < 900 * 1024, f"historical_summary.json too large: {hist_bytes} bytes"
    (SITE / "data" / "historical_summary.json").write_text(hist_text, encoding="utf-8")

    for fname, payload, budget in (
        ("search_index.json", build_search_index(dossiers_bundle), 64),
        ("dossier_context.json", build_dossier_context(dossiers_bundle, hist_summary), 160),
    ):
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        assert len(text.encode("utf-8")) < budget * 1024, f"{fname} exceeds its {budget} KiB budget"
        (SITE / "data" / fname).write_text(text, encoding="utf-8")

    # Publish compact validation summary from finalized retrospective_validation_results.json
    val_raw = load(RETRO_VAL)
    val_text = json.dumps(val_raw, ensure_ascii=False, separators=(",", ":"))
    if len(val_text.encode("utf-8")) > 1800 * 1024 and isinstance(val_raw, dict):
        val_compact = {
            k: v for k, v in val_raw.items() if k not in ("raw_trials", "per_trial_details", "trials")
        }
        val_text = json.dumps(val_compact, ensure_ascii=False, separators=(",", ":"))
    assert len(val_text.encode("utf-8")) < 2 * 1024 * 1024, "validation_summary.json exceeds 2 MiB cap"
    (SITE / "data" / "validation_summary.json").write_text(val_text, encoding="utf-8")

    # Combine frozen v0.1.0 (7) + v0.2.0 (4) + v0.3.0 (4) + v0.9.0 (8) CSV+Parquet pairs = 23 pairs
    with INTERVENTION_SC.open(encoding="utf-8", newline="") as fh:
        n_int_rows = sum(1 for _ in csv.DictReader(fh))
    assert n_int_rows == 48, f"Expected 48 intervention_scorecards rows, got {n_int_rows}"
    pair_tables: dict[str, tuple[Path, int]] = {
        **TABLES,
        **V2_TABLES,
        **V3_PAIR_TABLES,
        "intervention_scorecards": (INTERVENTION_SC, n_int_rows),
        **V9_PAIR_TABLES,
    }

    # Remove any accidental oversized district CSVs from site/downloads/ so Cloudflare 25 MiB limit holds
    for name in V3_PARQUET_ONLY_TABLES:
        oversized_csv = OUT / (name + ".csv")
        if oversized_csv.exists():
            oversized_csv.unlink()

    all_exports: list[tuple[str, Path, int, bool]] = [
        (name, src, expected, True) for name, (src, expected) in pair_tables.items()
    ] + [
        (name, src, expected, False) for name, (src, expected) in V3_PARQUET_ONLY_TABLES.items()
    ]

    files = []
    if duckdb is not None:
        with duckdb.connect(":memory:") as conn:
            conn.execute("SET threads=1")
            for name, src, expected, emit_csv in all_exports:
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
                emitted = []
                if emit_csv:
                    public_csv = OUT / (name + ".csv")
                    shutil.copyfile(src, public_csv)
                    emitted.append(public_csv)
                emitted.append(dst)
                for file in emitted:
                    entry = dict(
                        url="/downloads/" + file.name,
                        rows=expected,
                        bytes=file.stat().st_size,
                        source=src.relative_to(ROOT).as_posix(),
                        sha256=sha(file),
                    )
                    if not emit_csv:
                        entry["parquet_only"] = True
                        entry["parquet_only_reason"] = (
                            "Large district CSV distributed as ZSTD Parquet. The source CSV is available in the repository."
                        )
                    files.append(entry)
    else:
        text_id_cols = {
            "offence_code": pa.string(),
            "quarter_end": pa.string(),
            "quarter_end_month": pa.string(),
            "financial_year": pa.string(),
            "period": pa.string(),
            "cps_quarter": pa.string(),
            "snapshot_date": pa.string(),
            "month": pa.string(),
            "force_id": pa.string(),
            "primary_force_id": pa.string(),
            "offence_id": pa.string(),
            "pfa_code": pa.string(),
            "geography_code": pa.string(),
            "slug": pa.string(),
        }
        for name, src, expected, emit_csv in all_exports:
            dst = OUT / (name + ".parquet")
            with src.open(encoding="utf-8", newline="") as fh:
                header = next(csv.reader(fh))
            col_types = {k: v for k, v in text_id_cols.items() if k in header}
            table = pacsv.read_csv(
                str(src),
                read_options=pacsv.ReadOptions(block_size=32 * 1024 * 1024),
                convert_options=pacsv.ConvertOptions(
                    strings_can_be_null=True, column_types=col_types
                ),
            )
            assert table.num_rows == expected, (name, table.num_rows, expected)
            # When running locally without duckdb, preserve byte-identical existing Parquet files
            # if their columns and row values already match the source CSV 100%.
            keep_existing = False
            if dst.exists():
                existing = papq.read_table(str(dst))
                if (
                    existing.num_rows == table.num_rows
                    and existing.column_names == table.column_names
                ):
                    old_d = existing.to_pydict()
                    new_d = table.to_pydict()
                    keep_existing = all(
                        all(
                            a == b
                            or (
                                isinstance(a, float)
                                and isinstance(b, float)
                                and math.isnan(a)
                                and math.isnan(b)
                            )
                            for a, b in zip(old_d[c], new_d[c])
                        )
                        for c in table.column_names
                    )
            if not keep_existing:
                papq.write_table(table, str(dst), compression="zstd")
                reloaded = papq.read_table(str(dst))
                assert reloaded.schema.equals(table.schema), name
                assert reloaded.equals(table), name
            emitted = []
            if emit_csv:
                public_csv = OUT / (name + ".csv")
                shutil.copyfile(src, public_csv)
                emitted.append(public_csv)
            emitted.append(dst)
            for file in emitted:
                entry = dict(
                    url="/downloads/" + file.name,
                    rows=expected,
                    bytes=file.stat().st_size,
                    source=src.relative_to(ROOT).as_posix(),
                    sha256=sha(file),
                )
                if not emit_csv:
                    entry["parquet_only"] = True
                    entry["parquet_only_reason"] = (
                        "Large district CSV distributed as ZSTD Parquet. The source CSV is available in the repository."
                    )
                files.append(entry)

    from publish_evaluation import publish
    files.extend(publish())
    from publish_experiments import publish as experiments
    files.extend(experiments())
    manifest = {
        "schema_version": 3,
        "observatory_version": RELEASE,
        "home_office_release_date": PIN,
        "source": "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables",
        "attribution": "Contains public sector information licensed under the Open Government Licence v3.0.",
        "licence_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "methodology": f"https://github.com/postrv/uk-crime-observatory/blob/v{RELEASE}/docs/STATISTICAL_METHODOLOGY.md",
        "additional_sources": {
            "police_uk": "https://data.police.uk/data/archive/",
            "historical_provenance": f"https://github.com/postrv/uk-crime-observatory/blob/v{RELEASE}/data/historical/historical_manifest.json",
            "interventions": f"https://github.com/postrv/uk-crime-observatory/blob/v{RELEASE}/docs/INTERVENTION_REGISTER.md",
            "justice_provenance": f"https://github.com/postrv/uk-crime-observatory/blob/v{RELEASE}/data/justice/justice_manifest.json",
            "justice_methodology": f"https://github.com/postrv/uk-crime-observatory/blob/v{RELEASE}/docs/JUSTICE_OBSERVATORY.md",
        },
        "files": files,
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    # Hard Cloudflare Workers Static Assets per-file ceiling check (< 24 MiB vs 25 MiB limit)
    largest_file = None
    largest_size = 0
    for f in SITE.rglob("*"):
        if f.is_file():
            sz = f.stat().st_size
            assert sz < MAX_SITE_ASSET_BYTES, (
                f"Static asset {f.relative_to(ROOT)} ({sz:,} B) exceeds 24 MiB safety limit (CF max 25 MiB)"
            )
            if sz > largest_size:
                largest_size = sz
                largest_file = f.relative_to(ROOT).as_posix()

    print(
        f"Published {len(pair_tables)} CSV/Parquet pairs + {len(V3_PARQUET_ONLY_TABLES)} ZSTD-Parquet-only district panels and six evaluation downloads, "
        f"historical_summary.json ({hist_bytes/1024:.1f} KB), and manifest (schema v3). "
        f"Largest file in site/: {largest_file} ({largest_size/1024/1024:.2f} MiB < 24 MiB limit)."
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
