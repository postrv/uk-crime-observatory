#!/usr/bin/env python3
"""Check a public Worker deployment against this checkout using GET requests only."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
VERSION = "0.10.0"
# The justice model keeps the version in which it was fitted.
JUSTICE_MODEL = "v0.9.0"
DOWNLOAD_COUNT = 54
MANIFEST = "/downloads/manifest.json"
ENDPOINTS = {
    "/v1/corridors": "/data/uk_town_centroids.json",
    "/v1/nations": "/data/nations.json",
    "/v1/research": "/data/research6.json",
    "/v1/matching": "/data/evaluation7.json",
    "/v1/matching/v8": "/data/evaluation8.json",
    "/v1/discovery": "/data/discovery8.json",
    "/v1/experiments": "/data/experiments.json",
    "/v1/evaluation": "/data/seasonal_benchmark.json",
    "/v1/prospective": "/data/prospective_events_v4.json",
    "/v1/coverage-audit": "/data/coverage_audit.json",
}


JUSTICE_ASSETS = {
    "/v1/justice": "/data/justice_bundle.json",
    "/v1/severity": "/data/justice_bundle.json",
    "/v1/dossier": "/data/dossiers_bundle.json",
    "/v1/openapi.json": "/data/openapi.json",
}


def require(test, message):
    if not test:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tracked_files():
    names = subprocess.check_output(["git", "ls-files", "-z", "--", "site"], cwd=ROOT)
    for name in names.decode().split("\0"):
        if name:
            yield (ROOT / name).relative_to(SITE)


def public_route(path):
    if (path.as_posix() == "data/appeals.json" or any(part.startswith(".") or part in ("test", "tests", "__pycache__", "node_modules")
            for part in path.parts)
            or path.name in ("_headers", "_redirects", "_routes.json", "_worker.js")
            or path.name.endswith((".py", ".pyc", ".test.mjs", ".test.js"))):
        return None
    route = "/" + path.as_posix()
    if path.name == "index.html":
        return route.removesuffix("index.html")
    # Workers static assets redirect other .html files to their extensionless path.
    return route.removesuffix(".html") if path.suffix == ".html" else route


def snapshot(files):
    """Freeze local expectations once. A retry must never change the target."""
    assets = {}
    data = {}
    for path in files:
        route = public_route(path)
        if route is None:
            continue
        source = SITE / path
        require(not source.is_symlink() and source.resolve().is_relative_to(SITE), f"Unsafe path {path}")
        require(route not in assets, f"Duplicate asset route {route}")
        body = source.read_bytes()
        assets[route] = (len(body), sha(body))
        if route == MANIFEST or route in ENDPOINTS.values() or route in JUSTICE_ASSETS.values():
            data[route] = json.loads(body)

    for route in ("/", "/about/", MANIFEST, *ENDPOINTS.values(), *JUSTICE_ASSETS.values(), "/dossier/", "/recover/", "/find/", "/sources/", "/evidence/", "/accommodation/", "/404"):
        require(route in assets, f"Missing release asset {route}")
    manifest = data[MANIFEST]
    require(manifest["observatory_version"] == VERSION, f"Expected release v{VERSION}")
    require(manifest["home_office_release_date"], "Missing Home Office release date")
    downloads = {route for route in assets if route.startswith("/downloads/") and route != MANIFEST}
    entries = manifest["files"]
    require(len(entries) == len(downloads) == DOWNLOAD_COUNT and {x["url"] for x in entries} == downloads,
            f"Manifest must cover exactly {DOWNLOAD_COUNT} distinct tracked downloads")
    for entry in entries:
        route = entry["url"]
        require(assets[route] == (entry["bytes"], entry["sha256"]), f"Local manifest mismatch for {route}")
    return assets, data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(origin, route, limit, etag=None):
    headers = {"Accept-Encoding": "identity", "User-Agent": "Observatory-release-check/" + VERSION}
    if etag:
        headers["If-None-Match"] = etag
    request = urllib.request.Request(origin + urllib.parse.quote(route, safe="/?=&"), headers=headers)
    try:
        try:
            response = urllib.request.build_opener(NoRedirect).open(request, timeout=15)
        except urllib.error.HTTPError as exc:
            response = exc  # urllib also raises on a successful conditional GET (304).
        with response:
            expected = 304 if etag else 200
            require(response.status == expected, f"{route} returned HTTP {response.status}, expected {expected}")
            body = response.read(limit + 1)
            require(len(body) <= limit, f"{route} exceeded the expected response size")
            if etag:
                require(response.headers.get("ETag") == etag, f"{route} changed ETag on revalidation")
            elif route.startswith("/v1/"):
                mime = "application/openapi+json" if route == "/v1/openapi.json" else "application/json"
                require(response.headers.get_content_type() == mime, f"{route} did not return JSON")
            return body, response.headers.get("ETag")
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(f"{route} request failed ({exc})") from exc


def api_json(origin, route):
    body, etag = fetch(origin, route, 2 * 1024 * 1024)
    try:
        doc = json.loads(body)
    except ValueError as exc:
        raise ValueError(f"{route} returned malformed JSON") from exc
    require(isinstance(doc, dict), f"{route} must return an object")
    return doc, etag


def check_health(origin, release):
    health, _ = api_json(origin, "/v1/health")
    require(health.get("service") == "uk-crime-observatory-api" and health.get("release") == release,
            f"/v1/health expected the Observatory API with Home Office release {release}")
    require(health.get("status") in ("ok", "degraded", "awaiting_probe") and isinstance(health.get("sources"), list),
            "/v1/health has an unexpected status or missing source list")
    return {
        "status": health["status"], "last_probe_at": health.get("last_probe_at"),
        "failure_state_counts": health.get("failure_state_counts"),
        "sources": [{k: row.get(k) for k in ("source_id", "state", "http_status", "checked_at")}
                    for row in health["sources"] if isinstance(row, dict)],
    }


def check_api(origin, route, asset, expected, digest):
    doc, etag = api_json(origin, route)
    lineage = doc.pop("lineage", None)
    require(isinstance(lineage, dict) and lineage.get("release") == "v" + VERSION
            and lineage.get("object_key") == asset and lineage.get("sha256_digest") == digest,
            f"{route} has stale or missing lineage for {asset} at v{VERSION}")
    require(doc == expected, f"{route} JSON differs from {asset}")
    require(etag, f"{route} lacks an ETag")
    fetch(origin, route, 0, etag)
    return {"sha256": digest, "conditional_get": 304}


def check_appeals(origin):
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).date().isoformat()
    data, etag = api_json(origin, "/v1/appeals")
    require(data == api_json(origin, "/data/appeals.json")[0], "Static alias bypasses the active register")
    require(etag, "Missing register ETag")
    fetch(origin, "/v1/appeals", 0, etag)
    lineage = data.pop("lineage", {})
    digest = sha(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    require(lineage.get("release") == "v" + VERSION and lineage.get("sha256_digest") == digest
            and lineage.get("object_key") == "d1/appeals_public", "Appeal lineage mismatch")
    from appeals import validate
    pages = validate(data)
    require(all(x["checked"] <= today <= x["expires"] for x in data["items"]), "Stale review")
    report, _ = api_json(origin, "/v1/appeal-sources")
    forces = report["forces"]
    local = json.loads((SITE / "data/appeal-sources.json").read_bytes())["forces"]
    require(report["as_of"] == today and report["release"] == "v"+VERSION and
            len(forces) == len(local) == len({s["slug"] for s in forces}) == 48 and
            sum(f["scope"]=="Territorial" for f in forces)==45, "Force registry mismatch")
    for row in forces:
        config = next((f for f in local if row["slug"]==f["slug"]),None)
        require(config and all(row.get(k)==config[k] for k in ("force","area","listing","adapter","enabled")),
                "Force registry differs from release")
        owned = [r for r in data["items"] if r["force"] == row["slug"]]
        require(len(owned) == row["active"] and row["pages"]==len({r["url"] for r in owned})
                and row["categories"] == sorted({r["category"] for r in owned}), "Appeals coverage mismatch")
        require(row["queue"] >= 0 and row["state"] and (row["enabled"] or row["state"]=="manual"),
                "Unexpected discovery state")
    due = sum(f["due_pages"] for f in forces)
    enabled = {x["slug"]:x["state"] for x in forces if x["enabled"]}
    if due or not pages:
        print("::warning::Appeal coverage needs review. Pages expiring within a week: "+str(due),file=sys.stderr)
    if any(x not in ("ok","unchanged") for x in enabled.values()):
        print("::warning::Check enabled source states on /sources/.",file=sys.stderr)
    return {"active_entries":len(data["items"]),"pages":len(pages),"sha256":digest,
            "forces_with_entries":sum(bool(f["active"]) for f in forces),"forces_listed":len(forces),
            "queue":sum(f["queue"] for f in forces),"discovery":enabled,"due_pages":due}


def check_justice(origin, assets, data):
    justice = data[JUSTICE_ASSETS["/v1/justice"]]
    dossiers = data[JUSTICE_ASSETS["/v1/dossier"]]
    require(justice["observatory_version"] == dossiers["observatory_version"] == JUSTICE_MODEL,
            "Unexpected justice model version")
    charter = justice["metadata"]["unit_separation_charter"]
    directory = {k: v for k, v in dossiers.items() if k not in ("directory", "dossiers")}
    directory["forces"] = dossiers["directory"]
    require(len(directory["forces"]) == directory["count"] == 46, "Dossier directory incomplete")
    out = {}
    for route, asset in JUSTICE_ASSETS.items():
        digest = assets[asset][1]
        if route == "/v1/justice":
            expected = {**justice, "section": "all", "unit_separation_charter": charter}
            out[route] = check_api(origin, route, asset, expected, digest)
        elif route == "/v1/dossier":
            out[route] = check_api(origin, route, asset, directory, digest)
        else:
            doc, etag = api_json(origin, route)
            if route == "/v1/severity":
                lineage = doc.get("lineage", {})
                require(lineage.get("sha256_digest") == digest and lineage.get("release") == "v" + VERSION
                        and doc["count"] == 43 and doc["scorecards"] == justice["harm_vs_volume"]["force_scorecards"],
                        "Severity scorecards differ from the published model")
            else:
                require(doc == data[asset] and doc["info"]["version"] == VERSION and len(doc["paths"]) == 31,
                        "OpenAPI specification differs from the release")
            require(etag, f"No ETag for {route}")
            fetch(origin, route, 0, etag)
            out[route] = {"sha256": digest, "conditional_get": 304}
    counts = {f["slug"]: f["active"] for f in api_json(origin, "/v1/appeal-sources")[0]["forces"]}
    for slug in ("dorset", "scotland", "northern-ireland", "btp", "humberside"):
        detail, _ = api_json(origin, "/v1/dossier?force=" + slug)
        active = detail.pop("active_appeals")
        require(active["source"] == "d1_active_register" and active["count"] == counts[slug],
                f"Dossier review count differs from live register for {slug}")
        require(detail.pop("lineage")["sha256_digest"] == assets[JUSTICE_ASSETS["/v1/dossier"]][1]
                and detail == dossiers["dossiers"][slug], f"Dossier mismatch for {slug}")
    harm, _ = api_json(origin, "/v1/justice?section=harm")
    require(harm["data"] == justice["harm_vs_volume"], "Justice section mismatch")
    return out


def check_once(origin, assets, data):
    def verify_file(route):
        size, digest = assets[route]
        body, _ = fetch(origin, route, size)
        require(len(body) == size and sha(body) == digest, f"{route} does not match the local SHA-256")

    # Check small release indicators first to avoid re-downloading a stale deployment.
    verify_file(MANIFEST)
    health = check_health(origin, data[MANIFEST]["home_office_release_date"])
    api = {}
    for route, asset in ENDPOINTS.items():
        api[route] = check_api(origin, route, asset, data[asset], assets[asset][1])
    api.update(check_justice(origin, assets, data))
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(verify_file, sorted(assets.keys() - {MANIFEST})))
    return {
        "url": origin, "release": "v" + VERSION, "assets_verified": len(assets),
        "downloads_verified": DOWNLOAD_COUNT, "manifest_sha256": assets[MANIFEST][1],
        "api": api, "health": health, "appeals": check_appeals(origin),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Worker origin, e.g. http://localhost:8794/")
    parser.add_argument("--attempts", type=int, default=8, help="Total passes including the first (default 8)")
    parser.add_argument("--appeals-only", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.attempts <= 20:
        parser.error("--attempts must be between 1 and 20")
    try:
        url = urllib.parse.urlsplit(args.url)
        require(url.scheme in ("https", "http") and url.hostname and url.username is None
                and url.path in ("", "/") and not url.query and not url.fragment and url.port != 0,
                "Supply a bare HTTP(S) origin without credentials, path, query or fragment")
        origin = f"{url.scheme}://{url.netloc}"
        if not args.appeals_only:
            assets, data = snapshot(tracked_files())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.error(f"Invalid local release or URL ({exc})")

    for attempt in range(1, args.attempts + 1):
        try:
            report = check_appeals(origin) if args.appeals_only else check_once(origin, assets, data)
        except (ValueError, KeyError, TypeError) as exc:
            print(f"Attempt {attempt}/{args.attempts} failed. {exc}", file=sys.stderr)
            if attempt == args.attempts:
                return 1
            delay = min(2**attempt, 30)
            print(f"Retrying the full check in {delay}s.", file=sys.stderr)
            time.sleep(delay)
        else:
            print(json.dumps({"attempt": attempt, **report}, indent=2))
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
