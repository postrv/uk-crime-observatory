"""Numerical, holdout and reporting checks for the synthetic benchmark."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
import json
import math
from pathlib import Path
import random
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import seasonal_benchmark as sb


def fixture():
    coords = {str(i): (51.0, -1 + i * 0.001) for i in range(20)}
    train = {s: (int(s) + 1,) + (0,) * 23 for s in coords}
    test = {s: (1,) + (0,) * 11 for s in coords}
    return sb.Panel("example", "test", "city", "burglary", "original", coords, train, test)


class TestForecast(unittest.TestCase):
    def test_shrinkage_calendar_and_rate_ablation(self):
        row = (8,) + (0,) * 11 + (2,) + (0,) * 11
        history = sb.fit_history({"a": row})
        self.assertAlmostEqual(history.dispersion, (36 - 10) / 32)
        self.assertAlmostEqual(history.shares[0], 11 / 22)
        seasonal, flat = sb.forecast(row, history)
        self.assertAlmostEqual(sum(seasonal), sum(flat))
        self.assertAlmostEqual(seasonal[0], 5.25 * (10 + 24 * .5) / 34)
        self.assertGreater(seasonal[0], flat[0])
        self.assertEqual(len(set(flat)), 1)
        self.assertTrue(all(x > 0 for x in sb.forecast((0,) * 24, history)[0]))
        self.assertEqual(sb.fit_history({"a": (1,) * 24}).dispersion, 0)
        self.assertEqual(sb.fit_history({"a": (1,) * 12 + sb.ZERO}).dispersion, 0)
        with self.assertRaises(ValueError):
            sb.fit_history({"a": (1,) * 36})

    def test_deviance_poisson_limit_and_nonzero_dispersion(self):
        score = sb.deviance_score
        self.assertAlmostEqual(score(5, 2, 0), 5 * math.log(2.5) - 3)
        self.assertAlmostEqual(score(5, 2, .5), 5 * math.log(2.5) - 7 * math.log(7 / 4))
        self.assertLess(score(5, 2, .5), score(5, 2, 0))
        self.assertEqual(score(5, 5, 1), 0)
        self.assertLess(score(1, 5, 1), 0)

    def test_reserved_test_months_do_not_change_forecast_or_anchors(self):
        p = fixture()
        changed = replace(p, test={**p.test, "new": (1000,) * 12})
        h = sb.fit_history(p.train)
        def first(panel):
            return next(c for c in sb.candidates(panel.test, h, panel.train, panel.name)
                        if c.site == "0" and c.window == 0)
        self.assertEqual(first(p).scores[:2], first(changed).scores[:2])
        bins = sb.volume_deciles(changed.train, changed.name)
        self.assertEqual([len(b) for b in bins], [2] * 10)
        self.assertEqual([s for b in bins for s in b], list(map(str, range(20))))
        with self.assertRaises(ValueError):
            sb.volume_deciles({"x": (0,) * 24}, p.name)

    def test_sparse_ties_do_not_exclude_any_decile(self):
        tied = {str(i): (1,) + (0,) * 23 for i in range(19)}
        groups = sb.volume_deciles(tied, ("a", "b"))
        self.assertEqual(Counter(s for g in groups for s in g), Counter(tied.keys()))
        self.assertEqual(len(groups), 10)
        self.assertEqual(min(map(len, groups)), 1)
        self.assertEqual(groups, sb.volume_deciles(dict(reversed(list(tied.items()))), ("a", "b")))


class TestReview(unittest.TestCase):
    def test_recurrence_pair_excess_and_raw_counts(self):
        test = {"s": (3, 2) + (0,) * 10, "t": (1, 4) + (0,) * 10}
        pool = sb.candidates(test, sb.fit_history({}), {}, ("area", "cat"))
        a, b = [c for c in pool if c.site == "s"][:2]
        self.assertAlmostEqual(a.scores[2][0], 3 - 10 * 6 / 45)
        self.assertAlmostEqual(b.scores[2][0], 6 - 10 * 4 * 6 / 45)
        self.assertEqual((a.scores[3:], b.scores[3:]), (((5, 3), (3,)), ((5, 5), (5,))))
        self.assertEqual(len(sb.WINDOWS), 23)
        self.assertNotIn((11, 0), sb.WINDOWS)

    def test_matching_requires_two_injected_reports_at_one_point(self):
        self.assertFalse(sb.labels({"x": (1, 0, 1) + (0,) * 9, "y": (1,) + (0,) * 11}))
        self.assertEqual(sb.labels({"x": (1, 1) + (0,) * 10}), {("x", 1)})
        self.assertEqual(sb.labels({"x": (2,) + (0,) * 11}), {("x", 0), ("x", 1)})

    def test_exact_ranked_ap_and_one_window_per_point(self):
        order = [sb.Candidate(s, w, ((5,),), tie) for s, w, tie in
                 (("a", 1, 4), ("a", 2, 3), ("b", 1, 2), ("c", 1, 1))]
        positives = {("a", 2), ("b", 1)}
        distinct = sb.evaluate(order, positives, True)
        repeated = sb.evaluate(order, positives, False)
        # At point a the best-ranked window misses. The target still counts.
        self.assertAlmostEqual(distinct.ap, .5 / 2)
        self.assertAlmostEqual(repeated.ap, (.5 + 2 / 3) / 2)
        self.assertEqual(distinct.hits, (0, 1, 1))
        self.assertEqual(distinct.reviews, (1, 3, 3))
        self.assertEqual(repeated.hits, (0, 2, 2))
        self.assertEqual(repeated.reviews, (1, 3, 4))
        self.assertEqual(sb.evaluate(order, set(), True).ap, 0)

    def test_generation_is_balanced_reproducible_and_keeps_misses(self):
        p = fixture()
        background = p.test.copy()
        rows = list(sb.run_panel(p))
        self.assertEqual(rows, list(sb.run_panel(p)))
        self.assertEqual(p.test, background)
        self.assertEqual(len(rows), 80)
        self.assertEqual(len({(t["scenario"], t["size"], t["decile"]) for t in rows}), 80)
        self.assertTrue(all(t["observed"] == int(t["size"]) and t["recoverable"]
                            for t in rows if t["scenario"] == "compact"))
        self.assertTrue(any(t["observed"] < int(t["size"]) for t in rows))
        added, fallback = sb.inject(p, "0", "dispersed", 4, random.Random(1))
        self.assertFalse(fallback)
        self.assertTrue(set(added) <= {"0", "1", "2"})
        self.assertFalse(sb.trial(p, sb.fit_history(p.train), {})[0])

    def test_area_bootstrap_paired_methods_and_single_cluster(self):
        yes = sb.Result(1, (1, 1, 1), sb.BUDGETS)
        no = sb.Result(0, (0, 0, 0), sb.BUDGETS)
        def record(area, value):
            methods = dict.fromkeys(sb.METHODS, value)
            methods["busy"] = no
            return dict(area=area, panel=(area, "cat"), recoverable=True, fallback=False,
                        observed=4, distinct=methods)
        rows = [record("a", yes)] * 3 + [record("b", no)]
        result = sb.summary(rows)["methods"]["seasonal"]["top_3"]
        self.assertEqual(result["recall"], 0.75)
        self.assertEqual(result["precision"], 0.25)
        self.assertEqual(result["ci95"], [0, 1])
        self.assertEqual(result["delta_vs_busy_ci95"], [0, 1])
        self.assertEqual(result["delta_vs_count_ci95"], [0, 0])
        self.assertIsNone(sb.summary(rows[:3])["methods"]["seasonal"]["top_3"]["ci95"])


class TestArchive(unittest.TestCase):
    def test_no_overlap_and_complete_calendar(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            doc = json.loads(sb.EXTENSION.read_bytes())
            doc["footprints"][0]["force_id"] = json.loads(sb.ORIGINAL.read_bytes())["footprints"][0]["force_id"]
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "overlaps original force"):
                sb.load_inputs(sb.ORIGINAL, path)
            doc["window_months"][5] = doc["window_months"][6]
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "36 consecutive"):
                sb.load_inputs(sb.ORIGINAL, path)

    def test_published_coverage_and_denominators(self):
        d = json.loads(sb.OUTPUT.read_bytes())
        panels, months, sources = sb.load_inputs(sb.ORIGINAL, sb.EXTENSION)
        self.assertEqual(d["design"]["sources"], sources)
        self.assertEqual(d["design"]["train_months"], months[:24])
        self.assertEqual(d["design"]["test_months"], months[24:])
        self.assertEqual(d["design"]["panels"], [sb.inventory(p) for p in panels])
        self.assertEqual(len(panels), 26)
        self.assertEqual(d["overall"]["n_trials"], 80 * len(panels))
        self.assertEqual(d["by_split"]["held_out"]["n_trials"], 1440)
        self.assertEqual(d["held_out"]["at_least_50_train_reports"]["n_trials"], 1200)
        for group in ("by_split", "by_decile", "by_size", "by_area", "by_category", "by_scenario", "by_setting"):
            self.assertEqual(sum(x["n_trials"] for x in d[group].values()), d["overall"]["n_trials"])
        for method in sb.METHODS:
            out = d["by_split"]["held_out"]["methods"][method]
            self.assertEqual(out["top_1"], d["held_out"]["repeated_windows"]["methods"][method]["top_1"])
            self.assertLessEqual(out["top_1"]["recovered"], out["top_3"]["recovered"])
            self.assertLessEqual(out["top_3"]["recovered"], out["top_5"]["recovered"])
            self.assertLessEqual(out["top_5"]["recovered"], d["by_split"]["held_out"]["n_recoverable"])
            self.assertEqual(out["top_3"]["n_reviews"], 4320)
            self.assertAlmostEqual(out["top_3"]["recall"], out["top_3"]["recovered"] / 1440, places=5)


if __name__ == "__main__":
    unittest.main()
