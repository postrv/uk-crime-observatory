"""Checks for the pooled accommodation study: estimators, plan and publication limits."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import accommodation as study  # noqa: E402


def synthetic(effect=0.05, seed=7):
    rng = np.random.default_rng(seed)
    rows = []
    for a in range(60):
        level, base, pop = rng.normal(6, 1), rng.uniform(0, 3), rng.uniform(5e4, 5e5)
        for t in range(10):
            if a % 7 == 0 and t > 7:
                continue
            x = base + rng.normal(0, 0.5)
            rows.append({"area": f"a{a}", "force": f"f{a % 6}", "quarter": f"q{t}", "population": pop, "x": x,
                         "z": rng.normal(), "y": level + 0.3 * base + 0.1 * t * (a % 6) + effect * x + rng.normal(0, 0.05)})
    return pd.DataFrame(rows)


class Estimators(unittest.TestCase):
    def test_fixed_effects_match_dummy_regression(self):
        d = synthetic()
        fit = study.panel_fit(d, ["x", "z"])
        dummies = pd.get_dummies(d[["area"]].assign(cell=d.force + d.quarter), drop_first=True).to_numpy(float)
        X = np.column_stack([d[["x", "z"]].to_numpy(), np.ones(len(d)), dummies])
        sw = np.sqrt(d.population.to_numpy())
        beta = np.linalg.lstsq(X * sw[:, None], d.y.to_numpy() * sw, rcond=None)[0]
        np.testing.assert_allclose(fit["beta"], beta[:2], atol=1e-7)
        self.assertAlmostEqual(fit["beta"][0], 0.05, delta=0.01)
        self.assertEqual(fit["df"], 59)

    def test_clustered_errors_match_sandwich(self):
        rng = np.random.default_rng(1)
        g = np.repeat(np.arange(20), 5)
        X, y, w = rng.normal(size=(100, 1)), rng.normal(size=100), np.ones(100)
        fit = study.clustered(y, X, w, g, [np.zeros(100, int)], 1)
        Xc, yc = X - X.mean(), y - y.mean()
        b = (Xc[:, 0] @ yc) / (Xc[:, 0] @ Xc[:, 0])
        meat = sum((Xc[g == i, 0] @ (yc - b * Xc[:, 0])[g == i]) ** 2 for i in range(20))
        expected = np.sqrt(meat * 20 / 19 * 99 / 98) / (Xc[:, 0] @ Xc[:, 0])
        self.assertAlmostEqual(fit["se"][0], expected, places=10)

    def test_hc3(self):
        rng = np.random.default_rng(2)
        x = rng.normal(size=50)
        y, w = x + rng.normal(size=50), rng.uniform(1, 3, 50)
        fit = study.robust(y, x[:, None], w)
        X = np.column_stack([x, np.ones(50)]) * np.sqrt(w)[:, None]
        bread = np.linalg.inv(X.T @ X)
        e = y * np.sqrt(w) - X @ fit["beta"]
        h = np.diag(X @ bread @ X.T)
        cov = bread @ (X.T * (e / (1 - h)) ** 2) @ X @ bread
        np.testing.assert_allclose(fit["se"], np.sqrt(np.diag(cov)))

    def test_holm(self):
        np.testing.assert_allclose(study.holm([0.01, 0.04, 0.03, 0.5]), [0.04, 0.09, 0.09, 0.5])

    def test_bins_follow_the_slope(self):
        rng = np.random.default_rng(3)
        X = rng.normal(5, 1, (400, 2))
        y = 2 + 0.2 * X[:, 0] - 0.5 * X[:, 1] + rng.normal(0, 0.01, 400)
        points = np.array(study.cross_bins(study.robust(y, X, np.ones(400)), 0))
        self.assertAlmostEqual(np.polyfit(points[:, 0], points[:, 1], 1)[0], 0.2, delta=0.01)
        self.assertAlmostEqual(points[:, 1].mean(), y.mean(), delta=0.01)


class Published(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = study.OUT.read_text(encoding="utf-8")
        cls.result = json.loads(cls.text)

    def test_family_and_readings(self):
        self.assertEqual(len(self.result["within"]), 12)
        self.assertEqual(len(self.result["hmo"]), 6)
        for family, pick in ((self.result["within"], lambda r: r), (self.result["hmo"], lambda r: r["adjusted"])):
            for row, adjusted in zip(family, study.holm([pick(r)["p"] for r in family])):
                self.assertAlmostEqual(row["p_holm"], adjusted, delta=1e-3)
                self.assertEqual(row["reading"] == "none", row["p_holm"] >= 0.05)
                self.assertLess(pick(row)["low"], pick(row)["high"])

    def test_no_individual_area_is_published(self):
        areas = pd.read_csv(study.INPUTS / "areas.csv")
        allowed = set(areas.force) | set(areas.region)
        for name in set(areas.area) - allowed:
            self.assertNotIn(f'"{name}"', self.text)
        for row in self.result["within"] + self.result["between"] + self.result["hmo"]:
            self.assertGreaterEqual(row["areas"], 150)
            for key, value in row.items():
                if key.startswith("bins"):
                    self.assertEqual(len(value), 10)

    def test_inputs_match_manifest(self):
        import hashlib
        manifest = json.loads((study.INPUTS / "sources.json").read_text())
        for name, meta in manifest["extracts"].items():
            self.assertEqual(hashlib.sha256((study.INPUTS / name).read_bytes()).hexdigest(), meta["sha256"], name)
        self.assertEqual(hashlib.sha256((study.INPUTS / "PROTOCOL.md").read_bytes()).hexdigest(),
                         self.result["protocol_sha256"])


if __name__ == "__main__":
    unittest.main()
