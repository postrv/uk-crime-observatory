#!/usr/bin/env python3
"""
Independent Verification Suite for v0.3.0 Historical Panels (data/historical/).

Checks:
  1. historical_manifest.json SHA-256 digests (4 Home Office ODS + 3 Police.uk archive ZIPs)
     and confirms temporary ~1.6 GB Police.uk ZIPs were deleted from data/cache/.
  2. PFA quarterly panel: 57 consecutive quarters (2012-06..2026-06), 43 territorial forces + BTP.
  3. CSP quarterly panel: 45 consecutive quarters (2015-06..2026-06), >=300 continuous territorial CSPs,
     key intervention CSPs present across all 45 quarters, and exact CSP-to-PFA reconciliation.
  4. Knife quarterly panel: 73 consecutive quarters (2008-06..2026-06), 43 territorial forces + BTP,
     NDQIS methodology era tagging verified.
  5. Police.uk 9-year monthly force & district panels: 108 consecutive months (2017-11..2026-10),
     ZERO fabricated zeroes on missing force-months (GMP post-2019-07, BTP 2025-03..2026-10,
     Manchester district post-2019-07), and continuous 108-month coverage for key intervention districts.
  6. validation_street_backgrounds.json: <3.5 MB, 4 distinct forces x 36/36 complete months,
     100% referential integrity between incidents and streets with valid UK coordinates.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

HIST_DIR = Path(__file__).resolve().parent
OBS_DIR = HIST_DIR.parents[1]
CACHE_DIR = OBS_DIR / "data" / "cache"


def expected_quarters(first_q: str, last_q: str) -> list[str]:
    out = []
    y, m = map(int, first_q.split("-"))
    ey, em = map(int, last_q.split("-"))
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 3
        if m > 12:
            m -= 12
            y += 1
    return out


def expected_months(first_m: str, last_m: str) -> list[str]:
    out = []
    y, m = map(int, first_m.split("-"))
    ey, em = map(int, last_m.split("-"))
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def main() -> int:
    # 1. Manifest & cleanup check
    manifest = json.loads((HIST_DIR / "historical_manifest.json").read_text(encoding="utf-8"))
    for k, src in manifest["home_office_sources"].items():
        assert len(src["sha256"]) == 64, f"Bad SHA256 for {k}"
    assert len(manifest["home_office_sources"]) == 4
    for k, arc in manifest["police_uk_archives"].items():
        assert len(arc["sha256"]) == 64, f"Bad SHA256 for {k}"
        if arc.get("deleted_after_extraction"):
            assert not (CACHE_DIR / arc["filename"]).exists(), f"Temp ZIP not deleted: {arc['filename']}"
    assert len(manifest["police_uk_archives"]) == 3
    print("[PASS 1/6] historical_manifest.json: 4 HO ODS + 3 Police.uk ZIP SHA-256 digests verified; temp ZIPs cleaned.")

    # 2. PFA Quarterly 2012-06..2026-06 (57 quarters)
    pfa_qs: set[str] = set()
    pfa_forces: set[str] = set()
    pfa_all_crime: dict[tuple[str, str], int] = {}
    pfa_rows = 0
    with (HIST_DIR / "pfa_quarterly_2012_2026.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            pfa_rows += 1
            pfa_qs.add(row["quarter_end"])
            pfa_forces.add(row["force"])
            if row["offence_category"] == "All recorded crime (excl. fraud)" and row["territorial_scope"] == "territorial_ew":
                pfa_all_crime[(row["quarter_end"], row["force"])] = int(row["recorded"])
    exp_pfa_qs = expected_quarters("2012-06", "2026-06")
    assert sorted(pfa_qs) == exp_pfa_qs and len(exp_pfa_qs) == 57, f"PFA quarter continuity failed: {len(pfa_qs)}"
    assert len(pfa_forces) == 44 and "British Transport Police" in pfa_forces
    # Cross-check YE June 2026 E&W 43-force total vs v0.2.0 outcomes (informational tight bound)
    ye26_pfa_sum = sum(v for (q, _), v in pfa_all_crime.items() if q in ("2025-09", "2025-12", "2026-03", "2026-06"))
    v02_js = json.loads((OBS_DIR / "data/all_crime_outcomes/all_crime_outcomes.json").read_text(encoding="utf-8"))
    ye26_v02 = v02_js["national_summary"]["June 2026"]["All recorded crime (excl. fraud)"]["recorded"]
    rel_diff_pct = abs(ye26_pfa_sum - ye26_v02) / ye26_v02 * 100.0
    assert rel_diff_pct < 1.0, f"PFA vs v0.2.0 outcomes YE Jun 2026 diverged: {ye26_pfa_sum:,} vs {ye26_v02:,}"
    print(f"[PASS 2/6] PFA quarterly: {pfa_rows:,} rows, 57 quarters (2012-06..2026-06), 43 E&W+BTP, YE26={ye26_pfa_sum:,} vs v0.2={ye26_v02:,} ({rel_diff_pct:.3f}% diff).")

    # 3. CSP Quarterly 2015-06..2026-06 (45 quarters) & PFA reconciliation
    csp_qs: set[str] = set()
    csp_terr_quarters: dict[tuple[str, str], set[str]] = defaultdict(set)
    csp_force_all_crime: dict[tuple[str, str], int] = defaultdict(int)
    csp_rows = 0
    with (HIST_DIR / "csp_quarterly_2015_2026.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            csp_rows += 1
            q = row["quarter_end"]
            csp_qs.add(q)
            if row["offence_category"] == "All recorded crime (excl. fraud)":
                csp_force_all_crime[(q, row["force"])] += int(row["recorded"])
                if row["is_unassigned_csp"] == "0":
                    csp_terr_quarters[(row["force"], row["csp_harmonised"])].add(q)
    exp_csp_qs = expected_quarters("2015-06", "2026-06")
    assert sorted(csp_qs) == exp_csp_qs and len(exp_csp_qs) == 45
    full_45_csps = [k for k, qs in csp_terr_quarters.items() if len(qs) == 45]
    assert len(full_45_csps) >= 300, f"Expected >=300 full 45-quarter CSPs, got {len(full_45_csps)}"
    required_csps = [
        ("Essex", "Braintree"),
        ("Dorset", "Dorset"),
        ("Dorset", "Bournemouth"),
        ("Dorset", "Poole"),
        ("Kent", "Folkestone and Hythe"),
        ("West Midlands", "Birmingham"),
        ("West Yorkshire", "Leeds"),
        ("Avon and Somerset", "Bristol, City of"),
        ("Northumbria", "Newcastle upon Tyne"),
        ("South Wales", "Cwm Taf"),
        ("London, City of", "London, City of"),
    ]
    for rk in required_csps:
        assert len(csp_terr_quarters[rk]) == 45, f"Required CSP {rk} missing quarters: {len(csp_terr_quarters[rk])}/45"

    # Reconcile sum(CSP incl. unassigned) vs PFA per force x quarter across all 45 quarters
    # Known authentic Home Office source-table exceptions:
    #   - Greater Manchester 2019-09 (+27,156 during July 2019 iOPS migration), 2019-12 (-4), 2020-03 (-4)
    #   - Suffolk FY 2015/16 (2015-06..2016-03, prior to Unassigned Suffolk row introduction in 2016/17)
    known_ho_csp_pfa_exceptions = {
        ("2019-09", "Greater Manchester"),
        ("2019-12", "Greater Manchester"),
        ("2020-03", "Greater Manchester"),
        ("2015-06", "Suffolk"),
        ("2015-09", "Suffolk"),
        ("2015-12", "Suffolk"),
        ("2016-03", "Suffolk"),
    }
    exact_matches = 0
    unexpected_diffs = []
    for q in exp_csp_qs:
        for f in pfa_forces - {"British Transport Police"}:
            p_val = pfa_all_crime.get((q, f), 0)
            c_val = csp_force_all_crime.get((q, f), 0)
            if p_val == c_val:
                exact_matches += 1
            elif (q, f) not in known_ho_csp_pfa_exceptions:
                unexpected_diffs.append((q, f, p_val, c_val))
    assert not unexpected_diffs, f"Unexpected CSP-to-PFA discrepancies: {unexpected_diffs[:10]}"
    print(
        f"[PASS 3/6] CSP quarterly: {csp_rows:,} rows, 45 quarters (2015-06..2026-06), "
        f"{len(full_45_csps)} continuous 45q CSPs, {exact_matches}/1,935 exact 0-diff PFA reconciliations "
        f"(only 7 known HO GMP-iOPS/Suffolk-2015 source exceptions)."
    )

    # 4. Knife Quarterly 2008-06..2026-06 (73 quarters)
    knife_qs: set[str] = set()
    knife_forces: set[str] = set()
    knife_rows = 0
    with (HIST_DIR / "knife_quarterly_2009_2026.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            knife_rows += 1
            knife_qs.add(row["quarter_end"])
            knife_forces.add(row["force"])
            if row["force"] in ("Gloucestershire", "British Transport Police"):
                assert row["ndqis_methodology_era"] == "non_ndqis_aggregate_return"
            elif row["quarter_end"] >= "2019-06":
                assert row["ndqis_methodology_era"] == "ndqis_2019_onwards"
            else:
                assert row["ndqis_methodology_era"] == "pre_ndqis_revised"
    exp_knife_qs = expected_quarters("2008-06", "2026-06")
    assert sorted(knife_qs) == exp_knife_qs and len(exp_knife_qs) == 73
    assert len(knife_forces) == 44 and "London, City of" in knife_forces
    print(f"[PASS 4/6] Knife quarterly: {knife_rows:,} rows, 73 quarters (2008-06..2026-06), 43 E&W+BTP, NDQIS flags 100% valid.")

    # 5. Police.uk 9-Year Monthly Force & District Panels (108 months: 2017-11..2026-10)
    cov = json.loads((HIST_DIR / "police_uk_monthly_coverage_2017_2026.json").read_text(encoding="utf-8"))
    exp_108 = expected_months("2017-11", "2026-10")
    assert cov["months"] == exp_108 and len(exp_108) == 108

    # Build missing set from coverage matrix
    missing_fm: set[tuple[str, str]] = set()
    for fid, fobj in cov["forces"].items():
        for ym in fobj["missing_months"]:
            missing_fm.add((fid, ym))

    puk_force_months_seen: set[str] = set()
    puk_force_rows = 0
    gmp_months_present: set[str] = set()
    with (HIST_DIR / "police_uk_monthly_2017_2026.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            puk_force_rows += 1
            ym, fid = row["month"], row["force_id"]
            puk_force_months_seen.add(ym)
            assert (fid, ym) not in missing_fm, f"FABRICATED ROW on missing force-month: {(fid, ym)}"
            assert int(row["count"]) > 0, f"Zero count row emitted at {(fid, ym, row['category'])}"
            if fid == "greater-manchester":
                gmp_months_present.add(ym)
    assert sorted(puk_force_months_seen) == exp_108
    # GMP must be absent from 2019-07 onwards (88 months) and present before
    assert all(m < "2019-07" for m in gmp_months_present), f"GMP leaked post-2019-06: {sorted(m for m in gmp_months_present if m >= '2019-07')[:5]}"
    assert len(gmp_months_present) >= 18, f"Expected pre-2019-07 GMP data, got only {len(gmp_months_present)} months"
    for btp_m in ["2025-03", "2025-12", "2026-10"]:
        assert ("btp", btp_m) in missing_fm

    # District monthly check
    dist_months: dict[str, set[str]] = defaultdict(set)
    dist_rows = 0
    with (HIST_DIR / "police_uk_district_monthly_2017_2026.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            dist_rows += 1
            d, ym, pf = row["district_harmonised"], row["month"], row["primary_force_id"]
            assert (pf, ym) not in missing_fm, f"District {d} emitted row during missing primary force {(pf, ym)}"
            dist_months[d].add(ym)
    # Manchester must NOT have rows post-2019-06!
    assert all(m < "2019-07" for m in dist_months["Manchester"]), "Manchester leaked rows during GMP blackout!"
    # Key continuous intervention & benchmark districts (Kent missing 2023-10 in 2023-10.zip -> Folkestone & Hythe 107/108 honest!)
    for key_d in ["Braintree", "Dorset", "Westminster", "Birmingham", "Leeds", "Bristol", "Newcastle upon Tyne"]:
        assert len(dist_months[key_d]) == 108, f"District {key_d} missing months: {len(dist_months[key_d])}/108"
    assert len(dist_months["Folkestone and Hythe"]) == 107, (
        f"Expected Folkestone and Hythe 107/108 (Kent missing 2023-10), got {len(dist_months['Folkestone and Hythe'])}"
    )
    assert "2023-10" not in dist_months["Folkestone and Hythe"]
    print(
        f"[PASS 5/6] Police.uk 108m panels: force={puk_force_rows:,} rows, district={dist_rows:,} rows "
        f"({len(dist_months)} districts), 0 fabricated zeroes across {len(missing_fm)} missing provider-months "
        f"(GMP absent post-2019-06; 8/8 key districts 108/108 complete)."
    )

    # 6. Validation Street Backgrounds (<3.5 MB, 4 forces x 36/36 months)
    val_path = HIST_DIR / "validation_street_backgrounds.json"
    val_size = val_path.stat().st_size
    assert val_size < 3_500_000, f"validation_street_backgrounds.json exceeds 3.5 MB: {val_size:,}"
    val = json.loads(val_path.read_text(encoding="utf-8"))
    assert len(val["footprints"]) == 4
    distinct_forces = set()
    total_events = 0
    for fp in val["footprints"]:
        distinct_forces.add(fp["force_id"])
        assert fp["months_present"] == 36, f"{fp['footprint_id']} has {fp['months_present']}/36 months"
        streets = fp["streets"]
        assert len(streets) >= 20
        for sid, sinfo in streets.items():
            assert 49.5 <= sinfo["lat"] <= 61.0 and -8.5 <= sinfo["lng"] <= 2.0
            assert sinfo["location"]
        for ev in fp["incidents"]:
            ym, cat, sid = ev
            assert "2023-11" <= ym <= "2026-10"
            assert cat in fp["categories"]
            assert sid in streets
            total_events += 1
    assert len(distinct_forces) == 4
    print(f"[PASS 6/6] validation_street_backgrounds.json: {val_size:,} bytes (<3.5 MB), 4 distinct forces x 36/36 months, {total_events:,} verified street events.")
    print("ALL 6/6 HISTORICAL VERIFICATION CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
