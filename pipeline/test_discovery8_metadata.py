"""Offline source metadata monitor tests. Returned links are never requested."""
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discovery8_metadata as d


def reference(url):
    if url == d.POLICE:
        return [{"id": k} for k in d.DIRECTORY]
    if url == d.MDP:
        return {"base_path": d.MDP_PATH, "public_updated_at": "example",
                "links": {"documents": [{"content_id": "PRIVATE-ID", "public_updated_at": "PRIVATE-TIME",
                                         "web_url": "https://untrusted.invalid/" }]}}
    slug = url.split("/")[-1]
    return {"id": slug, "engagement_methods": [{"type": "rss", "url": u} for u in d.RSS.get(slug, [])]}


class DirectoryTests(unittest.TestCase):
    def test_complete_unchanged_sample(self):
        urls, waits = [], []

        def fake(url):
            urls.append(url)
            return reference(url)
        with patch.object(d, "COLLECTION", d.collection(reference(d.MDP))):
            result = d.check(fake, waits.append)
        self.assertEqual(len(urls), 46)
        self.assertEqual(set(urls), d.ALLOWED)
        self.assertEqual(len(waits), 44)
        self.assertEqual(min(waits), 1.0)
        self.assertEqual(44, result["checked_profiles"])
        self.assertEqual(2, result["rss_routes_seen"])
        self.assertTrue(result["complete"])
        self.assertIn("No changes detected", d.summary(result))
        self.assertNotIn("PRIVATE", d.summary(result))

    def test_untrusted_directory_fields_never_become_targets_or_output(self):
        calls = []

        def fake(url):
            calls.append(url)
            data = reference(url)
            if url == d.POLICE:
                data = [q for q in data if q["id"] != "dorset"] + [{"id": "PRIVATE-url"}]
            if url == d.POLICE + "/kent":
                data["engagement_methods"] = [{"type": "rss", "url": "https://PRIVATE.invalid/"}]
            return data

        result = d.check(fake, lambda n: None)
        self.assertTrue(set(calls).issubset(d.ALLOWED))
        self.assertEqual(43, result["checked_profiles"])
        self.assertEqual({"added_count": 1, "missing": ["dorset"]}, result["directory_changes"])
        self.assertEqual(["kent"], result["profile_changes"])
        self.assertTrue(result["mdp_changed"])
        self.assertNotIn("PRIVATE", d.summary(result))
        self.assertIn("Review changes", d.summary(result))

    def test_backoff_and_partial_failure(self):
        for status in [403, 429, 503]:
            calls = []

            def fake(url):
                calls.append(url)
                if url in (d.MDP, d.POLICE):
                    return reference(url)
                raise HTTPError(url, status, "PRIVATE", {}, None)
            result = d.check(fake, lambda n: None)
            self.assertEqual(len(calls), 3)
            self.assertFalse(result["complete"])
            self.assertIn("Incomplete", d.summary(result))
            self.assertNotIn("PRIVATE", d.summary(result))

    def test_failed_directory_and_missing_collection(self):
        result = d.check(lambda url: {}, lambda n: None)
        self.assertFalse(result["complete"])
        self.assertEqual(0, result["checked_profiles"])
        self.assertIsNone(result["mdp_changed"])
        self.assertIsNone(result["directory_changes"])

    def test_never_fetch_enclosed_feeds_or_redirects(self):
        with self.assertRaises(ValueError):
            d.read(d.RSS["derbyshire"][0])
        self.assertIsNone(d.NoRedirects().redirect_request(None, None, 302, "", {}, d.MDP))

    def test_order_independent_collection_digest(self):
        doc = reference(d.MDP)
        doc["links"]["documents"].append({"content_id":"another"})
        before = d.collection(doc)
        doc["links"]["documents"].reverse()
        self.assertEqual(before, d.collection(doc))
        doc["links"]["documents"][0]["content_id"] = "changed"
        self.assertNotEqual(before, d.collection(doc))


if __name__ == "__main__":
    unittest.main()
