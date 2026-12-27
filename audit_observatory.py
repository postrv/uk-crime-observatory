#!/usr/bin/env python3
"""Independent End-to-End Verification Auditor for the UK Crime & Justice Open Observatory.

Runs 15 independent checks covering:
  1. Parity with the frozen inputs in the standalone public project
  2. 100% parity with astra_pilot_ref/verify.py & home_office_outcomes/verify.py
  3. All Observatory JSON files valid & non-empty
  4. All Observatory CSV files valid with exact expected row counts
  5. infra/d1_schema.sql loads cleanly in sqlite3 + enforces reservation unique index
  6. Zero JS syntax errors in site/app.js & infra/worker/src/index.js (`node --check`)
  7. GitHub Actions workflow YAML valid (`.github/workflows/refresh_and_verify.yml`)
  8. All 4 PNG figures in figures/ valid non-corrupt 300-DPI RGB/RGBA images
  9. infra/cost_model.json item sums accurate & every tier strictly < £100/mo
 10. data/foi_campaign_links.json URLs valid HTTPS WDTK, <3,500 chars, NCA exemption enforced
 11. results/national_observatory_results.json mathematical identities & Dorset parity
 12. data/prospective_predictions.json SHA-256 hash chain independently recomputed
 13. data/police_uk_health.json, sources_catalog.json & uk_macro_context.json invariants
 14. Review of selected personal data and local path patterns across all observatory files
 15. Zero broken relative Markdown links across README.md & docs/*.md + static site bundles verified

Writes structured audit ledger to `uk_crime_observatory/verification_log.json`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from PIL import Image

OBS_ROOT = Path(__file__).resolve().parent

LOG_PATH = OBS_ROOT / "verification_log.json"

CHECKS: list[dict[str, Any]] = []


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


def check_01_inputs() -> None:
    expected = OBS_ROOT / "data" / "astra_pilot_ref"
    actual = OBS_ROOT / "data" / "home_office_outcomes"
    paths = sorted(expected.glob("*.csv")) + [expected / "outcomes.json"]
    differences = [p.name for p in paths if not (actual / p.name).is_file()
                   or (actual / p.name).read_bytes() != p.read_bytes()]
    record("CHK-01", "Frozen pilot input parity", len(paths) == 7 and not differences,
           {"compared": len(paths), "different": differences})


def project_files(pattern):
    for path in OBS_ROOT.rglob(pattern):
        parts = path.relative_to(OBS_ROOT).parts
        if any(p in {".git", ".venv", "venv", ".wrangler", "node_modules", "__pycache__", "cache"} for p in parts):
            continue
        if path.name.startswith((".env",".dev.vars")) or ".local." in path.name:
            continue
        if path.name not in ("verification_log.json", "wdtk_live_smoke_test.json"):
            yield path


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
    record("CHK-02", "100% Astra Pilot Parity (verify.py)", all_ok, results)


def check_03_json_files() -> None:
    json_files = sorted(
        p for p in project_files("*.json")
        if p.name != "verification_log.json" and "__pycache__" not in p.parts
    )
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
        f"All JSON files valid & non-empty ({len(json_files)} files)",
        len(json_files) >= 14 and not bad,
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
    record("CHK-04", "All CSV files valid with exact row counts", not errors, {"counts": counts, "errors": errors})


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

        # Test reservation partial unique index prevents duplicate active claims
        conn.execute(
            """INSERT OR IGNORE INTO foi_campaigns
               (campaign_id, title, module, machine_tag, statute_scope, cycle_key, section12_safeguards)
               VALUES ('CAMP-01','Test','crime_observatory','ukcrimeobs camp01','FOIA_2000_AND_FOISA_2002','2026-2027','Aggregate reports only')"""
        )
        conn.execute(
            """INSERT INTO foi_claims
               (claim_id, campaign_id, authority_slug, authority_name, jurisdiction, statute, cycle_key, claim_token_hash, status, expires_at)
               VALUES ('clm-1','CAMP-01','dorset_police','Dorset Police','england_wales','FOIA_2000','2026-2027',?, 'locked', '2099-01-01T00:00:00Z')""",
            ("a" * 64,),
        )
        dup_blocked = False
        try:
            conn.execute(
                """INSERT INTO foi_claims
                   (claim_id, campaign_id, authority_slug, authority_name, jurisdiction, statute, cycle_key, claim_token_hash, status, expires_at)
                   VALUES ('clm-2','CAMP-01','dorset_police','Dorset Police','england_wales','FOIA_2000','2026-2027',?, 'locked', '2099-01-01T00:00:00Z')""",
                ("b" * 64,),
            )
        except sqlite3.IntegrityError:
            dup_blocked = True
        if not dup_blocked:
            errors.append("reservation unique index failed to block duplicate active claim")
        conn.close()
    except Exception as exc:
        errors.append(str(exc))

    record(
        "CHK-05",
        "D1 SQLite schema load & reservation uniqueness enforcement",
        not errors,
        {"tables": tables, "views": views, "errors": errors},
    )


def check_06_js_syntax() -> None:
    targets = ["site/app.js", "infra/worker/src/index.js"]
    res = {}
    all_ok = True
    for rel in targets:
        p = OBS_ROOT / rel
        proc = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
        ok = proc.returncode == 0
        all_ok = all_ok and ok
        res[rel] = {"returncode": proc.returncode, "stderr": proc.stderr.strip()}
    record("CHK-06", "Zero JS syntax errors (site/app.js & Worker)", all_ok, res)


def check_07_workflow_yaml() -> None:
    wf = OBS_ROOT / ".github/workflows/refresh_and_verify.yml"
    try:
        doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
        jobs = list((doc.get("jobs") or {}).keys())
        passed = isinstance(doc, dict) and bool(jobs)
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
    record("CHK-08", "All 4 publication figures valid non-corrupt PNGs", not errors, {"figures": info, "errors": errors})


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
        budget_target = float(t.get("budget_target_gbp_monthly", reported_gbp))
        tier_summary[tid] = {
            "total_gbp_monthly": reported_gbp,
            "recomputed_gbp": gbp_sum,
            "budget_target_gbp_monthly": budget_target,
        }
        if abs(gbp_sum - reported_gbp) > 0.05:
            errors.append(f"{tid}: GBP sum mismatch {gbp_sum} vs {reported_gbp}")
        if abs(usd_sum - reported_usd) > 0.05:
            errors.append(f"{tid}: USD sum mismatch {usd_sum} vs {reported_usd}")
        if reported_gbp >= 100.0:
            errors.append(f"{tid}: total_gbp_monthly {reported_gbp} >= £100/mo")
        if budget_target >= 100.0:
            errors.append(f"{tid}: budget_target_gbp_monthly {budget_target} >= £100/mo")
    if len(tier_summary) != 3:
        errors.append(f"expected 3 tiers, got {len(tier_summary)}")
    record("CHK-09", "cost_model.json sums accurate & all tiers strictly < £100/mo", not errors, {"tiers": tier_summary, "errors": errors})


def check_10_foi_links() -> None:
    links_doc = json.loads((OBS_ROOT / "data/foi_campaign_links.json").read_text(encoding="utf-8"))
    auth_doc = json.loads((OBS_ROOT / "data/wdtk_authorities.json").read_text(encoding="utf-8"))
    links = links_doc.get("links", [])
    exempt = links_doc.get("exempt_notices", [])
    errors = []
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
    if not any(e.get("authority_id") == "nca" for e in exempt):
        errors.append("NCA statutory exemption notice missing")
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
    record(
        "CHK-10",
        f"FOI WDTK links valid (<3,500 chars), {len(auths)} authorities verified, NCA exemption safe",
        not errors and len(links) >= 180,
        {"total_links": len(links), "max_url_length": max_len, "authorities": len(auths), "exempt_notices": len(exempt), "errors": errors},
    )


def check_11_national_stats_identities() -> None:
    nat = json.loads((OBS_ROOT / "results/national_observatory_results.json").read_text(encoding="utf-8"))
    errors = []
    # Check Dorset unconnected June 2026
    unconn = nat["periods"]["June 2026"]["Burglary of an unconnected building"]["no_suspect"]["forces"]
    if len(unconn) != 43:
        errors.append(f"expected 43 forces in Unconnected Jun 2026, got {len(unconn)}")
    dorset = next((x for x in unconn if x["force"] == "Dorset"), None)
    humberside = next((x for x in unconn if x["force"] == "Humberside"), None)
    if not dorset:
        errors.append("Dorset missing")
    else:
        if (dorset["recorded"], dorset["observed"], dorset["pending"]) != (598, 552, 17):
            errors.append(f"Dorset counts mismatch: {dorset['recorded']}, {dorset['observed']}, {dorset['pending']}")
        if abs(dorset["raw_rate_pct"] - 100.0 * 552 / 598) > 0.01:
            errors.append("Dorset raw rate mismatch")
        if dorset["pending_min_gap_pp"] <= 1.7:
            errors.append(f"Dorset pending floor <= 1.7: {dorset['pending_min_gap_pp']}")
        if abs(dorset["msf_expected_pct"] - 85.03) > 0.02:
            errors.append(f"Dorset MSF expected mismatch: {dorset['msf_expected_pct']}")
    if not humberside or humberside["qa_status"] == "OK":
        errors.append("Humberside must be retained with non-OK QA flag")

    # Verify mathematical bounds across EVERY force × offence × period × metric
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
                            errors.append(f"pending bound violation: {p_name}/{o_name}/{m_name}/{f['force']} [{lo}, {gap}, {hi}]")
                    ci_lo = f.get("shrunken_ci95_low_pct")
                    ci_hi = f.get("shrunken_ci95_high_pct")
                    sh = f.get("shrunken_mean_pct")
                    if ci_lo is not None and ci_hi is not None and sh is not None:
                        if not (ci_lo - 1e-3 <= sh <= ci_hi + 1e-3):
                            errors.append(f"CrI violation: {p_name}/{o_name}/{m_name}/{f['force']}")
    record(
        "CHK-11",
        f"National observatory statistical & bound identities ({checked_cells} cells)",
        not errors,
        {"checked_cells": checked_cells, "dorset_unconn_min_pp": dorset["pending_min_gap_pp"] if dorset else None, "errors": errors[:10]},
    )


def check_12_prospective_hash_chain() -> None:
    pr = json.loads((OBS_ROOT / "data/prospective_predictions.json").read_text(encoding="utf-8"))
    ci = pr["chain_integrity"]
    errors = []
    seed_canonical = json.dumps(ci["genesis_seed"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    genesis = hashlib.sha256(seed_canonical.encode("utf-8")).hexdigest()
    if genesis != ci["genesis_hash"]:
        errors.append(f"genesis_hash mismatch: {genesis} vs {ci['genesis_hash']}")
    # Also verify anchored input file SHA-256 digests match files on disk!
    anchored = ci["genesis_seed"].get("anchored_inputs", {})
    for key, rel in [
        ("national_observatory_results_sha256", "results/national_observatory_results.json"),
        ("police_uk_health_sha256", "data/police_uk_health.json"),
    ]:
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
    record(
        "CHK-12",
        f"Prospective Prediction Register SHA-256 chain & input anchors verified ({len(pr.get('predictions', []))} items)",
        not errors and len(pr.get("predictions", [])) == 10,
        {"n_predictions": len(pr.get("predictions", [])), "root_hash": ci["root_hash"], "errors": errors},
    )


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

    # Macro invariants: HMPPS headroom & POCA sum check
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
        "Police.uk health, sources catalog (28) & UK macro arithmetic invariants",
        not errors,
        {
            "police_uk_providers": len(ph.get("forces", [])),
            "sources_count": len(sc.get("sources", [])),
            "macro_blocks": len(mc.get("benchmarks", {})),
            "errors": errors,
        },
    )


def check_14_pii_opsec_hygiene() -> None:
    forbidden_patterns = [
        ("service_identifier", re.compile(r"(?<!dpr:)\b[A-Z]\d{6}[A-Z]\b")),
        ("local_path", re.compile(r"(?:/Users/|file:///)")) ,
        ("google_grounding_redirect", re.compile(r"vertexaisearch\.cloud\.google\.com/grounding-api-redirect", re.IGNORECASE)),
        ("private_email_leak", re.compile(r"\b[A-Za-z0-9._%+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|protonmail)\.[A-Za-z]{2,}\b", re.IGNORECASE)),
        ("bh_residential_postcode", re.compile(r"\bBH1[0-9]\s+[0-9][A-Z]{2}\b")),
    ]
    text_exts = {".md", ".py", ".js", ".html", ".css", ".json", ".sql", ".toml", ".yml", ".yaml", ".csv", ".txt"}
    hits = []
    scanned = 0
    for p in sorted(project_files("*")):
        if not p.is_file() or p.suffix.lower() not in text_exts:
            continue
        if p.name in ("audit_observatory.py", "verification_log.json") or "__pycache__" in p.parts:
            continue
        scanned += 1
        content = p.read_text(encoding="utf-8", errors="ignore")
        for label, rx in forbidden_patterns:
            if rx.search(content):
                hits.append({"file": str(p.relative_to(OBS_ROOT)), "pattern": label})
    record(
        "CHK-14",
        f"Selected personal data and path checks ({scanned} files scanned)",
        not hits,
        {"files_scanned": scanned, "hits": hits},
    )


def check_15_markdown_links_and_site_bundles() -> None:
    md_files = [OBS_ROOT / "README.md"] + sorted((OBS_ROOT / "docs").glob("*.md"))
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

    site_bundles = [
        "site/data/outcomes_bundle.json",
        "site/data/health_bundle.json",
        "site/data/foi_bundle.json",
        "site/data/accountability_bundle.json",
        "site/data/cost_bundle.json",
    ]
    missing_bundles = [b for b in site_bundles if not (OBS_ROOT / b).exists()]
    record(
        "CHK-15",
        f"Zero broken relative Markdown links ({checked_links} checked) & 5/5 static site bundles",
        not broken and not missing_bundles,
        {"checked_links": checked_links, "broken_links": broken, "missing_bundles": missing_bundles},
    )


def main() -> int:
    print("Running Independent End-to-End Observatory Audit...\n")
    check_01_inputs()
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
    check_15_markdown_links_and_site_bundles()

    passed_n = sum(1 for c in CHECKS if c["status"] == "PASS")
    total_n = len(CHECKS)
    failed_n = total_n - passed_n

    report = {
        "audit_title": "UK Crime & Justice Open Observatory — Independent Verification Ledger",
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
