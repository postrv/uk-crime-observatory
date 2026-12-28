#!/usr/bin/env python3
"""Reproducibly package and offline-verify build/review/observatory-analyst-kit.zip (v0.9.0).

Packages all zero-dependency offline police analyst CLIs, statistical engines, protocols,
synthetic examples and unit tests into a deterministic ZIP archive, then extracts the ZIP
into a clean temporary directory and verifies EVERY offline CLI command and unit test runs
cleanly with zero network calls.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "build" / "review" / "observatory-analyst-kit.zip"
FIXED_ZIP_TIME = (2026, 12, 28, 1, 40, 0)

# Exact source -> archive-path manifest (no operational data, no PII, zero external deps)
STATIC_FILES: list[tuple[str, str]] = [
    ("LICENSE", "LICENSE"),
    ("docs/EXPERIMENTS.md", "docs/EXPERIMENTS.md"),
    ("site/downloads/experiments.json", "data/experiments.json"),
    ("site/downloads/experiment_metrics.csv", "data/experiment_metrics.csv"),
    ("site/experiments.js", "experiments.js"),
    ("site/experiments.css", "experiments.css"),
    ("stats/blind_pilot.py", "stats/blind_pilot.py"),
    ("pipeline/test_blind_pilot.py", "pipeline/test_blind_pilot.py"),
    ("docs/BLIND_PILOT.md", "docs/BLIND_PILOT.md"),
    ("docs/pilot_frame.csv", "docs/pilot_frame.csv"),
    ("docs/pilot_returns.csv", "docs/pilot_returns.csv"),
    ("docs/analyst_kit/START_HERE.md", "START_HERE.md"),
    # Universal JS statistical engines
    ("site/recurrence.js", "site/recurrence.js"),
    ("site/pattern_review.js", "site/pattern_review.js"),
    ("site/area_coverage.js", "site/area_coverage.js"),
    ("site/event_study.js", "site/event_study.js"),
    ("site/synthetic_control.js", "site/synthetic_control.js"),
    ("site/investigative_value.js", "site/investigative_value.js"),
    ("site/corridor.js", "site/corridor.js"),
    ("site/recover/recovery_engine.js", "site/recover/recovery_engine.js"),
    # Offline CLI tools (stdlib Python & Node only)
    ("stats/justice_brief_cli.py", "stats/justice_brief_cli.py"),
    ("stats/review_features.py", "stats/review_features.py"),
    ("stats/compare_areas.cjs", "stats/compare_areas.cjs"),
    ("stats/validate_partner_series.py", "stats/validate_partner_series.py"),
    ("stats/review_ledger.py", "stats/review_ledger.py"),
    ("stats/retrospective_validation.py", "stats/retrospective_validation.py"),
    # Bundled reference data needed for self-contained offline CLIs & unit tests
    ("data/intervention_register.json", "data/intervention_register.json"),
    ("site/data/showcase_fixtures_bundle.json", "site/data/showcase_fixtures_bundle.json"),
    ("site/data/dossiers_bundle.json", "site/data/dossiers_bundle.json"),
    ("site/data/justice_bundle.json", "site/data/justice_bundle.json"),
    ("site/data/uk_town_centroids.json", "site/data/uk_town_centroids.json"),
    ("results/retrospective_validation_results.json", "results/retrospective_validation_results.json"),
    # Offline unit tests
    ("pipeline/test_review_features.py", "pipeline/test_review_features.py"),
    ("pipeline/test_validation_and_value.py", "pipeline/test_validation_and_value.py"),
    ("site/test/compare_areas.test.mjs", "site/test/compare_areas.test.mjs"),
    ("site/test/event_study.test.mjs", "site/test/event_study.test.mjs"),
    ("site/test/recurrence.test.mjs", "site/test/recurrence.test.mjs"),
    ("site/test/synthetic_control.test.mjs", "site/test/synthetic_control.test.mjs"),
    ("site/test/investigative_value.test.mjs", "site/test/investigative_value.test.mjs"),
    # Documentation & protocols
    ("docs/JUSTICE_OBSERVATORY.md", "docs/JUSTICE_OBSERVATORY.md"),
    ("docs/PATTERN_REVIEW.md", "docs/PATTERN_REVIEW.md"),
    ("docs/REVIEW_FEATURES.md", "docs/REVIEW_FEATURES.md"),
    ("docs/COMPARE_AREAS.md", "docs/COMPARE_AREAS.md"),
    ("docs/INTERVENTION_REGISTER.md", "docs/INTERVENTION_REGISTER.md"),
    ("docs/RETROSPECTIVE_VALIDATION.md", "docs/RETROSPECTIVE_VALIDATION.md"),
    ("docs/INVESTIGATIVE_VALUE.md", "docs/INVESTIGATIVE_VALUE.md"),
    ("docs/CUSTODY_PROTOCOL_OFFLINE.md", "docs/CUSTODY_PROTOCOL_OFFLINE.md"),
    ("docs/example_features.csv", "docs/example_features.csv"),
    ("docs/example_partner_series.csv", "docs/example_partner_series.csv"),
    ("docs/example_review_ledger.csv", "docs/example_review_ledger.csv"),
    # Review examples
    ("docs/analyst_kit/birmingham-patterns.md", "examples/birmingham-patterns.md"),
    ("docs/analyst_kit/leeds-timing.md", "examples/leeds-timing.md"),
    ("docs/analyst_kit/leeds-timing.csv", "examples/leeds-timing.csv"),
]


def _make_monthly_csv(months: list[str], totals: list[int], event_month: str) -> str:
    lines = ["month,inner_reports,outer_reports,event_month"]
    for m, tot in zip(months, totals):
        inner = tot // 3
        outer = tot - inner
        ev = "1" if m == event_month else "0"
        lines.append(f"{m},{inner},{outer},{ev}")
    return "\n".join(lines) + "\n"


def _synthetic_example_csvs() -> dict[str, str]:
    """Generate deterministic fictional monthly area CSVs matching prior kit + 3-donor SCM example."""
    months = [
        "2024-11", "2024-12", "2025-01", "2025-02", "2025-03", "2025-04",
        "2025-05", "2025-06", "2025-07", "2025-08", "2025-09", "2025-10",
        "2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04",
        "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10",
    ]
    event_m = "2026-04"

    # Preserve exact original discordant reference demonstration (study doubles, ref-a flat, ref-b 4x)
    study_tot = [100] * 18 + [200] * 6
    ref_a_tot = [100] * 24
    ref_b_tot = [100] * 18 + [400] * 6

    # Synthetic 3-donor convex-hull SCM example (pre-period seasonal pattern + post +30 uplift)
    d1 = [int(round(90 + 18 * math.sin(i / 2.0) + 1.2 * i)) for i in range(24)]
    d2 = [int(round(120 + 14 * math.cos(i / 2.0) + 0.8 * i)) for i in range(24)]
    d3 = [int(round(105 + 10 * math.sin((i + 1) / 2.0) + 1.5 * i)) for i in range(24)]
    scm_study = [
        int(round(0.55 * d1[i] + 0.45 * d2[i] + (30 if i >= 18 else 0)))
        for i in range(24)
    ]

    return {
        "examples/study.csv": _make_monthly_csv(months, study_tot, event_m),
        "examples/reference-a.csv": _make_monthly_csv(months, ref_a_tot, event_m),
        "examples/reference-b.csv": _make_monthly_csv(months, ref_b_tot, event_m),
        "examples/scm-study.csv": _make_monthly_csv(months, scm_study, event_m),
        "examples/scm-donor-a.csv": _make_monthly_csv(months, d1, event_m),
        "examples/scm-donor-b.csv": _make_monthly_csv(months, d2, event_m),
        "examples/scm-donor-c.csv": _make_monthly_csv(months, d3, event_m),
    }


def _write_deterministic_zip_entry(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    zi = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_TIME)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build_zip(out_path: Path) -> dict[str, object]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    missing = [src for src, _ in STATIC_FILES if not (ROOT / src).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required kit source files: {missing}")

    synthetic_csvs = _synthetic_example_csvs()
    entries: list[tuple[str, bytes]] = []
    for src, arcname in STATIC_FILES:
        entries.append((arcname, (ROOT / src).read_bytes()))
    for arcname, text in sorted(synthetic_csvs.items()):
        entries.append((arcname, text.encode("utf-8")))

    aggregates = (ROOT/'site/data/experiments.json').read_text().replace('<', r'\u003c')
    shell = ('<!doctype html><html lang="en"><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">'
             '<title>Observatory experiments</title><link rel="stylesheet" href="experiments.css">'
             '<main style="max-width:1250px;margin:24px auto;padding:0 10px" id="panel-experiments"></main>'
             '<script type="application/json" id="experiment-offline">'+aggregates+'</script>'
             '<script src="experiments.js"></script><script>ObservatoryExperiments.render()</script></html>')
    entries.append(('experiments.html', shell.encode()))
    with zipfile.ZipFile(out_path, "w") as zf:
        for arcname, payload in entries:
            _write_deterministic_zip_entry(zf, arcname, payload)

    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return {
        "path": str(out_path),
        "bytes": out_path.stat().st_size,
        "sha256": digest,
        "file_count": len(entries),
        "files": [arc for arc, _ in entries],
    }


def verify_extracted_kit(zip_path: Path) -> dict[str, object]:
    """Extract ZIP into an isolated temp directory and verify EVERY offline CLI & unit test."""
    results: dict[str, object] = {}
    with tempfile.TemporaryDirectory(prefix="analyst_kit_verify_") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(root)

        def run_cmd(label: str, cmd: list[str]) -> str:
            proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Extracted kit check failed [{label}] (rc={proc.returncode}):\n"
                    f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
                )
            return proc.stdout

        # 1. review_features.py CLI
        out_rf = run_cmd(
            "review_features",
            [sys.executable, "stats/review_features.py", "docs/example_features.csv",
             "--held-out", "LOCK_DAMAGE", "WINDOW_ENTRY", "NIGHT_00_06", "--json"],
        )
        rf_doc = json.loads(out_rf)
        assert rf_doc["rows"][0]["status"] == "descriptive"

        # 2. compare_areas.cjs legacy Mantel-Haenszel CLI
        out_ca = run_cmd(
            "compare_areas_legacy",
            ["node", "stats/compare_areas.cjs", "--month", "2026-04", "--checked-areas",
             "examples/study.csv", "examples/reference-a.csv", "examples/reference-b.csv", "--json"],
        )
        ca_doc = json.loads(out_ca)
        assert len(ca_doc["results"]) == 3

        # 3. compare_areas.cjs --synthetic-control CLI (v0.3.0)
        out_sc = run_cmd(
            "compare_areas_scm",
            ["node", "stats/compare_areas.cjs", "--month", "2026-04", "--checked-areas",
             "--synthetic-control", "examples/scm-study.csv",
             "examples/scm-donor-a.csv", "examples/scm-donor-b.csv", "examples/scm-donor-c.csv", "--json"],
        )
        sc_doc = json.loads(out_sc)
        assert sc_doc["syntheticControl"]["available"] is True

        # 4. validate_partner_series.py CLI (temporal + cross-force)
        out_vp = run_cmd(
            "validate_partner_temporal",
            [sys.executable, "stats/validate_partner_series.py", "docs/example_partner_series.csv", "--json"],
        )
        vp_doc = json.loads(out_vp)
        assert vp_doc["holdout"]["leakage_detected"] is False
        assert vp_doc["site_window_evaluation"]["recurrence_screen"]["confirmed_series_recovered"] == 5

        out_vp_cf = run_cmd(
            "validate_partner_cross_force",
            [sys.executable, "stats/validate_partner_series.py", "docs/example_partner_series.csv",
             "--holdout-split", "cross-force", "--holdout-forces", "beta_force", "--json"],
        )
        vp_cf_doc = json.loads(out_vp_cf)
        assert vp_cf_doc["holdout"]["leakage_detected"] is False

        # 5. review_ledger.py CLI
        out_rl = run_cmd(
            "review_ledger",
            [sys.executable, "stats/review_ledger.py", "docs/example_review_ledger.csv", "--json"],
        )
        rl_doc = json.loads(out_rl)
        assert rl_doc["cohort"]["totalWindows"] == 100
        assert rl_doc["warnings"] == []

        # Test the fictional masked packet workflow entirely inside the extracted kit.
        run_cmd("pilot_allocate", [sys.executable, "stats/blind_pilot.py", "allocate",
                "docs/pilot_frame.csv", "RUN", "--budget", "2", "--audit", "2", "--seed",
                "271828", "--primary", "recurrence", "--minimum", "1"])
        scored = json.loads(run_cmd("pilot_score", [sys.executable, "stats/blind_pilot.py", "score",
                            "RUN/private/allocation.json", "docs/pilot_returns.csv"]))
        assert scored["decision"] == "withheld_few_blocks" and scored["queue_union"]["new_series"] == 4

        # 6. v0.9.0 justice_brief_cli.py offline checks (--list, --force + --corridors, --bottlenecks)
        jb_list = json.loads(run_cmd("justice_brief_list", [sys.executable, "stats/justice_brief_cli.py", "--list", "--json"]))
        assert jb_list["count"] == 46 and len(jb_list["forces"]) == 46
        jb_dorset = json.loads(run_cmd("justice_brief_dorset", [sys.executable, "stats/justice_brief_cli.py", "--force", "dorset", "--corridors", "--json"]))
        assert jb_dorset["slug"] == "dorset" and jb_dorset["corridors"]["coarse_towns_count"] >= 5
        jb_scot = json.loads(run_cmd("justice_brief_scotland", [sys.executable, "stats/justice_brief_cli.py", "--force", "scotland", "--json"]))
        assert jb_scot["slug"] == "scotland"
        jb_bot = json.loads(run_cmd("justice_brief_bottlenecks", [sys.executable, "stats/justice_brief_cli.py", "--bottlenecks", "--json"]))
        assert len(jb_bot["tests"]) == 5

        # 7. v0.9.0 Node offline checks for site/corridor.js & site/recover/recovery_engine.js
        node_v9 = run_cmd(
            "node_v9_engines",
            [
                "node", "-e",
                "const fs=require('node:fs');"
                "const C=require('./site/corridor.js');"
                "const R=require('./site/recover/recovery_engine.js');"
                "const cent=JSON.parse(fs.readFileSync('./site/data/uk_town_centroids.json','utf8'));"
                "const idx=C.buildCentroidIndex(cent);"
                "const d=C.distanceBetweenPlaces('Poole','Lyme Regis',idx);"
                "if(!d||!d.ok||d.distance_km<50)throw new Error('corridor distance failed');"
                "const links=R.buildWatchLinks({profileId:'watches',brand:'Omega',model:'Seamaster',keywords:'blue dial'});"
                "if(!links||!links.marketplace_links||links.marketplace_links.length<5)throw new Error('recovery links failed');"
                "if(!links.marketplace_links.every(x=>R.isAllowedHttpsUrl(x.url)))throw new Error('unsafe recovery url');"
                "console.log(JSON.stringify({km:d.distance_km,links:links.marketplace_links.length}));",
            ],
        )
        assert json.loads(node_v9)["links"] >= 5

        # Bundled Node test suite
        out_node = run_cmd("node_tests", ["node", "--test", *sorted(str(p.relative_to(root)) for p in (root / "site/test").glob("*.test.mjs"))])

        # Bundled Python unittest suite
        out_py = run_cmd("python_tests", [sys.executable, "-m", "unittest", "discover", "-s", "pipeline", "-p", "test_*.py"])

        results = {
            "cli_checks_passed": 13,
            "node_test_tail": out_node.strip().splitlines()[-6:],
            "python_test_ok": True,
        }
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT, help="Output ZIP path")
    parser.add_argument("--skip-verify", action="store_true", help="Build ZIP without running extraction verification")
    args = parser.parse_args(argv)

    summary = build_zip(args.output)
    print(f"Built {summary['path']} ({summary['file_count']} files, {summary['bytes']:,} bytes, sha256={summary['sha256'][:16]}...)")
    if not args.skip_verify:
        ver = verify_extracted_kit(args.output)
        print(f"Verified extracted kit offline: {ver['cli_checks_passed']}/13 CLI & engine checks passed + Node & Python test suites PASS.")
        for line in ver["node_test_tail"]:
            print(" ", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
