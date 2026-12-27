"""Temporal replay invariants and an exact offline snapshot check."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import temporal_benchmark as tb


class ForecastChecks(unittest.TestCase):
    def test_same_daily_rate_and_future_calendar(self):
        days = tb.days(tb.BLOCKS["early"][:42])
        forces = list(map(str, range(10)))
        scales = np.arange(1, 11)[:, None]
        train = days[:30] * scales
        f = tb.forecast(train, forces, days, influence=True)
        for method in tb.METHODS:
            np.testing.assert_allclose(f[method], days[30:]*scales)
        np.testing.assert_allclose(f["omissions"][:, 0], f["pooled"])
        with self.assertRaises(ValueError):
            tb.forecast(train[:, :29], forces, days)

    def test_matching_is_stable_and_never_reuses_a_force(self):
        forces = ["aa", "aa", "bb", "bb", "cc", "dd", "ee", "ff", "gg", "hh", "ii"]
        c = tb.comparators(np.ones(len(forces)), forces)
        np.testing.assert_array_equal(c[0], [2, 4, 5, 6, 7, 8, 9, 10])
        for i, row in enumerate(c):
            self.assertEqual(len({forces[i], *(forces[j] for j in row)}), tb.N_PEERS + 1)
        with self.assertRaises(ValueError):
            tb.comparators(np.ones(10), ["aa"]*10)

    def test_pooling_reduces_spurious_peak_and_removes_one_peer(self):
        days = np.full(42, 30)
        sample = np.full((9, 30), 10)
        sample[0, 29] = 100
        sample[1, 29] = 45
        f = tb.forecast(sample, list(map(str, range(9))), days, influence=True)
        # Last training month has the same phase as the last forecast month.
        self.assertEqual(f["seasonal"][0, -1], 40)
        self.assertLess(f["pooled"][0, -1], 40)
        self.assertGreater(f["pooled"][0, -1], 10)
        self.assertLess(f["omissions"][0, 0, -1], f["pooled"][0, -1])
        self.assertGreater(f["omissions"][0, 1, -1], f["pooled"][0, -1])

    def test_censoring_uses_only_historical_baseline_and_force_quality(self):
        x = np.ones((5, 12))
        x[1, 8] = np.nan
        observed = np.full((5, 12), 100.)
        observed[2, 3] = np.nan
        observed[3, :] = 34
        observed[4, 7] = 251
        baseline = np.full((5, 30), 100.)
        np.testing.assert_array_equal(tb.clean(x, observed, baseline), [1, 0, 0, 0, 0])
        with self.assertRaises(ValueError):
            tb.first(x, np.ones(len(x)))

    def test_calibration_fallback_and_rank(self):
        n = 60
        expected = np.full((n, 12), 10)
        labels = np.arange(n) < 24
        y = expected + np.arange(n)[:, None]
        cal = tb.thresholds(y, {m: expected for m in tb.METHODS}, labels)
        self.assertEqual(cal[True]["local_rows"], 24)
        self.assertEqual(cal[True]["calibration_rows"], 60)
        self.assertEqual(cal[False]["calibration_rows"], 36)
        self.assertEqual(tb.cutoff(np.arange(1, 61)), 55)
        with self.assertRaises(ValueError):
            tb.cutoff(np.arange(29))

    def test_first_crossing_scales_time_and_preserves_direction(self):
        scores = np.array([[2., -3., 7.], [0., 0., 0.], [4., 8., -9.]])
        direction, delay = tb.first(scores, np.full(3, 2.))
        np.testing.assert_array_equal(direction, [-1, 0, 1])
        np.testing.assert_array_equal(delay, [1, -1, 0])
        y = np.tile(np.arange(1, 13), (2, 1))
        np.testing.assert_allclose(tb.residuals(y, np.ones_like(y), 3)[0],
                                   np.arange(3, 33, 3) / np.sqrt(3.5))

    def test_reporting_control_conserves_annual_volume_and_shifts_are_paired(self):
        y = np.array([[31]*12])
        delay = tb.inject(y, "reporting_delay")
        self.assertEqual(delay.sum(), y.sum())
        self.assertEqual(list(delay[0, 3:5]), [16, 46])
        up, down = tb.inject(y, "short_up"), tb.inject(y, "short_down")
        np.testing.assert_array_equal(up-y, y-down)
        self.assertEqual(list(up[0]), [31]*3+[40]*3+[31]*6)
        self.assertEqual(list(tb.inject(y, "persistent_down")[0]), [31]*3+[22]*9)
        self.assertEqual(y.sum(), 31*12)

    def test_simulation_and_first_sign_no_postselection(self):
        actual = np.full((2, 12), 100.)
        actual[0, 3:6] = 10
        expected = np.full((2, 12), 100.)
        alarms = np.ones(2)
        result = tb.score(actual, expected, alarms, alarms,
                          np.zeros((2, tb.REPLICATES), bool))
        self.assertEqual(list(result["persistent_up_wrong"]), [True, False])
        self.assertEqual(list(result["persistent_up_correct"]), [False, True])
        self.assertEqual(list(result["persistent_up_delay"]), [-1, 0])
        self.assertEqual(list(result["coverage"]), [9, 12])


class HistoricalChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(tb.OUTPUT.read_text())

    def test_public_replay_exact(self):
        self.assertEqual(tb.serialise(tb.make()), tb.OUTPUT.read_text())

    def test_date_and_primary_force_blocks_disjoint(self):
        self.assertEqual(tb.BLOCKS["early"] + tb.BLOCKS["late"], sorted(set(tb.TIMELINE)))
        first, second = self.report["blocks"]
        self.assertLess(first["end"], second["start"])
        self.assertFalse(set(first["forces"]) & set(second["forces"]))
        self.assertEqual(len(first["forces"] + second["forces"]), 43)
        self.assertEqual(first["districts"]+second["districts"], self.report["districts"])

    def test_later_counts_and_availability_cannot_change_fits_or_peer_lists(self):
        # Change the entire final year for one category, including a withdrawal.
        panel = tb.load_panel()
        block = self.report["blocks"][0]
        names = sorted(k for k, f in panel.area_forces.items() if f in block["forces"])
        dates = tb.BLOCKS[block["id"]]
        def fit():
            result = []
            for part in (dates[:42], dates[12:]):
                x = tb.extract(panel, names, "burglary", part)
                f = tb.forecast(x.train, x.providers, tb.days(part), influence=True)
                result.append((x, f))
            return result
        before = fit()
        panel.by_category["burglary"].loc[names, dates[42:]] = np.nan
        panel.forces.loc[block["forces"], dates[42:]] = 1.e7
        after = fit()
        self.assertTrue(before[1][0].valid.any())
        self.assertFalse(after[1][0].valid.any())
        np.testing.assert_array_equal(before[0][0].follow, after[0][0].follow)
        np.testing.assert_array_equal(before[0][0].valid, after[0][0].valid)
        for (h1, p1), (h2, p2) in zip(before, after):
            self.assertEqual(h1.names, h2.names)
            for k in p1:
                np.testing.assert_array_equal(p1[k], p2[k])

    def test_reconciliation(self):
        r = self.report
        n = r["overall"]["evaluated"]
        self.assertEqual(len(r["categories"]), 13)
        self.assertEqual(n, sum(q["evaluated"] for b in r["blocks"] for q in b["audit"].values()))
        for grp in ("by_category", "by_volume", "by_block"):
            self.assertEqual(sum(g["evaluated"] for g in r[grp].values()), n)
            for group in r[grp].values():
                size = group["evaluated"]
                self.assertEqual(group["eligible"], size+group["withheld"])
                for method in tb.METHODS:
                    results = group["methods"][method]
                    self.assertAlmostEqual(results["alerts"]*100/size,
                                           results["false_alerts_per_100"], places=3)
                    self.assertLessEqual(results["districts_flagged_any"], group["districts"])
                    self.assertLessEqual(results["coverage_pct"], 100)
                    for key, row in results["scenarios"].items():
                        if key == "reporting_delay":
                            self.assertIsNone(row["correct_pct"])
                        else:
                            self.assertEqual(row["correct"]+row["wrong"]+row["missed"], size)
                            self.assertLessEqual(row["additional_correct_pct"], row["correct_pct"])
                        self.assertLessEqual(row["new_alert_pct"], row["alert_pct"])


if __name__ == "__main__":
    unittest.main()
