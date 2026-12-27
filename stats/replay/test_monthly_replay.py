"""Offline regression tests. Tiny artificial fixtures never leave memory."""
from collections import Counter
from dataclasses import replace
import json
import math
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import monthly_replay as mr


def artificial():
    records = [Counter({"a": 2, "b": 1, "c": 4, "d": 1}) for _ in range(36)]
    return mr.Panel("example", "vehicle-crime", tuple(map(str, range(36))), records)


class Chronology(unittest.TestCase):
    def test_future_changes_cannot_change_earlier_outputs(self):
        panels, _ = mr.load(HERE.parents[1]/"data/historical/validation_fresh.json")
        for p in panels:
            pristine = mr.replay(p, {})
            for stop in (1, 6, 11):
                modified = replace(p, observations=p.observations[:24 + stop] +
                                   [Counter({"never-seen": 500}) for _ in range(12-stop)])
                self.assertEqual(mr.replay(modified, {})[:stop], pristine[:stop])
                self.assertEqual(mr.plant(modified, "warm", 8, 9, 3), mr.plant(p, "warm", 8, 9, 3))
                self.assertTrue(all("never-seen" not in v for q in pristine[:stop] for v in q.values()))

    def test_future_injections_cannot_change_earlier_decisions(self):
        p = artificial()
        planted = {"future": [0]*10 + [500, 500]}
        a, b = mr.replay(p, planted), mr.replay(p, {})
        self.assertEqual(a[:10], b[:10])
        self.assertTrue(all("future" in q for q in a[10].values()))
        self.assertFalse(any("future" in row for row in p.observations))

    def test_history_rolls_and_only_current_points_are_candidates(self):
        p = artificial()
        p.observations[0]["expired"] = 20000
        p.observations[24] = Counter({"first-time": 1})
        self.assertTrue(all(picks == {"first-time"} for picks in mr.replay(p, {})[0].values()))
        clean = replace(p, observations=[Counter()] + p.observations[1:])
        self.assertEqual(mr.replay(p, {})[1:], mr.replay(clean, {})[1:])
        self.assertTrue(all(not picks for picks in mr.decide(p.observations[:24], {}, p.name, "x").values()))
        self.assertRaises(ValueError, mr.historical, p.observations[:23])

    def test_paired_loads_and_cold_starts(self):
        p = artificial()
        pre = set().union(*p.observations[:24])
        for placement in ("warm", "cold"):
            for t in range(10):
                a, b = [mr.plant(p, placement, 8, t, k) for k in (1, 3)]
                self.assertEqual(a, dict(list(b.items())[:1]))
                self.assertEqual(len(b), 3)
                self.assertTrue(set(b) <= pre if placement == "warm" else set(b).isdisjoint(pre))
                for x in b.values():
                    self.assertEqual(sum(x), sum(x[t:t+3]))
                    self.assertLessEqual(sum(x), 8)
        self.assertRaises(ValueError, mr.plant, replace(p, observations=[Counter(a=1)]*36), "warm", 4, 0, 3)


