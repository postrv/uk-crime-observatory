"""Independent numerical checks and regression tests for the revised national model."""
import csv
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy import integrate, special, stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats.all_crime_observatory_model import (
    adjust_screen, bh_fdr, predictive_p, prepare_screen,
)


class TestWorkingDistribution(unittest.TestCase):
    def test_sparse_guards(self):
        fits, tests = prepare_screen([1, 0], [1, 100], [0, .1])
        self.assertFalse(fits.any() or tests.any())
        fits, tests = prepare_screen([0, 1, 10, 5], [100, 100, 100, 100], [0, .5, 10, 99])
        self.assertEqual(fits.tolist(), [False, True, True, True])
        self.assertEqual(tests.tolist(), [False, False, True, False])
        with self.assertRaises(ValueError):
            prepare_screen([2], [1], [0.1])

    def test_predictive_tails_against_adaptive_integration(self):
        for y, n, p, sd in ((0, 20, .25, .4), (20, 20, .65, .4), (10, 100, .06, .21),
                            (154, 1065, .01977, .44), (76000, 900000, .088, .21)):
            def tail(z, upper):
                rate = special.expit(special.logit(p) + sd * z)
                v = stats.binom.sf(y - 1, n, rate) if upper else stats.binom.cdf(y, n, rate)
                return v * math.exp(-.5*z*z) / math.sqrt(2*math.pi)
            ref = min(1., 2 * min(integrate.quad(tail, -12, 12, args=(upper,),
                                                epsabs=1e-14, points=[0])[0]
                                    for upper in (False, True)))
            obs = predictive_p([y], [n], [p], sd)[0]
            self.assertAlmostEqual(obs, ref, delta=max(1e-12, ref * 1e-7))

    def test_overdispersed_tails_and_sparse_omissions(self):
        y, n, p = [15], [100], [.07]
        self.assertAlmostEqual(predictive_p(y, n, p, 0)[0], 2 * stats.binom.sf(14, 100, .07))
        self.assertGreater(predictive_p(y, n, p, .5)[0], predictive_p(y, n, p, 0)[0])
        rows = [{"p_od": p, "fdr_q_family": None} for p in (.001, .08, None, .001, .92)]
        group = {"charge": {"forces": dict(enumerate(rows[:2]))}}
        group2 = {"other": {"forces": dict(enumerate(rows[2:]))}}
        self.assertEqual(adjust_screen({"a": group, "b": group2}), 4)
        self.assertIsNone(rows[2]["fdr_q_family"])
        by = [r["fdr_q_family"] for r in rows if r["p_od"] is not None]
        bh = bh_fdr([.001, .08, .001, .92])
        np.testing.assert_allclose(by, np.minimum(1., bh * (1 + .5 + 1/3 + .25)))


class TestNationalSnapshot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "results/all_crime_revised.json").read_text())
        cls.periods = cls.data["periods"]

    def test_model_coverage_and_numerical_diagnostics(self):
        blocks = [v for period in self.periods.values() for group in period.values()
                  for v in group.values()]
        self.assertEqual(len(blocks), 336)
        fitted = [b["hierarchical_model"] for b in blocks if b["hierarchical_model"]["n_forces_modelled"]]
        self.assertEqual(len(fitted), 330)
        self.assertTrue(self.data["verification"]["all_mcmc_pass"])
        self.assertLess(max(h["max_marginal_edge_mass"] for h in fitted), 1e-4)
        for t, period in self.periods.items():
            rows = [r for group in period.values() for b in group.values() for r in b["forces"].values()]
            self.assertEqual(sum(r["p_od"] is not None for r in rows),
                             self.data["metadata"]["n_tests_by_period"][t])
            for r in rows:
                if r["model_status"] != "FITTED":
                    self.assertIsNone(r["shrunk_pct"])
                    self.assertIsNone(r["fdr_q_family"])
                    continue
                self.assertLessEqual(r["ci95"][0], r["shrunk_pct"])
                self.assertLessEqual(r["shrunk_pct"], r["ci95"][1])
                self.assertLessEqual(r["pend_min_pp"], r["raw_gap_pp"])
                self.assertLessEqual(r["raw_gap_pp"], r["pend_max_pp"])
                self.assertAlmostEqual(r["pend_max_pp"] - r["raw_gap_pp"],
                                       100 * r["pending"] / r["recorded"], delta=.00011)

    def test_exact_case_mix_except_unmatched_exposure(self):
        met = self.periods["June 2026"]["all_recorded_crime"]["charge"]["forces"]["Metropolitan Police"]
        self.assertEqual(met["n_fallback"], 2)
        self.assertEqual(met["recorded"], 916555)
        self.assertAlmostEqual(met["exp_pct"], 100 * 81226.286308 / met["recorded"], places=4)
        case = self.periods["June 2026"]["homicide"]["victim_attrition"]["forces"]["Humberside"]
        self.assertEqual((case["recorded"], case["observed"], case["exp_pct"]), (1, 1, 0))
        self.assertEqual(case["model_status"], "SPARSE_OUTCOME")
        self.assertIsNone(case["z_od"])
        self.assertIsNone(case["fdr_q_family"])

    def test_source_counts_in_all_three_periods(self):
        path = ROOT / "data/all_crime_outcomes/all_crime_outcomes.csv"
        with path.open(newline="") as source:
            for row in csv.DictReader(source):
                if row["year_ending"] not in self.periods:
                    continue
                period = self.periods[row["year_ending"]]
                for metric in period[row["offence_id"]].values():
                    cell = metric["forces"][row["force"]]
                    self.assertEqual(cell["recorded"], int(row["recorded"]))
                    self.assertEqual(cell["pending"], int(row["pending"]))
        for profile in self.data["force_profiles"].values():
            if profile["suppress_per_capita_default"]:
                self.assertIsNone(profile["all_recorded_crime_ye26"]["rate_per_100k"])


if __name__ == "__main__":
    unittest.main()
