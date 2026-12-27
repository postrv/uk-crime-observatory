"""Offline pilot checks using invented codes and outcomes only."""

import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import blind_pilot as bp

FRAME = ROOT / "docs/pilot_frame.csv"
RETURNS = ROOT / "docs/pilot_returns.csv"
SCRIPT = ROOT / "stats/blind_pilot.py"


def synthetic(blocks=24, audit=1, primary="recurrence", minimum=1.0):
    rows = []
    for i in range(blocks):
        for j, ranks in enumerate(("122", "213", "331", "444", "555")):
            rows.append([f"W{5*i+j:012x}", f"B{i:08x}", *ranks])
    plan = bp.allocate(rows, 1, audit, 8, primary, minimum)
    reviews = {}
    for packet, info in plan["allocation"].items():
        b = int(info["block_id"][1:], 16)
        if info["queues"] == ["recurrence"] and b % 3:
            reviews[packet] = ("confirmed", f"S{b:012x}", True, 60)
        else:
            reviews[packet] = ("rejected", "", False, 60)
    return plan, reviews


class BlindPilot(unittest.TestCase):
    def setUp(self):
        self.frame = list(bp.read_rows(FRAME, bp.FRAME))
        self.args = (2, 2, 271828, "recurrence", 1.0)
        self.plan = bp.allocate(self.frame, *self.args)
        self.allocation = self.plan["allocation"]
        self.returns = list(bp.read_rows(RETURNS, bp.PACKETS))

    def test_cli_masks_scores_and_refuses_overwrite_or_edited_allocation(self):
        with TemporaryDirectory() as tmp:
            def invoke(*args, ok=True):
                cmd = [sys.executable, "-B", str(SCRIPT), *args]
                proc = subprocess.run(cmd, cwd=tmp, text=True, capture_output=True)
                self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
                if ok:
                    return json.loads(proc.stdout)
                self.assertFalse(proc.stdout)
                self.assertNotIn("SENSITIVE_CELL", proc.stderr)

            folder = Path(tmp) / "pilot"
            args = ["allocate", FRAME, folder, "--budget", "2", "--audit", "2",
                    "--seed", "271828", "--primary", "recurrence", "--minimum", "1"]
            draw = invoke(*args)
            invoke(*args, ok=False)
            self.assertEqual(draw["packets"], 24)
            private = folder / "private/allocation.json"
            packet_csv = folder / "packets.csv"
            self.assertEqual(bp.load_plan(private), self.plan)
            self.assertEqual(list(bp.read_rows(packet_csv, bp.PACKETS)),
                             [[p, "", "", "", ""] for p in self.allocation])
            self.assertEqual(invoke("score", private, packet_csv)["decision"], "withheld_incomplete")

            report = invoke("score", private, RETURNS)
            self.assertEqual(report["plan_sha256"], draw["plan_sha256"])
            for packet, info in self.allocation.items():
                for value in (packet, info["block_id"], info["window_id"]):
                    self.assertNotIn(value, json.dumps(report))
            self.assertNotIn("S000000000001", json.dumps(report))

            bad = Path(tmp) / "bad.csv"
            bad.write_text(RETURNS.read_text().replace("rejected", "SENSITIVE_CELL"))
            invoke("score", private, bad, ok=False)
            edited = self.plan
            edited["allocation"][next(iter(self.allocation))]["queues"] = []
            # Even a recomputed digest cannot repair an inconsistent allocation.
            private.write_text(json.dumps({"plan": edited, "plan_sha256": bp.digest(edited)}))
            invoke("score", private, RETURNS, ok=False)

    def test_reproducible_assignment_and_protocol_specific_tokens(self):
        self.assertEqual(self.plan, bp.allocate(self.frame[::-1], *self.args))
        self.assertEqual([i["audit"] for i in self.plan["populations"].values()], [2] * 4)
        for item in self.allocation.values():
            self.assertEqual(item["inclusion_probability"], 1 if item["queues"] else 0.5)
        for seed, primary in ((7, "recurrence"), (271828, "seasonal")):
            other = bp.allocate(self.frame, 2, 2, seed, primary, 1.0)
            self.assertTrue(set(self.allocation).isdisjoint(other["allocation"]))

    def test_reject_unmasked_frames_bad_ranks_and_unsafe_options(self):
        for i, value in enumerate(("address", "county", "2", "01", "0")):
            rows = [row.copy() for row in self.frame]
            rows[0][i] = value
            with self.assertRaises(ValueError):
                bp.allocate(rows, *self.args)
        with self.assertRaises(ValueError):
            bp.allocate(self.frame + self.frame[:1], *self.args)
        for i, value in ((0, 0), (0, 9), (1, 0), (2, -1), (3, "count"), (4, float("nan")), (4, 0)):
            args = list(self.args)
            args[i] = value
            with self.assertRaises(ValueError):
                bp.allocate(self.frame, *args)

    def test_strict_return_schema_and_novelty_consistency(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "returns.csv"
            for header in (bp.PACKETS + ["notes"], bp.FRAME + ["postcode"]):
                path.write_text(",".join(header) + "\n")
                with self.assertRaises(ValueError):
                    list(bp.read_rows(path, header[:-1]))
            a, b = list(self.allocation)[:2]
            valid = [a, "confirmed", "S123456789abc", "1", "60"]
            for rows in (
                [valid, valid], [valid, [b, "confirmed", valid[2], "0", "60"]],
                [[a, "confirmed", "", "", "60"]], [[a, "rejected", "", "0", "60"]],
                [[a, "unresolved", "S123456789abc", "", "60"]], [[a, "rejected", "", "", "0"]],
                [[a, "suspected", "", "", "20"]], [[a, "confirmed", "name", "1", "60"]],
                [["unknown", "rejected", "", "", "30"]], [valid + ["extra"]],
            ):
                with path.open("w", newline="") as f:
                    csv.writer(f).writerows([bp.PACKETS, *rows])
                with self.assertRaises(ValueError):
                    bp.read_reviews(path, self.allocation)

    def test_example_deduplicates_time_and_new_series_and_merges_blocks(self):
        report = bp.score(self.plan, bp.read_reviews(RETURNS, self.allocation))
        self.assertEqual(report["decision"], "withheld_few_blocks")
        self.assertEqual((report["original_blocks"], report["paired_blocks"]), (4, 3))
        self.assertEqual(report["actual_reviews"]["minutes"], 678)
        self.assertEqual(report["queue_union"]["minutes"], 434)
        self.assertEqual(report["queue_union"]["already_known_windows"], 2)
        self.assertEqual(report["queue_union"]["new_series"], 4)
        self.assertEqual(report["queues"]["recurrence"]["duplicate_new_windows"], 1)
        comparison = report["comparisons"]["recurrence"]
        self.assertEqual(comparison["shared_windows"], 4)
        self.assertEqual(comparison["shared_new_series"], 1)
        self.assertEqual(comparison["candidate_only_new_series"], 2)
        self.assertAlmostEqual(comparison["extra_series_per_100_hours"], 18000 / 223 - 6000 / 217)
        self.assertEqual(comparison["unresolved_bounds"], [18000 / 223 - 18000 / 217, 24000 / 223 - 6000 / 217])
        self.assertIsNone(comparison["bootstrap"])
        audit = report["unflagged"]
        self.assertEqual(audit["additional_distinct_series_observed"], 1)
        self.assertEqual(audit["ht_missed_positive_windows"], 4)
        self.assertEqual(audit["possible_missed_windows_including_unsampled"], [2, 10])

    def test_audit_census_and_unresolved_and_no_outside(self):
        plan, reviews = synthetic(blocks=2, audit=4)
        audit = [p for p, a in plan["allocation"].items() if not a["queues"]]
        reviews[audit[0]] = ("confirmed", "S000000000001", True, 60)  # Already found by recurrence.
        reviews[audit[1]] = ("unresolved", "", False, 60)
        info = bp.score(plan, reviews)["unflagged"]
        self.assertEqual(info["eligible"], 4)
        self.assertEqual(info["ht_missed_positive_windows"], 0)
        self.assertEqual(info["ht_if_all_unresolved_positive"], 1)
        self.assertEqual(info["possible_missed_windows_including_unsampled"], [0, 1])
        full = bp.allocate(self.frame, 8, 1, 0, "seasonal", 1)
        reviews = {p: ("rejected", "", False, 15) for p in full["allocation"]}
        self.assertEqual(bp.score(full, reviews)["unflagged"]["eligible"], 0)

    def test_even_one_missing_audit_forces_withholding(self):
        reviews = bp.read_reviews(RETURNS, self.allocation)
        del reviews[next(p for p, a in self.allocation.items() if not a["queues"])]
        out = bp.score(self.plan, reviews)
        self.assertEqual(out["missing"], 1)
        self.assertIsNone(out["comparisons"])
        self.assertIsNone(out["unflagged"])
        self.assertEqual(out["decision"], "withheld_incomplete")

    def test_paired_uncertainty_precommitted_primary_and_extremes(self):
        plan, reviews = synthetic()
        report = bp.score(plan, reviews)
        self.assertEqual(report["decision"], "replication_warranted")
        self.assertEqual(report, bp.score(plan, dict(reversed(list(reviews.items())))))
        boot = report["comparisons"]["recurrence"]["bootstrap"]
        self.assertEqual(boot["draws"], 2000)
        self.assertEqual(boot["paired_percentile_95"], boot["unresolved_sensitivity_95"])
        self.assertGreater(boot["paired_percentile_95"][0], 1)
        for p, info in plan["allocation"].items():
            if "count" in info["queues"]:
                reviews[p] = ("unresolved", "", False, 60)
        self.assertEqual(bp.score(plan, reviews)["decision"], "inconclusive")
        self.assertEqual(bp.score(*synthetic(minimum=101))["decision"], "below_minimum")
        self.assertEqual(bp.score(*synthetic(primary="seasonal"))["decision"], "withheld_degenerate")


if __name__ == "__main__":
    unittest.main()
