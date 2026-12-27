"""Offline historical, archive, chronology and queue membership checks."""
import csv
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import vintage_capture as vc
from pipeline import vintage_monitor as monitor
from pipeline import vintages as v


class TestRangeAndCapture(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(vc.months("2026-01", 2), ["2025-12","2026-01"])
        self.assertEqual(vc.months("2026-10", 36)[0],"2023-11")
        for invalid in ("2026-00", "../zip", "2026-13", "2020-2"):
            with self.assertRaises(ValueError):
                vc.months(invalid)

    def test_no_cross_version_range_or_short_reads(self):
        h = {"Content-Range": "bytes 3-5/10", "ETag": '"versionA"'}
        vc.validate_range(h, b"123", 3, 3, '"versionA"', 10)
        for body, offset, etag in [(b"12",3,'"versionA"'), (b"123",4,'"versionA"'),
                                   (b"123",3,'"versionB"')]:
            with self.assertRaises(ValueError):
                vc.validate_range(h, body, offset, 3, etag, 10)

    def test_member_counts_row_invariance_and_exclusions(self):
        area = v.AREAS["essex"]
        def make(rows):
            s = StringIO()
            writer = csv.writer(s)
            writer.writerow(["Month","Longitude","Latitude","Location","Crime type"])
            writer.writerows(rows)
            return vc.extract(s.getvalue().encode(), "2026-09", area)
        rows = [["2026-09",area["center_lng"],area["center_lat"],"Fixture","Burglary"],
                ["2026-09",area["center_lng"],area["center_lat"],"Fixture","Vehicle crime"],
                ["2026-09",0,0,"Not here","Burglary"],
                ["2026-09","","","Unknown","Burglary"]]
        a = make(rows)
        self.assertEqual(a["rows"],4)
        self.assertEqual(a["counts"], make(reversed(rows))["counts"])
        self.assertEqual(a["counts"]["burglary"], a["counts"]["vehicle-crime"])
        self.assertEqual(sum(a["counts"]["burglary"].values()),1)
        self.assertNotIn("Fixture",json.dumps(a))
        rows[0][0] = "2026-10"
        with self.assertRaises(ValueError):
            make(rows)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            p = Path(work)/"2026-10.json"
            p.write_bytes(b"retained")
            with self.assertRaises(FileExistsError):
                vc.write_snapshot(Path(work),{"source":{"month":"2026-10"}})
            self.assertEqual(p.read_bytes(),b"retained")


class TestReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frozen = v.make()
        cls.ref = json.loads((v.DIR/"2026-10.json").read_bytes())

    def test_offline_aggregate_invariants(self):
        z = self.frozen
        self.assertEqual(json.loads(v.OUT.read_bytes()), z)
        self.assertEqual(z["releases_expected"], 11)
        self.assertEqual(z["provider_months_compared"] + z["missing_provider_months"], 66)
        self.assertEqual(z["panels_compared"] + z["panels_withheld"], 132)
        self.assertEqual(z["provider_months_revised"],2)
        self.assertEqual((z["original_reports"],z["revised_reports"]),(3057,3053))
        for values in z["methods"].values():
            self.assertEqual(values["slots_original"]-values["removed"]+values["added"],
                             values["slots_revised"])
            self.assertEqual(values["queues_changed"],2)
        for k in ('"counts":','"csv_sha256":','"location":'):
            self.assertNotIn(k, json.dumps(z))

    def test_missing_upload_is_not_an_empty_queue(self):
        july = next(r for r in self.frozen["releases"] if r["month"]=="2026-07")
        skip = next(p for p in july["providers"] if p["force"]=="north-yorkshire")
        self.assertIsNone(skip["original_rows"])
        self.assertEqual(skip["revised_rows"],6077)
        self.assertEqual(skip["unavailable_original"],["2026-07"])
        self.assertEqual((july["panels_compared"],july["panels_withheld"]),(10,2))

    def test_missing_release_recorded_not_imputed(self):
        with tempfile.TemporaryDirectory() as d:
            for month in ("2026-10","2026-09"):
                shutil.copy(v.DIR/(month+".json"), d)
            a = v.make(Path(d))
            self.assertEqual(a["releases_available"],1)
            self.assertEqual(len(a["missing_releases"]),10)
            self.assertEqual(a["panels_unavailable_release"],120)
            self.assertEqual(a["panels_compared"],12)
            self.assertNotIn("methods",a["releases"][0])

    def test_target_month_without_backfill_or_future_leakage(self):
        single = json.loads((v.DIR/"2026-09.json").read_bytes())
        force = "leicestershire"
        before = v.pair(force,"2026-09",single,self.ref)
        future = {"providers": {force: {**self.ref["providers"][force],"2026-10":None}}}
        self.assertEqual(before,v.pair(force,"2026-09",single,future))
        single["providers"][force]["2025-08"] = None
        details, r = v.pair(force,"2026-09",single,self.ref)
        self.assertIn("2025-08",details["unavailable_original"])
        self.assertEqual(r["panels_compared"],0)
        self.assertEqual(r["provider_months_compared"],1)

    def test_abnormally_small_or_empty_uploads(self):
        self.assertEqual(v.withheld([{"rows":100}]*21+[None,{"rows":0},{"rows":14},{"rows":15}]),
                         [21,22,23])

    def test_partial_aggregate_preserves_changed_queue_sizes(self):
        old = {(k,s):{"a","b","c"} for k in v.m.METHODS for s in [-1,1]}
        new = {(k,s):{"c","d"} for k in v.m.METHODS for s in [-1,1]}
        for row in v.compare_queues(old,new).values():
            self.assertEqual((row["removed"],row["added"],row["queues_changed"]), (2,1,1))

    def test_repeat_monitor_keeps_frozen_reference_and_flags_replacements(self):
        altered = {**self.ref, "source":{**self.ref["source"],"etag":"replacement"}}
        with redirect_stdout(StringIO()), tempfile.TemporaryDirectory() as d, patch.object(vc,"available",return_value=["2026-10"]), \
                patch.object(monitor,"capture",return_value=altered):
            with self.assertRaisesRegex(ValueError, "differs from the pinned"):
                monitor.monitor(Path(d))
            self.assertTrue(json.loads((Path(d)/"observation.json").read_text())
                            ["latest_differs_from_same_month_pin"])
            self.assertNotEqual(altered["source"],json.loads((v.DIR/"2026-10.json").read_bytes())["source"])


    def test_monitor_carries_series_and_backfills_missing_months(self):
        self.assertEqual(monitor.period("2027-01")[0],"2025-11")
        self.assertEqual(len(monitor.period("2027-01")),15)
        def fixture(month,width):
            self.assertEqual(width,36)
            return {"source":{"object_modified_utc":month+"-01T00:00:00Z","month":month}}
        with tempfile.TemporaryDirectory() as work, redirect_stdout(StringIO()), \
                patch.object(vc,"available",return_value=["2026-11","2026-12","2027-01"]), \
                patch.object(monitor,"capture",side_effect=fixture) as get, \
                patch.object(v,"check_snapshot"), patch.object(v,"make",return_value={"panels_compared":0}):
            folder = Path(work)
            a,b=folder/"first",folder/"second"
            monitor.monitor(a)
            self.assertEqual(get.call_count,3)
            old=json.loads((a/"ledger.json").read_bytes())
            get.reset_mock()
            monitor.monitor(b,previous=a)
            get.assert_called_once_with("2027-01",36)
            self.assertEqual(old,json.loads((b/"ledger.json").read_bytes()))
            self.assertEqual(len(old),15)
            (b/"snapshots/2026-11.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"checksum"):
                monitor.monitor(folder/"third",previous=b)

    def test_full_width_vintage_as_an_earlier_snapshot(self):
        v.check_snapshot(self.ref,"2026-10",25)
        with self.assertRaises(ValueError):
            v.check_snapshot(self.ref,"2026-09",25)


if __name__ == "__main__":
    unittest.main()
