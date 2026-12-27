#!/usr/bin/env python3
"""Stage all monthly releases and an eleven-month rolling audit for review."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import vintage_capture as vc
from pipeline import vintages


def capture(month, width):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "members.zip"
        source = vc.download(month, path, width)
        return vc.build(path, source, width)


def period(last):
    """Full series starting eleven months before the frozen reference."""
    def index(month):
        vc.months(month)
        y, m = map(int, month.split("-"))
        return y*12+m
    return vc.months(last, 12+index(last)-index(vintages.REFERENCE))


def restored(path, month, expected_hash):
    data = path.read_bytes()
    if vc.sha(data) != expected_hash:
        raise ValueError(f"Previous snapshot checksum differs for {month}")
    vintages.check_snapshot(json.loads(data), month, 36)


def monitor(output, pinned=vintages.DIR, previous=None):
    listed = vc.available()
    last = max(listed)
    prior = {}
    if previous and previous.exists():
        prior = json.loads((previous/"ledger.json").read_bytes())
    if last < max(prior, default=vintages.REFERENCE):
        raise ValueError("Catalogue has regressed behind the latest retained observation")
    folder = output / "snapshots"
    folder.mkdir(parents=True, exist_ok=False)
    fresh, reused, carried, unlisted, ledger = [], [], [], [], {}
    replaced = False
    for month in period(last):
        name = month+".json"
        release = pinned / name
        path = folder/name
        first_seen = None
        if release.is_file():
            shutil.copyfile(release, path)
            reused.append(month)
            first_seen = "2026-12-27"
        elif month in prior:
            src = previous/"snapshots"/name
            restored(src, month, prior[month]["sha256"])
            shutil.copyfile(src, path)
            carried.append(month)
            first_seen = prior[month]["first_observed_utc"]
        if month == last or (not path.exists() and month in listed):
            snap = capture(month, 36)
            fresh.append(month)
            if path.exists():
                if json.loads(path.read_bytes()) != snap:
                    replaced = True
                    vc.write_snapshot(output/"replacements", snap)
            else:
                vintages.check_snapshot(snap, month, 36)
                vc.write_snapshot(folder, snap)
                first_seen = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not path.exists():
            unlisted.append(month)
            continue
        ledger[month] = dict(first_observed_utc=first_seen, sha256=vc.sha(path.read_bytes()),
                             object_modified_utc=json.loads(path.read_bytes())["source"]["object_modified_utc"])
    report = dict(observed_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  latest=last, fetched=fresh, reused_frozen=reused, carried_forward=carried,
                  absent_from_catalogue=unlisted, latest_differs_from_same_month_pin=replaced)
    (output/"observation.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"ledger.json").write_text(json.dumps(ledger, indent=2)+"\n")
    print(json.dumps(report))
    if replaced:
        raise ValueError("The latest archive differs from the pinned version. Investigate before adoption.")
    results = vintages.make(folder, last)
    (output/"vintages.json").write_text(json.dumps(results, indent=2, sort_keys=True)+"\n")
    print(f"Compared {results['panels_compared']} monthly queues per method.")
    if unlisted:
        raise ValueError(f"Missing releases: {unlisted}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="Directory restored from the prior successful observation")
    args = parser.parse_args()
    monitor(args.output, previous=args.previous)
