#!/usr/bin/env python3
"""
Unit & reconciliation tests for UK Crime & Justice Open Observatory v0.9.0
Harm-Weighted Clearance & Whole-System Justice Bottleneck Engine.
"""

from __future__ import annotations

import csv
import json
import hashlib
import math
import struct
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_JSON = BASE_DIR / "results" / "justice_pipeline_results.json"
SCORECARDS_CSV = BASE_DIR / "results" / "force_harm_scorecards.csv"
TIMESERIES_CSV = BASE_DIR / "results" / "justice_system_timeseries.csv"
DATA_JUSTICE = BASE_DIR / "data" / "justice"
FIG_DIR = BASE_DIR / "figures"


def _walk_finite(obj, path="root"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            _walk_finite(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_finite(v, f"{path}[{i}]")
    elif isinstance(obj, float):
        if not math.isfinite(obj):
            raise AssertionError(f"Non-finite float at {path}: {obj}")


class TestJusticePipelineV9(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
        with SCORECARDS_CSV.open(encoding="utf-8") as f:
            cls.scorecards = list(csv.DictReader(f))
        with TIMESERIES_CSV.open(encoding="utf-8") as f:
            cls.ts_rows = list(csv.DictReader(f))

    def test_01_json_finite_and_unit_charter(self) -> None:
        _walk_finite(self.payload)
        self.assertEqual(self.payload["observatory_version"], "v0.9.0")
        self.assertEqual(self.payload["seed"], 20261227)
        charter = self.payload["metadata"]["unit_separation_charter"]
        self.assertIn("NEVER", charter.upper())
        self.assertIn("POCA", charter)

    def test_02_force_harm_scorecards_43_forces_and_qa_rules(self) -> None:
        self.assertEqual(len(self.scorecards), 43)
        hv = self.payload["harm_vs_volume"]
        self.assertEqual(hv["qa_clean_forces_count"], 42)
        self.assertEqual(hv["qa_flagged_forces"], ["Humberside"])
        self.assertEqual(hv["total_recorded_offences_ew43"], 5152584)
        self.assertAlmostEqual(hv["code_weight_coverage_pct"], 100.0, places=3)

        by_force = {r["force"]: r for r in hv["force_scorecards"]}
        # Humberside QA respect: excluded from clean pool, raw counts kept
        humb = by_force["Humberside"]
        self.assertFalse(humb["is_qa_clean"])
        self.assertGreater(humb["recorded_ye_jun2026"], 70000)
        self.assertEqual(humb["neg_pending_codes_excluded"], 2)

        # City of London per-resident suppression
        col = by_force["London, City of"]
        self.assertTrue(col["suppress_per_capita_default"])
        self.assertIsNone(col["css_fy2024_25"])
        self.assertIsNone(col["lcjb_open_cases_per_100k"])
        self.assertIsNone(col["poca_aris_gbp_per_100k"])
        self.assertIsNotNone(col["harm_weighted_charge_pct"])

        # Bounds, CI ordering & transparency grades across all 43 forces
        for r in hv["force_scorecards"]:
            self.assertTrue(0.0 < r["volume_charge_pct"] < 100.0)
            self.assertTrue(0.0 < r["harm_weighted_charge_pct"] < 100.0)
            self.assertLessEqual(r["harm_charge_ci95_lo"], r["harm_weighted_charge_pct"])
            self.assertGreaterEqual(r["harm_charge_ci95_hi"], r["harm_weighted_charge_pct"])
            self.assertLessEqual(r["harm_charge_pending_lo"], r["harm_charge_pending_hi"])
            self.assertAlmostEqual(
                r["volume_charge_pct"] - r["harm_weighted_charge_pct"],
                r["volume_minus_harm_gap_pp"],
                places=3,
            )
            self.assertTrue(0.0 <= r["transparency_score"] <= 100.0)
            self.assertIn(r["transparency_grade"], {"A", "B", "C", "D", "F"})

        # Clean-42 quadrant sum == 42
        self.assertEqual(sum(hv["quadrant_counts_clean42"].values()), 42)

    def test_03_timeseries_alignment_and_reconciliations(self) -> None:
        self.assertEqual(len(self.ts_rows), 43)
        self.assertEqual(self.ts_rows[0]["period"], "2016-Q1")
        self.assertEqual(self.ts_rows[-1]["period"], "2026-Q3")

        # Exact 4-quarter Home Office YE June 2026 reconciliation = 5,152,584
        ye_jun26_pers = {"2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2"}
        ho_sum = sum(int(float(r["ho_recorded_crime_ew_offences"])) for r in self.ts_rows if r["period"] in ye_jun26_pers)
        self.assertEqual(ho_sum, 5152584)
        # 2026-Q3 Home Office recorded crime must remain blank/null (not fabricated!)
        self.assertEqual(self.ts_rows[-1]["ho_recorded_crime_ew_offences"], "")

        # Exact MoJ 2026-Q3 reconciliations
        last = self.ts_rows[-1]
        self.assertEqual(int(last["moj_cc_open_cases"]), 83055)
        self.assertEqual(int(last["moj_cc_receipts_cases"]), 31393)
        self.assertEqual(int(last["moj_cc_disposals_cases"]), 29224)
        self.assertAlmostEqual(float(last["moj_cc_trials_effective_pct"]), 44.66, places=2)
        self.assertAlmostEqual(float(last["moj_cc_median_days_offence_to_completion"]), 377.0, places=1)
        self.assertEqual(int(float(last["omsq_remand_pop_stock"])), 15921)

    def test_04_five_econometric_tests_reconciled(self) -> None:
        econ = self.payload["bottleneck_econometrics"]

        # Test 1: Prison & Remand
        t1 = econ["test_1_prison_remand_and_backlog"]
        self.assertEqual(t1["verdict"], "ASSOCIATION")
        wk = t1["weekly_hmpps_estate_2025_2026"]
        self.assertEqual(wk["latest_total_population"], 86160)
        self.assertEqual(wk["latest_usable_capacity"], 89086)
        self.assertEqual(wk["latest_headroom_places"], 2926)
        self.assertAlmostEqual(wk["latest_occupancy_pct"], 96.72, places=2)
        self.assertIn("chow_pre_vs_post_covid", t1["contemporaneous_first_diff_models"])

        # Test 2: Crown Court backlog & exact offence-group sum = 83,055
        t2 = econ["test_2_crown_court_backlog_and_timeliness"]
        self.assertEqual(t2["backlog_milestones"]["open_cases_2026_q3"], 83055)
        off_sum = sum(x["open_cases"] for x in t2["offence_group_concentration_2026q3"])
        self.assertEqual(off_sum, 83055)

        # Test 3: Variance decomposition covers all stages
        t3 = econ["test_3_cross_force_variance_decomposition"]
        self.assertGreaterEqual(len(t3["ranked_by_relative_dispersion_cv"]), 9)
        cvs = [x["cv"] for x in t3["ranked_by_relative_dispersion_cv"]]
        self.assertEqual(cvs, sorted(cvs, reverse=True))

        # Test 4: POCA 6-year strictly non-additive reconciliation
        t4 = econ["test_4_poca_economic_crime_funnel"]
        self.assertEqual(len(t4["six_year_pipeline"]), 6)
        fy25 = t4["six_year_pipeline"][-1]
        self.assertEqual(fy25["financial_year"], "2025-26")
        self.assertAlmostEqual(fy25["assets_denied_frozen_gbp_m"], 1053.37, places=2)
        self.assertAlmostEqual(fy25["confiscation_orders_imposed_gbp_m"], 367.29, places=2)
        self.assertAlmostEqual(fy25["cash_recovered_nominal_gbp_m"], 345.29, places=2)
        self.assertAlmostEqual(fy25["bank_afo_receipts_gbp_m"], 100.42, places=2)
        self.assertAlmostEqual(fy25["victim_compensation_paid_gbp_m"], 26.09, places=2)
        self.assertAlmostEqual(fy25["confiscation_collection_ratio_pct"], 41.08, places=1)
        self.assertIn("NEVER", t4["non_additive_warning"].upper())

        # Test 5: FNO 67 quarters, YE Sep 2026 = 5,995, Ret_02d = 5,962 exact, CAMP-05/06 linked
        t5 = econ["test_5_fno_returns_structural_audit"]
        self.assertEqual(t5["era_summary"]["quarters_total"], 67)
        self.assertEqual(t5["era_summary"]["ye_sep2026_fno_returns"], 5995)
        self.assertEqual(t5["era_summary"]["ye_sep2026_uk_all_enforced_returns"], 9464)
        self.assertEqual(t5["era_summary"]["ye_sep2026_uk_all_voluntary_returns"], 31657)
        self.assertEqual(t5["era_summary"]["ye_sep2026_uk_all_port_returns"], 18409)
        ret = t5["ret_02d_ye_jun2026_composition"]
        self.assertEqual(ret["total_fno_returns_n"], 5962)
        self.assertEqual(sum(x["count"] for x in ret["by_offence_group"]), 5962)
        self.assertEqual(sum(x["count"] for x in ret["by_sentence_length_band"]), 5962)
        camp_ids = {c["campaign_id"] for c in t5["missing_denominator_and_foi_gap"]["linked_foi_campaigns"]}
        self.assertEqual(camp_ids, {"CAMP-05", "CAMP-06"})

    def test_05_all_46_force_dossiers_present(self) -> None:
        dossiers = self.payload["force_dossiers"]
        self.assertEqual(len(dossiers), 46)
        for req in ("metropolitan", "city-of-london", "dorset", "humberside", "merseyside", "btp", "scotland", "northern-ireland"):
            self.assertIn(req, dossiers)
            self.assertIn("unit_boundary_warning", dossiers[req])
        # Separate jurisdictions must not fabricate E&W ONS CSS or CPS scores
        self.assertIsNone(dossiers["scotland"]["ons_crime_severity"])
        self.assertIsNone(dossiers["northern-ireland"]["cps_prosecution"])
        self.assertIsNotNone(dossiers["northern-ireland"]["poca_aris_fy2025_26"]["aris_gbp_m"])
        self.assertIsNotNone(dossiers["btp"]["police_outcomes_ye_jun2026"]["harm_weighted_charge_pct"])

    def test_06_publication_300dpi_figures_valid(self) -> None:
        for fn in ("fig9_harm_vs_volume_clearance.png", "fig10_whole_system_justice_bottlenecks.png"):
            p = FIG_DIR / fn
            self.assertTrue(p.exists(), f"Missing {fn}")
            data = p.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", f"Invalid PNG signature in {fn}")
            width, height = struct.unpack(">II", data[16:24])
            self.assertGreaterEqual(width, 4000, f"Expected 300-DPI wide figure for {fn}, got {width}px")
            self.assertGreaterEqual(height, 2500, f"Expected 300-DPI tall figure for {fn}, got {height}px")

    def test_07_replay_weighted_totals_and_decision_denominators(self) -> None:
        hv = self.payload["harm_vs_volume"]
        self.assertEqual(hv["weight_match_modes"], {"exact": 128, "homicide_crosswalk": 1})
        self.assertEqual(hv["national_ew_benchmark_clean42"]["recorded_modelled"], 5058256)
        self.assertEqual(self.payload["metadata"]["justice_manifest_sha256"],
                         hashlib.sha256((DATA_JUSTICE / "justice_manifest.json").read_bytes()).hexdigest())
        codes = json.loads((BASE_DIR / "site/data/code_index.json").read_text())
        with (DATA_JUSTICE / "ons_css_weights.csv").open() as f:
            weights = {r["offence_code"]: float(r["css_weight"]) for r in csv.DictReader(f)
                       if r["weight_table"] == "police_recorded_crime"}
        weights["1/4.1/4.10/4.2"] = weights["1, 4.1/2/10"]
        idx = codes["periods"].index("June 2026")
        n, weighted, charges, weighted_charges = 0, 0., 0, 0.
        for r in hv["force_scorecards"]:
            f = codes["forces"].index(r["force"])
            if not r["is_qa_clean"]:
                self.assertIsNone(r["harm_charge_yoy_pp"])
                self.assertIn("withheld", r["quadrant"])
                continue
            for c in codes["codes"]:
                row = c["rows"][idx][f]
                if not row or not row[0]:
                    continue
                w = weights[c["code"]]
                n += row[0]
                weighted += row[0] * w
                charges += row[2]
                weighted_charges += row[2] * w
        benchmark = hv["national_ew_benchmark_clean42"]
        self.assertEqual(n, benchmark["recorded_modelled"])
        self.assertEqual(round(100 * charges / n, 4), benchmark["volume_charge_pct"])
        self.assertEqual(round(100 * weighted_charges / weighted, 4), benchmark["harm_weighted_charge_pct"])
        for d in self.payload["force_dossiers"].values():
            cps = d["cps_prosecution"]
            if cps:
                self.assertAlmostEqual(100 * cps["charged"] / cps["legal_decisions"], cps["charge_rate_pct"], places=2)
                self.assertAlmostEqual(100 * cps["convictions"] / cps["total_prosecutions"], cps["conviction_rate_pct"], places=2)

    def test_08_calendar_gaps_stock_flow_and_multiplicity(self) -> None:
        econ = self.payload["bottleneck_econometrics"]
        wk = econ["test_1_prison_remand_and_backlog"]["weekly_hmpps_estate_2025_2026"]
        self.assertEqual((wk["n_weeks"], wk["calendar_weeks_inclusive"], wk["missing_weekly_snapshots"]), (93, 103, 10))
        trend = wk["headroom_weekly_trend"]["coefficients"]["weekly_slope_places"]
        self.assertAlmostEqual(trend["coef"], 10.35648, places=4)
        self.assertAlmostEqual(trend["hac_se"], 4.10918, places=4)
        self.assertEqual(self.ts_rows[0]["moj_cc_open_stock_change_cases"], "")
        for previous, row in zip(self.ts_rows, self.ts_rows[1:]):
            delta = int(row["moj_cc_open_cases"]) - int(previous["moj_cc_open_cases"])
            self.assertEqual(delta, float(row["moj_cc_open_stock_change_cases"]))
            self.assertEqual(delta - int(row["moj_cc_net_backlog_change_cases"]),
                             float(row["moj_cc_stock_change_minus_net_flow_cases"]))
        self.assertEqual(float(self.ts_rows[-1]["moj_cc_stock_change_minus_net_flow_cases"]), 19)
        terms = econ["econometric_protocol"]["quarterly_contrasts"]
        self.assertEqual(len(terms), 7)
        self.assertAlmostEqual(terms["court_net_flow"]["holm_p_value"], 0.07955)
        self.assertAlmostEqual(terms["remand_backlog"]["holm_p_value"], 0.035376)
        self.assertEqual(econ["test_2_crown_court_backlog_and_timeliness"]["verdict"], "MIXED")
        self.assertEqual(econ["test_3_cross_force_variance_decomposition"]["verdict"], "DESCRIPTIVE")
        self.assertEqual(econ["test_4_poca_economic_crime_funnel"]["verdict"], "DESCRIPTIVE")
        self.assertEqual(terms["returns_2023_26"]["holm_p_value"], 0.403096)

    def test_09_reject_partial_weight_joins_and_irregular_calendar_errors(self) -> None:
        import numpy as np
        from stats.justice_pipeline_model import resolve_code_weight, ols_newey_west
        self.assertEqual(resolve_code_weight("42/unknown", {"42": 2.0}), (None, "unmatched"))
        y = np.array([2., 0., 4., 7., 3., 11., 8., 5.])
        x = np.column_stack([np.ones_like(y), np.arange(len(y))])
        with self.assertRaises(ValueError):
            ols_newey_west(y, x, ["constant", "x"], time_index=np.array([0, 1, 2, 2, 4, 5, 6, 7]))
        # Explicit calendar gaps and missing periods produce identical HAC results.
        irregular = ols_newey_west(np.delete(y, 3), np.delete(x, 3, axis=0),
                                   ["constant", "x"], time_index=np.delete(np.arange(len(y)), 3))
        y[3] = np.nan
        self.assertEqual(irregular, ols_newey_west(y, x, ["constant", "x"]))


if __name__ == "__main__":
    unittest.main()
