"""All RSS here is fictional. No network connections or live feed fixtures."""
import csv
from datetime import date
import io
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discovery8 as study


def item(n=1, title="Appeal after theft", host="www.dorsetalert.co.uk", pub="Thu, 24 Dec 2026 10:10:00 GMT"):
    return (f"<item><link>https://{host}/Alerts/A/{n}/PRIVATE-path</link><title>{title}</title>"
            f"<description>PRIVATE-body</description><pubDate>{pub}</pubDate>"
            "<sender>PRIVATE-name</sender></item>")


def rss(*rows):
    return ('<rss version="2.0"><channel>' + "".join(rows) + "</channel></rss>").encode()


def table(*rows):
    return io.StringIO(",".join(study.FIELDS) + "\n" + "\n".join(rows))


class DiscoveryTests(unittest.TestCase):
    def test_inventory(self):
        rows = study.inventory()
        self.assertEqual(48, len(rows))
        self.assertEqual(35, len({r['host'] for r in rows if 'host' in r}))
        self.assertEqual(34, sum(r["route"] == "observed" for r in rows))

    def test_redacted_counts(self):
        sample = rss(item(1, "Apêl am wybodaeth am ladrad"),
                     item(2, "Theft PRIVATE-title"), item(3, "Missing child"),
                     item(4, "UPDATE to burglary"), item(5, "Have you seen this?"),
                     item(6, "Local event", pub="unknown"))
        r = study.compare(sample)
        self.assertEqual(6, r["distinct"])
        self.assertEqual(1, r["undated"])
        self.assertEqual("2026-12-24", r["first_publication_day"])
        self.assertEqual("first_check", r["continuity"])
        self.assertEqual(6, r["distribution"]["dorset"]["messages"])
        self.assertEqual(dict(property_request=1, property=1, withhold=1, possible_change=1,
                              request=1, other=1), r["headings"])
        self.assertNotIn("PRIVATE", json.dumps(r))
        self.assertNotIn("/Alerts/", json.dumps(r))
        self.assertFalse(r["publication_enabled"])

    def test_exact_hosts_and_paths_only(self):
        hosts = {"www.dorsetalert.co.uk": "dorset"}
        for url in ("https://foo.www.dorsetalert.co.uk/Alerts/A/1",
                    "https://www.dorsetalert.co.uk.bad.test/Alerts/A/1",
                    "https://guest@www.dorsetalert.co.uk/Alerts/A/1",
                    "https://www.dorsetalert.co.uk:443/Alerts/A/1",
                    "http://www.dorsetalert.co.uk/Alerts/A/1",
                    "https://www.dorsetalert.co.uk/PRIVATE/1",
                    "https://www.dorsetalert.co.uk/Alerts/A/1x"):
            self.assertIsNone(study.route(url, hosts))
        self.assertEqual(("dorset", "9"), study.route(
            "https://WWW.DORSETALERT.CO.UK/Alerts/A/9/another-name?x=2", hosts))
        summary = study.compare(rss(item(host="unknown.invalid")), rss(item()))
        self.assertEqual(1, summary["unassigned_items"])
        self.assertEqual("unassessed", summary["continuity"])
        self.assertNotIn("unknown.invalid", json.dumps(summary))

    def test_group_updates_and_compare_windows(self):
        a = rss(item(1), item(2), item(3))
        b = rss(item(1, "Appeal withdrawn"), item(4), item(4, host="www.ecops.org.uk"),
                item(5), item(5, "Missing child"))
        result = study.compare(b, a)
        self.assertEqual(2, result["repeats"])
        self.assertEqual(1, result["overlap"])
        self.assertEqual(1, result["changed_titles"])
        self.assertEqual(2, result["unseen_in_previous"])
        self.assertEqual("overlap_observed", result["continuity"])
        self.assertEqual(1, result["distribution"]["multiple_portals"]["messages"])
        self.assertEqual(1, result["headings"]["withhold"])
        self.assertEqual(1, result["headings"]["possible_change"])
        self.assertEqual("possible_gap", study.compare(rss(item(42)), b)["continuity"])

    def test_bad_windows(self):
        for value in (b'<!DOCTYPE doc>' + rss(item()), b'<rss/>', b'<rss>', b'\x00', b'?' * (study.LIMIT + 1),
                      rss(*(["<item/>"] * 1501))):
            with self.assertRaises((ET.ParseError, ValueError)):
                study.compare(value)

    def test_independent_plan(self):
        with self.assertRaises(ValueError):
            list(study.plan(date(2027, 1, 5)))
        rows = list(study.plan(date(2027, 1, 4)))
        self.assertEqual(272, len(rows))
        self.assertEqual(136, sum(date.fromisoformat(r["day"]).weekday() >= 5 for r in rows))
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=study.FIELDS)
        writer.writeheader()
        writer.writerows(rows)
        text.seek(0)
        result = study.review(text)
        self.assertIsNone(result["pooled"]["capture_24h"])
        self.assertEqual({"planned": 272}, result["force_days"])

    def test_unknown_denominators_and_unequal_forces(self):
        ledger = table("dorset,2027-01-05,assessed,3,1,2,4,2,30",
                       "kent,2027-01-06,assessed,1,1,1,2,1,15",
                       "kent,2027-01-07,inaccessible,,,,,,",
                       "dorset,2027-01-08,assessed,0,0,0,0,0,0")
        result = study.review(ledger)
        self.assertEqual(0.5, result["pooled"]["capture_24h"])
        self.assertAlmostEqual(2/3, result["equal_force"]["capture_24h"]["estimate"], places=4)
        self.assertEqual(0.75, result["pooled"]["capture_72h"])
        self.assertEqual(4, result["pooled"]["useful_per_hour"])
        self.assertEqual(1, result["force_days"]["inaccessible"])
        self.assertIsNone(result["pooled_95pct_force_week_bootstrap"])

    def test_cluster_intervals(self):
        weeks = [dict(eligible=2, found24=1, found72=1, reviewed=2, useful=1, minutes=10)] * 8
        self.assertEqual([0.5, 0.5], study.uncertainty(weeks)["capture_24h"])

    def test_invalid_reference_rows(self):
        good = "dorset,2027-01-05,assessed,3,1,2,4,2,30"
        for values in [(good, good), (good.replace("assessed", "planned"),),
                       (good.replace("dorset", "other"),), (good.replace("3,1,2", "3,2,1"),),
                       (good.replace("4,2", "1,2"),), (good+",PRIVATE",), (good.replace("30", "-1"),)]:
            with self.assertRaises(ValueError):
                study.review(table(*values))


if __name__ == "__main__":
    unittest.main()
