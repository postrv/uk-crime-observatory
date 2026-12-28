"""Offline discovery study. Only aggregate counts leave the process."""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

DATA = Path(__file__).resolve().parents[1] / "site/data"
LIMIT = 4 * 1024 * 1024
ROUTES = {"existing": 3, "observed": 34, "documented": 3, "shared": 2, "manual": 5, "general": 1}
PROPERTY = re.compile(
    r"\b(burglar(?:y|ies|s?)|break[ -]?ins?|thefts?|stolen|stole|robber(?:y|ies)|shoplift\w*|"
    r"criminal damage|byrgleriaeth|l{1,2}adrad|dwyn|difrod)\b", re.I)
REQUEST = re.compile(
    r"\b(appeal\w*|witness\w*|information sought|did you see|have you seen|can you help|"
    r"CCTV|dash[ -]?cam|ap[eê]l\w*|tystion|gwybodaeth)\b", re.I)
SENSITIVE = re.compile(
    r"\b(missing (?:person|man|woman|boy|girl|people)|child\w*|assault|domestic abuse|rape|"
    r"murder|sexual|vulnerable|wanted|plentyn|plant ar goll|ar goll)\b", re.I)
UPDATE = re.compile(r"\b(cancel\w*|withdraw\w*|resolved|located|identified|update\w*|diweddariad)\b", re.I)
# Specific paths only. A new provider format needs a fresh review.
MESSAGE = re.compile(r"/alerts/a/([1-9]\d{0,17})(?:/[^/]+)?/?", re.I | re.ASCII)
HOST = re.compile(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,}")
FIELDS = ["slug", "day", "status", "eligible", "found24", "found72", "reviewed", "useful", "minutes"]
COUNTS = FIELDS[3:]


def require(condition):
    if not condition:
        raise ValueError("Validation failed")


def inventory():
    survey = json.loads((DATA / "discovery8.json").read_bytes())
    sources = json.loads((DATA / "appeal-sources.json").read_bytes())["forces"]
    registry = {r["slug"]: r for r in sources}
    records = survey["forces"]
    require(survey["schema"] == 1 and survey["scheduled"] is False)
    require(len(records) == len(registry) == 48 and {r["slug"] for r in records} == set(registry))
    require(Counter(r["route"] for r in records) == ROUTES)
    require(sum(r.get("messages", 0) for r in records) == survey["messages"] == 499)
    require(0 <= survey["appeal_in_title"] <= survey["messages"])
    require(date.fromisoformat(survey["oldest"]) <= date.fromisoformat(survey["newest"])
            <= date.fromisoformat(survey["checked"]))
    for r in records:
        source = registry[r["slug"]]
        require(r["force"] == source["force"])
        require((r["route"] == "existing") == source["enabled"])
        require(("host" in r) == (r["route"] == "observed" or r["slug"] == "west-yorkshire"))
        require(("example_site_id" in r) == (r["route"] == "documented"))
        require(("host" in r) == ("messages" in r))
        if "host" in r:
            require(HOST.fullmatch(r["host"]) and type(r["messages"]) is int and r["messages"] > 0)
        link = urlsplit(r["url"])
        require(link.scheme == "https" and HOST.fullmatch(link.netloc) and (not link.query or r["url"] == source["listing"])
                and not link.fragment and "/alerts/a/" not in link.path.lower())
    require(len({r["host"] for r in records if "host" in r}) == 35)
    return records


def route(link, hosts):
    """Return a provisional distribution label and an in-memory comparison key."""
    if len(link) > 2048 or "\\" in link or any(ord(c) <= 32 for c in link):
        return None
    try:
        url = urlsplit(link)
    except ValueError:
        return None
    # Compare the complete authority, including any credentials or port.
    host = url.netloc.lower()
    match = MESSAGE.fullmatch(url.path)
    if url.scheme != "https" or host not in hosts or not match:
        return None
    return hosts[host], match[1]


