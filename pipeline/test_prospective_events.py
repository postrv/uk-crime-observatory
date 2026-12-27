"""Frozen protocol, historical replay, diagnostic family and future-scoring tests."""
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import prospective_events as pe


class ProspectiveEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = pe.read_register()
        cls.history = pe.load_panel()
        cls.plans = [pe.prepare(cls.reg, s, cls.history, 2027) for s in cls.reg["studies"]]
        cls.snapshot = json.loads(pe.OUTPUT.read_text(encoding="utf8"))

    def example(self):
        """In-memory test only. Copy the previous year for zero growth and a known null."""
        x = self.history.window(pe.months(2026, 10))
        for df in [*x.by_category.values(), x.forces]:
            df.columns = pe.months(2027)
        return x

    def test_snapshot_reproduces(self):
        actual = pe.assemble(self.reg, self.history)
        self.assertEqual(pe.serialise(actual), pe.OUTPUT.read_text(encoding="utf8"))
        self.assertEqual(actual["status"], "pending")
        self.assertIsNone(actual["followup_source"])
        self.assertEqual(actual["register_sha256"], pe.REGISTER_SHA256)
        self.assertTrue(all(s["result"] is None for s in actual["studies"]))

    def test_freeze_excludes_targets_rings_and_shared_forces(self):
        excluded = {a for s in self.reg["studies"] for a in [s["geography"], *s["ring_areas"]]}
        excluded_forces = {p.forces[0] for p in self.plans}
        for p in self.plans:
            self.assertEqual(len(set(p.names)), 80)
            self.assertEqual(p.names[1:], p.study["comparison_areas"])
            self.assertTrue(excluded.isdisjoint(p.names[1:]))
            self.assertTrue(excluded_forces.isdisjoint(p.forces[1:]))
            self.assertEqual(p.summary["placebo_dates"], ["2024-01", "2025-01"])
        self.assertEqual([p.summary["pretrend_pass"] for p in self.plans], [True, False, True])

    def test_holdout_and_embargo_invisible_to_matching_and_forecasts(self):
        cutoff = self.history.window(pe.months(2023, 10, 48))
        full = self.history.window(pe.months(2024, 12, 62))
        # Poison the two-month buffer and holdout. No selection or pre-fit value may change.
        for df in [*full.by_category.values(), full.forces]:
            df.loc[:, "2023-11":] = 123456
        for spec in self.reg["studies"]:
            before = pe.prepare(self.reg, spec, cutoff, 2024)
            after = pe.prepare(self.reg, spec, full, 2024)
            self.assertEqual(before.summary, after.summary)

    def test_actual_historical_counts_and_windows(self):
        rows = self.snapshot["historical_backtest"]["windows"]
        self.assertEqual(len({(r["id"], r["year"]) for r in rows}), 12)
        self.assertTrue(all(w["training_end"] == str(w["year"] - 1) + "-10" for w in rows))
        self.assertEqual(sum(w["flagged"] for w in rows), 0)
        self.assertIsNone(rows[0]["ring_gap_pct"])  # Devon upload missing
        self.assertEqual(rows[0]["observed_count"], 1039)
        self.assertEqual(self.snapshot["historical_backtest"]["median_abs_persistence_error_count"], 122.5)
        self.assertGreater(self.snapshot["historical_backtest"]["median_abs_trend_error_count"], 122.5)
        self.assertTrue(all(60 <= w["comparison_count"] <= 79 for w in rows))

    def test_holm_nonmonotone_and_tied(self):
        np.testing.assert_allclose(pe.holm([.012, .01, .01, .2]), [.04, .04, .04, .2])
        self.assertRaises(ValueError, pe.holm, [.01, float("nan")])
        self.assertRaises(ValueError, pe.holm, [-.01, 1.])
        self.assertEqual(pe.contrast([100] * 3, [100] * 3, 365, 365)["p_raw"], 1.)

    def test_synthetic_spike_and_opposing_ring(self):
        sample = self.example()
        x = sample.by_category["burglary"]
        x.loc["Dorset"] *= 2
        x.loc[self.plans[0].study["ring_areas"]] *= 0.5
        rows = pe.score_family(self.reg, self.plans, sample)
        self.assertEqual(rows[0]["p_raw"], 1/80)
        self.assertAlmostEqual(rows[0]["p_holm"], 3/80)
        self.assertEqual([r["flagged"] for r in rows], [True, False, False])
        self.assertTrue(rows[0]["opposing_ring"])
        self.assertEqual(rows[0]["loo_min_pct"], rows[0]["loo_max_pct"])
        self.assertRaises(ValueError, pe.score_family, self.reg, self.plans[:1], sample)

    def test_pretrend_and_negative_control_veto(self):
        sample = self.example()
        for cat in ("burglary", "public-order"):
            sample.by_category[cat].loc["Dorset"] *= 2
        sample.by_category["shoplifting"].loc["Worthing"] *= 3
        rows = pe.score_family(self.reg, self.plans, sample)
        self.assertIn("negative_control", rows[0]["checks_failed"])
        self.assertIn("pretrend", rows[1]["checks_failed"])
        self.assertFalse(any(r["flagged"] for r in rows))

    def test_inclusive_control_threshold(self):
        sample = self.example()
        for cat, target, comparator in (("burglary", 111, 41), ("public-order", 104, 31)):
            values = sample.by_category[cat]
            values.loc["Dorset", "2027-01"] += target
            values.loc["Central Bedfordshire", "2027-01"] += comparator
        row = pe.score_family(self.reg, self.plans, sample)[0]
        self.assertEqual((row["gap_pct"], row["control_gap_pct"]), (16.042, 9.6252))
        self.assertIn("negative_control", row["checks_failed"])
        self.assertFalse(row["flagged"])

    def test_missing_data_withheld_no_substitution(self):
        sample = self.example()
        p = self.plans[0]
        sample.by_category["burglary"].loc[p.names[1:20], "2027-02"] = np.nan
        r = pe.evaluate(self.reg, p, sample)
        self.assertEqual(r["comparison_count"], 60)
        self.assertEqual(r["missing_comparisons"], p.names[1:20])
        sample.by_category["burglary"].loc[p.names[20], "2027-02"] = np.nan
        self.assertEqual(pe.evaluate(self.reg, p, sample)["status"], "withheld")
        sample = self.example()
        sample.forces.loc["dorset", "2027-02"] = 1
        self.assertEqual(pe.evaluate(self.reg, p, sample)["status"], "withheld")
        sample = self.example()
        sample.by_category["burglary"].loc["Dorset", "2027-02"] = np.nan
        self.assertEqual(pe.evaluate(self.reg, p, sample)["status"], "withheld")

    def test_reject_unregistered_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "input.csv"
            header = ",".join(pe.FORCE_COLUMNS)
            row = "2027-01,dorset,Dorset,burglary,10"
            for body in (header + ",extra\n" + row + ",x", header + "\n" + row + "\n" + row,
                         header + "\n" + row[:-2] + "-1", header + "\n" + row.replace("2027", "2026")):
                path.write_text(body)
                with self.assertRaises(ValueError):
                    pe._read(path, pe.FORCE_COLUMNS, "force_id", pe.months(2027))
            with patch.object(pe, "REGISTER", path):
                self.assertRaises(ValueError, pe.read_register)
        with self.assertRaises(ValueError):
            pe.read_followup(self.reg, self.history, None, None, "https://example.com/data/")

    def test_scoring_cli_on_aggregate_fixture_after_holdout(self):
        # Never write generated test data to the project, never change the actual clock.
        with tempfile.TemporaryDirectory() as d:
            dst, frc, out = (Path(d) / s for s in ("district.csv", "force.csv", "out.json"))
            sample = self.example()
            categories = {p.study[k] for p in self.plans for k in ("outcome", "negative_control")}
            areas = {a for p in self.plans for a in [*p.names, *p.study["ring_areas"]]}
            with dst.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(pe.DISTRICT_COLUMNS)
                for a in areas:
                    fid = sample.area_forces[a]
                    for c in categories:
                        for m, count in sample.by_category[c].loc[a].items():
                            if np.isfinite(count):
                                w.writerow([m, a, fid, fid, 0, c, int(count)])
            with frc.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(pe.FORCE_COLUMNS)
                for fid in {sample.area_forces[a] for a in areas}:
                    for m, count in sample.forces.loc[fid].items():
                        if np.isfinite(count):
                            for c in pe.CATEGORIES - {"anti-social-behaviour"}:
                                w.writerow([m, fid, fid, c, int(count) // 13])
            args = ["score", "--districts", str(dst), "--forces", str(frc),
                    "--source", "https://data.police.uk/data/", "--output", str(out)]
            with patch.object(sys, "argv", args), patch.object(pe, "datetime") as dt:
                dt.now.return_value.year = 2027
                with self.assertRaises(SystemExit), patch.object(sys, "stderr", io.StringIO()):
                    pe.main()
                self.assertFalse(out.exists())
                dt.now.return_value.year = 2028
                pe.main()
            item = json.loads(out.read_text())
            self.assertTrue(all(r["status"] == "scored" for r in item["studies"]))
            self.assertEqual(item["followup_source"]["district_sha256"], pe.digest(dst))
            self.assertEqual(item["studies"][0]["result"]["gap_pct"], 0.)
            contents = dst.read_text().splitlines()
            dst.write_text("\n".join(s for s in contents if not s.startswith("2027-12,")) + "\n")
            with self.assertRaisesRegex(ValueError, "twelve"):
                pe.read_followup(self.reg, self.history, dst, frc, "https://data.police.uk/data/")

    def test_unrounded_v3_family(self):
        result = pe.v3_sensitivity()
        self.assertEqual(result["family_size"], 48)
        self.assertEqual(result["survivors"], 0)
        # Rounding first would incorrectly include a fifth raw diagnostic.
        self.assertEqual(result["all_diagnostics_passing_holm"], 4)
        self.assertEqual([x["p_holm"] for x in result["tests"]], [.56109084, .63633908, .06324104])


if __name__ == "__main__":
    unittest.main()
