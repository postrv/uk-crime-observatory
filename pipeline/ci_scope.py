#!/usr/bin/env python3
"""Choose which optional CI jobs a change needs.

Compares the commit with the last successful push run on main, or with the
pull request base. Manual runs, unknown history and very large changes run
everything.
"""
from __future__ import annotations

import json
import os
import re
import subprocess

EVERYTHING = re.compile(r"^(\.github/|requirements|pipeline/ci_scope\.py)")
# Inputs and outputs of the statistical replays.
REPLAY = re.compile(r"^(stats/|data/|results/|pipeline/[^/]+\.(py|txt)$|site/data/|site/downloads/|"
                    r"site/synthetic_control\.js$|docs/SPATIAL_BENCHMARK\.md$)")
BROWSER = re.compile(r"^(site/|pipeline/[^/]*browser[^/]*\.cjs$)")
LIMIT = 300  # The compare API lists at most this many files.


def scope(files):
    if files is None or len(files) >= LIMIT or any(EVERYTHING.match(f) for f in files):
        return {"replay": True, "browser": True}
    return {"replay": any(REPLAY.match(f) for f in files), "browser": any(BROWSER.match(f) for f in files)}


def api(path):
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True, timeout=60).stdout)


def changed(env, call=api):
    repo, head, base = f"repos/{env['GITHUB_REPOSITORY']}", env["HEAD_SHA"], env.get("BASE_SHA")
    if env["EVENT"] == "workflow_dispatch":
        return None
    try:
        if env["EVENT"] == "push":
            runs = call(f"{repo}/actions/workflows/refresh_and_verify.yml/runs"
                        "?branch=main&event=push&status=success&per_page=1")["workflow_runs"]
            base = runs[0]["head_sha"] if runs else None
        if not base:
            return None
        diff = call(f"{repo}/compare/{base}...{head}")
        if diff.get("status") not in ("ahead", "identical") and env["EVENT"] == "push":
            return None
        files = diff.get("files", [])
        if len(files) >= LIMIT:
            return None
        return [name for f in files for name in (f["filename"], f.get("previous_filename")) if name]
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        return None


def main():
    files = changed(os.environ)
    chosen = scope(files)
    print("Running every check." if files is None else f"{len(files)} changed files.", chosen)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        for job, run in chosen.items():
            out.write(f"{job}={str(run).lower()}\n")


if __name__ == "__main__":
    main()
