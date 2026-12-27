"""Replay sources without contacting a service. Tests use anonymous fixtures."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import refresh


class RefreshTests(unittest.TestCase):
    def test_index(self):
        names = ["March 2025", "March 2026", "June 2026"]
        index = "".join(
            f'<a href="{link}">Outcomes open data, year ending {name}</a>'
            for link, name in zip(refresh.REVIEWED.values(), names)
        )
        self.assertFalse(refresh.release_status(index)["review_required"])
        revised = index.replace("prc-outcomes-open-data-jun", "replacement-jun")
        self.assertTrue(refresh.release_status(revised)["review_required"])
        update = (
            index
            + '<a href="mock.xlsx">Outcomes open data, year ending September 2026</a>'
        )
        self.assertEqual(refresh.release_status(update)["newest_period"], "2026-09")
        self.assertTrue(refresh.release_status(update)["review_required"])
        with self.assertRaises(ValueError):
            refresh.release_status("<h1>Temporarily unavailable</h1>")

    def test_health_crosscheck(self):
        record = json.loads(
            (refresh.ROOT / "data" / "police_uk_health.json").read_text()
        )
        summary, matrix = refresh.police_summary(record)
        self.assertEqual(
            (summary["missing_provider_months"], summary["backfilled_provider_months"]),
            (48, 29),
        )
        self.assertEqual(
            summary["latest_gap_slugs"],
            ["btp", "greater-manchester", "nottinghamshire"],
        )
        self.assertEqual(len(matrix["by_provider"]), 45)
        record["forces"].pop()
        with self.assertRaises(ValueError):
            refresh.police_summary(record)

    def test_court_or_outcome_changes_are_separate(self):
        page = (
            "<main><h2>October 2026</h2><ul>"
            "<li>Dorset Police: Crime data not provided for October 2026.</li>"
            "<li>Dorset Police: Outcome data refresh for September 2026.</li></ul></main>"
        )
        parsed = refresh.check_police_uk_gaps.parse_changelog(
            page, {"dorset police": "dorset"}
        )
        self.assertIn(("dorset", "2026-10"), parsed["crime_not_provided"])
        self.assertFalse(parsed["crime_refreshed"])

    def test_wdtk_counts_exclude_content(self):
        private = "SYNTHETIC_INPUT_ONLY"
        fixture = {
            "status": "ok",
            "http_status": 200,
            "feed_format": "atom_xml",
            "entries": [{"event_type": "response", "title": private}],
        }
        with (
            patch.object(refresh, "FEEDS", ["mock"]),
            patch.object(refresh, "poll_wdtk", return_value=fixture),
        ):
            result = refresh.wdtk()
        self.assertEqual((result["events"], result["responses"]), (1, 1))
        self.assertNotIn(private, json.dumps(result))

    def test_failed_feed_is_never_empty(self):
        with patch.object(
            refresh, "poll_wdtk", return_value={"http_status": 403}
        ) as probe:
            result = refresh.wdtk()
        self.assertEqual(probe.call_count, 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("responses", result)

    def test_source_failures_are_isolated(self):
        with (
            patch("builtins.print"),
            patch.object(refresh, "police_uk", side_effect=ValueError),
            patch.object(refresh, "wdtk", return_value={"status": "ok"}),
            patch.object(refresh, "home_office", side_effect=TimeoutError),
        ):
            latest, matrix = refresh.collect()
        self.assertEqual(latest["police_uk"], {"status": "unavailable"})
        self.assertEqual(latest["home_office"], {"status": "unavailable"})
        self.assertEqual(latest["wdtk"]["status"], "ok")
        self.assertIsNone(matrix)