def classify(title):
    if not title or len(title) > 550 or SENSITIVE.search(title):
        return "withhold"
    if UPDATE.search(title):
        return "possible_change"
    prop, request = PROPERTY.search(title), REQUEST.search(title)
    if prop and request:
        return "property_request"
    if prop:
        return "property"
    return "request" if request else "other"


def pubday(value):
    try:
        t = parsedate_to_datetime(value)
        return t.astimezone(timezone.utc).date() if t.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def window(raw, hosts):
    """Keys, headings and untrusted links must never be persisted or printed."""
    require(0 < len(raw) <= LIMIT and b"\0" not in raw)
    require(not re.search(br"<!\s*(DOCTYPE|ENTITY)\b", raw, re.I))
    root = ET.fromstring(raw.decode("utf-8-sig"))
    require(root.tag == "rss" and len(root.findall("channel")) == 1)
    items = root.findall("./channel/item")
    require(0 < len(items) <= 1500)
    seen = defaultdict(list)
    unmatched = 0
    for item in items:
        parsed = route((item.findtext("link") or "").strip(), hosts) if len(item.findall("link")) == 1 else None
        if not parsed:
            unmatched += 1
            continue
        slug, key = parsed
        title = " ".join((item.findtext("title") or "").split()) if len(item.findall("title")) == 1 else ""
        seen[key].append((slug, title, pubday(item.findtext("pubDate"))))
    result = {}
    for key, records in seen.items():
        targets = {s for s, _, _ in records}
        slug = next(iter(targets)) if len(targets) == 1 else "multiple_portals"
        titles = frozenset(t for _, t, _ in records)
        dates = {d for _, _, d in records}
        bucket = ("withhold" if any(classify(t) == "withhold" for t in titles) else
                  "possible_change" if len(titles) > 1 else classify(next(iter(titles))))
        result[key] = (slug, bucket, titles, next(iter(dates)) if len(dates) == 1 else None)
    return result, len(items), unmatched


def compare(raw, previous=None):
    hosts = {r["host"]: r["slug"] for r in inventory() if "host" in r}
    rows, total, unknown = window(raw, hosts)
    prior = window(previous, hosts)[0] if previous is not None else None
    common = set(rows).intersection(prior or {})
    if not rows or prior == {}:
        continuity = "unassessed"
    elif prior is None:
        continuity = "first_check"
    elif not common:
        continuity = "possible_gap"
    else:
        continuity = "overlap_observed"
    dates = [r[3] for r in rows.values() if r[3]]
    counts = Counter(r[0] for r in rows.values())
    routes = {slug: {"messages": counts[slug],
                     "latest_publication_day": max((str(r[3]) for r in rows.values()
                                                    if r[0] == slug and r[3]), default=None)}
              for slug in sorted(set(hosts.values()) | set(counts))}
    return {
        "unit": "public message IDs on recognised routes", "publication_enabled": False,
        "raw_items": total, "unassigned_items": unknown, "repeats": total - unknown - len(rows),
        "distinct": len(rows), "undated": len(rows) - len(dates),
        "first_publication_day": str(min(dates)) if dates else None,
        "last_publication_day": str(max(dates)) if dates else None,
        "continuity": continuity,
        "overlap": len(common) if prior is not None else None,
        "unseen_in_previous": len(rows) - len(common) if prior is not None else None,
        "changed_titles": sum(prior[k][2] != rows[k][2] for k in common) if prior is not None else None,
        "headings": dict(Counter(r[1] for r in rows.values())), "distribution": routes,
    }


def plan(monday, seed=801):
    """Four weeks of stratified independent reference checks, two per week."""
    require(monday.weekday() == 0)
    rng = random.Random(seed)
    for slug in sorted(r["slug"] for r in inventory() if r["route"] == "observed"):
        for week in range(4):
            for offset in [rng.randrange(5), rng.randrange(5, 7)]:
                day = monday + timedelta(days=week * 7 + offset)
                yield dict(slug=slug, day=day.isoformat(), status="planned")


def ratio(n, d):
    return round(n / d, 5) if d else None


