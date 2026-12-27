"""Release regression tests, independent of browser code."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publish_evaluation import OUT, ROOT, SITE, benchmarks, read, reconcile
from replay_models import check


class ReleaseTests(unittest.TestCase):
    def test_decisions_and_unexpected_fields_fail_closed(self):
        for old,new in [({"n":1},{"n":True}), ({"p_raw":.049999},{ "p_raw":.050001}),
                        ({"flag":False},{"flag":True}), ({"x":[]},{}),
                        ({"weight":2.0},{"weight":2.5}), ({"x":[1,2]},{"x":[1]})]:
            with self.assertRaises(AssertionError):
                check(old,new,tol=0.01)
        check({"metadata":{"runtime_seconds":82},"weight":1.0},
              {"metadata":{"runtime_seconds":70},"weight":1.00001},tol=.01)

    def test_plot_bands_have_separate_local_and_average_bounds(self):
        path = "local.in_space_placebo.fan_envelope.p90"
        check([2.4155]+[0.0]*20, [2.4288]+[0.0]*20, path, .01)
        for new in ([.06]+[0.0]*20, [.006]*21, [None]+[0.0]*20):
            with self.assertRaises(AssertionError):
                check([0.0]*21, new, path, .01)
        with self.assertRaises(AssertionError):
            check([2.4155], [2.4288], "local.series.synthetic", .01)

    def test_historical_differences(self):
        report, months = reconcile()
        self.assertEqual(report,read(SITE/"coverage_audit.json"))
        self.assertEqual(len(set((m["force_id"],m["month"]) for m in months)),4860)
        self.assertEqual(sum(d["archive_reports"] is None for d in months),135)
        self.assertTrue(all(not m["use_for_trend"] for m in months if
                            m["archive_status"]!="present" or m["disagrees"]))
        self.assertEqual({e["force"] for e in report["exceptions"]},{"Greater Manchester","Suffolk"})
        self.assertEqual(len(report["differences"]),5)
        with (OUT/"district_reconciliation.csv").open(newline="") as f:
            self.assertEqual(list(csv.DictReader(f)),
                             [{k:str(v) for k,v in row.items()} for row in report["exceptions"]])

    def test_exported_rankings(self):
        rows=benchmarks(read(ROOT/"results/seasonal_benchmark.json"))
        with (OUT/"review_benchmark.csv").open(newline="") as f:
            self.assertEqual(list(csv.DictReader(f)),[
                {k:str(v) if v is not None else "" for k,v in row.items()} for row in rows])
        for row in rows:
            self.assertAlmostEqual(row["recovered"]/row["trials"],row["recovery"],places=5)

    def test_extension(self):
        data=read(ROOT/"data/historical/validation_extension.json")
        self.assertEqual(len(data["footprints"]),6)
        self.assertEqual(set(a["setting"] for a in data["footprints"]),{"city","rural","suburban"})
        self.assertEqual(len(data["window_months"]),36)
        self.assertEqual(sum(len(a["incidents"]) for a in data["footprints"]),14564)
        for a in data["footprints"]:
            self.assertEqual(a["months_present"],36)
            self.assertTrue(all(m in data["window_months"] and c in a["categories"] and k in a["streets"]
                                for m,c,k in a["incidents"]))

    def test_register_matches_api_asset(self):
        register=(OUT/"prospective_register.json").read_bytes()
        self.assertEqual(register,(ROOT/"data/prospective_events_v4.json").read_bytes())
        digest=hashlib.sha256(register).hexdigest()
        self.assertEqual(digest,read(SITE/"prospective_events_v4.json")["register_sha256"])
        self.assertEqual(digest,"f797fe39fbad634b5154f6aaf4b425b9ebcff73c5bb0b4024013a94fd86294d6")
