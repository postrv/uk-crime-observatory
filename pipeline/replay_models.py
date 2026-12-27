"""Rebuild the v0.3/v0.4 published analyses in isolation and fail on changed decisions."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAUSAL = "causal_intervention_results.json"
VALIDATION = "retrospective_validation_results.json"
VOLATILE = {"metadata.generated_at_utc", "metadata.runtime_seconds", "generated_utc"}
# Numeric fit differences across optimisers. All decisions, flags, counts and IDs remain exact.
FIT_VALUES = {"p05", "p10", "median", "p90", "p95", "synthetic", "gap", "avg_post_pct_change",
              "average_post_pct_change", "average_post_effect", "cumulative_post_effect", "pre_rmspe",
              "post_rmspe", "rmspe_ratio", "effective_donor_count", "weight", "orig_weight",
              "pct_envelope", "pre_rmspe_relative_pct", "pre_rmspe_rel_pct", "post_gap"}
CSV_FITS = {"estimate", "comparison_estimate", "pre_rmspe_rel_pct", "rmspe_ratio", "spillover_pct"}


def check(a, b, path="", tol=0.0):
    if path in VOLATILE:
        return
    if type(a) is not type(b):
        raise AssertionError(f"Changed type at {path}")
    if isinstance(a, dict):
        if a.keys() != b.keys():
            raise AssertionError(f"Fields differ at {path}: {a.keys() ^ b.keys()}")
        for key in a:
            check(a[key], b[key], f"{path}.{key}".strip("."), tol)
    elif isinstance(a, list):
        if tol and ".in_space_placebo.fan_envelope." in path and path.split(".")[-1] in {"p05","p10","median","p90","p95"}:
            # Plot-only interpolated percentiles of daily placebo gaps can vary
            # across BLAS implementations. Bound both isolated and systematic drift.
            if len(a) != len(b) or [x is None for x in a] != [x is None for x in b]:
                raise AssertionError(f"Placebo band coverage changed at {path}")
            diffs = [abs(x-y) for x,y in zip(a,b) if x is not None]
            peak = max(diffs, default=0)
            mean = math.fsum(diffs) / max(1,len(diffs))
            if not peak <= .05 or not mean <= .005:
                raise AssertionError(f"{path}: max {peak}, mean {mean} reports per day")
            if peak > tol:
                print(f"Placebo display band {path}: max {peak:.5f}, mean {mean:.5f} reports per day")
            return
        if len(a) != len(b):
            raise AssertionError(f"Row count changed at {path}")
        for i, (x, y) in enumerate(zip(a, b)):
            check(x, y, f"{path}[{i}]", tol)
    elif isinstance(a, float):
        field = path.split(".")[-1].split("[")[0]
        limit = tol if field in FIT_VALUES else 1e-9
        if not math.isclose(a, b, rel_tol=0, abs_tol=limit):
            raise AssertionError(f"{path} changed from {a} to {b} (limit {limit})")
    elif a != b:
        raise AssertionError(f"{path} changed from {a} to {b}")


def rows(p):
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def compare_results(out: Path, filename: str):
    pinned = ROOT / "results"
    check(json.loads((pinned/filename).read_text()), json.loads((out/filename).read_text()),
          tol=0.01 if filename == CAUSAL else 0.0)
    if filename == CAUSAL:
        table = "intervention_scorecards.csv"
        previous, replay = rows(pinned/table), rows(out/table)
        if len(previous) != 48 or len(replay) != 48:
            raise AssertionError("Expected 48 intervention comparisons")
        for i, (a,b) in enumerate(zip(previous, replay)):
            if a.keys() != b.keys():
                raise AssertionError("Scorecard schema changed")
            for key in a:
                if a[key] == b[key]:
                    continue
                if key in CSV_FITS and math.isclose(float(a[key]),float(b[key]),rel_tol=0,abs_tol=.005):
                    continue
                raise AssertionError(f"Scorecard row {i} {key}: {a[key]!r} vs {b[key]!r}")
    print(f"Reproduced {filename}", flush=True)


def replay(which: str, workers: int):
    with tempfile.TemporaryDirectory(prefix="obs-replay-") as tmp:
        work = Path(tmp)
        shutil.copytree(ROOT/"stats", work/"stats", ignore=shutil.ignore_patterns("__pycache__"))
        (work/"data").symlink_to(ROOT/"data", target_is_directory=True)
        (work/"site").mkdir()
        shutil.copyfile(ROOT/"site/synthetic_control.js",work/"site/synthetic_control.js")
        out = work/"results"
        out.mkdir()
        def run(script, *args):
            subprocess.run([sys.executable, str(work/"stats"/script), *args], cwd=work, check=True,
                           env={**os.environ, "OPENBLAS_NUM_THREADS":"1", "OMP_NUM_THREADS":"1"})
        if which in ("all","interventions"):
            run("causal_intervention_engine.py")
            compare_results(out, CAUSAL)
        if which in ("all","validation"):
            run("retrospective_validation.py", "--workers", str(workers), "--output", str(out/VALIDATION))
            compare_results(out, VALIDATION)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", choices=["all","interventions","validation"], nargs="?", default="all")
    p.add_argument("--workers", type=int, default=4)
    opts = p.parse_args()
    replay(opts.model,opts.workers)