def measures(totals):
    return {
        "capture_24h": ratio(totals["found24"], totals["eligible"]),
        "capture_72h": ratio(totals["found72"], totals["eligible"]),
        "review_yield": ratio(totals["useful"], totals["reviewed"]),
        "useful_per_hour": ratio(totals["useful"] * 60, totals["minutes"]),
    }


def uncertainty(blocks):
    """Paired counts per observed force/week, preserving the whole block on resampling."""
    if len(blocks) < 8:
        return None
    rng, draws = random.Random(801), defaultdict(list)
    for _ in range(1000):
        sample = rng.choices(blocks, k=len(blocks))
        totals = {f: sum(r[f] for r in sample) for f in COUNTS}
        for key, value in measures(totals).items():
            if value is not None:
                draws[key].append(value)
    bands = {}
    for key, values in draws.items():
        values.sort()
        if len(values) >= 950:
            bands[key] = [values[int(len(values) * p)] for p in (0.025, 0.975)]
    return bands or None


def review(csv_stream):
    reader = csv.DictReader(csv_stream)
    require(reader.fieldnames == FIELDS)
    allowed = {r["slug"] for r in inventory() if r["route"] == "observed"}
    totals = Counter({key: 0 for key in COUNTS})
    statuses, seen, force, weeks = Counter(), set(), defaultdict(Counter), defaultdict(Counter)
    for row in reader:
        require(len(seen) < 4096 and set(row) == set(FIELDS) and None not in row.values())
        slug, day, status = row["slug"], date.fromisoformat(row["day"]), row["status"]
        require((slug, day) not in seen and slug in allowed)
        seen.add((slug, day))
        require(status in {"assessed", "planned", "inaccessible", "unassessed"})
        statuses[status] += 1
        if status != "assessed":
            require(all(not row[k] for k in COUNTS))
            continue
        require(all(re.fullmatch("[0-9]{1,7}", row[k]) for k in COUNTS))
        counts = {k: int(row[k]) for k in COUNTS}
        require(counts["found24"] <= counts["found72"] <= counts["eligible"])
        require(counts["useful"] <= counts["reviewed"])
        require(not counts["reviewed"] or counts["minutes"])
        totals.update(counts)
        force[slug].update(counts)
        weeks[(slug, day - timedelta(days=day.weekday()))].update(counts)
    require(seen)
    equal = {}
    for key in measures(totals):
        v = [measures(row)[key] for row in force.values()]
        valid = [x for x in v if x is not None]
        equal[key] = {"estimate": ratio(sum(valid), len(valid)), "forces": len(valid)}
    return {
        "force_days": dict(statuses), "assessed_force_weeks": len(weeks),
        "counts": dict(totals), "pooled": measures(totals), "equal_force": equal,
        "pooled_95pct_force_week_bootstrap": uncertainty(list(weeks.values())),
        "forces": {slug: {"counts": dict(row), **measures(row)} for slug, row in sorted(force.items())}
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="validate public route inventory")
    mode.add_argument("--stdin", action="store_true", help="summarise a permitted public RSS sample")
    mode.add_argument("--plan", type=date.fromisoformat, metavar="MONDAY", help="print a four-week CSV frame")
    mode.add_argument("--review", action="store_true", help="summarise aggregate force-day CSV on stdin")
    cli.add_argument("--previous", type=Path, help="compare a previous authorised local window to --stdin")
    args = cli.parse_args()
    if args.previous and not args.stdin:
        cli.error("--previous requires --stdin")
    if args.check:
        result = dict(routes=Counter(r["route"] for r in inventory()), scheduled=False)
    elif args.plan:
        writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, lineterminator="\n")
        rows = list(plan(args.plan))
        writer.writeheader()
        writer.writerows(rows)
        return
    elif args.review:
        result = review(sys.stdin)
    else:
        previous = None
        if args.previous:
            with args.previous.open("rb") as stream:
                previous = stream.read(LIMIT + 1)
        result = compare(sys.stdin.buffer.read(LIMIT + 1), previous)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ET.ParseError, OSError, ValueError, OverflowError, TypeError, LookupError, csv.Error):
        sys.exit("Invalid inventory or study input. No results produced.")
