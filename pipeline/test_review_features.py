"""Offline aggregate review, using public test counts only."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import review_features as review

EXAMPLE = ROOT / "docs/example_features.csv"
SCRIPT = ROOT / "stats/review_features.py"
HEADER = "feature,known_yes,known_assessed,candidate_yes,candidate_assessed,background_yes,background_assessed\n"
VALID = "LOCK_DAMAGE,60,100,50,100,80,400\n"


class ReviewFeatures(unittest.TestCase):
    def test_fixed_schema_and_counts(self):
        for bad in (
            "", HEADER, HEADER.replace("known_yes", "case_id") + VALID, HEADER + VALID * 2,
            HEADER + VALID.replace("LOCK_DAMAGE", "UNKNOWN"), HEADER + VALID.replace("60", "-1"),
            HEADER + VALID.replace("60", "101"), HEADER + VALID.replace("60", "6.0"),
            HEADER + VALID.replace("60", " 60"), HEADER + VALID.replace("60", "1e1"),
            HEADER + VALID.replace("60", "060"), HEADER + VALID.replace("60", "١"),
            HEADER + VALID.replace("60", "10000000"), HEADER + VALID.rstrip() + ",note\n",
            HEADER + VALID.replace(",60,", ",,"), HEADER + VALID.replace(",60,", ","),
        ):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                review.read_counts(io.StringIO(bad))

    def test_selection_guard_and_denominators(self):
        data = review.read_counts(io.StringIO(HEADER + VALID))
        row = review.compare(data, [])["rows"][0]
        self.assertEqual(row, {"feature": "LOCK_DAMAGE", "status": "selection_or_unverified"})
        for bad in (["LOCK_DAMAGE"] * 2, ["WEEKEND"], ["not a feature"]):
            with self.assertRaises(ValueError):
                review.compare(data, bad)
        for case in ("1,19,10,20,10,20", "10,20,0,0,10,20", "10,20,10,20,5,19"):
            data = review.read_counts(io.StringIO(HEADER + "LOCK_DAMAGE," + case))
            row = review.compare(data, ["LOCK_DAMAGE"])["rows"][0]
            self.assertEqual(row, {"feature": "LOCK_DAMAGE", "status": "low_denominator"})
        data = review.read_counts(io.StringIO(HEADER + "LOCK_DAMAGE,1,20,0,20,5,20"))
        self.assertEqual(review.compare(data, ["LOCK_DAMAGE"])["rows"][0]["status"], "descriptive")

    def test_exact_bounds_against_scipy_reference(self):
        # scipy.stats.beta.ppf(tail, k, n-k+1) and beta.ppf(1-tail, k+1, n-k).
        self.assertEqual(review.TAIL, 0.05 / 48)
        for yes, n, lo, hi in (
            (0, 20, 0.0, 0.2906077519832344),
            (20, 20, 0.7093922480167638, 1.0),
            (1, 20, 5.21091211947624e-05, 0.37613234477467106),
            (10, 20, 0.17835636118687637, 0.8216436388131225),
            (65, 100, 0.4919850344606964, 0.7878123765722335),
            (1, 2000, 5.211046534467739e-07, 0.0045846872275100885),
            (20000, 100000, 0.1961215517355663, 0.20391841832312),
        ):
            bounds = review.prevalence(yes, n)["interval_pct"]
            self.assertAlmostEqual(bounds[0] / 100, lo, delta=1e-10)
            self.assertAlmostEqual(bounds[1] / 100, hi, delta=1e-10)

    def test_simultaneous_excess_and_fixed_family(self):
        with EXAMPLE.open() as stream:
            data = review.read_counts(stream)
        all_rows = review.compare(data, list(data))["rows"]
        single = review.compare({"LOCK_DAMAGE": data["LOCK_DAMAGE"]}, ["LOCK_DAMAGE"])["rows"]
        self.assertEqual(single[0], all_rows[0])
        groups = single[0]["groups"]
        self.assertEqual(groups["known"]["excess_pp"], 60)
        self.assertEqual(groups["candidate"]["excess_pp"], 45)
        self.assertNotIn("excess_pp", groups["background"])
        lo, hi = groups["candidate"]["interval_pp"]
        self.assertAlmostEqual(lo, 100 * (0.4919850344606964 - 0.2543130207904322))
        self.assertAlmostEqual(hi, 100 * (0.7878123765722335 - 0.1524522822982144))

    def test_cli_suppresses_without_exposing_bad_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            def run(*args):
                return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=folder,
                                      capture_output=True, text=True)
            result = run(str(EXAMPLE))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("Withheld."), 8)
            self.assertNotIn("80/100", result.stdout)
            result = run(str(EXAMPLE), "--held-out", "LOCK_DAMAGE", "WINDOW_ENTRY", "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = json.loads(result.stdout)["rows"]
            self.assertEqual(rows[0]["status"], "descriptive")
            self.assertEqual(rows[1]["status"], "low_denominator")
            self.assertNotIn("groups", rows[1])
            self.assertEqual(list(Path(folder).iterdir()), [])
            invalid = Path(folder) / "invalid.csv"
            invalid.write_text(HEADER + VALID + "do-not-echo-this-field,1,1,1,1,1,1\n")
            result = run(str(invalid), "--held-out", "LOCK_DAMAGE")
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("do-not-echo-this-field", result.stderr)
            self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
