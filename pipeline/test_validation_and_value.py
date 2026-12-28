"""Comprehensive unit tests for retrospective validation & operational investigative value.

Covers:
  1. stats/validate_partner_series.py (schema/PII rejection, whole-series holdout integrity,
     bit-for-bit parity with site/recurrence.js, exact hypergeometric random baseline,
     tie-averaged AUPRC, stratified unflagged audit, CLI JSON/Markdown).
  2. stats/review_ledger.py (schema/PII rejection, exact parity with site/investigative_value.js,
     Horvitz-Thompson missed-series bounds, verification-bias warnings, CLI JSON/Markdown).
  3. stats/retrospective_validation.py (deterministic benchmark, null calibration, whole-series
     injection & head-to-head baseline aggregation).
"""

from __future__ import annotations

import io
import itertools
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stats import retrospective_validation as rv  # noqa: E402
from stats import review_ledger as rl  # noqa: E402
from stats import validate_partner_series as vps  # noqa: E402

PARTNER_EXAMPLE = ROOT / "docs/example_partner_series.csv"
LEDGER_EXAMPLE = ROOT / "docs/example_review_ledger.csv"
PARTNER_SCRIPT = ROOT / "stats/validate_partner_series.py"
LEDGER_SCRIPT = ROOT / "stats/review_ledger.py"

PARTNER_HEADER = "incident_id,site_id,month,category,series_id,confirmation_status\n"
LEDGER_HEADER = "window_id,flagged_by_screen,sampled_unflagged_audit,disposition,analyst_minutes,baseline_rank_busy\n"


