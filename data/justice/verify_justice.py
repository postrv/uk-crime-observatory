#!/usr/bin/env python3
"""
Standalone Audit & Integrity Verifier for UK Crime & Justice Open Observatory
v0.9.0 Justice Datasets (`data/justice/*`) and Coarse UK Town Centroids (`data/uk_town_centroids.json`).

Exit code 0 = ALL CHECKS PASS; non-zero = FAILURE with exact diagnostics.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

JUSTICE_DIR = Path(__file__).resolve().parent
BASE_DIR = JUSTICE_DIR.parents[1]
MANIFEST_PATH = JUSTICE_DIR / "justice_manifest.json"
CANON_OUTCOMES_CSV = BASE_DIR / "data" / "all_crime_outcomes" / "all_crime_outcomes.csv"
MACRO_JSON = BASE_DIR / "data" / "uk_macro_context.json"
CENTROIDS_JSON = BASE_DIR / "data" / "uk_town_centroids.json"
APPEALS_JSON = BASE_DIR / "site" / "data" / "appeals.json"

FORBIDDEN_URL_TOKENS = (
    "vertexaisearch",
    "grounding-api-redirect",
    "google.com/url",
    "googleusercontent.com/search",
    "bing.com/ck/a",
)

BAD_CELL_STRINGS = {"nan", "none", "null", "[..]", "[no data]", "[x]", "[z]", "[c]"}

FORBIDDEN_FNO_NATIONALITY_TOKENS = (
    "albania",
    "romania",
    "poland",
    "lithuania",
    "bulgaria",
    "portugal",
    "brazil",
    "india",
    "vietnam",
    "iraq",
    "afghanistan",
    "pakistan",
    "nigeria",
    "jamaica",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_canonical_forces() -> set[str]:
    forces: set[str] = set()
    with CANON_OUTCOMES_CSV.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("force"):
                forces.add(row["force"].strip())
    return forces


def norm_place_key(name: str) -> str:
    s = name.replace("\u2019", "'").replace("\u2018", "'").strip().lower()
    return " ".join(re.sub(r"[^a-z0-9'\s-]", " ", s).split())


def run_verification() -> list[str]:
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    check(MANIFEST_PATH.exists(), f"Missing manifest: {MANIFEST_PATH}")
    if not MANIFEST_PATH.exists():
        return errors

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    macro = json.loads(MACRO_JSON.read_text(encoding="utf-8"))["benchmarks"]
    canon_forces = load_canonical_forces()
    check(len(canon_forces) == 43, f"Expected 43 canonical E&W forces, got {len(canon_forces)}")

    # 1. Verify manifest integrity, SHA-256 digests, row counts, and zero redirect URLs
    manifest_text = MANIFEST_PATH.read_text(encoding="utf-8").lower()
    for tok in FORBIDDEN_URL_TOKENS:
        check(tok not in manifest_text, f"Forbidden search-redirect token {tok!r} in justice_manifest.json")

    sources = manifest.get("raw_sources", {})
    inputs = [row for row in sources.values() if "download_url" in row]
    estate = sources.get("hmpps_weekly_estate_2026", {})
    weekly = estate.get("sample_bulletins", [])
    check(len(inputs) == 17, "Expected 17 source tables")
    check(len(weekly) == estate.get("bulletins_ingested") == 47, "Incomplete weekly bulletin archive")
    records = inputs + weekly
    urls = {r.get("download_url", r.get("url")) for r in records}
    check(len(urls) == 64 and None not in urls, "Expected 64 distinct justice input URLs")
    for item in records:
        check(bool(re.fullmatch(r"[a-f0-9]{64}", item.get("sha256", ""))), "Invalid source digest")
        check(item.get("http_status", item.get("http_verified_status")) == 200, "Source not verified at acquisition")

    for ds_name, ds in manifest.get("datasets", {}).items():
        check(bool(ds.get("unit_boundary_warning")), f"Missing unit_boundary_warning on dataset {ds_name}")
        for out_key, meta in ds.get("outputs", {}).items():
            p = BASE_DIR / meta["path"]
            check(p.exists() and p.stat().st_size > 0, f"Missing/empty output: {meta['path']}")
            if not p.exists():
                continue
            check(sha256_file(p) == meta["sha256"], f"SHA-256 mismatch on {meta['path']}")
            if p.suffix == ".csv":
                rows = load_csv(p)
                check(len(rows) == meta["rows"] and len(rows) > 0, f"Row count mismatch on {meta['path']}: {len(rows)} vs {meta['rows']}")
                for idx, row in enumerate(rows):
                    for col, val in row.items():
                        if val is not None and val.strip().lower() in BAD_CELL_STRINGS:
                            errors.append(f"Corrupt/suppressed literal {val!r} in {p.name} row {idx} col {col}")
                            break
                    if len(errors) > 40:
                        break

    # 2. ONS CSS checks
    css_pfa = load_csv(JUSTICE_DIR / "ons_css_pfa.csv")
    css_forces = {r["force"] for r in css_pfa if r["geography_type"] == "pfa"}
    check(css_forces == canon_forces, f"ONS CSS PFA mismatch vs canonical 43 forces: {css_forces ^ canon_forces}")
    ew_2425 = [
        r for r in css_pfa
        if r["geography_type"] == "national" and r["offence_group"] == "Total recorded crime" and r["financial_year"] == "2024-25"
    ]
    check(len(ew_2425) == 1, "Missing E&W 2024-25 Total recorded crime row in ons_css_pfa.csv")
    if ew_2425:
        check(abs(float(ew_2425[0]["css_score"]) - 16.294) < 0.02, f"Unexpected E&W 2024-25 CSS: {ew_2425[0]['css_score']}")
    city_rows = [r for r in css_pfa if r["force"] == "London, City of"]
    check(all("non_resident_daytime_denominator_distortion" in r["caveat_flag"] for r in city_rows), "City of London missing denominator caveat in ons_css_pfa.csv")

    css_weights = load_csv(JUSTICE_DIR / "ons_css_weights.csv")
    check(len(css_weights) >= 1500, f"Too few ONS CSS weights rows: {len(css_weights)}")
    homicide_w = [float(r["css_weight"]) for r in css_weights if "murder of persons aged 1 year" in r["offence_name"].lower()]
    check(bool(homicide_w) and abs(homicide_w[0] - 7831.78) < 1.0, f"Unexpected Homicide CSS weight: {homicide_w}")

    # 3. MoJ CCSQ checks
    moj_q = load_csv(JUSTICE_DIR / "moj_crown_court_quarterly.csv")
    check(len(moj_q) >= 43, f"Expected >=43 quarterly MoJ rows (2016-Q1..2026-Q3), got {len(moj_q)}")
    q3_26 = [r for r in moj_q if r["period"] == "2026-Q3"]
    check(len(q3_26) == 1, "Missing 2026-Q3 in moj_crown_court_quarterly.csv")
    if q3_26:
        r = q3_26[0]
        check(int(r["open_cases_all"]) == 83055, f"MoJ Q3 2026 open cases mismatch: {r['open_cases_all']}")
        check(int(r["receipts_all"]) == 31393, f"MoJ Q3 2026 receipts mismatch: {r['receipts_all']}")
        check(int(r["disposals_all"]) == 29224, f"MoJ Q3 2026 disposals mismatch: {r['disposals_all']}")
        check(abs(float(r["trials_effective_pct"]) - 44.66) < 0.05, f"MoJ Q3 2026 effective trials % mismatch: {r['trials_effective_pct']}")
        check(abs(float(r["median_days_offence_to_completion"]) - 377.0) < 0.5, f"MoJ Q3 2026 timeliness median mismatch: {r['median_days_offence_to_completion']}")
        check(abs(float(r["open_caseload_median_days"]) - 195.0) < 0.5, f"MoJ Q3 2026 open median age mismatch: {r['open_caseload_median_days']}")

    moj_areas = load_csv(JUSTICE_DIR / "moj_court_areas.csv")
    q3_reg_sum = sum(int(r["open_cases"]) for r in moj_areas if r["period"] == "2026-Q3" and r["breakdown_type"] == "hmcts_region")
    check(q3_reg_sum == 83055, f"moj_court_areas.csv 2026-Q3 region sum mismatch: {q3_reg_sum} != 83055")

    # Rows for adult and child rape sit within the sexual offences total.
    # Reconcile each partition independently for every available snapshot.
    for n in moj_q:
        period = n["period"]
        related = [r for r in moj_areas if r["period"] == period and not r["included_in_offence_group"]]
        for grouping in {r["breakdown_type"] for r in related}:
            for field in ("receipts", "disposals", "open_cases"):
                total = sum(int(r[field]) for r in related if r["breakdown_type"] == grouping)
                check(total == int(n[field + "_all"]), f"MoJ {period} {grouping} {field} mismatch")

    # 4. CPS checks
    cps_q = load_csv(JUSTICE_DIR / "cps_area_quarterly.csv")
    cps_macro = macro["england_wales_cps_quarterly"]["metrics"]
    cps_sq = [r for r in cps_q if r["metric_window"] == "single_quarter_national" and r["cps_quarter"] == "2026/27-Q1"]
    check(len(cps_sq) == 1, "Missing 2026/27-Q1 single_quarter_national row in cps_area_quarterly.csv")
    if cps_sq:
        r = cps_sq[0]
        check(int(r["total_prosecutions"]) == cps_macro["completed_prosecutions"], f"CPS Q1 26-27 prosecutions mismatch: {r['total_prosecutions']}")
        check(int(r["convictions"]) == cps_macro["convictions"], f"CPS Q1 26-27 convictions mismatch: {r['convictions']}")
        check(int(r["victim_attrition_stops"]) == cps_macro["prosecutions_stopped_victim_attrition"], f"CPS victim attrition mismatch: {r['victim_attrition_stops']}")
        check(int(r["live_crown_court_caseload"]) == cps_macro["live_caseload_crown_court"], f"CPS live CC caseload mismatch: {r['live_crown_court_caseload']}")
        check(abs(float(r["conviction_rate_pct"]) - cps_macro["conviction_rate_pct"]) < 0.1, f"CPS conviction rate mismatch: {r['conviction_rate_pct']}")

    cps_pfa = load_csv(JUSTICE_DIR / "cps_pfa_latest.csv")
    for row in cps_q + cps_pfa:
        if row["legal_decisions"]:
            # Some source tables round percentages to one decimal place.
            expected = 100 * int(row["charged"]) / int(row["legal_decisions"])
            check(abs(float(row["charge_rate_pct"]) - expected) <= 0.051, "CPS charge rate denominator mismatch")
        if row["total_prosecutions"]:
            completions = int(row["total_prosecutions"])
            check(int(row["convictions"]) + int(row["non_convictions"]) == completions, "CPS completions mismatch")
            expected = 100 * int(row["convictions"]) / completions
            check(abs(float(row["conviction_rate_pct"]) - expected) <= 0.051, "CPS conviction rate denominator mismatch")
    cps_ew43 = {r["force"] for r in cps_pfa if r["is_territorial_ew43"] == "true"}
    check(cps_ew43 == canon_forces, f"CPS PFA mismatch vs canonical 43 forces: {cps_ew43 ^ canon_forces}")

    cps_map = json.loads((JUSTICE_DIR / "pfa_to_cps_area_map.json").read_text(encoding="utf-8"))
    check(set(cps_map["pfa_to_cps_area"].keys()) == canon_forces, "pfa_to_cps_area_map.json does not match exact 43 E&W forces")
    check(cps_map["cps_areas_count"] == 14, f"Expected 14 CPS Areas, got {cps_map['cps_areas_count']}")
    check(set(cps_map["pfa_to_cps_area"]["Metropolitan Police"]["cps_areas"]) == {"London North", "London South"}, "Metropolitan Police must map to both London North and London South")

    # 5. Home Office POCA checks (reconcile against uk_macro_context.json)
    poca = load_csv(JUSTICE_DIR / "poca_asset_recovery.csv")
    poca_macro = macro["ew_ni_home_office_poca_asset_recovery"]["metrics"]
    poca_2526 = {
        r["metric"]: float(r["value_gbp_millions"])
        for r in poca
        if r["record_type"] == "national_pipeline"
        and r["financial_year"] == "2025-26"
        and r["jurisdiction"] == "England, Wales and Northern Ireland"
    }
    poca_checks = [
        ("total_proceeds_recovered_nominal", poca_macro["total_proceeds_recovered_gbp_m"]),
        ("confiscation_order_receipts", poca_macro["confiscation_order_receipts_gbp_m"]),
        ("forfeiture_order_receipts_total", poca_macro["forfeiture_order_receipts_gbp_m"]),
        ("bank_afo_forfeiture_receipts", poca_macro["bank_account_forfeiture_receipts_gbp_m"]),
        ("civil_recovery_order_receipts", poca_macro["civil_recovery_order_receipts_gbp_m"]),
        ("confiscation_orders_imposed", poca_macro["confiscation_orders_imposed_gbp_m"]),
        ("restraint_orders_granted", poca_macro["restraint_orders_granted_gbp_m"]),
        ("forfeiture_seizures_and_afo_freezes_total", poca_macro["seized_or_frozen_forfeiture_powers_gbp_m"]),
        ("total_assets_denied_restraint_plus_seizures", poca_macro["total_assets_denied_frozen_restrained_gbp_m"]),
        ("victim_compensation_paid", poca_macro["victim_compensation_from_confiscation_gbp_m"]),
        ("aris_allocations_total", poca_macro["aris_distributed_to_agencies_gbp_m"]),
    ]
    for metric_k, expected_m in poca_checks:
        got = poca_2526.get(metric_k)
        check(got is not None and abs(got - expected_m) < 0.06, f"POCA FY25-26 {metric_k} mismatch: got {got}, expected {expected_m}")
    # Exact additive identity INSIDE Stage 3 cash_recovered only
    if all(k in poca_2526 for k in ("confiscation_order_receipts", "forfeiture_order_receipts_total", "civil_recovery_order_receipts", "total_proceeds_recovered_nominal")):
        comp_sum = poca_2526["confiscation_order_receipts"] + poca_2526["forfeiture_order_receipts_total"] + poca_2526["civil_recovery_order_receipts"]
        check(abs(comp_sum - poca_2526["total_proceeds_recovered_nominal"]) < 0.02, f"POCA Stage-3 receipts sum mismatch: {comp_sum:.4f} vs {poca_2526['total_proceeds_recovered_nominal']:.4f}")
    check(all(bool(r["non_additive_warning"]) for r in poca), "Missing non_additive_warning on POCA rows")

    # 6. Home Office FNO Returns checks (strictly aggregate, zero nationality profiling)
    fno = load_csv(JUSTICE_DIR / "fno_returns_quarterly.csv")
    fno_raw_text = (JUSTICE_DIR / "fno_returns_quarterly.csv").read_text(encoding="utf-8").lower()
    for nat in FORBIDDEN_FNO_NATIONALITY_TOKENS:
        check(nat not in fno_raw_text, f"Nationality token {nat!r} must NOT appear in aggregate fno_returns_quarterly.csv")
    check(all(bool(r["missing_denominator_note"]) for r in fno), "Missing missing_denominator_note in fno_returns_quarterly.csv")

    fno_macro = macro["uk_home_office_fno_returns"]["metrics"]
    fno_q_map = {r["period"]: r for r in fno if r["table_section"] == "quarterly_aggregate"}
    ye_qs = ("2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3")
    ye_fno_sum = sum(int(fno_q_map[q]["fno_returns_count"]) for q in ye_qs if q in fno_q_map)
    check(ye_fno_sum == fno_macro["fno_returns_total"], f"FNO YE Sep 2026 quarterly sum mismatch: {ye_fno_sum} != {fno_macro['fno_returns_total']}")
    ye_enf_sum = sum(int(fno_q_map[q]["uk_all_enforced_returns"]) for q in ye_qs if q in fno_q_map)
    ye_vol_sum = sum(int(fno_q_map[q]["uk_all_voluntary_returns"]) for q in ye_qs if q in fno_q_map)
    ye_port_sum = sum(int(fno_q_map[q]["uk_all_port_returns"]) for q in ye_qs if q in fno_q_map)
    check(ye_enf_sum == fno_macro["all_enforced_returns"], f"UK all enforced YE Sep 2026 mismatch: {ye_enf_sum} != {fno_macro['all_enforced_returns']}")
    check(ye_vol_sum == fno_macro["all_voluntary_returns"], f"UK all voluntary YE Sep 2026 mismatch: {ye_vol_sum} != {fno_macro['all_voluntary_returns']}")
    check(ye_port_sum == fno_macro["port_refusal_returns"], f"UK port refusal YE Sep 2026 mismatch: {ye_port_sum} != {fno_macro['port_refusal_returns']}")

    ret02d_tot = [r for r in fno if r["table_section"] == "offence_x_sentence_band" and r["offence_group"] == "Total" and r["sentence_length_band"] == "Total"]
    check(len(ret02d_tot) == 1 and int(ret02d_tot[0]["fno_returns_count"]) == 5962, f"Ret_02d total mismatch: {ret02d_tot}")

    # 7. HMPPS Prison Capacity & MoJ OMSQ checks
    prison = load_csv(JUSTICE_DIR / "hmpps_prison_capacity.csv")
    hmpps_macro = macro["england_wales_hmpps_prison_capacity"]["metrics"]
    wk_rows = [r for r in prison if r["series_granularity"] == "weekly_hmpps_estate"]
    mo_rows = [r for r in prison if r["series_granularity"] == "monthly_omsq_custody_split"]
    check(len(wk_rows) >= 47, f"Expected >=47 weekly HMPPS rows, got {len(wk_rows)}")
    check(len(mo_rows) >= 130, f"Expected >=130 monthly OMSQ rows (2015-2026), got {len(mo_rows)}")
    dec21 = [r for r in wk_rows if r["snapshot_date"] == "2026-12-21"]
    check(len(dec21) == 1, "Missing 2026-12-21 weekly HMPPS row")
    if dec21:
        d = dec21[0]
        check(int(d["total_population"]) == hmpps_macro["total_population"], f"HMPPS 21 Dec 2026 pop mismatch: {d['total_population']}")
        check(int(d["usable_operational_capacity"]) == hmpps_macro["usable_operational_capacity"], f"HMPPS 21 Dec 2026 cap mismatch: {d['usable_operational_capacity']}")
        check(int(d["headroom_places"]) == hmpps_macro["headroom_places"], f"HMPPS 21 Dec 2026 headroom mismatch: {d['headroom_places']}")
        check(int(d["hdc_caseload"]) == hmpps_macro["home_detention_curfew_caseload"], f"HMPPS 21 Dec 2026 HDC mismatch: {d['hdc_caseload']}")
        check(abs(float(d["occupancy_pct"]) - hmpps_macro["occupancy_pct_of_usable_capacity"]) < 0.05, f"HMPPS occupancy mismatch: {d['occupancy_pct']}")
    for r in wk_rows:
        check(int(r["usable_operational_capacity"]) - int(r["total_population"]) == int(r["headroom_places"]),
              f"Weekly estate headroom mismatch on {r['snapshot_date']}")
    for r in mo_rows:
        tot = int(r["total_population"])
        parts = int(r["remand_population"]) + int(r["sentenced_population"]) + int(r["non_criminal_population"])
        check(tot == parts, f"OMSQ custody split mismatch on {r['snapshot_date']}: {tot} != {parts}")

    # 8. Coarse UK Town Centroids checks
    check(CENTROIDS_JSON.exists(), f"Missing {CENTROIDS_JSON}")
    if CENTROIDS_JSON.exists():
        sz = CENTROIDS_JSON.stat().st_size
        check(sz < 80_000, f"uk_town_centroids.json too large: {sz:,} B (>= 80,000 B)")
        cd = json.loads(CENTROIDS_JSON.read_text(encoding="utf-8"))
        towns = cd.get("towns", {})
        aliases = cd.get("aliases", {})
        check(len(towns) >= 300, f"Expected >=300 UK towns, got {len(towns)}")
        nations = {t["nation"] for t in towns.values()}
        check(nations == {"England", "Wales", "Scotland", "Northern Ireland"}, f"Missing UK nations in centroids: {nations}")
        for k, t in towns.items():
            check(round(t["lat"], 2) == t["lat"] and round(t["lng"], 2) == t["lng"], f"Non-2dp coordinate in {k}: {t['lat']}, {t['lng']}")
            check(49.0 <= t["lat"] <= 61.0 and -8.5 <= t["lng"] <= 2.0, f"Out-of-UK bounds for {k}: {t['lat']}, {t['lng']}")
        appeals = json.loads(APPEALS_JSON.read_text(encoding="utf-8"))["items"]
        unique_places = sorted({it["place"].strip() for it in appeals if it.get("place")})
        missing = [p for p in unique_places if aliases.get(norm_place_key(p), norm_place_key(p)) not in towns]
        check(not missing, f"Unresolved appeals.json places in uk_town_centroids.json: {missing}")

    return errors


def main() -> int:
    errs = run_verification()
    if errs:
        print(f"FAIL ({len(errs)} error(s)):")
        for e in errs:
            print(f"  - {e}")
        return 1
    print("PASS: 64 source records, justice output hashes, accounting checks and town coverage against the bundled appeals fixture.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
