"""Collect dated public health counts, isolating feed errors from the pinned statistical release."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
import time

from bs4 import BeautifulSoup
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import check_police_uk_gaps
from foi.wdtk_engine import poll_wdtk, WDTK_BASE_URL

SOURCE = "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables"
# Review a changed title, file URL or quarter. A probe never upgrades the data.
RELEASE = "2026-10-22"
REVIEWED = {
    "2025-03": "https://assets.publishing.service.gov.uk/media/6ad23484e5db84746b479748/prc-outcomes-open-data-mar2025-tables-221026.xlsx",
    "2026-03": "https://assets.publishing.service.gov.uk/media/6ad8b6c5b63982f71c3bd411/prc-outcomes-open-data-mar2026-tables-221026.xlsx",
    "2026-06": "https://assets.publishing.service.gov.uk/media/6ad2342649ba86d6c953cb0b/prc-outcomes-open-data-jun2026-tables-221026.xlsx",
}
FEEDS = [
    "body/dorset_police",
    "body/home_office",
    "body/police_scotland",
    "search/burglary%20status:successful",
    "search/tag:ukcrimeobs",
]


def release_status(page):
    links = {}
    for a in BeautifulSoup(page, "html.parser").select("a[href]"):
        label = " ".join(a.stripped_strings)
        match = re.fullmatch(
            r"Outcomes open data,? year ending (March|June|September|December) (20\d\d)",
            label,
            re.I,
        )
        if match:
            month = {"march": "03", "june": "06", "september": "09", "december": "12"}[
                match[1].lower()
            ]
            links[f"{match[2]}-{month}"] = a["href"]
    if not links or max(links) < max(REVIEWED):
        raise ValueError("Missing or stale Home Office index")
    changed = any(links.get(k) != v for k, v in REVIEWED.items())
    return dict(
        status="ok",
        pinned_release=RELEASE,
        newest_period=max(links),
        review_required=changed or max(links) > max(REVIEWED),
    )


def home_office():
    r = requests.get(
        SOURCE, headers={"User-Agent": check_police_uk_gaps.USER_AGENT}, timeout=25
    )
    r.raise_for_status()
    return release_status(r.text)


def police_summary(snapshot):
    meta = snapshot["metadata"]
    months = meta["window_months"]
    latest = meta["latest_available_month"]
    if len(months) != 24 or latest != months[-1]:
        raise ValueError("Unexpected reporting window")
    if any(
        months[0] <= s[1:8] <= latest
        for s in snapshot["diagnostics"]["unparsed_crime_changelog_lines"]
    ):
        raise ValueError("Unparsed current changelog records")
    matrix = {}
    gaps = []
    for row in snapshot["forces"]:
        key = row["id"]
        if not re.fullmatch("[a-z0-9-]{1,50}", key):
            raise ValueError("Unknown provider identifier")
        flags = {
            "missing": "M",
            "backfilled_late": "B",
            "available": "A",
            "available_with_caveat": "C",
        }
        matrix[key] = "".join(flags[row["months"][m]["street_crime"]] for m in months)
        if matrix[key][-1] == "M":
            gaps.append(key)
    scope = snapshot["summary"]["providers_45_scope"]
    counts = "".join(matrix.values())
    if len(matrix) != 45 or sorted(gaps) != sorted(
        scope["latest_month_street_crime_missing_providers"]
    ):
        raise ValueError("Incomplete provider matrix")
    if (
        counts.count("M") != scope["street_crime_still_missing_provider_months"]
        or counts.count("B") != scope["street_crime_backfilled_late_provider_months"]
    ):
        raise ValueError("Provider totals differ")
    summary = dict(
        status="ok",
        latest_month=latest,
        lag_days=meta["reporting_lag_days_from_month_end"],
        providers=len(matrix),
        months=len(months),
        latest_gap_slugs=sorted(gaps),
        missing_provider_months=counts.count("M"),
        backfilled_provider_months=counts.count("B"),
    )
    return summary, dict(months=months, by_provider=matrix, flags=flags)


def police_uk():
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "health.json"
        check_police_uk_gaps.main(path)
        return police_summary(json.loads(path.read_text(encoding="utf-8")))


def wdtk():
    # Count observations in the current feed windows. Feeds can overlap and
    # repeated polls can contain the same event. Never sum across snapshots.
    ok = events = replies = 0
    for i, endpoint in enumerate(FEEDS):
        if i:
            time.sleep(2.2)
        try:
            feed = poll_wdtk(
                f"{WDTK_BASE_URL}/feed/{endpoint}", timeout=15, max_retries_429=0
            )
            if feed.get("http_status") in (403, 429):
                break
            if feed.get("status") != "ok" or feed.get("feed_format") != "atom_xml":
                continue
            records = feed["entries"]
            replies += sum(x["event_type"] == "response" for x in records)
            events += len(records)
            ok += 1
        except Exception as e:
            print("Feed unavailable:", type(e).__name__)
    result = dict(status="unavailable", feeds_ok=ok, feeds_tested=i + 1)
    if ok:
        result.update(
            status="ok" if ok == len(FEEDS) else "partial",
            events=events,
            responses=replies,
        )
    return result


def collect():
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = dict(schema_version=1, checked_at=stamp)
    matrix = None
    for name, probe in (
        ("police_uk", police_uk),
        ("home_office", home_office),
        ("wdtk", wdtk),
    ):
        try:
            if name == "police_uk":
                payload[name], matrix = probe()
            else:
                payload[name] = probe()
        except Exception as e:
            print(
                f"::warning::{name} unavailable ({type(e).__name__}). No estimates substituted."
            )
            payload[name] = {"status": "unavailable"}
        if payload[name]["status"] != "ok":
            print(f"::warning::Review {name} coverage before interpreting the counts.")
    if payload["home_office"].get("review_required"):
        print(
            "::warning::Review Home Office release changes. The public scorecards remain pinned."
        )
    return payload, matrix


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "public-data")
    args = parser.parse_args()
    snapshot, matrix = collect()
    raw = json.dumps(snapshot, indent=2, sort_keys=True) + "\n"
    if len(raw) > 3072:
        raise ValueError("Public feed exceeds size contract")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "latest.json").write_text(raw, encoding="utf-8")
    if matrix is None:
        matrix = {"status": "unavailable"}
    (args.out / "police_uk_matrix.json").write_text(
        json.dumps(
            {"checked_at": snapshot["checked_at"], **matrix}, sort_keys=True, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    print(raw)
