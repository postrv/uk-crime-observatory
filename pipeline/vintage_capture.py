#!/usr/bin/env python3
"""Capture the six provider panels from a month-labelled Police.uk ZIP."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import timezone
from email.utils import parsedate_to_datetime
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from ingest_police_uk_history import CAT_TO_SLUG, haversine_km

ARCHIVE = "https://data.police.uk/data/archive/"
STORAGE = "https://policeuk-data.s3.amazonaws.com/archive/"
FRESH = ROOT / "data/historical/validation_fresh.json"
MONTH = re.compile(r"20\d\d-(?:0[1-9]|1[012])")
MAX_PART = 8 * 1024 * 1024
TAIL = 1024 * 1024
AGENT = "UKCrimeObservatory-public-data/0.5 (github.com/postrv/uk-crime-observatory)"


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def months(last, n=25):
    if not MONTH.fullmatch(last):
        raise ValueError("Expected archive month YYYY-MM")
    y, m = map(int, last.split("-"))
    return [f"{i//12:04d}-{i%12+1:02d}" for i in range(y*12+m-n, y*12+m)]


def inputs():
    return {x["force_id"]: x for x in json.loads(FRESH.read_bytes())["footprints"]}


def member_name(month, force):
    return f"{month}/{month}-{force}-street.csv"


def request(url, interval=None, etag=None):
    headers = {"User-Agent": AGENT, "Accept-Encoding": "identity"}
    if interval:
        headers["Range"] = f"bytes={interval}"
    if etag:
        headers["If-Match"] = etag
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=35) as r:
                if interval and r.status != 206:
                    raise ValueError("Server did not supply the requested ZIP range")
                data = r.read(MAX_PART+1)
                if len(data) > MAX_PART:
                    raise ValueError("Unexpectedly large range or index")
                return r.url, r.headers, data
        except urllib.error.HTTPError as err:
            if err.code < 500 and err.code not in (408, 429):
                raise
            if attempt == 3:
                raise
        except OSError:
            if attempt == 3:
                raise
        time.sleep(2**attempt)


def validate_range(headers, data, offset, length, etag, size):
    expected = f"bytes {offset}-{offset+length-1}/{size}"
    if (headers["Content-Range"] != expected or len(data) != length
            or headers["ETag"] != etag or not etag):
        raise ValueError("ZIP member range or object identity mismatch")


def download(last, path, n=36):
    """Write just the selected members and directory into a temporary sparse ZIP."""
    window = months(last, n)
    url = ARCHIVE+last+".zip"
    source, h, data = request(url, f"-{TAIL}")
    if source not in (STORAGE+last+".zip", url):
        raise ValueError("Unexpected archive location")
    size = int(h["Content-Range"].rsplit("/", 1)[1])
    if not TAIL < size < 6_000_000_000:
        raise ValueError("Archive size outside expected bounds")
    etag = h["ETag"]
    validate_range(h, data, size-TAIL, TAIL, etag, size)
    modified = parsedate_to_datetime(h["Last-Modified"]).astimezone(timezone.utc)
    meta = dict(month=last, url=url, resolved_url=source, size_bytes=size,
                etag=etag.strip('"'), object_modified_utc=modified.strftime("%Y-%m-%dT%H:%M:%SZ"),
                directory_tail_sha256=sha(data), directory_tail_bytes=TAIL)
    with path.open("wb") as f:
        f.seek(size-TAIL)
        f.write(data)
    with zipfile.ZipFile(path) as z:
        if z.start_dir < size-TAIL:
            raise ValueError("ZIP directory exceeds tail")
        files = [i for i in z.infolist() if i.filename.endswith("-street.csv")]
        if max(i.filename[:7] for i in files) != last:
            raise ValueError("Archive data do not end in the requested month")
        wanted = {member_name(m, force) for force in inputs() for m in window}
        chunks = [(i.header_offset,min(size-i.header_offset, i.compress_size+1024))
                  for i in files if i.filename in wanted]
        if len(chunks) != len(set(z.namelist()) & wanted) or not chunks:
            raise ValueError("Duplicate or absent ZIP members")
    def read_part(item):
        offset, length = item
        if length > MAX_PART:
            raise ValueError("Unexpected member length")
        final, response, part = request(source, f"{offset}-{offset+length-1}", etag)
        if final != source:
            raise ValueError("Object location changed")
        validate_range(response, part, offset, length, etag, size)
        return offset, part

    with path.open("r+b") as f, ThreadPoolExecutor(max_workers=6) as pool:
        for offset, part in pool.map(read_part, chunks):
            f.seek(offset)
            f.write(part)
    return meta


def token(force, lat, lon, location):
    # Stable point labels stop ZIP row-order changes from changing the tie-breaker.
    key = json.dumps([force, lat, lon, location], ensure_ascii=False, separators=(",", ":"))
    return sha(key.encode())[:24]


def extract(body, month, area):
    """Count all provider rows, then retain only two categories in the fixed circle."""
    rows = csv.reader(io.TextIOWrapper(io.BytesIO(body), encoding="utf-8-sig", newline=""))
    hdr = next(rows)
    c, x, y, loc, date = [hdr.index(k) for k in ("Crime type", "Longitude", "Latitude", "Location", "Month")]
    grouped = {k: Counter() for k in sorted(area["categories"])}
    n = 0
    for row in rows:
        if len(row) != len(hdr) or row[date] != month:
            raise ValueError(f"Wrong month or malformed row in {area['force_id']} {month}")
        n += 1
        category = CAT_TO_SLUG[row[c]]
        if category not in grouped or not row[x] or not row[y]:
            continue
        lat, lon = float(row[y]), float(row[x])
        if (abs(lat-area['center_lat']) > area['radius_km']/110 or
                haversine_km(lat, lon, area['center_lat'], area['center_lng']) > area['radius_km']):
            continue
        grouped[category][token(area["force_id"], lat, lon, row[loc])] += 1
    return dict(csv_sha256=sha(body), rows=n, counts=grouped)


def build(path, meta, n=36):
    last = meta["month"]
    panels = {}
    with zipfile.ZipFile(path) as z:
        for force, area in inputs().items():
            panels[force] = {}
            for m in months(last, n):
                name = member_name(m, force)
                if name not in z.NameToInfo:
                    panels[force][m] = None
                    continue
                if z.getinfo(name).file_size > 64*1024*1024:
                    raise ValueError("Unexpectedly large member")
                panels[force][m] = extract(z.read(name), m, area)  # ZIP CRC checked by zipfile
    return dict(schema=1, source=meta, footprint_source_sha256=sha(FRESH.read_bytes()),
                licence="Open Government Licence v3.0", providers=panels)


def write_snapshot(directory, snapshot):
    """Immutable by default. A new upload of the same month needs review."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (snapshot["source"]["month"]+".json")
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(snapshot, separators=(",", ":"), sort_keys=True)+"\n")
    print(f"Captured {path.name}: {sha(path.read_bytes())}")


def available():
    _, _, body = request(ARCHIVE)
    dates = re.findall(r'/data/archive/(20\d\d-\d\d)\.zip', body.decode())
    if not dates:
        raise ValueError("No month-labelled ZIPs in Police.uk archive list")
    return sorted({month for month in dates if MONTH.fullmatch(month)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("month", help="YYYY-MM or latest")
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--history", type=int, default=36, choices=[25, 36])
    args = ap.parse_args()
    last = max(available()) if args.month == "latest" else args.month
    months(last)
    with tempfile.TemporaryDirectory() as stage:
        path = Path(stage) / "members.zip"
        source = download(last, path, args.history)
        write_snapshot(args.output, build(path, source, args.history))
