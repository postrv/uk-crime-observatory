"""Fictional support, common-draw, temporal and aggregate checks."""
from collections import Counter
import json
import unittest

import dispersion as d


def synthetic():
    # An invented line of sites. The last training record shares coordinates.
    streets = {str(i): {"lat": 0., "lng": .001 * min(i, 3)} for i in range(5)}
    streets["5"] = {"lat": 0., "lng": 5.}
    records = [Counter() for _ in range(36)]
    records[0].update("actual:" + p for p in streets)
    return d.monthly.Panel("synthetic", "example", tuple(map(str, range(36))), records), streets


class Dispersion(unittest.TestCase):
    def test_training_only_and_distinct_coordinates(self):
        p, coords = synthetic()
        groups, info = d.support(p, coords)
        self.assertEqual(info["historical_coordinates"], 5)
        self.assertEqual(info["supported_coordinates"], 4)
        self.assertEqual(len(groups), 4)
        for g in groups:
            self.assertEqual(len({coords[x.removeprefix("actual:")]["lng"] for x in g}), 4)
            self.assertNotIn("actual:5", g)
        # A future point lacks a lookup and must never be accessed for selection.
        p.observations[24]["actual:new"] = 99
        self.assertEqual((groups, info), d.support(p, coords))

    def test_no_distant_fallback(self):
        p, coords = synthetic()
        del p.observations[0]["actual:1"]
        self.assertEqual(d.support(p, coords)[0], [])

    def test_same_draws_across_all_partitions(self):
        p, coords = synthetic()
        groups, _ = d.support(p, coords)
        for size in d.SIZES:
            for start in (0, 9):
                pts, records = d.draw(p.name, groups, size, start, 0)
                self.assertEqual((pts, records), d.draw(p.name, groups, size, start, 0))
                for k in d.PARTITIONS:
                    current = d.partition(pts, records, k)
                    self.assertEqual(len(current), k)
                    self.assertEqual(list(map(sum, zip(*current.values()))),
                                     [records.count((i, True)) for i in range(12)])
                    self.assertLessEqual(max(map(sum, current.values())), size // k)

    def test_temporal_decisions_do_not_look_ahead(self):
        p, _ = synthetic()
        before = d.monthly.replay(p, {})
        p.observations[30]["actual:new"] = 900
        after = d.monthly.replay(p, {})
        self.assertEqual(before[:6], after[:6])
        self.assertNotEqual(before[6], after[6])

    def test_repeated_views_and_spatial_exposure(self):
        picks = [{("count", 1): {"a", "b"}}] * 3
        a = {"a": [1, 0, 0]}
        self.assertEqual(d.measure(picks, a, 0, "count"),
                         dict(direct=False, two_visible=False, two_points=False))
        a["b"] = [0, 1, 0]
        self.assertEqual(d.measure(picks, a, 0, "count"),
                         dict(direct=False, two_visible=True, two_points=True))
        a = {"a": [2, 0, 0]}
        self.assertEqual(d.measure(picks, a, 0, "count"),
                         dict(direct=True, two_visible=True, two_points=False))
        picks[0] = {("count", 1): set()}
        self.assertEqual(d.measure(picks, a, 0, "count"),
                         dict(direct=False, two_visible=True, two_points=False))

    def test_frozen_sources_and_report_bounds(self):
        d.verify()
        doc = json.loads((d.HERE / "aggregate.json").read_bytes())
        self.assertEqual(doc["runner_sha256"], d.monthly.digest(d.HERE / "dispersion.py"))
        self.assertEqual(doc["pooled"]["trials_per_partition"], 960)
        self.assertEqual(doc["by_nominal_size"]["4"]["4"]["structurally_possible"], 0)
        for data in (doc["pooled"], *doc["by_nominal_size"].values()):
            for k in "124":
                self.assertEqual(sum(data[k]["occupied_points"].values()), data["trials_per_partition"])
                for m, x in data[k]["methods"].items():
                    self.assertLessEqual(x["direct"], data[k]["structurally_possible"])
                    self.assertLessEqual(x["direct"], x["two_visible"])
                    self.assertLessEqual(x["two_points"], x["two_visible"])
                    self.assertLessEqual(x["two_visible"], data["at_least_two_retained"])
                    self.assertEqual(x["direct"] - data["1"]["methods"][m]["direct"],
                                     x["paired_gains"] - x["paired_losses"])


if __name__ == "__main__":
    unittest.main()
