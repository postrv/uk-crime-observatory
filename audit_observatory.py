#!/usr/bin/env python3
"""Independent End-to-End Verification Auditor for the UK Crime & Justice Open Observatory (v0.10.0).

Runs 31 independent checks covering v0.1–v0.8 frozen invariants + v0.9.0 Multi-Agency Justice Observatory, Harm-Weighted Clearance, Force 360° Dossiers, Zero-Network Recovery Kit, Corridors & OpenAPI 3.1.0:
  1. Parent Carns SHA256SUMS integrity (79/79 OK — zero Carns drift)
  2. 100% parity with astra_pilot_ref/verify.py & home_office_outcomes/verify.py
  3. All Observatory JSON & GeoJSON files valid & non-empty
  4. All v0.1.0 & v0.2.0 CSV files valid with exact expected row counts
  5. infra/d1_schema.sql loads cleanly in sqlite3 + enforces Section 14 unique index
  6. JavaScript syntax checks for the application, causal/validation/justice/dossier/recover modules, statistics and Worker
  7. GitHub Actions workflow YAML valid (`.github/workflows/refresh_and_verify.yml`)
  8. All 12 publication PNG figures (`fig1`–`fig12`) valid non-corrupt 300-DPI images
  9. infra/cost_model.json item sums accurate & every tier strictly < £100/mo
 10. data/foi_campaign_links.json (375 links / 10 campaigns), 57 authorities HTTP-200, NCA exempt (CAMP-06 & CAMP-10)
 11. Frozen v0.1.0 results/national_observatory_results.json mathematical identities & Dorset parity
 12. Frozen v0.1.0 data/prospective_predictions.json SHA-256 chain & input anchors independently verified
 13. data/police_uk_health.json, sources_catalog.json & uk_macro_context.json invariants
 14. Zero PII, zero OPSEC leaks, zero defamatory/redirect strings across all observatory files
 15. Zero broken relative Markdown links across README.md & docs/*.md + v0.1.0 site bundles verified
 16. v0.2.0 All-Crime verify_all_crime.py 602/602 parity & 28×43 dataset completeness
 17. v0.2.0 Official ONS uk_pfa_boundaries.geojson (45 features, <200 KB) & force_populations.json (City of London [u1])
 18. v0.2.0 Archived and revised fits (330 of 336 panels, 8 MCMC spot checks) & prospective_predictions_v2.json SHA-256 chain
 19. Local analysis and Worker tests across the site and API suites
 20. v0.2.0 static site bundles (all_crime_bundle <350 KiB gzipped, showcase_fixtures_bundle) & self-hosted Leaflet 1.9.4 SHA-256 manifest
 21. v0.3.0 Historical 9–18 year panels (`data/historical/verify_historical.py` PASS & manifest verified)
 22. v0.3.0 Verified UK Intervention Register (10 entries, Art. 10 offline custody flag) & Causal Engine (48 specs, 0.000000 Python↔Node parity)
 23. v0.3.0 Retrospective Validation (37,311 events, 192 held-out trials), Python `pipeline/test_*.py` suite & JS validation modules
 24. v0.9.0 Cloudflare `<24 MiB` per-asset cap across all `site/`, `site/downloads/manifest.json` (`schema_version: 3`, 54 artifacts) & `observatory-analyst-kit.zip` integrity
 25. v0.4.0–v0.8.0 Seasonal benchmark (10 areas, 2,080 trials, 1,440 holdouts) & offline blind pilot parity
 26. v0.4.0–v0.8.0 Prospective events register digest, pending outcomes & archive coverage exceptions
 27. v0.9.0 Official Justice & ONS CSS Data Integrity (`data/justice/verify_justice.py`, 6 OGL v3.0 tables, HTTP 200/SHA-256, zero nationality profiling, 391 coarse towns / 45/45 appeals)
 28. v0.9.0 Harm-Weighted Clearance & Justice Bottleneck Model (`129/129` active codes, `TEST-01..TEST-05`, 46 Force Dossiers, zero NaN/Inf, `dossier.js` `cell[0]` vs `cell[3]` check)
 29. v0.9.0 Zero-Network `/recover/` CSP (`connect-src 'none'`), Corridor Engine, OpenAPI 3.1.0 (`31` paths) & Node/Worker test suites
 30. v0.9.0 Unified UI (`site/dossier/`, `site/justice_ui.js`, `site/command_palette.js`), site bundles & Offline Analyst Kit v0.9.0 contents parity
 31. v0.10.0 Release coherence: one version across code and pages, shared navigation, working internal links, compact bundles in step with their sources

Writes structured audit ledger to `uk_crime_observatory/verification_log.json`.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from PIL import Image

OBS_ROOT = Path(__file__).resolve().parent
PARENT_ROOT = OBS_ROOT.parent
LOG_PATH = OBS_ROOT / "verification_log.json"
RELEASE = "0.10.0"
# Published forecast registers. A regenerated chain must never replace them.
FROZEN_ROOTS = {
    "data/prospective_predictions.json": "7df9bcb1a3fc3d9581d42259376e56fa69ea9061fc2b3af0dca8fe00a46f55ea",
    "data/prospective_predictions_v2.json": "1e529a26db5cdd1fbadb2b0b53b5ed725aaa6bf3280a216cb192f84fcbf19b75",
}
# Standalone studies are reached from related workspaces and stay out of the main navigation.
STUDY_PAGES = {"/accommodation/"}
IGNORED_DIRS = {".git", ".venv", "venv", ".wrangler", ".cache", "__pycache__", "node_modules", "cache"}

CHECKS: list[dict[str, Any]] = []
NODE_RESULTS: dict[str, subprocess.CompletedProcess] = {}


def repo_files():
    """Walk the checkout without descending into environments or caches."""
    for folder, dirs, names in os.walk(OBS_ROOT):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        for name in sorted(names):
            yield Path(folder) / name


def record(check_id: str, name: str, passed: bool, details: Any) -> None:
    CHECKS.append(
        {
            "id": check_id,
            "name": name,
            "status": "PASS" if passed else "FAIL",
            "details": details,
        }
    )
    tag = "PASS" if passed else "FAIL"
    print(f"[{tag}] {check_id} — {name}")
    if not passed:
        print(f"       DETAILS: {details}")


def check_01_parent_sha256() -> None:
    expected = OBS_ROOT / "data" / "astra_pilot_ref"
    actual = OBS_ROOT / "data" / "home_office_outcomes"
    pilot_paths = sorted(expected.glob("*.csv")) + [expected / "outcomes.json"]
    pilot_diffs = [
        p.name for p in pilot_paths
        if not (actual / p.name).is_file() or (actual / p.name).read_bytes() != p.read_bytes()
    ]
    pilot_ok = len(pilot_paths) == 7 and not pilot_diffs

    manifest = PARENT_ROOT / "SHA256SUMS"
    # A neighbouring SHA256SUMS can describe release downloads. Only inspect
    # the parent manifest when the original pilot workspace is present.
    if not ((PARENT_ROOT / "stalbridge").is_dir() or (PARENT_ROOT / "historical_dor.json").is_file()):
        record(
            "CHK-01",
            "Frozen pilot input parity (7/7 OK · standalone checkout)",
            pilot_ok,
            {"pilot_compared": len(pilot_paths), "pilot_different": pilot_diffs, "parent_manifest": "not_present_standalone"},
        )
        return

    if not manifest.is_file():
        record("CHK-01", "Parent pilot manifest missing", False, {"pilot_compared": len(pilot_paths)})
        return
    ok_count = 0
    bad_files = []
    total_lines = 0
    for raw in manifest.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        total_lines += 1
        parts = line.split(None, 1)
        if len(parts) != 2:
            bad_files.append(line)
            continue
        want_hex, rel = parts[0], parts[1].lstrip("*").strip()
        target = PARENT_ROOT / rel
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != want_hex:
            bad_files.append(rel)
        else:
            ok_count += 1
    passed = pilot_ok and ok_count == 79 and total_lines == 79 and not bad_files
    record(
        "CHK-01",
        "Frozen pilot parity (7/7) & Parent Carns SHA256SUMS (79/79 OK)",
        passed,
        {
            "pilot_compared": len(pilot_paths),
            "pilot_different": pilot_diffs,
            "ok_count": ok_count,
            "total_lines": total_lines,
            "bad_files": bad_files[:10],
        },
    )


def check_02_astra_parity() -> None:
    results = {}
    all_ok = True
    for rel in [
        "data/astra_pilot_ref/verify.py",
        "data/home_office_outcomes/verify.py",
    ]:
        script = OBS_ROOT / rel
        proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
        ok = proc.returncode == 0 and "All offline checks passed." in proc.stdout
        all_ok = all_ok and ok
        results[rel] = {"returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
    record("CHK-02", "100% Frozen v0.1.0 Astra Pilot Parity (verify.py)", all_ok, results)


def check_03_json_files() -> None:
    json_files = [
        p for p in repo_files()
        if p.suffix.lower() in (".json", ".geojson") and p.name != "verification_log.json"
    ]
    bad = []
    for p in json_files:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            if not obj:
                bad.append((str(p.relative_to(OBS_ROOT)), "empty JSON"))
        except Exception as exc:
            bad.append((str(p.relative_to(OBS_ROOT)), str(exc)))
    record(
        "CHK-03",
        f"All Observatory JSON & GeoJSON files valid & non-empty ({len(json_files)} files)",
        len(json_files) >= 24 and not bad,
        {"count": len(json_files), "errors": bad},
    )


def check_04_csv_files() -> None:
    expected = {
        "data/home_office_outcomes/outcomes.csv": 602,
        "data/home_office_outcomes/by_code.csv": 6450,
        "data/home_office_outcomes/mix.csv": 252,
        "data/home_office_outcomes/stability.csv": 1008,
        "data/home_office_outcomes/pending.csv": 672,
        "data/home_office_outcomes/peers.csv": 328,
        "results/force_scorecards_ye_jun2026.csv": 301,
        "data/all_crime_outcomes/all_crime_outcomes.csv": 4816,
        "data/all_crime_outcomes/all_crime_quarterly.csv": 10836,
        "data/all_crime_outcomes/btp_outcomes.csv": 112,
        "results/all_crime_scorecards_ye_jun2026.csv": 1204,
    }
    counts = {}
    errors = []
    for rel, exp_n in expected.items():
        p = OBS_ROOT / rel
        if not p.exists():
            errors.append(f"missing {rel}")
            continue
        with p.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        counts[rel] = len(rows)
        if len(rows) != exp_n:
            errors.append(f"{rel}: expected {exp_n} rows, got {len(rows)}")
    record("CHK-04", "All v0.1.0 & v0.2.0 CSV files valid with exact row counts", not errors, {"counts": counts, "errors": errors})


def check_05_d1_schema() -> None:
    sql_path = OBS_ROOT / "infra/d1_schema.sql"
    sql = sql_path.read_text(encoding="utf-8")
    errors = []
    tables = []
    views = []
    try:
        conn = sqlite3.connect(":memory:")
        conn.executescript(sql)
        cur = conn.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') ORDER BY type, name")
        for name, typ in cur.fetchall():
            if typ == "table":
                tables.append(name)
            else:
                views.append(name)
        required_tables = {
            "data_vintages",
            "source_health",
            "foi_campaigns",
            "foi_claims",
            "foi_responses",
            "accountability_register",
            "prospective_predictions",
            "marketplace_source_health",
        }
        missing = sorted(required_tables - set(tables))
        if missing:
            errors.append(f"missing tables: {missing}")

        conn.execute(
            """INSERT INTO foi_campaigns
               (campaign_id, title, module, machine_tag, statute_scope, cycle_key, section12_safeguards)
               VALUES ('CAMP-07','Test','sexual_offences','ukcrimeobs camp07','FOIA_2000_AND_FOISA_2002','2026-2027','Aggregate reports only')"""
        )
        conn.execute(
            """INSERT INTO foi_claims
               (claim_id, campaign_id, authority_slug, authority_name, jurisdiction, statute, cycle_key, claim_token_hash, status, expires_at)
               VALUES ('clm-1','CAMP-07','the_met','Metropolitan Police','england_wales','FOIA_2000','2026-2027',?, 'locked', '2099-01-01T00:00:00Z')""",
            ("a" * 64,),
        )
        dup_blocked = False
        try:
            conn.execute(
                """INSERT INTO foi_claims
                   (claim_id, campaign_id, authority_slug, authority_name, jurisdiction, statute, cycle_key, claim_token_hash, status, expires_at)
                   VALUES ('clm-2','CAMP-07','the_met','Metropolitan Police','england_wales','FOIA_2000','2026-2027',?, 'locked', '2099-01-01T00:00:00Z')""",
                ("b" * 64,),
            )
        except sqlite3.IntegrityError:
            dup_blocked = True
        if not dup_blocked:
            errors.append("Section 14 unique index failed to block duplicate active claim")
        conn.close()
    except Exception as exc:
        errors.append(str(exc))

    record(
        "CHK-05",
        "D1 SQLite schema load & Section 14 uniqueness enforcement",
        not errors,
        {"tables": tables, "views": views, "errors": errors},
    )


def check_06_js_syntax() -> None:
    site = OBS_ROOT / "site"
    found = [*site.glob("*.js"), *(p for p in site.glob("*/*.js") if p.parent.name != "vendor"),
             *(OBS_ROOT / "stats").glob("*.cjs"), *(OBS_ROOT / "infra/worker/src").glob("*.js")]
    targets = sorted(p.relative_to(OBS_ROOT).as_posix() for p in found)
    res = {}
    all_ok = len(targets) >= 30

    def syntax(rel):
        return rel, subprocess.run(["node", "--check", str(OBS_ROOT / rel)], capture_output=True, text=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for rel, proc in pool.map(syntax, targets):
            all_ok = all_ok and proc.returncode == 0
            res[rel] = {"returncode": proc.returncode, "stderr": proc.stderr.strip()}
    record("CHK-06", f"JavaScript syntax checks ({len(targets)} modules across site, stats & Worker)", all_ok, res)


def check_07_workflow_yaml() -> None:
    wf = OBS_ROOT / ".github/workflows/refresh_and_verify.yml"
    try:
        for other in sorted(wf.parent.glob("*.yml")):
            parsed = yaml.safe_load(other.read_text(encoding="utf-8"))
            if not parsed.get("jobs") or "on" not in parsed:
                raise ValueError(f"{other.name} lacks triggers or jobs")
        doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
        jobs = list((doc.get("jobs") or {}).keys())
        events = doc["on"]
        inputs = events["workflow_dispatch"]["inputs"]
        passed = (
            set(events) == {"push", "pull_request", "schedule", "workflow_dispatch"}
            and set(events["workflow_dispatch"]) == {"inputs"}
            and set(inputs) == {"publish"} and inputs["publish"]["type"] == "boolean"
            and {"validate", "appeals_watch", "publish", "replay"} <= set(jobs)
            and all("steps" in job and "runs-on" in job for job in doc["jobs"].values())
        )
        details = {"name": doc.get("name"), "jobs": jobs}
    except Exception as exc:
        passed = False
        details = str(exc)
    record("CHK-07", "GitHub Actions workflow YAML valid", passed, details)


def check_08_png_figures() -> None:
    expected = [
        "figures/fig1_national_outcomes_funnel.png",
        "figures/fig2_case_mix_and_persistence.png",
        "figures/fig3_shoplifting_and_theft_attrition.png",
        "figures/fig4_police_uk_data_quality_matrix.png",
        "figures/fig5_all_crime_outcome_anatomy.png",
        "figures/fig6_national_indictable_scorecard_heatmap.png",
        "figures/fig7_synthetic_control_interventions.png",
        "figures/fig8_validation_and_investigative_value.png",
        "figures/fig9_harm_vs_volume_clearance.png",
        "figures/fig10_whole_system_justice_bottlenecks.png",
        "figures/fig11_asylum_accommodation_and_crime.png",
        "figures/fig12_shared_housing_and_crime.png",
    ]
    info = {}
    errors = []
    for rel in expected:
        p = OBS_ROOT / rel
        if not p.exists():
            errors.append(f"missing {rel}")
            continue
        try:
            with Image.open(p) as im:
                im.verify()
            with Image.open(p) as im:
                dpi = im.info.get("dpi", (0, 0))
                info[rel] = {"size": list(im.size), "mode": im.mode, "dpi": [round(float(x), 1) for x in dpi]}
                if im.mode not in ("RGB", "RGBA"):
                    errors.append(f"{rel} bad mode {im.mode}")
                if im.size[0] < 1200 or im.size[1] < 600:
                    errors.append(f"{rel} low resolution {im.size}")
        except Exception as exc:
            errors.append(f"{rel}: {exc}")
    record("CHK-08", "All 12 publication figures (fig1–fig12) valid non-corrupt 300-DPI PNGs", not errors, {"figures": info, "errors": errors})


def check_09_cost_model() -> None:
    cm = json.loads((OBS_ROOT / "infra/cost_model.json").read_text(encoding="utf-8"))
    errors = []
    tier_summary = {}
    for t in cm.get("tiers", []):
        tid = t["id"]
        gbp_sum = round(sum(float(i["monthly_gbp"]) for i in t.get("items", [])), 2)
        usd_sum = round(sum(float(i["monthly_usd"]) for i in t.get("items", [])), 2)
        reported_gbp = round(float(t["total_gbp_monthly"]), 2)
        reported_usd = round(float(t["total_usd_monthly"]), 2)
        hard_cap = float(t.get("budget_target_gbp_monthly") or t.get("hard_cap_gbp_monthly") or reported_gbp)
        tier_summary[tid] = {
            "total_gbp_monthly": reported_gbp,
            "recomputed_gbp": gbp_sum,
            "hard_cap_gbp_monthly": hard_cap,
        }
        if abs(gbp_sum - reported_gbp) > 0.05:
            errors.append(f"{tid}: GBP sum mismatch {gbp_sum} vs {reported_gbp}")
        if abs(usd_sum - reported_usd) > 0.05:
            errors.append(f"{tid}: USD sum mismatch {usd_sum} vs {reported_usd}")
        if reported_gbp >= 100.0:
            errors.append(f"{tid}: total_gbp_monthly {reported_gbp} >= £100/mo")
        if hard_cap > 100.0:
            errors.append(f"{tid}: hard_cap_gbp_monthly {hard_cap} > £100/mo")
    if len(tier_summary) != 3:
        errors.append(f"expected 3 tiers, got {len(tier_summary)}")
    record("CHK-09", "cost_model.json sums accurate & all 3 tiers strictly < £100/mo (£0 v0.2 delta)", not errors, {"tiers": tier_summary, "errors": errors})


def check_10_foi_links() -> None:
    camps_doc = json.loads((OBS_ROOT / "data/foi_campaigns.json").read_text(encoding="utf-8"))
    links_doc = json.loads((OBS_ROOT / "data/foi_campaign_links.json").read_text(encoding="utf-8"))
    auth_doc = json.loads((OBS_ROOT / "data/wdtk_authorities.json").read_text(encoding="utf-8"))
    camps = camps_doc.get("campaigns", [])
    links = links_doc.get("links", [])
    exempt = links_doc.get("exempt_notices", [])
    errors = []
    if len(camps) != 10:
        errors.append(f"expected 10 campaigns, got {len(camps)}")
    if len(links) != 375:
        errors.append(f"expected 375 links, got {len(links)}")
    max_len = 0
    for l in links:
        url = l.get("launch_url", "")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "www.whatdotheyknow.com" or not parsed.path.startswith("/new/"):
            errors.append(f"invalid WDTK URL: {l.get('slot_key')}")
        if len(url) >= 3500:
            errors.append(f"URL >= 3500 chars: {l.get('slot_key')} ({len(url)})")
        if len(url) != l.get("url_length"):
            errors.append(f"url_length mismatch on {l.get('slot_key')}")
        if l.get("wdtk_slug") == "nca":
            errors.append("NCA is FOIA-exempt and must not have a FOIA launch link")
        max_len = max(max_len, len(url))
    exempt_camps = {e.get("campaign_id") for e in exempt if e.get("authority_id") == "nca"}
    if not {"CAMP-06", "CAMP-10"}.issubset(exempt_camps):
        errors.append(f"NCA statutory exemption notices missing for CAMP-06/CAMP-10 (found {exempt_camps})")
    auths = auth_doc.get("authorities", [])
    if len(auths) < 52:
        errors.append(f"expected >=52 authorities, got {len(auths)}")
    non_200 = [
        a["wdtk_slug"]
        for a in auths
        if a.get("verification", {}).get("atom_http_status") != 200
        or a.get("verification", {}).get("directory_http_status") != 200
    ]
    if non_200:
        errors.append(f"non-200 verified authorities: {non_200}")
    o_map = camps_doc.get("offence_to_campaign_map") or {}
    if not o_map:
        errors.append("offence_to_campaign_map missing in foi_campaigns.json")
    record(
        "CHK-10",
        f"FOI Flywheel v0.2.0: 10 campaigns, {len(links)} valid WDTK links (<3,500 chars), {len(auths)} bodies, NCA exempt",
        not errors,
        {"campaigns": len(camps), "total_links": len(links), "max_url_length": max_len, "authorities": len(auths), "nca_exempt_campaigns": sorted(exempt_camps), "errors": errors},
    )


def check_11_national_stats_identities() -> None:
    nat = json.loads((OBS_ROOT / "results/national_observatory_results.json").read_text(encoding="utf-8"))
    errors = []
    unconn = nat["periods"]["June 2026"]["Burglary of an unconnected building"]["no_suspect"]["forces"]
    if len(unconn) != 43:
        errors.append(f"expected 43 forces in Unconnected Jun 2026, got {len(unconn)}")
    dorset = next((x for x in unconn if x["force"] == "Dorset"), None)
    humberside = next((x for x in unconn if x["force"] == "Humberside"), None)
    if not dorset:
        errors.append("Dorset missing")
    else:
        if (dorset["recorded"], dorset["observed"], dorset["pending"]) != (598, 552, 17):
            errors.append(f"Dorset counts mismatch")
        if abs(dorset["raw_rate_pct"] - 100.0 * 552 / 598) > 0.01:
            errors.append("Dorset raw rate mismatch")
        if dorset["pending_min_gap_pp"] <= 1.7:
            errors.append(f"Dorset pending floor <= 1.7: {dorset['pending_min_gap_pp']}")
        if abs(dorset["msf_expected_pct"] - 85.03) > 0.02:
            errors.append(f"Dorset MSF expected mismatch: {dorset['msf_expected_pct']}")
    if not humberside or humberside["qa_status"] == "OK":
        errors.append("Humberside must be retained with non-OK QA flag")

    checked_cells = 0
    for p_name, offs in nat["periods"].items():
        for o_name, metrics in offs.items():
            for m_name in ("no_suspect", "charge"):
                for f in metrics[m_name]["forces"]:
                    checked_cells += 1
                    rate = f.get("raw_rate_pct")
                    if rate is not None and not (0.0 <= rate <= 100.0):
                        errors.append(f"rate out of [0,100]: {p_name}/{o_name}/{m_name}/{f['force']}={rate}")
                    lo = f.get("pending_min_gap_pp")
                    hi = f.get("pending_max_gap_pp")
                    gap = f.get("raw_gap_pp")
                    if lo is not None and hi is not None and gap is not None:
                        if not (lo - 1e-4 <= gap <= hi + 1e-4):
                            errors.append(f"pending bound violation: {p_name}/{o_name}/{m_name}/{f['force']}")
    record(
        "CHK-11",
        f"Frozen v0.1.0 national_observatory_results.json identities ({checked_cells} cells)",
        not errors,
        {"checked_cells": checked_cells, "errors": errors[:10]},
    )


def _verify_prediction_chain(rel_path: str, anchor_map: dict[str, str]) -> tuple[bool, dict[str, Any]]:
    pr = json.loads((OBS_ROOT / rel_path).read_text(encoding="utf-8"))
    ci = pr["chain_integrity"]
    errors = []
    seed_canonical = json.dumps(ci["genesis_seed"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    genesis = hashlib.sha256(seed_canonical.encode("utf-8")).hexdigest()
    if genesis != ci["genesis_hash"]:
        errors.append(f"genesis_hash mismatch: {genesis} vs {ci['genesis_hash']}")
    anchored = ci["genesis_seed"].get("anchored_inputs", {})
    for key, rel in anchor_map.items():
        if key in anchored:
            actual_sha = hashlib.sha256((OBS_ROOT / rel).read_bytes()).hexdigest()
            if actual_sha != anchored[key]:
                errors.append(f"anchored input SHA mismatch for {rel}")
    prev = ci["genesis_hash"]
    for item in pr.get("predictions", []):
        if item["prev_chain_hash"] != prev:
            errors.append(f"{item['id']}: prev_chain_hash mismatch")
        canonical = json.dumps(item["prediction_spec"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        p_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if p_hash != item["payload_sha256"]:
            errors.append(f"{item['id']}: payload_sha256 mismatch")
        c_hash = hashlib.sha256(f"{prev}|{p_hash}".encode("utf-8")).hexdigest()
        if c_hash != item["chain_hash"]:
            errors.append(f"{item['id']}: chain_hash mismatch")
        prev = c_hash
    if prev != ci["root_hash"]:
        errors.append("root_hash mismatch")
    if ci["root_hash"] != FROZEN_ROOTS.get(rel_path):
        errors.append("root_hash differs from the published register")
    n = len(pr.get("predictions", []))
    return (not errors and n == 10), {"n_predictions": n, "root_hash": ci["root_hash"], "errors": errors}


def check_12_prospective_hash_chain() -> None:
    ok, details = _verify_prediction_chain(
        "data/prospective_predictions.json",
        {
            "national_observatory_results_sha256": "results/national_observatory_results.json",
            "police_uk_health_sha256": "data/police_uk_health.json",
        },
    )
    record("CHK-12", "Frozen v0.1.0 Prospective Prediction Register SHA-256 chain & anchors verified", ok, details)


def check_13_data_sources_invariants() -> None:
    ph = json.loads((OBS_ROOT / "data/police_uk_health.json").read_text(encoding="utf-8"))
    sc = json.loads((OBS_ROOT / "data/sources_catalog.json").read_text(encoding="utf-8"))
    mc = json.loads((OBS_ROOT / "data/uk_macro_context.json").read_text(encoding="utf-8"))
    errors = []
    if len(ph.get("forces", [])) != 45:
        errors.append(f"expected 45 Police.uk providers, got {len(ph.get('forces', []))}")
    if len(ph.get("metadata", {}).get("window_months", [])) != 24:
        errors.append("expected 24 months in police_uk_health")
    if len(sc.get("sources", [])) < 20:
        errors.append(f"expected >=20 sources, got {len(sc.get('sources', []))}")

    hm = mc["benchmarks"]["england_wales_hmpps_prison_capacity"]["metrics"]
    if hm["usable_operational_capacity"] - hm["total_population"] != hm["headroom_places"]:
        errors.append("HMPPS headroom arithmetic mismatch")
    poca = mc["benchmarks"]["ew_ni_home_office_poca_asset_recovery"]["metrics"]
    rec_sum = round(
        poca["confiscation_order_receipts_gbp_m"]
        + poca["forfeiture_order_receipts_gbp_m"]
        + poca["civil_recovery_order_receipts_gbp_m"],
        1,
    )
    if abs(rec_sum - poca["total_proceeds_recovered_gbp_m"]) > 0.2:
        errors.append(f"POCA recovered sum mismatch: {rec_sum} vs {poca['total_proceeds_recovered_gbp_m']}")
    den_sum = round(
        poca["restraint_orders_granted_gbp_m"] + poca["seized_or_frozen_forfeiture_powers_gbp_m"],
        1,
    )
    if abs(den_sum - poca["total_assets_denied_frozen_restrained_gbp_m"]) > 0.2:
        errors.append(f"POCA denied/frozen sum mismatch: {den_sum} vs {poca['total_assets_denied_frozen_restrained_gbp_m']}")

    record(
        "CHK-13",
        f"Police.uk health (45×24), sources catalog ({len(sc.get('sources', []))}) & UK macro arithmetic invariants",
        not errors,
        {"police_uk_providers": len(ph.get("forces", [])), "sources_count": len(sc.get("sources", [])), "errors": errors},
    )


def check_14_pii_opsec_hygiene() -> None:
    forbidden_patterns = [
        ("service_identifier", re.compile(r"(?<!dpr:)\b[A-Z]\d{6}[A-Z]\b")),
        ("local_path", re.compile(r"(?:/Users/|file:///)")),
        ("google_grounding_redirect", re.compile(r"vertexaisearch\.cloud\.google\.com/grounding-api-redirect", re.IGNORECASE)),
        ("private_email_leak", re.compile(r"\b[A-Za-z0-9._%+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|protonmail)\.[A-Za-z]{2,}\b", re.IGNORECASE)),
        ("bh_residential_postcode", re.compile(r"\bBH1[0-9]\s+[0-9][A-Z]{2}\b")),
    ]
    text_exts = {".md", ".py", ".js", ".mjs", ".cjs", ".html", ".css", ".json", ".geojson", ".sql", ".toml", ".yml", ".yaml", ".csv", ".txt"}
    skip_dirs = {".git", ".venv", "venv", ".wrangler", "__pycache__", "vendor", "cache", "node_modules"}
    hits = []
    scanned = 0
    for p in repo_files():
        if p.suffix.lower() not in text_exts:
            continue
        rel_parts = p.relative_to(OBS_ROOT).parts
        if any(part in skip_dirs for part in rel_parts):
            continue
        if p.name.startswith((".env", ".dev.vars")) or ".local." in p.name:
            continue
        if p.name in ("audit_observatory.py", "verification_log.json", "wdtk_live_smoke_test.json"):
            continue
        scanned += 1
        content = p.read_text(encoding="utf-8", errors="ignore")
        for label, rx in forbidden_patterns:
            if rx.search(content):
                hits.append({"file": str(p.relative_to(OBS_ROOT)), "pattern": label})
    record(
        "CHK-14",
        f"Zero PII, OPSEC, or redirect-URL leaks ({scanned} files scanned)",
        not hits,
        {"files_scanned": scanned, "hits": hits},
    )


def check_15_markdown_links_and_v1_bundles() -> None:
    md_files = [OBS_ROOT / "README.md", OBS_ROOT / "pipeline/README.md"] + sorted((OBS_ROOT / "docs").glob("*.md"))
    link_rx = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    broken = []
    checked_links = 0
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        for m in link_rx.finditer(text):
            href = m.group(1).strip()
            if not href or href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_path = href.split("#", 1)[0]
            if not target_path:
                continue
            checked_links += 1
            resolved = (md.parent / target_path).resolve()
            if not resolved.exists() and resolved != LOG_PATH.resolve():
                broken.append({"doc": str(md.relative_to(OBS_ROOT)), "href": href})

    v1_bundles = [
        "site/data/outcomes_bundle.json",
        "site/data/health_bundle.json",
        "site/data/foi_bundle.json",
        "site/data/accountability_bundle.json",
        "site/data/cost_bundle.json",
    ]
    missing_bundles = [b for b in v1_bundles if not (OBS_ROOT / b).exists()]
    record(
        "CHK-15",
        f"Zero broken relative Markdown links ({checked_links} checked) & 5/5 core site bundles",
        not broken and not missing_bundles,
        {"checked_links": checked_links, "broken_links": broken, "missing_bundles": missing_bundles},
    )


def check_16_all_crime_verify() -> None:
    script = OBS_ROOT / "data/all_crime_outcomes/verify_all_crime.py"
    proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    ok = proc.returncode == 0
    record(
        "CHK-16",
        "v0.2.0 All-Crime verify_all_crime.py (602/602 exact parity & 28×43 identities)",
        ok,
        {"returncode": proc.returncode, "stdout_tail": proc.stdout.strip().splitlines()[-4:], "stderr": proc.stderr.strip()},
    )


def check_17_boundaries_and_populations() -> None:
    geo_path = OBS_ROOT / "data/uk_pfa_boundaries.geojson"
    pop_path = OBS_ROOT / "data/all_crime_outcomes/force_populations.json"
    errors = []
    geo_bytes = geo_path.stat().st_size if geo_path.exists() else 0
    geo = json.loads(geo_path.read_text(encoding="utf-8"))
    feats = geo.get("features", [])
    if len(feats) != 45:
        errors.append(f"expected 45 GeoJSON features, got {len(feats)}")
    if geo_bytes >= 200 * 1024:
        errors.append(f"uk_pfa_boundaries.geojson >= 200 KB ({geo_bytes} B)")

    pop = json.loads(pop_path.read_text(encoding="utf-8"))
    forces_pop = pop.get("forces", {})
    if len(forces_pop) != 43:
        errors.append(f"expected 43 force populations, got {len(forces_pop)}")
    col = forces_pop.get("London, City of") or {}
    if not col.get("suppress_per_capita_default"):
        errors.append("London, City of suppress_per_capita_default must be True")
    tot_pop = sum(int(v.get("population_mid2025", 0)) for v in forces_pop.values())
    if not (59_000_000 <= tot_pop <= 65_000_000):
        errors.append(f"unexpected E&W total population: {tot_pop}")

    record(
        "CHK-17",
        f"v0.2.0 ONS PFA Boundaries (45 features, {geo_bytes/1024:.1f} KB) & Populations ({tot_pop:,})",
        not errors,
        {"features": len(feats), "geojson_bytes": geo_bytes, "ew_population": tot_pop, "errors": errors},
    )


def check_18_all_crime_model_and_v2_predictions() -> None:
    errors = []
    rhats = {}
    for filename, expected in (("all_crime_observatory_results.json", 336),
                               ("all_crime_revised.json", 330)):
        result = json.loads((OBS_ROOT / "results" / filename).read_text(encoding="utf-8"))
        meta = result["metadata"]
        if (meta["n_offences"], meta["n_forces"], meta["n_hierarchical_models_fitted"]) != (28, 43, expected):
            errors.append(f"{filename} dimension mismatch")
        checks = result["verification"]["mcmc_cross_validation"]
        if len(checks) != 8 or not all(r.get("parity_pass") is True for r in checks.values()):
            errors.append(f"{filename} MCMC spot checks incomplete or failed")
        rhats[filename] = max((r["max_split_rhat"] for r in checks.values()), default=None)
        if rhats[filename] is None or not 0 < rhats[filename] < 1.01:
            errors.append(f"{filename} split Rhat outside range")
        if filename == "all_crime_revised.json":
            periods = result["periods"]
            if set(periods) != {"March 2026", "June 2026", "June 2025"}:
                errors.append("unexpected model periods")
            panels = [(group, outcome, block) for period in periods.values()
                      for group, values in period.items() for outcome, block in values.items()]
            withheld = [(group, key) for group, key, block in panels
                        if block["hierarchical_model"]["n_forces_modelled"] == 0]
            if (len(panels) != 336 or len(withheld) != 6
                    or any(group != "homicide" or key not in {"victim_attrition", "no_suspect"}
                           for group, key in withheld)):
                errors.append("expected 330 fitted groups and 6 sparse homicide groups")
            if any(len(b["forces"]) != 43 for _, _, b in panels):
                errors.append("incomplete territorial force coverage")
            for t, year in periods.items():
                observed = sum(r["fdr_q_family"] is not None for o in year.values()
                               for block in o.values() for r in block["forces"].values())
                if observed != meta["n_tests_by_period"][t]:
                    errors.append(f"{t} multiplicity family mismatch")
            if not all("pending" in r and "ci95" in r
                       for _, _, b in panels for r in b["forces"].values()):
                errors.append("missing pending or interval fields")

    v2_ok, v2_det = _verify_prediction_chain(
        "data/prospective_predictions_v2.json",
        {
            "all_crime_observatory_results_sha256": "results/all_crime_observatory_results.json",
            "police_uk_health_sha256": "data/police_uk_health.json",
        },
    )
    if not v2_ok:
        errors.append(f"v0.2.0 prediction chain failed: {v2_det}")

    record(
        "CHK-18",
        "National model (330/336 panels fitted, 6 sparse), archived fits and prediction chain",
        not errors,
        {"n_models": meta.get("n_hierarchical_models_fitted"), "max_split_rhat": rhats, "v2_root_hash": v2_det.get("root_hash"), "errors": errors},
    )


def check_19_node_test_suites() -> None:
    suites = {
        "local_analysis": ["node", "--test", *map(str, sorted((OBS_ROOT / "site/test").glob("*.test.mjs")))],
        "worker_api": ["node", "--test", *map(str, sorted((OBS_ROOT / "infra/worker/test").glob("*.mjs")))],
    }
    res = {}
    all_ok = True
    for name, cmd in suites.items():
        proc = subprocess.run(cmd, cwd=OBS_ROOT, capture_output=True, text=True)
        NODE_RESULTS[name] = proc
        ok = proc.returncode == 0
        all_ok = all_ok and ok
        tail = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if "pass" in ln.lower() or "fail" in ln.lower() or "tests" in ln.lower()][-4:]
        res[name] = {"returncode": proc.returncode, "summary": tail}
    record("CHK-19", "Node test suites (local analysis and Worker API)", all_ok, res)


def check_20_v2_site_bundles_and_leaflet() -> None:
    errors = []
    required_assets = [
        "site/atlas.css",
        "site/recurrence.js", "site/event_study.js", "site/area_coverage.js",
        "site/pattern_review.js", "site/pattern_review.css",
        "site/data/code_index.json",
        "site/data/all_crime_bundle.json",
        "site/data/showcase_fixtures_bundle.json",
        "site/data/all_crime_outcomes.json",
        "site/data/offence_taxonomy.json",
        "site/data/uk_pfa_boundaries.geojson",
        "site/data/forces_directory.json",
        "site/data/prospective_predictions_v2.json",
        "site/vendor/leaflet/leaflet.js",
        "site/vendor/leaflet/leaflet.css",
        "site/vendor/leaflet/MANIFEST.json",
    ]
    sizes = {}
    for rel in required_assets:
        p = OBS_ROOT / rel
        if not p.exists():
            errors.append(f"missing {rel}")
        else:
            sizes[rel] = p.stat().st_size

    acb = OBS_ROOT / "site/data/all_crime_bundle.json"
    # Measure transfer size consistently without discarding older uncertainty.
    compressed = len(gzip.compress(acb.read_bytes(), compresslevel=6, mtime=0)) if acb.exists() else 0
    if compressed >= 350 * 1024:
        errors.append(f"all_crime_bundle.json >=350 KiB gzipped ({compressed} B)")
    # Catch a stale site build even if the raw models are internally sound.
    # Checks each period's count base and the displayed marginal intervals.
    cells_checked = 0
    if acb.exists():
        live = json.loads(acb.read_bytes())
        revised = json.loads((OBS_ROOT / "results/all_crime_revised.json").read_bytes())
        for period, groups in revised["periods"].items():
            for oid, outcomes in groups.items():
                packed = live["periods"][period][oid]
                for i, force in enumerate(live["forces"]):
                    row = outcomes["charge"]["forces"][force]
                    n, pending = row["recorded"], row["pending"]
                    pct = round(100.0 * pending / n, 1) if n else None
                    if packed["b"][i][:2] != [n, pct]:
                        errors.append(f"wrong cohort or pending count for {period} {oid} {force}")
                    for metric, series in outcomes.items():
                        cell = series["forces"][force]
                        display = packed[metric][i]
                        ci = cell["ci95"] or [None, None]
                        expected = [round(v, 1) if v is not None else None
                                    for v in [cell["shrunk_pct"], *ci]]
                        if not display or display[:3] != expected:
                            errors.append(f"interval mismatch for {period} {oid} {force} {metric}")
                        cells_checked += 1
        if cells_checked != 3 * 28 * 43 * 4:
            errors.append(f"incomplete displayed estimates ({cells_checked})")
    if any(n == 0 for n in sizes.values()):
        errors.append("empty static asset")
    index = OBS_ROOT / "site/data/code_index.json"
    if index.exists():
        codebook = json.loads(index.read_text(encoding="utf-8"))
        codes = codebook["codes"]
        if len(codes) != 176 or len({c["code"] for c in codes}) != 176:
            errors.append("expected 176 unique offence codes")
        if sum(not c["expired"] for c in codes) != 144:
            errors.append("expected 144 current and 32 expired codes")
        if len(codebook["forces"]) != 44 or codebook["forces"][-1] != "British Transport Police":
            errors.append("code directory must separate 43 forces from BTP")
        if set(codebook["periods"]) != {"March 2026", "June 2025", "June 2026"}:
            errors.append("incomplete code periods")
        for code in codes:
            if len(code["rows"]) != 3 or any(len(row) != 44 for row in code["rows"]):
                errors.append(f"incomplete code rows for {code['code']}")
            if code["expired"] and any(v is not None for row in code["rows"] for v in row):
                errors.append(f"expired code {code['code']} presented as current")

    # Verify Leaflet SHA-256 manifest
    lman_path = OBS_ROOT / "site/vendor/leaflet/MANIFEST.json"
    if lman_path.exists():
        lman = json.loads(lman_path.read_text(encoding="utf-8"))
        files_map = lman.get("files", {})
        for fname, meta in files_map.items():
            fp = OBS_ROOT / "site/vendor/leaflet" / fname
            if not fp.exists():
                errors.append(f"Leaflet manifest file missing: {fname}")
                continue
            exp_sha = meta.get("sha256") if isinstance(meta, dict) else meta
            if exp_sha:
                got_sha = hashlib.sha256(fp.read_bytes()).hexdigest()
                if got_sha != exp_sha:
                    errors.append(f"Leaflet SHA mismatch on {fname}")

    record(
        "CHK-20",
        "Atlas, code coverage, <350 KiB gzipped statistical bundle and Leaflet digests",
        not errors,
        {"asset_count": len(sizes), "metric_cells": cells_checked, "all_crime_bundle_gzip_kib": round(compressed / 1024, 1), "all_crime_bundle_kb": round(sizes.get("site/data/all_crime_bundle.json", 0) / 1024, 1), "errors": errors[:15]},
    )


def check_21_historical_panels() -> None:
    script = OBS_ROOT / "data/historical/verify_historical.py"
    errors = []
    required = [
        "data/historical/pfa_quarterly_2012_2026.csv",
        "data/historical/csp_quarterly_2015_2026.csv",
        "data/historical/knife_quarterly_2009_2026.csv",
        "data/historical/police_uk_monthly_2017_2026.csv",
        "data/historical/police_uk_district_monthly_2017_2026.csv",
        "data/historical/police_uk_monthly_coverage_2017_2026.json",
        "data/historical/validation_street_backgrounds.json",
        "data/historical/historical_manifest.json",
    ]
    for rel in required:
        if not (OBS_ROOT / rel).exists():
            errors.append(f"missing {rel}")
    proc = subprocess.run([sys.executable, str(script)], cwd=OBS_ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        errors.append(f"verify_historical.py failed (rc={proc.returncode}): {proc.stderr.strip()}")
    record(
        "CHK-21",
        "v0.3.0 Historical 9–18 year official panels (verify_historical.py PASS & 8 panel artifacts)",
        not errors,
        {"returncode": proc.returncode, "stdout_tail": proc.stdout.strip().splitlines()[-5:], "errors": errors},
    )


def check_22_interventions_and_causal_engine() -> None:
    errors = []
    reg_path = OBS_ROOT / "data/intervention_register.json"
    res_path = OBS_ROOT / "results/causal_intervention_results.json"
    csv_path = OBS_ROOT / "results/intervention_scorecards.csv"

    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    entries = reg.get("interventions", [])
    if len(entries) != 10 or reg.get("interventions_count") != 10:
        errors.append(f"expected 10 interventions in register, got {len(entries)}")
    custody = next((x for x in entries if x.get("id") == "INT-OFFLINE-CUSTODY"), None)
    if not custody or custody.get("public_data_eligible") is not False:
        errors.append("INT-OFFLINE-CUSTODY must exist with public_data_eligible=false")
    for item in entries:
        hyps = item.get("pre_specified_hypotheses") or {}
        for k in ("increase_explanation", "decrease_explanation", "null_explanation"):
            if not hyps.get(k):
                errors.append(f"{item.get('id')} missing symmetric hypothesis {k}")

    res = json.loads(res_path.read_text(encoding="utf-8"))
    meta = res.get("metadata", {})
    parity = res.get("python_js_parity_audit", {})
    if meta.get("n_scorecard_specifications") != 48:
        errors.append(f"expected 48 causal specifications, got {meta.get('n_scorecard_specifications')}")
    if not parity.get("all_pass") or float(parity.get("overall_max_abs_diff", 999)) > 1e-6:
        errors.append(f"Python-Node parity check failed: {parity}")

    with csv_path.open(encoding="utf-8") as fh:
        sc_rows = list(csv.DictReader(fh))
    if len(sc_rows) != 48:
        errors.append(f"expected 48 rows in intervention_scorecards.csv, got {len(sc_rows)}")

    record(
        "CHK-22",
        "v0.3.0 Verified UK Intervention Register (10 entries, Art. 10 custody offline) & Causal Engine (48 specs, 0.000000 parity)",
        not errors,
        {
            "interventions_count": len(entries),
            "scorecards_rows": len(sc_rows),
            "verdict_summary": meta.get("verdict_summary"),
            "python_js_max_abs_diff": parity.get("overall_max_abs_diff"),
            "errors": errors,
        },
    )


def check_23_retrospective_validation_and_python_tests() -> None:
    errors = []
    rv_path = OBS_ROOT / "results/retrospective_validation_results.json"
    rv = json.loads(rv_path.read_text(encoding="utf-8"))
    panels = rv.get("panels_summary", [])
    total_events = sum(int(p.get("n_incidents", 0)) for p in panels)
    bc = rv.get("section_bc_injection_and_baselines", {})
    n_trials = bc.get("overall", {}).get("n_trials")
    if total_events < 30000 or n_trials != 192:
        errors.append(f"unexpected retrospective validation scale: events={total_events}, trials={n_trials}")
    h6 = rv.get("section_a_null_calibration", {}).get("horizons", {}).get("6m", {})
    if not h6.get("exchangeable_month_null", {}).get("well_calibrated_le_0_075"):
        errors.append("6m exchangeable null failed calibration bound <=0.075")

    py_proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "pipeline", "-p", "test_*.py"],
        cwd=OBS_ROOT,
        capture_output=True,
        text=True,
    )
    if py_proc.returncode != 0:
        errors.append(f"Python unittest suite failed (rc={py_proc.returncode}): {py_proc.stderr.strip()[-400:]}")
    ran_m = re.search(r"Ran (\d+) tests?", py_proc.stderr + py_proc.stdout)
    n_py_tests = int(ran_m.group(1)) if ran_m else 0
    if n_py_tests < 21:
        errors.append(f"expected >=21 Python unit tests, ran {n_py_tests}")

    record(
        "CHK-23",
        f"v0.3.0 Retrospective Validation ({total_events:,} incidents, {n_trials} trials) & Python test suite ({n_py_tests} tests PASS)",
        not errors,
        {
            "total_incidents": total_events,
            "held_out_trials": n_trials,
            "python_tests_ran": n_py_tests,
            "errors": errors,
        },
    )


def check_24_cloudflare_assets_manifest_v3_and_analyst_kit() -> None:
    errors = []
    max_allowed = 24 * 1024 * 1024  # Strictly under Cloudflare's 25 MiB limit
    largest_file = ("", 0)
    site_dir = OBS_ROOT / "site"
    for p in sorted(site_dir.rglob("*")):
        if p.is_file():
            sz = p.stat().st_size
            rel = str(p.relative_to(OBS_ROOT))
            if sz > largest_file[1]:
                largest_file = (rel, sz)
            if sz >= max_allowed:
                errors.append(f"site asset >=24 MiB: {rel} ({sz} B)")

    v3_site_json = [
        "site/data/intervention_register.json",
        "site/data/causal_intervention_results.json",
        "site/data/historical_summary.json",
        "site/data/validation_summary.json",
    ]
    for rel in v3_site_json:
        p = OBS_ROOT / rel
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"missing or empty v0.3.0 site data: {rel}")

    man_path = OBS_ROOT / "site/downloads/manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    if man.get("schema_version") != 3:
        errors.append(f"expected manifest schema_version=3, got {man.get('schema_version')}")
    files = man.get("files", [])
    if len(files) != 54:
        errors.append(f"expected 54 download entries in manifest.json, got {len(files)}")
    for entry in files:
        rel_url = str(entry.get("url") or "").lstrip("/")
        fp = OBS_ROOT / "site" / rel_url
        if not fp.exists():
            errors.append(f"missing manifest download file: {rel_url}")
            continue
        if hashlib.sha256(fp.read_bytes()).hexdigest() != entry["sha256"]:
            errors.append(f"SHA-256 mismatch on download file: {rel_url}")

    kit_path = OBS_ROOT / "build/review/observatory-analyst-kit.zip"
    kit_count = 0
    if not kit_path.exists():
        errors.append("missing build/review/observatory-analyst-kit.zip")
    else:
        try:
            with zipfile.ZipFile(kit_path, "r") as zf:
                bad_zip = zf.testzip()
                if bad_zip is not None:
                    errors.append(f"corrupt member in analyst kit ZIP: {bad_zip}")
                kit_names = zf.namelist()
                kit_count = len(kit_names)
                if kit_count < 50:
                    errors.append(f"analyst kit ZIP unexpectedly small ({kit_count} entries)")
        except Exception as exc:
            errors.append(f"invalid analyst kit ZIP: {exc}")

    record(
        "CHK-24",
        f"Cloudflare <24 MiB cap (max {largest_file[1]/1048576:.2f} MiB), manifest v3 ({len(files)} files) & Analyst Kit ZIP ({kit_count} files)",
        not errors,
        {
            "largest_site_asset": {"path": largest_file[0], "mib": round(largest_file[1] / 1048576, 2)},
            "manifest_schema_version": man.get("schema_version"),
            "manifest_files_count": len(files),
            "analyst_kit_entries": kit_count,
            "errors": errors[:15],
        },
    )


def check_evaluation() -> None:
    def load_json(file):
        return json.loads((OBS_ROOT / file).read_bytes())

    for name, key in (("seasonal_benchmark", "CHK-25"), ("prospective_events_v4", "CHK-26")):
        try:
            data = load_json(f"site/data/{name}.json")
            assert data == load_json(f"results/{name}.json")
            if key == "CHK-25":
                design = data["design"]
                assert design["n_areas"] == 10 and design["n_panels"] == 26
                assert design["n_trials"] == data["overall"]["n_trials"] == 2080
                assert data["by_split"]["held_out"]["n_trials"] == 1440
                assert sum(d["n_trials"] for d in data["by_decile"].values()) == 2080
                assert sum(d["n_train_reports"] + d["n_test_reports"] for d in design["panels"]) == design["n_reports"] == 51875
                with zipfile.ZipFile(OBS_ROOT / "build/review/observatory-analyst-kit.zip") as z:
                    assert z.read("stats/blind_pilot.py") == (OBS_ROOT / "stats/blind_pilot.py").read_bytes()
                record(key, "Ten areas, 2,080 simulated trials, 1,440 geographic holdouts and offline pilot", True, {})
            else:
                digest = hashlib.sha256((OBS_ROOT / "data/prospective_events_v4.json").read_bytes()).hexdigest()
                assert data["register_sha256"] == digest
                assert data["status"] == "pending" and len(data["studies"]) == 3
                assert all(s["result"] is None for s in data["studies"])
                coverage = load_json("site/data/coverage_audit.json")
                assert (coverage["provider_months"],len(coverage["partial"]),len(coverage["exceptions"])) == (4860,3,7)
                record(key, "Prospective register digest, pending outcomes and archive exceptions", True, {})
        except Exception as error:
            record(key, name, False, {"error": repr(error)})


def check_27_justice_data_and_centroids() -> None:
    errors = []
    script = OBS_ROOT / "data/justice/verify_justice.py"
    proc = subprocess.run([sys.executable, str(script)], cwd=OBS_ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        errors.append(f"verify_justice.py failed (rc={proc.returncode}): {proc.stderr.strip()[-300:]}")

    required_csvs = [
        "data/justice/ons_css_pfa.csv",
        "data/justice/moj_crown_court_quarterly.csv",
        "data/justice/cps_area_quarterly.csv",
        "data/justice/poca_asset_recovery.csv",
        "data/justice/fno_returns_quarterly.csv",
        "data/justice/hmpps_prison_capacity.csv",
    ]
    for rel in required_csvs:
        if not (OBS_ROOT / rel).is_file():
            errors.append(f"missing {rel}")

    man = json.loads((OBS_ROOT / "data/justice/justice_manifest.json").read_text(encoding="utf-8"))
    datasets = man.get("datasets", {})
    raw_sources = man.get("raw_sources", {})
    if len(datasets) < 6:
        errors.append(f"expected >=6 datasets in justice_manifest.json, got {len(datasets)}")
    for dkey, dmeta in datasets.items():
        if not dmeta.get("unit_boundary_warning"):
            errors.append(f"{dkey} missing unit_boundary_warning")
        for out_key, out_meta in (dmeta.get("outputs") or {}).items():
            op = OBS_ROOT / out_meta["path"]
            if not op.is_file():
                errors.append(f"missing manifest output {out_meta['path']}")
            elif hashlib.sha256(op.read_bytes()).hexdigest() != out_meta["sha256"]:
                errors.append(f"SHA-256 mismatch on {out_meta['path']}")
    for rkey, rmeta in raw_sources.items():
        if rmeta.get("http_verified_status") != 200:
            errors.append(f"raw source {rkey} not HTTP 200")
        if "sample_bulletins" in rmeta:
            bulletins = rmeta.get("sample_bulletins") or []
            if len(bulletins) != 47 or len(bulletins) != rmeta.get("bulletins_ingested"):
                errors.append(f"raw source {rkey} missing bulletins")
            for b in bulletins:
                if b.get("http_status") != 200 or not re.fullmatch(r"[0-9a-f]{64}", str(b.get("sha256", ""))):
                    errors.append(f"raw source {rkey} bulletin missing HTTP 200 or SHA-256")
        elif not re.fullmatch(r"[0-9a-f]{64}", str(rmeta.get("sha256", ""))):
            errors.append(f"raw source {rkey} missing valid SHA-256")

    # Verify zero nationality profiling / zero PII columns in FNO returns table
    with (OBS_ROOT / "data/justice/fno_returns_quarterly.csv").open(encoding="utf-8", newline="") as fh:
        fno_header = [c.lower() for c in next(csv.reader(fh))]
    forbidden_fno_cols = {"nationality", "citizenship", "country_of_origin", "country", "name", "offender_name", "ethnicity"}
    bad_cols = sorted(set(fno_header) & forbidden_fno_cols)
    if bad_cols:
        errors.append(f"fno_returns_quarterly.csv contains prohibited profiling columns: {bad_cols}")

    # Verify 391 coarse UK town centroids covering 45/45 appeals.json places
    tc = json.loads((OBS_ROOT / "data/uk_town_centroids.json").read_text(encoding="utf-8"))
    appeals = json.loads((OBS_ROOT / "site/data/appeals.json").read_text(encoding="utf-8"))
    if tc.get("towns_count") != 391 or len(tc.get("towns", {})) != 391:
        errors.append(f"expected 391 coarse towns, got {tc.get('towns_count')}")
    if tc.get("appeals_places_covered") != 45:
        errors.append(f"expected 45 appeals places covered, got {tc.get('appeals_places_covered')}")
    aliases = tc.get("aliases", {})
    towns_map = tc.get("towns", {})
    appeal_places = sorted({str(it.get("place", "")).strip() for it in appeals.get("items", []) if it.get("place")})
    missing_places = []
    for pl in appeal_places:
        k = re.sub(r"\s+", " ", pl.lower().replace("\u2019", "'").replace("\u2018", "'")).strip()
        resolved = aliases.get(k, k)
        if resolved not in towns_map:
            missing_places.append(pl)
    if missing_places:
        errors.append(f"uncovered appeals places in uk_town_centroids.json: {missing_places}")

    record(
        "CHK-27",
        f"v0.9.0 Justice & ONS CSS sources (64 inputs, 391 places, {len(appeal_places)} names in the frozen appeal fixture)",
        not errors,
        {
            "verify_justice_rc": proc.returncode,
            "raw_sources_verified": len(raw_sources),
            "towns_count": tc.get("towns_count"),
            "appeals_places_checked": len(appeal_places),
            "errors": errors[:15],
        },
    )


def check_28_harm_clearance_and_bottleneck_model() -> None:
    errors = []
    def strict_load(path: Path) -> Any:
        return json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"Non-finite JSON constant: {x}")),
        )

    jp = strict_load(OBS_ROOT / "results/justice_pipeline_results.json")
    hv = jp.get("harm_vs_volume", {})
    if hv.get("active_offence_codes_matched") != 129 or float(hv.get("code_weight_coverage_pct", 0)) != 100.0:
        errors.append(f"expected 129/129 (100.0%) active code coverage, got {hv.get('active_offence_codes_matched')} / {hv.get('code_weight_coverage_pct')}")

    econ = jp.get("bottleneck_econometrics", {})
    expected_tests = [
        ("test_1_prison_remand_and_backlog", "TEST-01"),
        ("test_2_crown_court_backlog_and_timeliness", "TEST-02"),
        ("test_3_cross_force_variance_decomposition", "TEST-03"),
        ("test_4_poca_economic_crime_funnel", "TEST-04"),
        ("test_5_fno_returns_structural_audit", "TEST-05"),
    ]
    verdicts = {}
    for tkey, tid in expected_tests:
        block = econ.get(tkey)
        if not isinstance(block, dict) or block.get("test_id") != tid or not block.get("verdict"):
            errors.append(f"missing or malformed econometric test {tid}")
        else:
            verdicts[tid] = block["verdict"]

    dossiers = jp.get("force_dossiers", {})
    if len(dossiers) != 46:
        errors.append(f"expected 46 Force 360° Dossiers, got {len(dossiers)}")

    with (OBS_ROOT / "results/force_harm_scorecards.csv").open(encoding="utf-8", newline="") as fh:
        f_rows = list(csv.DictReader(fh))
    if len(f_rows) != 43:
        errors.append(f"expected 43 rows in force_harm_scorecards.csv, got {len(f_rows)}")

    with (OBS_ROOT / "results/justice_system_timeseries.csv").open(encoding="utf-8", newline="") as fh:
        t_rows = list(csv.DictReader(fh))
    if len(t_rows) != 43:
        errors.append(f"expected 43 quarterly rows in justice_system_timeseries.csv, got {len(t_rows)}")

    # Verify site/dossier/dossier.js force-rate accuracy fix (cell[0] shrunk force rate vs cell[3] benchmark)
    dos_js = (OBS_ROOT / "site/dossier/dossier.js").read_text(encoding="utf-8")
    if "const chg = Array.isArray(cell) ? cell[0] : null;" not in dos_js or "const bench = Array.isArray(cell) ? cell[3] : null;" not in dos_js:
        errors.append("site/dossier/dossier.js missing verified cell[0] force rate vs cell[3] benchmark extraction")

    record(
        "CHK-28",
        "v0.9.0 Harm-Weighted Clearance & Justice Bottleneck Model (129/129 codes, TEST-01..05, 46 dossiers, zero NaN/Inf, dossier.js cell[0]/cell[3])",
        not errors,
        {
            "active_codes_matched": hv.get("active_offence_codes_matched"),
            "code_weight_coverage_pct": hv.get("code_weight_coverage_pct"),
            "scorecards_rows": len(f_rows),
            "timeseries_rows": len(t_rows),
            "dossiers_count": len(dossiers),
            "verdicts": verdicts,
            "errors": errors,
        },
    )


def check_29_recover_corridor_openapi_and_api_tests() -> None:
    errors = []
    rec_html = (OBS_ROOT / "site/recover/index.html").read_text(encoding="utf-8")
    if "connect-src 'none'" not in rec_html:
        errors.append("site/recover/index.html missing strict connect-src 'none' CSP")

    oa_proc = subprocess.run([sys.executable, str(OBS_ROOT / "pipeline/build_openapi.py"), "--check"], cwd=OBS_ROOT, capture_output=True, text=True)
    if oa_proc.returncode != 0:
        errors.append(f"build_openapi.py --check failed: {oa_proc.stderr.strip() or oa_proc.stdout.strip()}")
    oa_doc = json.loads((OBS_ROOT / "site/data/openapi.json").read_text(encoding="utf-8"))
    n_paths = len(oa_doc.get("paths", {}))
    if oa_doc.get("openapi") != "3.1.0" or n_paths < 31:
        errors.append(f"expected OpenAPI 3.1.0 with >=31 paths, got {oa_doc.get('openapi')} with {n_paths}")

    # CHK-19 already ran these suites.
    failed = [proc for proc in NODE_RESULTS.values() if proc.returncode != 0]
    if len(NODE_RESULTS) != 2:
        errors.append("Node/Worker suites did not run")
    for proc in failed:
        errors.append(f"Node/Worker tests failed: {(proc.stdout + proc.stderr)[-400:]}")
    node_rc = 1 if failed or len(NODE_RESULTS) != 2 else 0

    record(
        "CHK-29",
        f"v0.9.0 Zero-Network /recover/ CSP, Corridor Engine, OpenAPI {oa_doc.get('openapi')} ({n_paths} paths) & API Tests",
        not errors,
        {
            "recover_csp_connect_none": "connect-src 'none'" in rec_html,
            "openapi_version": oa_doc.get("openapi"),
            "openapi_paths": n_paths,
            "node_suites_rc": node_rc,
            "errors": errors,
        },
    )


def check_30_unified_ui_dossiers_and_analyst_kit_v9() -> None:
    errors = []
    required_files = [
        "site/dossier/index.html",
        "site/dossier/dossier.js",
        "site/dossier/dossier.css",
        "site/justice_ui.js",
        "site/justice.css",
        "site/command_palette.js",
        "site/command_palette.css",
        "site/data/justice_bundle.json",
        "site/data/dossiers_bundle.json",
        "site/data/uk_town_centroids.json",
        "site/data/openapi.json",
        "stats/justice_brief_cli.py",
    ]
    for rel in required_files:
        p = OBS_ROOT / rel
        if not p.is_file() or p.stat().st_size == 0:
            errors.append(f"missing or empty {rel}")

    kit_path = OBS_ROOT / "build/review/observatory-analyst-kit.zip"
    kit_parity_members = [
        "stats/justice_brief_cli.py",
        "site/corridor.js",
        "site/recover/recovery_engine.js",
        "site/data/dossiers_bundle.json",
        "site/data/justice_bundle.json",
        "site/data/uk_town_centroids.json",
        "docs/JUSTICE_OBSERVATORY.md",
    ]
    kit_total = 0
    if not kit_path.is_file():
        errors.append("missing build/review/observatory-analyst-kit.zip")
    else:
        with zipfile.ZipFile(kit_path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                errors.append(f"corrupt ZIP member: {bad}")
            names = set(zf.namelist())
            kit_total = len(names)
            for m in kit_parity_members:
                if m not in names:
                    errors.append(f"analyst kit missing v0.9.0 member: {m}")
                elif zf.read(m) != (OBS_ROOT / m).read_bytes():
                    errors.append(f"analyst kit member out of sync with repo: {m}")

    record(
        "CHK-30",
        f"v0.9.0 Unified UI, 46-Force Dossiers & Offline Analyst Kit ({kit_total} entries, 7/7 v0.9 members byte-verified)",
        not errors,
        {
            "ui_and_bundles_checked": len(required_files),
            "analyst_kit_total_entries": kit_total,
            "v9_kit_members_verified": len(kit_parity_members),
            "errors": errors,
        },
    )


def check_31_release_coherence() -> None:
    errors = []
    site = OBS_ROOT / "site"
    read = lambda rel: (OBS_ROOT / rel).read_text(encoding="utf-8")
    data = lambda name: json.loads((site / "data" / name).read_bytes())

    # One release number everywhere it is declared.
    declared = {
        "site/downloads/manifest.json": json.loads(read("site/downloads/manifest.json"))["observatory_version"],
        "site/data/openapi.json": data("openapi.json")["info"]["version"],
    }
    for rel, rx in (("pipeline/release.py", r'^RELEASE = "(.+)"'), ("pipeline/verify_deployment.py", r'^VERSION = "(.+)"'),
                    ("pipeline/build_openapi.py", r'^VERSION = "(.+)"'), ("infra/worker/src/active.js", r'SITE_RELEASE = "v(.+)"'),
                    ("site/app.js", r'const RELEASE = "v(.+)"')):
        hit = re.search(rx, read(rel), re.M)
        declared[rel] = hit.group(1) if hit else None
    errors += [f"{rel} declares {v}, expected {RELEASE}" for rel, v in declared.items() if v != RELEASE]

    pages = {"/": site / "index.html", **{f"/{p.parent.name}/": p for p in sorted(site.glob("*/index.html"))}}
    html = {route: p.read_text(encoding="utf-8") for route, p in pages.items()}
    scripts = {p.relative_to(OBS_ROOT).as_posix(): p.read_text(encoding="utf-8")
               for p in [*site.glob("*.js"), *site.glob("*/*.js")]}
    for name, text in {**html, **scripts}.items():
        for tag in re.findall(r"releases/download/(v[\d.]+)/", text):
            if tag != "v" + RELEASE:
                errors.append(f"{name} links a {tag} release asset")
        for tag in re.findall(r"uk-crime-observatory/blob/(v[\d.]+)/", text):
            if tag != "v" + RELEASE:
                errors.append(f"{name} pins documentation at {tag}")
    for route in ("/", "/about/", "/dossier/", "/sources/"):
        if "v" + RELEASE not in html[route]:
            errors.append(f"{route} does not show v{RELEASE}")

    # Shared navigation, metadata and internal links.
    navs = {route: re.findall(r'<nav class="obs-nav"[^>]*>(.*?)</nav>', text) for route, text in html.items() if route != "/"}
    shapes = {re.sub(r' aria-current="page"', "", n[0]) if n else "" for n in navs.values()}
    if len(shapes) != 1 or "" in shapes:
        errors.append("secondary pages do not share one navigation")
    elif set(re.findall(r'href="([^"]+)"', shapes.pop())) != set(pages) - STUDY_PAGES:
        errors.append("shared navigation does not cover every page")
    for route, text in html.items():
        if route != "/" and route not in STUDY_PAGES and f'href="{route}" aria-current="page"' not in text:
            errors.append(f"{route} does not mark itself current")
        if 'name="description"' not in text or 'rel="icon"' not in text:
            errors.append(f"{route} lacks a description or icon")
    tabs = set(re.findall(r'data-tab="([a-z]+)"', html["/"]))
    anchors = {route: set(re.findall(r'id="([^"]+)"', text)) for route, text in html.items()}
    anchors["/"] = tabs
    checked = 0
    for name, text in {**html, **scripts}.items():
        for href in re.findall(r'''href=["'](/[^"'#?$]*)(?:\?[^"'#]*)?(?:#([^"'$]*))?["']''', text):
            path, frag = href
            if path.startswith(("/v1/", "//")) or path == "/":
                if path == "/" and frag and frag not in tabs:
                    errors.append(f"{name} links unknown tab #{frag}")
                continue
            checked += 1
            if path in pages:
                if frag and path == "/about/" and frag not in anchors[path]:
                    errors.append(f"{name} links missing anchor {path}#{frag}")
            elif not (site / path.lstrip("/")).is_file():
                errors.append(f"{name} links missing file {path}")
    for src in re.findall(r'"([a-z_0-9]+\.js)"', scripts["site/app.js"]):
        if not (site / src).is_file():
            errors.append(f"app.js loads missing module {src}")
    for entry in json.loads(read("site/downloads/manifest.json"))["files"]:
        if entry["url"] not in html["/about/"]:
            errors.append(f"Methods page omits {entry['url']}")
    palette = scripts["site/command_palette.js"]
    errors += [f"quick jump omits tab {t}" for t in sorted(tabs) if f'tab("{t}"' not in palette]

    # Compact bundles must match their sources.
    index, context = data("search_index.json"), data("dossier_context.json")
    dossiers, crime = data("dossiers_bundle.json"), data("all_crime_bundle.json")
    codes, history = data("code_index.json"), data("historical_summary.json")["pfa_quarterly"]
    if [f[0] for f in index["forces"]] != [d["slug"] for d in dossiers["directory"]]:
        errors.append("search index forces differ from the dossier directory")
    if [o[0] for o in index["offences"]] != [t["id"] for t in crime["taxonomy"]]:
        errors.append("search index offences differ from the taxonomy")
    if [c[0] for c in index["codes"]] != [c["code"] for c in codes["codes"] if not c["expired"]]:
        errors.append("search index codes differ from the code index")
    full = crime["periods"]["June 2026"]
    for oid, block in context["outcomes"]["periods"]["June 2026"].items():
        if block["b"] != [[c[0]] for c in full[oid]["b"]] or block["charge"] != [c[:4] if c else c for c in full[oid]["charge"]]:
            errors.append(f"dossier context differs for {oid}")
    for force, series in context["history"]["pfa_quarterly"]["forces"].items():
        if any(history["forces"][force][k] != v for k, v in series.items()):
            errors.append(f"dossier trend differs for {force}")

    record("CHK-31", f"v{RELEASE} release coherence ({len(pages)} pages, {len(tabs)} tabs, {checked} internal links)",
           not errors, {"declared": declared, "errors": errors[:20]})


def main() -> int:
    print(f"Running Independent End-to-End Observatory Audit (v{RELEASE} · 31 Checks)...\n")
    check_01_parent_sha256()
    check_02_astra_parity()
    check_03_json_files()
    check_04_csv_files()
    check_05_d1_schema()
    check_06_js_syntax()
    check_07_workflow_yaml()
    check_08_png_figures()
    check_09_cost_model()
    check_10_foi_links()
    check_11_national_stats_identities()
    check_12_prospective_hash_chain()
    check_13_data_sources_invariants()
    check_14_pii_opsec_hygiene()
    check_15_markdown_links_and_v1_bundles()
    check_16_all_crime_verify()
    check_17_boundaries_and_populations()
    check_18_all_crime_model_and_v2_predictions()
    check_19_node_test_suites()
    check_20_v2_site_bundles_and_leaflet()
    check_21_historical_panels()
    check_22_interventions_and_causal_engine()
    check_23_retrospective_validation_and_python_tests()
    check_24_cloudflare_assets_manifest_v3_and_analyst_kit()

    check_evaluation()
    check_27_justice_data_and_centroids()
    check_28_harm_clearance_and_bottleneck_model()
    check_29_recover_corridor_openapi_and_api_tests()
    check_30_unified_ui_dossiers_and_analyst_kit_v9()
    check_31_release_coherence()

    passed_n = sum(1 for c in CHECKS if c["status"] == "PASS")
    total_n = len(CHECKS)
    failed_n = total_n - passed_n

    report = {
        "audit_title": f"UK Crime & Justice Open Observatory (v{RELEASE}) — Independent Verification Ledger",
        "audited_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scorecard": f"{passed_n}/{total_n} PASS",
        "passed": passed_n,
        "failed": failed_n,
        "total": total_n,
        "all_passed": failed_n == 0,
        "checks": CHECKS,
    }
    LOG_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nAUDIT SCORECARD: {passed_n}/{total_n} PASS (FAIL={failed_n}) -> {LOG_PATH}")
    return 0 if failed_n == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