class Scores(unittest.TestCase):
    def test_calendar_moments_match_dense_formula(self):
        h = [Counter({"a": i % 7, "b": i % 2}) for i in range(24)]
        c, total, share, dispersion = mr.historical(h)
        self.assertEqual(c, sum(h, Counter()))
        self.assertEqual(total, sum(c.values()))
        self.assertAlmostEqual(share, (1 + sum(h[0].values()) + sum(h[12].values())) / (12 + total))
        terms = [(h[i][s], h[i+12][s]) for s in ("a", "b") for i in range(12)]
        self.assertAlmostEqual(dispersion, max(0, sum((x-y)**2-x-y for x,y in terms))/sum(2*x*y for x,y in terms))
        mu = (c["a"]+.5)/2 * (h[0]["a"]+h[12]["a"]+24*share)/(c["a"]+24)
        size = 1/(dispersion+1/(c["a"]+.5))
        expected = 9*math.log(9/mu) - (9+size)*math.log((9+size)/(mu+size))
        self.assertAlmostEqual(mr.seasonal_score(9,c["a"],h[0]["a"]+h[12]["a"],share,dispersion), expected)

    def test_actual_pair_and_count_rank_independent_check(self):
        panels, _ = mr.load(HERE.parents[1]/"data/historical/validation_fresh.json")
        for p in panels:
            for t, q in enumerate(mr.replay(p, {}), 24):
                a, b = p.observations[t], p.observations[t-1]
                totals = sum(p.observations[t-24:t+1], Counter())
                X, Y = sum(a.values()), sum(b.values())
                prob = (math.comb(X,2)+X*Y)/max(1,math.comb(sum(totals.values()),2))
                for method in ("recurrence", "count"):
                    def score(s):
                        tie = mr.seed("tie", p.name, p.calendar[t], s)
                        if method == "count":
                            return (a[s]+b[s], tie)
                        obs = math.comb(a[s],2) + a[s]*b[s]
                        return (round(obs-math.comb(totals[s],2)*prob, 11), obs, tie)
                    expected = set(sorted(a, key=score, reverse=True)[:3])
                    self.assertEqual(q[method, 1], expected)

    def test_ties_and_no_series(self):
        tied = Counter({str(i): 1 for i in range(6)})
        v = mr.decide([Counter()]*24, tied, ("x","y"), "m")
        for m in mr.METHODS:
            self.assertEqual(len(v[m, 1]), 3)
            self.assertFalse(v[m, 1] & v[m, -1])
        panel = artificial()
        rows = mr.summary([mr.trial(panel, mr.replay(panel, {}))])
        self.assertIsNone(rows["paired"])
        self.assertNotIn("recovery", rows["methods"]["count"])
        self.assertEqual(rows["methods"]["count"]["occupied_slots"], 36)

    def test_first_detection_needs_current_contribution_and_one_pair(self):
        yes = [{("count",1): {"target"}} for _ in range(12)]
        def lag(x):
            return mr.first_hit(yes, "target", x, 0, "count")
        self.assertIsNone(lag([1,0,1]))
        self.assertIsNone(lag([0,0,0]))
        self.assertFalse(mr.eligible([2,0], 1))
        self.assertIsNone(lag([1,0,0,2]))
        self.assertEqual(lag([2,1,1]), 0)
        self.assertEqual(lag([1,1,0]), 1)
        self.assertEqual(lag([0,1,1]), 2)


class Published(unittest.TestCase):
    def test_lock_aggregate_and_denominators(self):
        mr.lock()
        result = json.loads((HERE/"monthly_results.json").read_text())
        self.assertEqual(result["protocol_sha256"], mr.LOCK)
        self.assertEqual(result["input_sha256"], mr.digest(HERE.parents[1]/"data/historical/validation_fresh.json"))
        self.assertEqual(result["scorer_sha256"], mr.digest(HERE/"monthly_replay.py"))
        self.assertEqual(result["unchanged"]["trials"], 12)
        main = result["planted"]
        self.assertEqual((main["trials"], main["series"], main["recoverable"]), (960,1920,1866))
        self.assertEqual(sum(main["paired"].values()), main["series"])
        self.assertEqual(main["paired"]["both"] + main["paired"]["count_only"], main["methods"]["count"]["detected"])
        self.assertEqual(main["paired"]["both"] + main["paired"]["recurrence_only"], main["methods"]["recurrence"]["detected"])
        for r in main["methods"].values():
            self.assertLessEqual(r["detected"], main["recoverable"])
            self.assertEqual(r["detected"],r["cumulative_detections"][-1])
            self.assertEqual(r["occupied_slots"] + r["unused_slots"], 960*36)
        for field in ("load", "size", "category", "placement", "area"):
            self.assertEqual(sum(v["series"] for v in result["by_"+field].values()), 1920)


if __name__ == "__main__":
    unittest.main()