class TestRecurrenceParityAndValidation(unittest.TestCase):
    def test_bit_for_bit_parity_with_site_recurrence_js(self):
        bundle = json.loads((ROOT / "site/data/showcase_fixtures_bundle.json").read_text(encoding="utf-8"))
        fx = next(x for x in bundle["fixtures"] if x["fixture_id"] == "birmingham_digbeth_vehicle_crime")
        months = fx["packed"]["months"]
        rows = fx["packed"]["rows"]
        streets = fx["packed"]["streets"]
        incidents = [
            {
                "id": r[0],
                "month": months[r[1]],
                "category": fx["police_uk_category"],
                "location": {"street": {"id": streets[r[4]][0]}},
            }
            for r in rows
        ]
        py_res = vps.recurrence_screen(incidents, months, restrict_police_uk_categories=True)

        node_code = """
        const fs = require("node:fs");
        const Recurrence = require("./site/recurrence.js");
        const bundle = JSON.parse(fs.readFileSync("./site/data/showcase_fixtures_bundle.json", "utf8"));
        const fx = bundle.fixtures.find(x => x.fixture_id === "birmingham_digbeth_vehicle_crime");
        const { months, rows, streets } = fx.packed;
        const incidents = rows.map(([id, m, lat, lng, site]) => ({
          id, month: months[m], lat, lng, category: fx.police_uk_category, location: { street: { id: streets[site][0] } },
        }));
        console.log(JSON.stringify(Recurrence.review({ incidents, months })));
        """
        proc = subprocess.run(["node", "-e", node_code], cwd=ROOT, capture_output=True, text=True, check=True)
        js_res = json.loads(proc.stdout)

        for key in ("ok", "used", "excluded", "permutations", "windows"):
            self.assertEqual(py_res[key], js_res[key], f"Mismatch on {key}")
        for pt, jt in zip(py_res["tests"], js_res["tests"]):
            for key in ("key", "observed", "p", "adjusted", "flagged"):
                self.assertEqual(pt[key], jt[key], f"Mismatch on test.{key}")
            self.assertAlmostEqual(pt["expected"], jt["expected"], delta=1e-12)
            self.assertAlmostEqual(pt["ratio"], jt["ratio"], delta=1e-12)
            for a, b in zip(pt["leaveOneOut"], jt["leaveOneOut"]):
                self.assertAlmostEqual(a, b, delta=1e-12)

    def test_partner_schema_rejects_pii_extra_cols_and_malformed_rows(self):
        valid_row = "INC-1,S01,2026-01,burglary,,unresolved\n"
        bad_payloads = [
            "",
            PARTNER_HEADER,
            PARTNER_HEADER.replace("site_id", "offender_name") + valid_row,
            PARTNER_HEADER + valid_row.rstrip() + ",extra_note\n",
            PARTNER_HEADER + "John Doe,S01,2026-01,burglary,,unresolved\n",
            PARTNER_HEADER + "INC-1,High Street 12,2026-01,burglary,,unresolved\n",
            PARTNER_HEADER + "INC-1,S01,2026-13,burglary,,unresolved\n",
            PARTNER_HEADER + "INC-1,S01,2026-01-15,burglary,,unresolved\n",
            PARTNER_HEADER + "INC-1,S01,2026-01,Burglary With Spaces,,unresolved\n",
            PARTNER_HEADER + "INC-1,S01,2026-01,burglary,alice@example.org,confirmed\n",
            PARTNER_HEADER + "INC-1,S01,2026-01,burglary,,confirmed\n",  # confirmed with empty series_id
            PARTNER_HEADER + "INC-1,S01,2026-01,burglary,SER-1,bogus_status\n",
            PARTNER_HEADER + valid_row + valid_row,  # duplicate incident_id
            # Conflicting status for same series_id
            PARTNER_HEADER + "INC-1,S01,2026-01,burglary,SER-1,confirmed\nINC-2,S01,2026-01,burglary,SER-1,rejected\n",
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload[:60]), self.assertRaises(ValueError):
                vps.read_partner_series(io.StringIO(payload))

    def test_whole_series_holdout_prevents_leakage_and_quarantines_straddlers(self):
        with PARTNER_EXAMPLE.open("r", encoding="utf-8", newline="") as fh:
            rows, has_force = vps.read_partner_series(fh)
        self.assertTrue(has_force)

        # Temporal holdout quarantines SER-BND-01 (spans 2025-12 and 2026-01)
        sp_t = vps.split_whole_series_holdout(rows, mode="temporal", cutoff_month="2026-01")
        self.assertFalse(sp_t["leakage_detected"])
        self.assertIn("SER-BND-01", sp_t["quarantined_boundary_series"])
        self.assertTrue(set(sp_t["train_series_ids"]).isdisjoint(set(sp_t["test_series_ids"])))
        self.assertNotIn("SER-BND-01", sp_t["train_series_ids"])
        self.assertNotIn("SER-BND-01", sp_t["test_series_ids"])

        # Cross-force holdout keeps all beta_force series in test and alpha_force in train
        sp_f = vps.split_whole_series_holdout(rows, mode="cross-force", holdout_forces=["beta_force"])
        self.assertFalse(sp_f["leakage_detected"])
        self.assertTrue(set(sp_f["train_series_ids"]).isdisjoint(set(sp_f["test_series_ids"])))
        self.assertTrue(all(r["force_id"] == "beta_force" for r in sp_f["test_rows"]))
        self.assertTrue(all(r["force_id"] == "alpha_force" for r in sp_f["train_rows"]))

        # Cross-border series spanning both forces must be quarantined, never split
        cross_border = list(rows) + [
            {"incident_id": "XB-1", "site_id": "AR01", "month": "2026-02", "category": "burglary",
             "series_id": "SER-XB-99", "confirmation_status": "confirmed", "force_id": "alpha_force"},
            {"incident_id": "XB-2", "site_id": "BR01", "month": "2026-02", "category": "burglary",
             "series_id": "SER-XB-99", "confirmation_status": "confirmed", "force_id": "beta_force"},
        ]
        sp_xb = vps.split_whole_series_holdout(cross_border, mode="cross-force", holdout_forces=["beta_force"])
        self.assertFalse(sp_xb["leakage_detected"])
        self.assertIn("SER-XB-99", sp_xb["quarantined_boundary_series"])
        self.assertNotIn("SER-XB-99", sp_xb["train_series_ids"])
        self.assertNotIn("SER-XB-99", sp_xb["test_series_ids"])

    def test_hypergeometric_random_series_recall_matches_exact_enumeration(self):
        # 6 candidate windows, 2 confirmed series: S1 appears in windows {0, 1}, S2 appears in {1, 2, 3}
        win_sets = [{"S1"}, {"S1", "S2"}, {"S2"}, {"S2"}, set(), set()]
        series_counts = {"S1": 2, "S2": 3}
        for k in (1, 2, 3, 4, 6):
            formula = vps._hypergeometric_expected_series_recall(series_counts, 6, k)
            # Brute-force average over all C(6, k) subsets
            subsets = list(itertools.combinations(range(6), k))
            exact = sum(len(set().union(*(win_sets[i] for i in sub))) for sub in subsets) / len(subsets)
            self.assertAlmostEqual(formula, exact, delta=1e-12)

    def test_tie_averaged_auprc_is_order_invariant(self):
        # Perfect separation -> AUPRC == 1.0
        self.assertAlmostEqual(vps.compute_auprc([5.0, 4.0, 1.0, 0.0], [1, 1, 0, 0]), 1.0, delta=1e-12)
        # All tied scores -> invariant to label ordering
        a = vps.compute_auprc([1.0, 1.0, 1.0, 1.0], [1, 0, 1, 0])
        b = vps.compute_auprc([1.0, 1.0, 1.0, 1.0], [0, 0, 1, 1])
        self.assertAlmostEqual(a, b, delta=1e-12)
        self.assertAlmostEqual(a, 0.5, delta=1e-12)

    def test_partner_cli_runs_cleanly_and_never_echoes_bad_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [sys.executable, str(PARTNER_SCRIPT), str(PARTNER_EXAMPLE), "--review-budget", "10", "--json"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout)
            self.assertFalse(doc["holdout"]["leakage_detected"])
            self.assertEqual(doc["holdout"]["test_confirmed_series_count"], 5)
            self.assertGreaterEqual(doc["site_window_evaluation"]["recurrence_screen"]["confirmed_series_recovered"], 4)
            self.assertEqual(list(Path(tmp).iterdir()), [])

            # Default Holm-flagged run recovers all 5 held-out confirmed series
            proc_holm = subprocess.run(
                [sys.executable, str(PARTNER_SCRIPT), str(PARTNER_EXAMPLE), "--json"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_holm.returncode, 0, proc_holm.stderr)
            doc_holm = json.loads(proc_holm.stdout)
            self.assertEqual(doc_holm["site_window_evaluation"]["recurrence_screen"]["confirmed_series_recovered"], 5)

            # Secret PII text in invalid row must NEVER appear in stderr
            bad = Path(tmp) / "bad.csv"
            bad.write_text(PARTNER_HEADER + "Secret Name Do Not Echo,S01,2026-01,burglary,,unresolved\n", encoding="utf-8")
            fail = subprocess.run([sys.executable, str(PARTNER_SCRIPT), str(bad)], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(fail.returncode, 2)
            self.assertNotIn("Secret Name Do Not Echo", fail.stderr)
            self.assertEqual(fail.stdout, "")


class TestReviewLedgerAndJsParity(unittest.TestCase):
    def test_exact_mathematical_parity_with_investigative_value_js(self):
        js_probe = """
        const IV = require("./site/investigative_value.js");
        const out = {
          wilson: [IV.wilsonInterval(0, 25), IV.wilsonInterval(1, 24), IV.wilsonInterval(10, 20), IV.wilsonInterval(20, 20)],
          nb: IV.netBenefitAtThreshold({ tp: 10, fp: 8, n: 100, threshold: 0.2, minutesPerWindow: 45 }),
          time: IV.analystTimeMetrics({ tp: 10, fp: 8, unresolved: 2, totalMinutes: 918, minutesPerWindow: 45 }),
          lift: IV.workloadMatchedLift({ screenTp: 10, screenReviewed: 20, baselineTp: 4, baselineReviewed: 20, totalPositive: 14, totalWindows: 100 }),
          dca: IV.decisionCurve({
            totalWindows: 100,
            prevalence: 0.14,
            falseLeadPrevalence: 0.80,
            minutesPerWindow: 45,
            strategies: [
              { id: "recurrence_screen", label: "Recurrence", tp: 10, fp: 8, unresolved: 2 },
              { id: "busy_baseline", label: "Busy", tp: 4, fp: 14, unresolved: 2 },
            ],
          }),
          be: IV.breakevenFalseLeadTolerance({ sensitivity: 0.75, fpr: 0.09, threshold: 0.2, minutesPerWindow: 45, maxMinutesPerFinding: 180 }),
        };
        console.log(JSON.stringify(out));
        """
        proc = subprocess.run(["node", "-e", js_probe], cwd=ROOT, capture_output=True, text=True, check=True)
        js = json.loads(proc.stdout)

        for (k, n), jw in zip([(0, 25), (1, 24), (10, 20), (20, 20)], js["wilson"]):
            pw = rl.wilson_interval(k, n)
            for key in ("rate", "low", "high"):
                self.assertAlmostEqual(pw[key], jw[key], delta=1e-12)

        pnb = rl.net_benefit_at_threshold(10, 8, 100, 0.2, 45.0)
        for key in ("threshold", "odds", "netBenefit", "netBenefitPer100h"):
            self.assertAlmostEqual(pnb[key], js["nb"][key], delta=1e-12)

        ptm = rl.analyst_time_metrics(10, 8, 2, 918.0, 45.0)
        for key, val in js["time"].items():
            self.assertAlmostEqual(ptm[key], val, delta=1e-12)

        plf = rl.workload_matched_lift(10, 20, 4, 20, 14, 100)
        for key, val in js["lift"].items():
            self.assertAlmostEqual(plf[key], val, delta=1e-12)

        pdca = rl.decision_curve(
            total_windows=100.0,
            prevalence=0.14,
            false_lead_prevalence=0.80,
            minutes_per_window=45.0,
            strategies=[
                {"id": "recurrence_screen", "label": "Recurrence", "tp": 10, "fp": 8, "unresolved": 2},
                {"id": "busy_baseline", "label": "Busy", "tp": 4, "fp": 14, "unresolved": 2},
            ],
        )
        for cname in ("recurrence_screen", "busy_baseline", "review_all", "review_none"):
            for field in ("netBenefit", "netBenefitPer100h", "netBenefitConservative", "netBenefitPer100hConservative"):
                for a, b in zip(pdca["curves"][cname][field], js["dca"]["curves"][cname][field]):
                    self.assertAlmostEqual(a, b, delta=1e-12)

        pbe = rl.breakeven_false_lead_tolerance(0.75, 0.09, 0.2, 45.0, 180.0)
        for key in ("minBaseRateBeatsNone", "maxBaseRateBeatsAll", "likelihoodRatioPos", "likelihoodRatioNeg"):
            self.assertAlmostEqual(pbe[key], js["be"][key], delta=1e-12)
        for prow, jrow in zip(pbe["frontier"], js["be"]["frontier"]):
            self.assertEqual(prow["savesAnalystTime"], jrow["savesAnalystTime"])
            self.assertAlmostEqual(prow["netBenefitPer100hScreen"], jrow["netBenefitPer100hScreen"], delta=1e-12)

    def test_ledger_schema_validation_and_audit_warnings(self):
        bad_payloads = [
            "",
            LEDGER_HEADER,
            LEDGER_HEADER.replace("window_id", "case_number") + "W1,1,0,corroborated,45,1\n",
            LEDGER_HEADER + "W 1,1,0,corroborated,45,1\n",  # space in window_id
            LEDGER_HEADER + "W1,1,1,corroborated,45,1\n",   # both flagged & unflagged audit
            LEDGER_HEADER + "W1,1,0,not_reviewed,45,1\n",   # flagged must have reviewed disposition
            LEDGER_HEADER + "W1,0,0,corroborated,0,1\n",    # unreviewed cannot have reviewed disposition
            LEDGER_HEADER + "W1,0,0,not_reviewed,30,1\n",   # unreviewed must have 0 minutes
            LEDGER_HEADER + "W1,1,0,corroborated,-5,1\n",   # negative minutes
            LEDGER_HEADER + "W1,1,0,corroborated,45,0\n",   # busy rank must be >=1
            LEDGER_HEADER + "W1,1,0,corroborated,45,1\nW1,0,1,false_lead,30,2\n",  # duplicate ID
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload[:60]), self.assertRaises(ValueError):
                rl.read_ledger(io.StringIO(payload))

        # Missing unflagged audit -> NO_UNFLAGGED_AUDIT warning
        no_aud = LEDGER_HEADER + "W1,1,0,corroborated,45,1\nW2,1,0,false_lead,45,2\nW3,0,0,not_reviewed,0,3\n"
        rep_none = rl.evaluate_ledger(rl.read_ledger(io.StringIO(no_aud)))
        self.assertTrue(any(w.startswith("NO_UNFLAGGED_AUDIT") for w in rep_none["warnings"]))
        self.assertIsNone(rep_none["unflaggedAudit"]["estimatedMissed"])

        # Small unflagged audit (<20) -> UNDERPOWERED_UNFLAGGED_AUDIT warning
        small_aud = LEDGER_HEADER + "W1,1,0,corroborated,45,1\n" + "".join(
            f"U{i},0,1,false_lead,30,{i+1}\n" for i in range(1, 11)
        )
        rep_small = rl.evaluate_ledger(rl.read_ledger(io.StringIO(small_aud)), total_unflagged_override=50)
        self.assertTrue(any(w.startswith("UNDERPOWERED_UNFLAGGED_AUDIT") for w in rep_small["warnings"]))
        self.assertEqual(rep_small["cohort"]["totalWindows"], 51)

    def test_busy_baseline_requires_full_top_k_and_one_record_per_rank(self):
        base = LEDGER_HEADER + "S1,1,0,corroborated,30,1\nS2,1,0,false_lead,30,3\n"
        for row in ["", "U1,0,0,not_reviewed,0,2\n", "U2,0,1,corroborated,30,1\n"]:
            report = rl.evaluate_ledger(rl.read_ledger(io.StringIO(base + row)))
            self.assertIsNone(report["busyBaseline"])
            self.assertIsNone(report["lift"])
            self.assertNotIn("busy_baseline", report["decisionCurve"]["curves"])
            self.assertIn("BUSY_BASELINE_PARTIAL_VERIFICATION", rl.render_markdown(report))
        reviewed = rl.evaluate_ledger(rl.read_ledger(io.StringIO(base + "U1,0,1,unresolved,25,2\n")))
        self.assertEqual(reviewed["busyBaseline"]["verifiedInTopK"], 2)
        self.assertEqual(reviewed["busyBaseline"]["unresolved"], 1)

    def test_one_unsampled_stratum_withholds_whole_cohort_claims(self):
        csv = LEDGER_HEADER.strip() + ",stratum\nS1,1,0,corroborated,30,1,a\n"
        csv += "U1,0,1,corroborated,30,2,a\nU2,0,0,not_reviewed,0,3,b\n"
        rep = rl.evaluate_ledger(rl.read_ledger(io.StringIO(csv)))
        self.assertIsNone(rep["cohort"]["estimatedCohortPrevalence"])
        self.assertIsNone(rep["breakeven"])
        self.assertNotIn("review_all", rep["decisionCurve"]["curves"])
        self.assertIn("UNSAMPLED_STRATUM", rl.render_markdown(rep))

    def test_ledger_cli_runs_cleanly_and_never_echoes_pii(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [sys.executable, str(LEDGER_SCRIPT), str(LEDGER_EXAMPLE), "--json"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout)
            self.assertEqual(doc["cohort"]["totalWindows"], 100)
            self.assertEqual(doc["cohort"]["auditedUnflaggedWindows"], 24)
            self.assertEqual(doc["warnings"], [])
            self.assertEqual(list(Path(tmp).iterdir()), [])

            bad = Path(tmp) / "bad_ledger.csv"
            bad.write_text(LEDGER_HEADER + "Private Suspect Label,1,0,corroborated,45,1\n", encoding="utf-8")
            fail = subprocess.run([sys.executable, str(LEDGER_SCRIPT), str(bad)], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(fail.returncode, 2)
            self.assertNotIn("Private Suspect Label", fail.stderr)
            self.assertEqual(fail.stdout, "")


class TestRetrospectiveValidationBenchmark(unittest.TestCase):
    def test_benchmark_deterministic_and_well_calibrated_on_synthetic_backgrounds(self):
        # Build 2 compact 24-month synthetic Poisson footprints across 2 forces to test full pipeline A-D
        rng = random.Random(42)

        def pois(lam: float) -> int:
            l_val = math.exp(-lam)
            k = 0
            p = 1.0
            while p > l_val:
                k += 1
                p *= rng.random()
            return k - 1

        months = [f"2024-{m:02d}" for m in range(1, 13)] + [f"2025-{m:02d}" for m in range(1, 13)]
        footprints = []
        for f_idx, force in enumerate(("force_north", "force_south")):
            inc = []
            seq = 1
            for s_idx in range(1, 16):
                lam = 3.5 if s_idx <= 2 else 0.4
                lat = 52.0 + f_idx + s_idx * 0.001
                lng = -1.5 + s_idx * 0.001
                for m in months:
                    for _ in range(pois(lam)):
                        inc.append({
                            "incident_id": f"{force}_{seq}",
                            "month": m,
                            "category": "burglary",
                            "street_id": 1000 * (f_idx + 1) + s_idx,
                            "lat": lat,
                            "lng": lng,
                        })
                        seq += 1
            footprints.append({
                "area_id": f"area_{f_idx+1}",
                "force_id": force,
                "label": f"Synthetic {force}",
                "months": months,
                "incidents": inc,
            })

        with tempfile.TemporaryDirectory() as tmp:
            bg_path = Path(tmp) / "bg.json"
            bg_path.write_text(json.dumps({"footprints": footprints}), encoding="utf-8")
            r1 = rv.run_benchmark(bg_path, draws=199, null_replicates=5, seed=20261227, workers=1)
            r2 = rv.run_benchmark(bg_path, draws=199, null_replicates=5, seed=20261227, workers=2)

            # Deterministic reproducibility across sequential & parallel workers (ignoring UTC timestamp)
            r1["generated_utc"] = r2["generated_utc"] = "FIXED"
            self.assertEqual(r1, r2)

            # Section A null calibration & Section B/C injection checks
            a12 = r1["section_a_null_calibration"]["horizons"]["12m"]
            self.assertGreater(a12["real_uninjected"]["windows_tested"], 0)
            self.assertEqual(a12["exchangeable_month_null"]["replicates_tested"], 20)
            self.assertLessEqual(a12["exchangeable_month_null"]["wilson_95ci"][0], 0.06)

            bc = r1["section_bc_injection_and_baselines"]
            self.assertEqual(bc["design"]["n_forces"], 2)
            self.assertGreater(bc["design"]["total_trials"], 0)
            # Overall Recurrence Screen AUPRC should beat Busy-Location Baseline on Poisson hotspots
            auprc = bc["overall"]["mean_auprc"]
            self.assertGreater(auprc["recurrence_screen"], auprc["busy_location_baseline"])

            # Section D Phase 4 benchmark integrity
            d = r1["section_d_public_series_structural_check"]
            self.assertEqual(d["parent_phase4_benchmark"]["convicted_series_audited"], 19)
            self.assertEqual(d["parent_phase4_benchmark"]["pre_subsequent_public_appeals"], 2)

    def test_published_retrospective_results_if_present(self):
        out_path = ROOT / "results/retrospective_validation_results.json"
        if not out_path.exists():
            return
        doc = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(doc["seed"], 20261227)
        self.assertEqual(doc["permutations"], 999)
        bc = doc["section_bc_injection_and_baselines"]
        self.assertGreaterEqual(bc["design"]["n_forces"], 4)
        self.assertGreater(bc["design"]["total_trials"], 0)
        for sz in ("4", "6", "10", "15"):
            self.assertIn(sz, bc["by_series_size"])
        for bname in ("top_1", "top_3", "top_5", "holm_p05"):
            self.assertIn(bname, bc["overall"]["budgets"])


class TestJusticeBriefCli(unittest.TestCase):
    def test_justice_brief_cli_offline_modes(self):
        script = ROOT / "stats/justice_brief_cli.py"
        if not (ROOT / "site/data/dossiers_bundle.json").exists():
            return
        with tempfile.TemporaryDirectory() as tmp:
            def run_cli(*args):
                return subprocess.run(
                    [sys.executable, str(script), *args],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )

            p_list = run_cli("--list", "--json")
            self.assertEqual(p_list.returncode, 0, p_list.stderr)
            d_list = json.loads(p_list.stdout)
            self.assertEqual(d_list["count"], 46)
            self.assertEqual(len(d_list["forces"]), 46)

            p_dorset = run_cli("--force", "dorset", "--corridors", "--json")
            self.assertEqual(p_dorset.returncode, 0, p_dorset.stderr)
            d_dorset = json.loads(p_dorset.stdout)
            self.assertEqual(d_dorset["slug"], "dorset")
            self.assertGreaterEqual(d_dorset["corridors"]["coarse_towns_count"], 10)
            self.assertIn("A35", [c["code"] for c in d_dorset["corridors"]["arterial_corridors"]])
            for force in ("west-yorkshire", "scotland", "metropolitan", "northern-ireland"):
                result = run_cli("--force", force, "--corridors", "--json")
                self.assertGreater(json.loads(result.stdout)["corridors"]["coarse_towns_count"], 0, force)
            rail = run_cli("--force", "btp", "--corridors", "--json")
            self.assertIsNone(json.loads(rail.stdout)["corridors"]["bounding_diameter_km"])

            p_scot = run_cli("--force", "Police Scotland", "--json")
            self.assertEqual(p_scot.returncode, 0, p_scot.stderr)
            self.assertEqual(json.loads(p_scot.stdout)["slug"], "scotland")

            p_bot = run_cli("--bottlenecks", "--json")
            self.assertEqual(p_bot.returncode, 0, p_bot.stderr)
            d_bot = json.loads(p_bot.stdout)
            self.assertEqual(len(d_bot["tests"]), 5)

            p_bad = run_cli("--force", "NonExistentForce_DO_NOT_ECHO")
            self.assertEqual(p_bad.returncode, 2)
            self.assertNotIn("NonExistentForce_DO_NOT_ECHO", p_bad.stderr)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
