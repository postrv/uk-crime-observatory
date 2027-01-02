"""Integrity checks for the built release, plus two commands used by CI.

  python pipeline/test_release_integrity.py --check-drift
      After `pipeline/release.py`, fail if rebuilt JSON or CSV differs from HEAD
      or if the build created files that Git does not track.
  python pipeline/test_release_integrity.py --replay-justice
      Rerun the justice model in a temporary directory and compare every output.
"""
from __future__ import annotations

import argparse
from collections import Counter
import contextlib
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JUSTICE_RESULTS = "results/justice_pipeline_results.json"
JUSTICE_TABLES = ("results/force_harm_scorecards.csv", "results/justice_system_timeseries.csv")
BUILT = ("site/data", "site/downloads")
MANIFEST = "site/downloads/manifest.json"


def load(rel, root=ROOT):
    return json.loads((Path(root) / rel).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table(path):
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


# ---------------------------------------------------------------- build drift

def portable_manifest(manifest):
    """Drop the Parquet byte counts and digests, which can vary between platforms."""
    manifest = copy.deepcopy(manifest)
    for entry in manifest.get("files", []):
        if str(entry.get("url", "")).endswith(".parquet"):
            entry.pop("bytes", None)
            entry.pop("sha256", None)
    return manifest


def build_drift(root=ROOT):
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout

    def names(*args):
        return [n for n in git(*args, "-z", "--", *BUILT).decode().split("\0") if n]

    problems = [f"untracked: {n}" for n in names("ls-files", "--others", "--exclude-standard")]
    for name in names("diff", "--name-only", "--no-renames", "HEAD"):
        path = Path(root) / name
        if not path.exists():
            problems.append(f"deleted: {name}")
        elif path.suffix not in (".json", ".geojson", ".csv"):
            continue  # Parquet and compressed encodings can vary between platforms.
        elif name == MANIFEST:
            before = portable_manifest(json.loads(git("show", f"HEAD:{name}")))
            after = portable_manifest(load(name, root))
            if before != after:
                keys = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
                problems.append(f"changed: {name} ({', '.join(keys)})")
        else:
            problems.append(f"changed: {name}")
    return problems


# ------------------------------------------------------------- justice replay

# Decimal places at which stats/justice_pipeline_model.py publishes each field.
SIX_PLACES = {"coef", "hac_se", "ci95_lo", "ci95_hi"}
FOUR_PLACES = {"t_stat", "f_stat", "r_squared", "adj_r_squared", "rss", "cv", "between_unit_icc", "aris_fy2526_gbp_m"}
THREE_PLACES = {"mean", "median", "sd", "iqr", "min", "max", "p90_p10_ratio"}
ONE_PLACE = {"offence_to_charge", "charge_to_first_listing", "sending_to_main_hearing",
             "main_hearing_to_completion", "offence_to_completion"}
P_VALUES = {"p_value", "holm_p_value"}
NUMBER = re.compile(r"(?<![\w.])[+-]?\d[\d,]*(?:\.\d+)?(?:e[+-]?\d+)?")


def last_place(field):
    if field in SIX_PLACES:
        return 1e-6
    if field in FOUR_PLACES:
        return 1e-4
    if field in THREE_PLACES:
        return 1e-3
    if field in ONE_PLACE or field.endswith(("_per_q", "_days")):
        return 0.1
    return 0.01


def close(a, b, field):
    """Allow one step in the last published digit, which covers rounding at a boundary."""
    if a == b:
        return True
    scale = max(abs(a), abs(b))
    if field in P_VALUES:
        # Six places, or four significant digits below 0.0001.
        limit = max(1e-6, 1e-4 * scale) if scale >= 1e-4 else 1.01e-3 * scale
    else:
        limit = max(last_place(field), 1e-6 * scale)
    return abs(a - b) <= limit * (1 + 1e-6)


def printed_step(token):
    mantissa, _, exponent = token.replace(",", "").partition("e")
    places = len(mantissa.partition(".")[2])
    return 10.0 ** (int(exponent or 0) - places)


def same_text(a, b):
    """Identical wording, with each printed figure at most one step apart."""
    if a == b:
        return True
    if NUMBER.sub("#", a) != NUMBER.sub("#", b):
        return False
    for x, y in zip(NUMBER.findall(a), NUMBER.findall(b)):
        if x != y:
            gap = abs(float(x.replace(",", "")) - float(y.replace(",", "")))
            if gap > max(printed_step(x), printed_step(y)) * (1 + 1e-6):
                return False
    return True


def compare(a, b, path="", field="", drift=None):
    """Compare nested results. Returns the paths that differ within tolerance."""
    drift = [] if drift is None else drift
    if type(a) is not type(b):
        raise AssertionError(f"{path}: type changed from {a!r} to {b!r}")
    if isinstance(a, dict):
        if a.keys() != b.keys():
            raise AssertionError(f"{path}: fields differ {sorted(a.keys() ^ b.keys())}")
        # The headline restates other fields, so judge it last.
        for key in sorted(a, key=lambda k: k == "headline_finding"):
            compare(a[key], b[key], f"{path}.{key}".lstrip("."), key, drift)
    elif isinstance(a, list):
        if len(a) != len(b):
            raise AssertionError(f"{path}: length changed from {len(a)} to {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            compare(x, y, f"{path}[{i}]", field, drift)
    elif a != b:
        if isinstance(a, float) and close(a, b, field):
            drift.append(path)
        elif field == "headline_finding" and drift and same_text(a, b):
            drift.append(path)
        else:
            raise AssertionError(f"{path}: changed from {a!r} to {b!r}")
    return drift


def compare_tables(a, b, name):
    if len(a) != len(b) or a[0] != b[0]:
        raise AssertionError(f"{name}: columns or row count changed")
    for i, (x, y) in enumerate(zip(a[1:], b[1:]), 2):
        if x == y:
            continue
        if len(x) != len(y):
            raise AssertionError(f"{name} line {i}: width changed")
        for column, u, v in zip(a[0], x, y):
            if u == v:
                continue
            decimal = r"-?\d+\.\d+"
            if not (re.fullmatch(decimal, u) and re.fullmatch(decimal, v)):
                raise AssertionError(f"{name} line {i} {column}: changed from {u!r} to {v!r}")
            step = min(printed_step(u), printed_step(v))
            if abs(float(u) - float(v)) > max(step, 1e-4) * (1 + 1e-6):
                raise AssertionError(f"{name} line {i} {column}: changed from {u} to {v}")


def check_justice_outputs(results, root=ROOT):
    """Each published CSV must match the digest and row count in the results file."""
    outputs = {o["path"]: o for o in results["metadata"]["outputs"].values()}
    if set(outputs) != set(JUSTICE_TABLES):
        raise AssertionError(f"Unexpected justice outputs: {sorted(outputs)}")
    for rel, meta in outputs.items():
        path = Path(root) / rel
        if sha(path) != meta["sha256"]:
            raise AssertionError(f"{rel} does not match the SHA-256 recorded in {JUSTICE_RESULTS}")
        if len(table(path)) - 1 != meta["rows"]:
            raise AssertionError(f"{rel} does not have {meta['rows']} rows")


def replay_justice():
    from stats import justice_pipeline_model as model

    reviewed = load(JUSTICE_RESULTS)
    check_justice_outputs(reviewed)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "results"
        out.mkdir()
        with mock.patch.object(model, "RESULTS_DIR", out), contextlib.redirect_stdout(io.StringIO()):
            model.main()
        fresh = load(JUSTICE_RESULTS, tmp)
        check_justice_outputs(fresh, tmp)
        for rel in JUSTICE_TABLES:
            compare_tables(table(ROOT / rel), table(Path(tmp) / rel), rel)
    drift = []
    for section in sorted(reviewed.keys() | fresh.keys()):
        a, b = reviewed.get(section), fresh.get(section)
        if section == "metadata":
            a, b = copy.deepcopy(a), copy.deepcopy(b)
            for meta in (a, b):
                for output in meta["outputs"].values():
                    output.pop("sha256")
        if section == "bottleneck_econometrics":
            if a.keys() != b.keys():
                raise AssertionError(f"{section}: tests differ {sorted(a.keys() ^ b.keys())}")
            for name in a:
                drift += compare(a[name], b[name], f"{section}.{name}")
        else:
            drift += compare(a, b, section)
    print(f"Reproduced every justice output ({len(drift)} values within rounding tolerance).")
    for path in drift[:10]:
        print("  within tolerance:", path)


# ---------------------------------------------------------------------- tests

class ForecastRegisters(unittest.TestCase):
    def generators(self):
        from stats import prospective_register, prospective_register_v2
        return prospective_register, prospective_register_v2

    def test_generators_refuse_to_overwrite(self):
        for module in self.generators():
            with self.subTest(module.__name__), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / module.OUT_JSON.name
                target.write_bytes(b"published")
                with mock.patch.object(module, "OUT_JSON", target), self.assertRaises(SystemExit):
                    module.main()
                self.assertEqual(target.read_bytes(), b"published")


class JusticeReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = load(JUSTICE_RESULTS)
        cls.econ = cls.results["bottleneck_econometrics"]

    def test_csv_outputs_match_recorded_digests(self):
        check_justice_outputs(self.results)
        altered = copy.deepcopy(self.results)
        next(iter(altered["metadata"]["outputs"].values()))["sha256"] = "0" * 64
        with self.assertRaises(AssertionError):
            check_justice_outputs(altered)

    def test_rounding_noise_passes(self):
        name = "test_1_prison_remand_and_backlog"
        fresh = copy.deepcopy(self.econ[name])
        fit = fresh["contemporaneous_first_diff_models"]["full_2016q2_2026q3"]
        fit["coefficients"]["d_remand"]["coef"] += 1e-6
        fit["coefficients"]["d_remand"]["p_value"] += 1e-6
        fit["rss"] += 1e-4
        self.assertEqual(len(compare(self.econ[name], fresh)), 3)
        self.assertTrue(close(3.489e-16, 3.49e-16, "p_value"))
        self.assertTrue(same_text("shift of +1,644 (p = 7.43e-08)", "shift of +1,645 (p = 7.44e-08)"))

    def test_real_changes_fail(self):
        def changed(name, edit):
            fresh = copy.deepcopy(self.econ[name])
            edit(fresh)
            with self.assertRaises(AssertionError):
                compare(self.econ[name], fresh)

        t1, t3, t4 = ("test_1_prison_remand_and_backlog", "test_3_cross_force_variance_decomposition",
                      "test_4_poca_economic_crime_funnel")
        changed(t1, lambda t: t.update(verdict="INCONCLUSIVE"))
        changed(t1, lambda t: t.update(bidirectional_lag_dynamics={}))
        changed(t1, lambda t: t["contemporaneous_first_diff_models"]["full_2016q2_2026q3"]
                ["coefficients"]["d_remand"].update(coef=2.06))
        changed(t3, lambda t: t["ranked_by_relative_dispersion_cv"][0].update(cv=0.5))
        changed(t4, lambda t: t.update(headline_finding="Altered"))
        changed(t4, lambda t: t["six_year_pipeline"].pop())
        self.assertFalse(close(3.489e-16, 3.6e-16, "p_value"))
        self.assertFalse(close(0.0118, 0.0128, "p_value"))
        self.assertFalse(same_text("shift of +1,644", "shift of +1,650"))
        with self.assertRaises(AssertionError):
            compare_tables([["a", "b"], ["x", "1.25"]], [["a", "b"], ["x", "1.35"]], "t")


class BuildDrift(unittest.TestCase):
    def test_only_parquet_encoding_may_differ(self):
        base = {"observatory_version": "1", "files": [
            {"url": "/downloads/a.csv", "rows": 1, "bytes": 5, "sha256": "c"},
            {"url": "/downloads/a.parquet", "rows": 1, "bytes": 9, "sha256": "p"}]}

        def edit(i, **kw):
            other = copy.deepcopy(base)
            other["files"][i].update(kw)
            return portable_manifest(other)

        same = portable_manifest(base)
        self.assertEqual(same, edit(1, bytes=10, sha256="q"))
        self.assertNotEqual(same, edit(1, rows=2))
        self.assertNotEqual(same, edit(0, sha256="d"))
        self.assertNotEqual(same, portable_manifest({**base, "observatory_version": "2"}))
        self.assertIn("sha256", base["files"][1])

    def test_drift_reports_changes_and_new_files(self):
        def manifest(digest):
            return json.dumps({"files": [{"url": "/downloads/a.parquet", "rows": 1, "bytes": 1, "sha256": digest}]})

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "site/data").mkdir(parents=True)
            (root / "site/downloads").mkdir()
            (root / MANIFEST).write_text(manifest("two"))
            (root / "site/downloads/a.parquet").write_bytes(b"two")
            (root / "site/data/a.json").write_text("[]")
            answers = {"ls-files": b"", "show": manifest("one").encode(),
                       "diff": f"{MANIFEST}\0site/downloads/a.parquet\0".encode()}

            def git(cmd, **_):
                return subprocess.CompletedProcess(cmd, 0, answers[cmd[1]])

            with mock.patch.object(subprocess, "run", git):
                self.assertEqual(build_drift(root), [])
                answers["ls-files"] = b"site/data/new.json\0"
                answers["diff"] += b"site/data/a.json\0site/downloads/a.csv\0"
                self.assertEqual(build_drift(root), ["untracked: site/data/new.json", "changed: site/data/a.json",
                                                     "deleted: site/downloads/a.csv"])


class SourcesCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load("data/sources_catalog.json")
        cls.sources = cls.catalog["sources"]
        cls.assets = {a["url"]: a.get("sha256") for s in cls.sources for a in s.get("pinned_assets", [])}

    def test_summary_matches_entries(self):
        summary = self.catalog["summary"]
        self.assertEqual(summary["total_sources"], len(self.sources))
        self.assertEqual(len({s["id"] for s in self.sources}), len(self.sources))
        for field in ("module", "jurisdiction", "comparability_tag"):
            self.assertEqual(summary["by_" + field], Counter(s[field] for s in self.sources))

    def test_entries_are_displayable(self):
        tags = set(self.catalog["guardrails"]["comparability_tags"])
        for s in self.sources:
            with self.subTest(s["id"]):
                self.assertIn(s["comparability_tag"], tags)
                self.assertTrue(s["url"].startswith("https://"))
                self.assertTrue(s["known_blind_spots"] and s["ingestion_strategy"])
                for field in ("http_verified_status", "typical_lag_days"):
                    self.assertTrue(s[field] is None or isinstance(s[field], int))
                for rel in s.get("provenance", []):
                    self.assertTrue((ROOT / rel).is_file(), rel)
                self.assertNotRegex(s["ingestion_strategy"], r"\bR2\b")

    def test_pinned_inputs_are_catalogued(self):
        expected = {}
        for raw in load("data/justice/justice_manifest.json")["raw_sources"].values():
            if "download_url" in raw:
                expected[raw["download_url"]] = raw["sha256"]
            else:
                first = raw["sample_bulletins"][0]
                expected[first["url"]] = first["sha256"]
        for f in load("data/nations_sources_v6.json")["files"].values():
            expected[f["url"]] = f["sha256"]
        history = load("data/historical/historical_manifest.json")
        for group in ("home_office_sources", "police_uk_archives"):
            expected.update({f["url"]: f["sha256"] for f in history[group].values()})
        for url, digest in expected.items():
            self.assertEqual(self.assets.get(url), digest, url)
        listed = {s["url"] for s in self.sources}
        for source in load("data/uk_town_centroids.json")["sources"]:
            self.assertIn(source["url"], listed)


class DocumentationIndex(unittest.TestCase):
    def test_every_doc_is_indexed(self):
        docs = ROOT / "docs"
        index = (docs / "README.md").read_text(encoding="utf-8")
        linked = {(docs / h.split("#")[0]).resolve() for h in re.findall(r"\]\(([^)\s]+)\)", index)}
        # Partnership briefs are ignored local drafts.
        pages = [p for p in docs.glob("*.md") if p.name != "README.md" and not p.name.endswith("PARTNERSHIP_BRIEF.md")]
        pages += [docs / "analyst_kit/START_HERE.md", ROOT / "pipeline/README.md",
                  *(ROOT / "stats/replay").rglob("README.md")]
        self.assertEqual([str(p.relative_to(ROOT)) for p in pages if p.resolve() not in linked], [])


class CiScope(unittest.TestCase):
    def test_scope(self):
        from pipeline import ci_scope
        self.assertEqual(ci_scope.scope(["README.md"]), {"replay": False, "browser": False})
        self.assertEqual(ci_scope.scope(["site/app.js"]), {"replay": False, "browser": True})
        self.assertEqual(ci_scope.scope(["stats/query6.py"]), {"replay": True, "browser": False})
        self.assertEqual(ci_scope.scope(["site/data/research6.json"]), {"replay": True, "browser": True})
        self.assertTrue(all(ci_scope.scope(["requirements.txt"]).values()))
        self.assertTrue(all(ci_scope.scope(None).values()))

    def test_unknown_history_runs_everything(self):
        from pipeline import ci_scope
        env = {"GITHUB_REPOSITORY": "o/r", "HEAD_SHA": "b", "EVENT": "push"}
        self.assertIsNone(ci_scope.changed(env, lambda _: {"workflow_runs": []}))
        self.assertIsNone(ci_scope.changed({**env, "EVENT": "workflow_dispatch"}))
        replies = iter([{"workflow_runs": [{"head_sha": "a"}]},
                        {"status": "ahead", "files": [{"filename": "x", "previous_filename": "stats/y.py"}]}])
        self.assertEqual(ci_scope.changed(env, lambda _: next(replies)), ["x", "stats/y.py"])


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-drift", action="store_true")
    mode.add_argument("--replay-justice", action="store_true")
    if parser.parse_args(argv).replay_justice:
        replay_justice()
        return 0
    problems = build_drift()
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print("Rebuilt files differ from the commit. Run pipeline/release.py and commit the result.", file=sys.stderr)
        return 1
    print("Rebuilt site data and downloads match the commit.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] and sys.argv[1].startswith(("--check", "--replay")):
        sys.exit(main(sys.argv[1:]))
    unittest.main()
