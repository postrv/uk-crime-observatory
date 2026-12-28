"""Read-only weekly directory check. Never follow links returned by publishers."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

if __package__:
    from .discovery8 import inventory, require
else:
    from discovery8 import inventory, require

POLICE = "https://data.police.uk/api/forces"
MDP_PATH = "/government/collections/ministry-of-defence-police"
MDP = "https://www.gov.uk/api/content" + MDP_PATH
DIRECTORY = frozenset(r["slug"] for r in inventory()) - {"scotland", "btp", "mdp", "cnc"}
ALLOWED = {POLICE, MDP} | {POLICE + "/" + slug for slug in DIRECTORY}
MAX_BYTES = 2 * 1024 * 1024
USER_AGENT = "UK-Crime-Observatory-metadata/0.8 (+https://github.com/postrv/uk-crime-observatory)"

# Snapshot taken on 27–28 December 2026. These are comparison strings, never destinations.
RSS = {
    "derbyshire": ["https://www.derbyshire.police.uk/news/derbyshire/news/GetNewsRss/"],
    "leicestershire": ["https://www.leics.police.uk/news/leicestershire/news/GetNewsRss/"],
}
COLLECTION = {
    "documents": 19,
    "updated": "2026-10-01T14:35:16+01:00",
    "digest": "a33925cbc29e5b46e6f736bb9faa21e909d1c2793b102a34ee53564e8e90b6e1",
}


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read(url):
    require(url in ALLOWED)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with build_opener(NoRedirects()).open(request, timeout=7) as response:
        require(response.status == 200 and response.headers.get_content_type() == "application/json")
        data = response.read(MAX_BYTES + 1)
        require(len(data) <= MAX_BYTES)
        return json.loads(data)


def collection(data):
    require(data["base_path"] == MDP_PATH and isinstance(data["public_updated_at"], str))
    docs = data["links"]["documents"]
    require(isinstance(docs, list) and all(isinstance(doc["content_id"], str) for doc in docs))
    records = sorted((d["content_id"], d.get("public_updated_at")) for d in docs)
    return {"documents": len(docs), "updated": data["public_updated_at"],
            "digest": hashlib.sha256(json.dumps(records).encode()).hexdigest()}


def method_urls(data, slug):
    require(data["id"] == slug)
    methods = data["engagement_methods"]
    require(isinstance(methods, list) and all(isinstance(m, dict) for m in methods))
    rss = [m["url"] for m in methods if m.get("type") == "rss"]
    require(all(isinstance(v, str) and v for v in rss))
    return sorted(set(rss))


ERRORS = (OSError, HTTPException, ValueError, TypeError, AttributeError, LookupError, RecursionError)


def check(fetch=read, pause=time.sleep):
    # Output only counts, booleans and slugs from our own published register.
    result = dict(expected_profiles=len(DIRECTORY), checked_profiles=0, rss_routes_seen=0,
                  profile_changes=[], profile_failures=[], directory_changes=None,
                  mdp_changed=None, mdp_documents=None, complete=False)
    try:
        snapshot = collection(fetch(MDP))
        result.update(mdp_changed=snapshot != COLLECTION, mdp_documents=snapshot["documents"])
    except ERRORS:
        pass
    try:
        listing = fetch(POLICE)
        require(isinstance(listing, list) and listing)
        observed = {item["id"] for item in listing}
        require(len(observed) == len(listing) and all(isinstance(k, str) and k for k in observed))
        result["directory_changes"] = {
            "added_count": len(observed - DIRECTORY),
            "missing": sorted(DIRECTORY - observed),
        }
    except ERRORS:
        return result
    for slug in sorted(DIRECTORY & observed):
        pause(1.0)
        try:
            urls = method_urls(fetch(POLICE + "/" + slug), slug)
            if urls != RSS.get(slug, []):
                result["profile_changes"].append(slug)
            result["rss_routes_seen"] += len(urls)
            result["checked_profiles"] += 1
        except HTTPError as error:
            result["profile_failures"].append(slug)
            if error.code in {401, 403, 429} or error.code >= 500:
                break
        except ERRORS:
            result["profile_failures"].append(slug)
            if len(result["profile_failures"]) >= 3:
                break
    result["complete"] = (result["mdp_changed"] is not None and
                          result["checked_profiles"] == len(DIRECTORY & observed))
    return result


def summary(result):
    changes = result["directory_changes"]
    changed = bool(result["profile_changes"] or result["mdp_changed"] or
                   (changes and (changes["added_count"] or changes["missing"])))
    status = "Review changes" if changed else "No changes detected"
    if not result["complete"]:
        status = "Incomplete check"
    return (f"## Source metadata · {status}\n\n"
            "Read-only comparison with the December 2026 reference. "
            "No feed, subscriber service or document links were requested. "
            "Counts measure metadata only. A change requires manual review.\n\n"
            "```json\n" + json.dumps(result, indent=2) + "\n```\n")


if __name__ == "__main__":
    report = check()
    text = summary(report)
    print(text)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
            out.write(text)
    sys.exit(0 if report["complete"] else 1)
