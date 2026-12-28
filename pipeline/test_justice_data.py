#!/usr/bin/env python3
"""
Unit & Reconciliation Tests for v0.9.0 Justice Observatory Datasets & Coarse UK Town Centroids.

Discovered automatically by:
  python3 -m unittest discover -s pipeline -p 'test_*.py'
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
JUSTICE_DIR = BASE_DIR / "data" / "justice"
if str(JUSTICE_DIR) not in sys.path:
    sys.path.insert(0, str(JUSTICE_DIR))

import verify_justice  # noqa: E402


class TestJusticeObservatoryData(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((JUSTICE_DIR / "justice_manifest.json").read_text(encoding="utf-8"))
        cls.macro = json.loads((BASE_DIR / "data" / "uk_macro_context.json").read_text(encoding="utf-8"))["benchmarks"]
        cls.canon_forces = verify_justice.load_canonical_forces()

    def test_01_full_verifier_passes_zero_errors(self) -> None:
        errors = verify_justice.run_verification()
        self.assertEqual(errors, [], f"verify_justice.py reported errors: {errors}")

    def test_02_manifest_covers_all_six_official_datasets(self) -> None:
        expected = {
            "ons_crime_severity_score",
            "moj_crown_court_ccsq",
            "cps_quarterly_data_summary",
            "home_office_poca_asset_recovery",
            "home_office_fno_returns",
            "hmpps_prison_capacity_and_omsq",
        }
        self.assertEqual(set(self.manifest["datasets"].keys()), expected)
        for name, ds in self.manifest["datasets"].items():
            self.assertTrue(ds.get("unit_boundary_warning"), f"Missing unit_boundary_warning on {name}")
            self.assertTrue(ds.get("statistical_unit"), f"Missing statistical_unit on {name}")
            self.assertTrue(ds.get("denominator"), f"Missing denominator on {name}")

    def test_03_ons_css_force_alignment_and_caveats(self) -> None:
        rows = verify_justice.load_csv(JUSTICE_DIR / "ons_css_pfa.csv")
        pfa_forces = {r["force"] for r in rows if r["geography_type"] == "pfa"}
        self.assertEqual(pfa_forces, self.canon_forces)
        fys = sorted({r["financial_year"] for r in rows})
        self.assertEqual(fys[0], "2002-03")
        self.assertEqual(fys[-1], "2024-25")
        self.assertEqual(len(fys), 23)
        # City of London denominator caveat present on every row
        city_rows = [r for r in rows if r["force"] == "London, City of"]
        self.assertGreater(len(city_rows), 100)
        self.assertTrue(all("non_resident_daytime_denominator_distortion" in r["caveat_flag"] for r in city_rows))

    def test_04_moj_crown_court_backlog_and_area_reconciliation(self) -> None:
        q_rows = verify_justice.load_csv(JUSTICE_DIR / "moj_crown_court_quarterly.csv")
        by_p = {r["period"]: r for r in q_rows}
        self.assertIn("2016-Q1", by_p)
        self.assertIn("2026-Q3", by_p)
        q3 = by_p["2026-Q3"]
        self.assertEqual(int(q3["open_cases_all"]), 83055)
        self.assertEqual(int(q3["receipts_all"]), 31393)
        self.assertEqual(int(q3["disposals_all"]), 29224)
        self.assertAlmostEqual(float(q3["trials_effective_pct"]), 44.66, places=1)
        # Sum of regional open cases in moj_court_areas.csv must equal national Table_C1 total
        a_rows = verify_justice.load_csv(JUSTICE_DIR / "moj_court_areas.csv")
        reg_sum = sum(int(r["open_cases"]) for r in a_rows if r["period"] == "2026-Q3" and r["breakdown_type"] == "hmcts_region")
        self.assertEqual(reg_sum, 83055)
        lcjb_sum = sum(int(r["open_cases"]) for r in a_rows if r["period"] == "2026-Q3" and r["breakdown_type"] == "lcjb_area")
        self.assertEqual(lcjb_sum, 83055)

    def test_05_cps_quarterly_reconciliation_and_43_to_14_crosswalk(self) -> None:
        cps_q = verify_justice.load_csv(JUSTICE_DIR / "cps_area_quarterly.csv")
        sq = [r for r in cps_q if r["metric_window"] == "single_quarter_national" and r["cps_quarter"] == "2026/27-Q1"]
        self.assertEqual(len(sq), 1)
        self.assertEqual(int(sq[0]["total_prosecutions"]), 119611)
        self.assertEqual(int(sq[0]["convictions"]), 97170)
        self.assertEqual(int(sq[0]["victim_attrition_stops"]), 3323)
        self.assertEqual(int(sq[0]["live_crown_court_caseload"]), 92571)
        # Check 6 consecutive rolling-4q Area snapshots exist
        rolling_qs = sorted({r["cps_quarter"] for r in cps_q if r["metric_window"].startswith("rolling_4q")})
        self.assertEqual(len(rolling_qs), 6)
        # Crosswalk covers exact 43 territorial E&W forces -> 14 CPS Areas
        xwalk = json.loads((JUSTICE_DIR / "pfa_to_cps_area_map.json").read_text(encoding="utf-8"))
        self.assertEqual(set(xwalk["pfa_to_cps_area"].keys()), self.canon_forces)
        self.assertEqual(len(xwalk["cps_area_to_pfas"]), 14)

    def test_06_poca_non_additive_pipeline_reconciliation(self) -> None:
        rows = verify_justice.load_csv(JUSTICE_DIR / "poca_asset_recovery.csv")
        m25 = {
            r["metric"]: float(r["value_gbp_millions"])
            for r in rows
            if r["record_type"] == "national_pipeline"
            and r["financial_year"] == "2025-26"
            and r["jurisdiction"] == "England, Wales and Northern Ireland"
        }
        # Exact reconciliation with Home Office FY 2025-26 release & uk_macro_context.json
        self.assertAlmostEqual(m25["total_proceeds_recovered_nominal"], 345.2948, places=2)
        self.assertAlmostEqual(
            m25["confiscation_order_receipts"] + m25["forfeiture_order_receipts_total"] + m25["civil_recovery_order_receipts"],
            m25["total_proceeds_recovered_nominal"],
            places=2,
        )
        self.assertAlmostEqual(m25["total_assets_denied_restraint_plus_seizures"], 1053.3694, places=2)
        self.assertAlmostEqual(m25["confiscation_orders_imposed"], 367.2909, places=2)
        self.assertAlmostEqual(m25["aris_allocations_total"], 129.6187, places=2)
        # Confirm ARIS agency rows cover all 43 E&W territorial police forces (normalised) + ROCUs
        aris_pf = {r["agency"] for r in rows if r["record_type"] == "aris_agency" and r["sector"] == "Local Police"}
        self.assertTrue(self.canon_forces.issubset(aris_pf), f"Missing E&W forces in POCA ARIS: {self.canon_forces - aris_pf}")
        aris_rocu = {r["agency"] for r in rows if r["record_type"] == "aris_agency" and r["sector"] == "Regional Police"}
        self.assertGreaterEqual(len(aris_rocu), 8)

    def test_07_fno_returns_aggregate_only_and_zero_nationality_profiling(self) -> None:
        rows = verify_justice.load_csv(JUSTICE_DIR / "fno_returns_quarterly.csv")
        q_rows = [r for r in rows if r["table_section"] == "quarterly_aggregate"]
        self.assertGreaterEqual(len(q_rows), 67)
        q_map = {r["period"]: int(r["fno_returns_count"]) for r in q_rows}
        self.assertEqual(q_map["2025-Q4"] + q_map["2026-Q1"] + q_map["2026-Q2"] + q_map["2026-Q3"], 5995)
        raw_low = (JUSTICE_DIR / "fno_returns_quarterly.csv").read_text(encoding="utf-8").lower()
        for tok in verify_justice.FORBIDDEN_FNO_NATIONALITY_TOKENS:
            self.assertNotIn(tok, raw_low)

    def test_08_hmpps_weekly_headroom_and_omsq_custody_split(self) -> None:
        rows = verify_justice.load_csv(JUSTICE_DIR / "hmpps_prison_capacity.csv")
        wk = {r["snapshot_date"]: r for r in rows if r["series_granularity"] == "weekly_hmpps_estate"}
        mo = {r["snapshot_date"]: r for r in rows if r["series_granularity"] == "monthly_omsq_custody_split"}
        self.assertGreaterEqual(len(wk), 47)
        self.assertGreaterEqual(len(mo), 130)
        d21 = wk["2026-12-21"]
        self.assertEqual(int(d21["total_population"]), 86160)
        self.assertEqual(int(d21["usable_operational_capacity"]), 89086)
        self.assertEqual(int(d21["headroom_places"]), 2926)
        self.assertEqual(int(d21["hdc_caseload"]), 1979)
        for dt_s, r in mo.items():
            self.assertEqual(
                int(r["total_population"]),
                int(r["remand_population"]) + int(r["sentenced_population"]) + int(r["non_criminal_population"]),
                f"OMSQ split arithmetic failed on {dt_s}",
            )

    def test_09_uk_town_centroids_size_precision_and_appeals_fixture_coverage(self) -> None:
        p = BASE_DIR / "data" / "uk_town_centroids.json"
        self.assertLess(p.stat().st_size, 80_000)
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertGreaterEqual(data["towns_count"], 350)
        self.assertEqual(data["appeals_places_covered"], 45)
        towns = data["towns"]
        aliases = data["aliases"]
        appeals = json.loads((BASE_DIR / "site" / "data" / "appeals.json").read_text(encoding="utf-8"))["items"]
        for it in appeals:
            pl = it.get("place")
            if not pl:
                continue
            k = verify_justice.norm_place_key(pl)
            rk = aliases.get(k, k)
            self.assertIn(rk, towns, f"Appeals place {pl!r} missing from uk_town_centroids.json")
            t = towns[rk]
            self.assertEqual(round(t["lat"], 2), t["lat"])
            self.assertEqual(round(t["lng"], 2), t["lng"])


    def test_10_bulletin_hashes_and_publication_dates(self) -> None:
        raw = self.manifest["raw_sources"]
        archive = raw["hmpps_weekly_estate_2026"]
        self.assertEqual(len({w["sha256"] for w in archive["sample_bulletins"]}), 47)
        self.assertEqual(raw["ons_css_datatool"]["release_date"], "2025-12-09")
        self.assertEqual(raw["cps_area_q1_26_27"]["release_date"], "2026-10-22")
        self.assertEqual(raw["ho_poca_tables"]["updated_date"], "2026-09-15")

    def test_11_retained_court_subtotals_have_parent_labels(self) -> None:
        rows = verify_justice.load_csv(JUSTICE_DIR / "moj_court_areas.csv")
        by_offence = [r for r in rows if r["period"] == "2026-Q3" and r["breakdown_type"] == "offence_group"]
        nested = [r for r in by_offence if r["included_in_offence_group"]]
        self.assertEqual({r["included_in_offence_group"] for r in nested}, {"02: Sexual offences"})
        self.assertEqual(sum(int(r["open_cases"]) for r in nested), 7885)
        self.assertEqual(sum(int(r["open_cases"]) for r in by_offence if r not in nested), 83055)

    def test_12_corrupted_or_absent_inputs_fail_closed(self) -> None:
        from pipeline.ingest_justice_observatory import ensure_cached

        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "input.ods"
            expected = "a" * 64
            with self.assertRaises(FileNotFoundError):
                ensure_cached("", path, expected, offline=True)
            path.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                ensure_cached("", path, expected, offline=True)
            digest = verify_justice.sha256_file(path)
            self.assertEqual(ensure_cached("", path, digest, offline=True), path)


if __name__ == "__main__":
    unittest.main()
