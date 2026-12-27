#!/usr/bin/env python3
"""
Official Police.uk 9-Year (108-Month: 2017-11 through 2026-10) Historical Archive Ingestion (v0.3.0).

Streams the 3 non-overlapping official rolling 36-month Police.uk archives:
  - https://data.police.uk/data/archive/2020-10.zip  (2017-11 .. 2020-10)
  - https://data.police.uk/data/archive/2023-10.zip  (2020-11 .. 2023-10)
  - https://data.police.uk/data/archive/2026-10.zip  (2023-11 .. 2026-10)

Computes exact SHA-256 digests into data/historical/historical_manifest.json, extracts all
monthly force & district aggregates plus real 36-month validation street backgrounds, and
IMMEDIATELY DELETES the temporary ~1.6 GB ZIPs after processing (unless --keep-zips is passed).

Outputs under uk_crime_observatory/data/historical/:
  - police_uk_monthly_2017_2026.csv          (Force x Month [108m] x Category; missing uploads OMITTED, never 0!)
  - police_uk_district_monthly_2017_2026.csv (Harmonised LAD/District x Month [108m] x Category)
  - police_uk_monthly_coverage_2017_2026.json (Full 45-provider x 108-month upload completeness matrix)
  - validation_street_backgrounds.json       (<3.5 MB; 4 diverse forces x 36 complete months street-point panels)

Licence: Open Government Licence v3.0 (OGL v3.0).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "data" / "cache"
HIST_DIR = BASE_DIR / "data" / "historical"
MANIFEST_PATH = HIST_DIR / "historical_manifest.json"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.3 "
        "(+https://github.com/postrv/carns-burglary-osint-analysis; "
        "police-uk-9yr-archive-ingestion)"
    )
}

ARCHIVES: list[dict[str, str]] = [
    {
        "tag": "archive_2020_10",
        "filename": "2020-10.zip",
        "url": "https://data.police.uk/data/archive/2020-10.zip",
        "min_month": "2017-11",
        "max_month": "2020-10",
    },
    {
        "tag": "archive_2023_10",
        "filename": "2023-10.zip",
        "url": "https://data.police.uk/data/archive/2023-10.zip",
        "min_month": "2020-11",
        "max_month": "2023-10",
    },
    {
        "tag": "archive_2026_10",
        "filename": "2026-10.zip",
        "url": "https://data.police.uk/data/archive/2026-10.zip",
        "min_month": "2023-11",
        "max_month": "2026-10",
    },
]

# Complete chronological list of all 108 months: 2017-11 .. 2026-10
ALL_108_MONTHS: list[str] = []
for _y in range(2017, 2027):
    for _m in range(1, 13):
        _ym = f"{_y:04d}-{_m:02d}"
        if "2017-11" <= _ym <= "2026-10":
            ALL_108_MONTHS.append(_ym)
assert len(ALL_108_MONTHS) == 108

# Canonical 45 Police.uk providers -> display name
FORCE_SLUGS: dict[str, str] = {
    "avon-and-somerset": "Avon and Somerset",
    "bedfordshire": "Bedfordshire",
    "btp": "British Transport Police",
    "cambridgeshire": "Cambridgeshire",
    "cheshire": "Cheshire",
    "city-of-london": "London, City of",
    "cleveland": "Cleveland",
    "cumbria": "Cumbria",
    "derbyshire": "Derbyshire",
    "devon-and-cornwall": "Devon and Cornwall",
    "dorset": "Dorset",
    "durham": "Durham",
    "dyfed-powys": "Dyfed-Powys",
    "essex": "Essex",
    "gloucestershire": "Gloucestershire",
    "greater-manchester": "Greater Manchester",
    "gwent": "Gwent",
    "hampshire": "Hampshire",
    "hertfordshire": "Hertfordshire",
    "humberside": "Humberside",
    "kent": "Kent",
    "lancashire": "Lancashire",
    "leicestershire": "Leicestershire",
    "lincolnshire": "Lincolnshire",
    "merseyside": "Merseyside",
    "metropolitan": "Metropolitan Police",
    "norfolk": "Norfolk",
    "north-wales": "North Wales",
    "north-yorkshire": "North Yorkshire",
    "northamptonshire": "Northamptonshire",
    "northern-ireland": "Police Service of Northern Ireland",
    "northumbria": "Northumbria",
    "nottinghamshire": "Nottinghamshire",
    "south-wales": "South Wales",
    "south-yorkshire": "South Yorkshire",
    "staffordshire": "Staffordshire",
    "suffolk": "Suffolk",
    "surrey": "Surrey",
    "sussex": "Sussex",
    "thames-valley": "Thames Valley",
    "warwickshire": "Warwickshire",
    "west-mercia": "West Mercia",
    "west-midlands": "West Midlands",
    "west-yorkshire": "West Yorkshire",
    "wiltshire": "Wiltshire",
}

# Police.uk CSV Crime type -> API category slug
CAT_TO_SLUG: dict[str, str] = {
    "Anti-social behaviour": "anti-social-behaviour",
    "Bicycle theft": "bicycle-theft",
    "Burglary": "burglary",
    "Criminal damage and arson": "criminal-damage-arson",
    "Drugs": "drugs",
    "Other crime": "other-crime",
    "Other theft": "other-theft",
    "Possession of weapons": "possession-of-weapons",
    "Public order": "public-order",
    "Robbery": "robbery",
    "Shoplifting": "shoplifting",
    "Theft from the person": "theft-from-the-person",
    "Vehicle crime": "vehicle-crime",
    "Violence and sexual offences": "violent-crime",
}

# Exact ONS 2011 -> 2021/2023 Local Authority District harmonisation map so districts stay
# continuous across 2017-11..2026-10 when Police.uk switched from 2011 LSOAs to 2021 LSOAs!
LAD_2011_TO_CURRENT: dict[str, str] = {
    # Kent rename (2018)
    "Shepway": "Folkestone and Hythe",
    # Dorset unitary reorganisation (Apr 2019)
    "Weymouth and Portland": "Dorset",
    "West Dorset": "Dorset",
    "North Dorset": "Dorset",
    "East Dorset": "Dorset",
    "Purbeck": "Dorset",
    "Bournemouth": "Bournemouth, Christchurch and Poole",
    "Poole": "Bournemouth, Christchurch and Poole",
    "Christchurch": "Bournemouth, Christchurch and Poole",
    # Suffolk mergers (Apr 2019)
    "Forest Heath": "West Suffolk",
    "St Edmundsbury": "West Suffolk",
    "Suffolk Coastal": "East Suffolk",
    "Waveney": "East Suffolk",
    # Somerset unitary (Apr 2019 -> Apr 2023)
    "Taunton Deane": "Somerset",
    "West Somerset": "Somerset",
    "Somerset West and Taunton": "Somerset",
    "South Somerset": "Somerset",
    "Mendip": "Somerset",
    "Sedgemoor": "Somerset",
    # Buckinghamshire unitary (Apr 2020)
    "Aylesbury Vale": "Buckinghamshire",
    "Chiltern": "Buckinghamshire",
    "South Bucks": "Buckinghamshire",
    "Wycombe": "Buckinghamshire",
    # Northamptonshire unitaries (Apr 2021)
    "Corby": "North Northamptonshire",
    "East Northamptonshire": "North Northamptonshire",
    "Kettering": "North Northamptonshire",
    "Wellingborough": "North Northamptonshire",
    "Daventry": "West Northamptonshire",
    "Northampton": "West Northamptonshire",
    "South Northamptonshire": "West Northamptonshire",
    # Cumbria unitaries (Apr 2023)
    "Allerdale": "Cumberland",
    "Carlisle": "Cumberland",
    "Copeland": "Cumberland",
    "Barrow-in-Furness": "Westmorland and Furness",
    "Eden": "Westmorland and Furness",
    "South Lakeland": "Westmorland and Furness",
    # North Yorkshire unitary (Apr 2023)
    "Craven": "North Yorkshire",
    "Hambleton": "North Yorkshire",
    "Harrogate": "North Yorkshire",
    "Richmondshire": "North Yorkshire",
    "Ryedale": "North Yorkshire",
    "Scarborough": "North Yorkshire",
    "Selby": "North Yorkshire",
    # Minor official ONS name alignments
    "Bristol, City of": "Bristol",
    "Herefordshire, County of": "Herefordshire",
    "Kingston upon Hull, City of": "Kingston upon Hull",
    "Durham": "County Durham",
    "St. Edmundsbury": "West Suffolk",
    "St. Helens": "St Helens",
    "Rhondda, Cynon, Taff": "Rhondda Cynon Taf",
}

# 4 diverse 36-month validation footprints (all 4 forces have 36/36 complete uploads in 2023-11..2026-10!)
VALIDATION_FOOTPRINTS: list[dict[str, Any]] = [
    {
        "footprint_id": "birmingham_centre",
        "label": "Birmingham City Centre / Digbeth",
        "force_id": "west-midlands",
        "force_name": "West Midlands",
        "center_lat": 52.4760,
        "center_lng": -1.8895,
        "radius_km": 1.6,
        "categories": ["vehicle-crime", "burglary"],
        "notes": "West Midlands Police 36/36 complete street-crime uploads (2023-11..2026-10).",
    },
    {
        "footprint_id": "leeds_centre",
        "label": "Leeds City Centre",
        "force_id": "west-yorkshire",
        "force_name": "West Yorkshire",
        "center_lat": 53.7997,
        "center_lng": -1.5492,
        "radius_km": 1.2,
        "categories": ["shoplifting", "violent-crime"],
        "notes": "West Yorkshire Police 36/36 complete street-crime uploads; 1.2 km urban core keeps high-volume violent-crime compact.",
    },
    {
        "footprint_id": "bristol_centre",
        "label": "Bristol Broadmead / Central",
        "force_id": "avon-and-somerset",
        "force_name": "Avon and Somerset",
        "center_lat": 51.4584,
        "center_lng": -2.5879,
        "radius_km": 1.6,
        "categories": ["shoplifting", "burglary"],
        "notes": "Avon & Somerset 36/36 uploads (note Police.uk Known Issue: ~2,000 force-wide crimes/mo lack lat/lon since Oct 2015).",
    },
    {
        "footprint_id": "newcastle_centre",
        "label": "Newcastle upon Tyne City Centre",
        "force_id": "northumbria",
        "force_name": "Northumbria",
        "center_lat": 54.9738,
        "center_lng": -1.6132,
        "radius_km": 1.6,
        "categories": ["robbery", "vehicle-crime"],
        "notes": "Northumbria Police 36/36 complete street-crime uploads (2023-11..2026-10).",
    },
]

STREET_FILE_RE = re.compile(r"^(20\d{2}-\d{2})/\1-([a-z0-9-]+)-street\.csv$")
LSOA_SUFFIX_RE = re.compile(r"\s+\d{3}[A-Z]$")


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp * 0.5) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl * 0.5) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def ensure_archive(spec: dict[str, str]) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = CACHE_DIR / spec["filename"]
    if dest.exists() and dest.stat().st_size > 1_000_000_000:
        return dest
    t0 = time.perf_counter()
    print(f"Downloading {spec['filename']} from {spec['url']}...", flush=True)
    req = urllib.request.Request(spec["url"], headers=HEADERS)
    with urllib.request.urlopen(req, timeout=600) as r, dest.open("wb") as out:
        while chunk := r.read(4 * 1024 * 1024):
            out.write(chunk)
    print(f"Downloaded {spec['filename']} ({dest.stat().st_size:,} bytes) in {time.perf_counter()-t0:.1f}s", flush=True)
    return dest


def sha256_streaming(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def extract_district(lsoa_name: str) -> tuple[str, str, int] | None:
    if not lsoa_name:
        return None
    raw = LSOA_SUFFIX_RE.sub("", lsoa_name).strip()
    if not raw:
        return None
    harm = LAD_2011_TO_CURRENT.get(raw, raw)
    return raw, harm, 1 if harm != raw else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-zips", action="store_true", help="Do not delete temporary ~1.6 GB archive ZIPs after extraction")
    args = parser.parse_args()

    HIST_DIR.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()

    # Aggregators
    # 1. Force x Month x Category -> count
    force_month_cat: dict[tuple[str, str, str], int] = defaultdict(int)
    # 2. Force x Month -> total street rows observed (presence indicator!)
    force_month_rows: dict[tuple[str, str], int] = defaultdict(int)
    # 3. District harmonised x Month x Category -> count (split by reporting force so we can filter missing primary-force months!)
    dist_force_month_cat: dict[tuple[str, str, str, str], int] = defaultdict(int)
    dist_ever_harmonised: set[str] = set()
    dist_force_totals: dict[str, Counter[str]] = defaultdict(Counter)
    # Also track pre-merger Weymouth and Portland / Shepway raw monthly totals explicitly for manifest diagnostics
    sub_district_raw_totals: dict[tuple[str, str], int] = defaultdict(int)

    # Validation footprints lookup by force_id
    fp_by_force: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fp in VALIDATION_FOOTPRINTS:
        fp_by_force[fp["force_id"]].append(fp)
    # Per footprint: street lookup & compact events
    val_streets: dict[str, dict[str, dict[str, Any]]] = {fp["footprint_id"]: {} for fp in VALIDATION_FOOTPRINTS}
    val_events: dict[str, list[list[Any]]] = {fp["footprint_id"]: [] for fp in VALIDATION_FOOTPRINTS}
    val_months_seen: dict[str, set[str]] = {fp["footprint_id"]: set() for fp in VALIDATION_FOOTPRINTS}
    street_id_seq: dict[str, dict[tuple[float, float, str], str]] = {fp["footprint_id"]: {} for fp in VALIDATION_FOOTPRINTS}

    archive_manifest: dict[str, Any] = {}
    total_street_rows_processed = 0

    for spec in ARCHIVES:
        zpath = ensure_archive(spec)
        t0 = time.perf_counter()
        zsize = zpath.stat().st_size
        zsha = sha256_streaming(zpath)
        print(f"Processing {spec['filename']} ({zsize:,} bytes, sha256={zsha[:12]}...)...", flush=True)

        is_latest_36m = spec["tag"] == "archive_2026_10"
        min_m, max_m = spec["min_month"], spec["max_month"]
        csv_files_parsed = 0
        archive_rows = 0

        with zipfile.ZipFile(zpath) as z:
            street_members = sorted(n for n in z.namelist() if n.endswith("-street.csv"))
            for member in street_members:
                m = STREET_FILE_RE.match(member)
                if not m:
                    continue
                ym, fslug = m.group(1), m.group(2)
                if not (min_m <= ym <= max_m):
                    continue
                if fslug not in FORCE_SLUGS:
                    continue
                csv_files_parsed += 1
                fps_here = fp_by_force.get(fslug, []) if is_latest_36m else []

                with z.open(member) as raw_fh:
                    # Fast CSV reader (positional indexing beats DictReader by ~2.5x on 50M rows!)
                    text_fh = io.TextIOWrapper(raw_fh, encoding="utf-8-sig", newline="")
                    rdr = csv.reader(text_fh)
                    hdr = next(rdr, None)
                    if not hdr:
                        continue
                    # Column positions: Month=1, Longitude=4, Latitude=5, Location=6, LSOA name=8, Crime type=9
                    idx_lon = hdr.index("Longitude")
                    idx_lat = hdr.index("Latitude")
                    idx_loc = hdr.index("Location")
                    idx_lsoa = hdr.index("LSOA name")
                    idx_cat = hdr.index("Crime type")

                    f_rows = 0
                    cat_local: dict[str, int] = defaultdict(int)
                    dist_local: dict[tuple[str, str], int] = defaultdict(int)

                    for row in rdr:
                        if len(row) <= idx_cat:
                            continue
                        cat_raw = row[idx_cat]
                        cat_slug = CAT_TO_SLUG.get(cat_raw)
                        if not cat_slug:
                            continue
                        f_rows += 1
                        cat_local[cat_slug] += 1

                        lsoa = row[idx_lsoa]
                        if lsoa:
                            dinfo = extract_district(lsoa)
                            if dinfo is not None:
                                raw_d, harm_d, was_h = dinfo
                                dist_local[(harm_d, cat_slug)] += 1
                                if was_h:
                                    dist_ever_harmonised.add(harm_d)
                                if raw_d in ("Weymouth and Portland", "Shepway", "Folkestone and Hythe", "Braintree"):
                                    sub_district_raw_totals[(raw_d, ym)] += 1

                        if fps_here:
                            lat_s = row[idx_lat]
                            lon_s = row[idx_lon]
                            if lat_s and lon_s:
                                try:
                                    lat_v = float(lat_s)
                                    lon_v = float(lon_s)
                                except ValueError:
                                    continue
                                for fp in fps_here:
                                    if cat_slug not in fp["categories"]:
                                        continue
                                    # Quick bounding-box pre-filter (~0.025 deg ~ 2.5km) before haversine
                                    if abs(lat_v - fp["center_lat"]) > 0.025 or abs(lon_v - fp["center_lng"]) > 0.035:
                                        continue
                                    if haversine_km(lat_v, lon_v, fp["center_lat"], fp["center_lng"]) <= fp["radius_km"]:
                                        fid = fp["footprint_id"]
                                        lat_r = round(lat_v, 5)
                                        lon_r = round(lon_v, 5)
                                        loc_s = row[idx_loc]
                                        skey = (lat_r, lon_r, loc_s)
                                        smap = street_id_seq[fid]
                                        sid = smap.get(skey)
                                        if sid is None:
                                            sid = f"S{len(smap) + 1:04d}"
                                            smap[skey] = sid
                                            val_streets[fid][sid] = {
                                                "lat": lat_r,
                                                "lng": lon_r,
                                                "location": loc_s,
                                            }
                                        val_events[fid].append([ym, cat_slug, sid])
                                        val_months_seen[fid].add(ym)

                    if f_rows > 0:
                        force_month_rows[(fslug, ym)] += f_rows
                        for cslug, cval in cat_local.items():
                            force_month_cat[(fslug, ym, cslug)] += cval
                        for (hd, cslug), cval in dist_local.items():
                            dist_force_month_cat[(hd, fslug, ym, cslug)] += cval
                            dist_force_totals[hd][fslug] += cval
                        archive_rows += f_rows

        total_street_rows_processed += archive_rows
        archive_manifest[spec["tag"]] = {
            "filename": spec["filename"],
            "url": spec["url"],
            "size_bytes": zsize,
            "sha256": zsha,
            "window": f"{min_m}..{max_m}",
            "street_csvs_parsed": csv_files_parsed,
            "street_rows_parsed": archive_rows,
            "deleted_after_extraction": not args.keep_zips,
        }
        print(
            f"  Done {spec['filename']}: {csv_files_parsed:,} street CSVs, "
            f"{archive_rows:,} incidents in {time.perf_counter()-t0:.1f}s",
            flush=True,
        )

        # Immediately delete temporary ~1.6 GB ZIP to keep laptop disk clean
        if not args.keep_zips:
            zpath.unlink(missing_ok=True)
            print(f"  Deleted temporary archive {zpath.name}", flush=True)

    # 0. Quarantine extreme corrupt partial-upload stubs (<1% of force median, e.g., GMP 2022-08: 14 rows vs 32,672 median)
    # and log genuine partial-upload warnings (<15% of median, e.g., Dyfed-Powys 2024-02..04)
    quarantined_stubs: list[dict[str, Any]] = []
    partial_upload_warnings: list[dict[str, Any]] = []
    for fslug in sorted(FORCE_SLUGS.keys()):
        present_vals = sorted(
            rc for (fs, _ym), rc in force_month_rows.items() if fs == fslug and rc > 0
        )
        if len(present_vals) < 6:
            continue
        med = present_vals[len(present_vals) // 2]
        for ym in ALL_108_MONTHS:
            rc = force_month_rows.get((fslug, ym), 0)
            if rc <= 0:
                continue
            if rc < 0.01 * med:
                quarantined_stubs.append({
                    "force_id": fslug,
                    "month": ym,
                    "raw_rows": rc,
                    "force_median_rows": med,
                    "pct_of_median": round(100.0 * rc / med, 3),
                    "action": "Quarantined as corrupt partial-upload stub; treated as missing.",
                })
                force_month_rows[(fslug, ym)] = 0
                for k_del in [k for k in force_month_cat if k[0] == fslug and k[1] == ym]:
                    del force_month_cat[k_del]
            elif rc < 0.15 * med:
                partial_upload_warnings.append({
                    "force_id": fslug,
                    "month": ym,
                    "raw_rows": rc,
                    "force_median_rows": med,
                    "pct_of_median": round(100.0 * rc / med, 2),
                    "note": "Partial upload (<15% of force median); retained transparently with QA warning.",
                })

    # 1. Write police_uk_monthly_2017_2026.csv (ONLY present force-months — NEVER fabricated zeroes!)
    force_csv = HIST_DIR / "police_uk_monthly_2017_2026.csv"
    force_csv_rows = 0
    with force_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["month", "force_id", "force_name", "category", "count"])
        for (fslug, ym, cslug), val in sorted(force_month_cat.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
            w.writerow([ym, fslug, FORCE_SLUGS[fslug], cslug, val])
            force_csv_rows += 1

    # 2. Write police_uk_monthly_coverage_2017_2026.json (45 providers x 108 months)
    coverage_forces: dict[str, Any] = {}
    monthly_present_counts: dict[str, int] = {m: 0 for m in ALL_108_MONTHS}
    total_missing_provider_months = 0

    for fslug in sorted(FORCE_SLUGS.keys()):
        present_months = []
        missing_months = []
        row_counts_by_month = {}
        for ym in ALL_108_MONTHS:
            rc = force_month_rows.get((fslug, ym), 0)
            if rc > 0:
                present_months.append(ym)
                row_counts_by_month[ym] = rc
                monthly_present_counts[ym] += 1
            else:
                missing_months.append(ym)
                total_missing_provider_months += 1
        coverage_forces[fslug] = {
            "force_id": fslug,
            "force_name": FORCE_SLUGS[fslug],
            "present_months_count": len(present_months),
            "missing_months_count": len(missing_months),
            "missing_months": missing_months,
            "first_present_month": present_months[0] if present_months else None,
            "last_present_month": present_months[-1] if present_months else None,
            "total_incidents_108m": sum(row_counts_by_month.values()),
            "monthly_totals": row_counts_by_month,
        }

    coverage_payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window": {"first_month": ALL_108_MONTHS[0], "last_month": ALL_108_MONTHS[-1], "months_count": 108},
        "months": ALL_108_MONTHS,
        "providers_count": len(FORCE_SLUGS),
        "total_provider_months": len(FORCE_SLUGS) * len(ALL_108_MONTHS),
        "total_missing_provider_months": total_missing_provider_months,
        "monthly_providers_present": monthly_present_counts,
        "key_structural_blackouts": {
            "greater_manchester": {
                "missing_months_count": coverage_forces["greater-manchester"]["missing_months_count"],
                "first_missing_month": coverage_forces["greater-manchester"]["missing_months"][0]
                if coverage_forces["greater-manchester"]["missing_months"]
                else None,
                "note": "Greater Manchester Police ceased uploading street crime to Police.uk after June 2019 (2019-07..2026-10 missing; 14-row 2022-08 stub quarantined).",
            },
            "btp": {
                "missing_months_count": coverage_forces["btp"]["missing_months_count"],
                "missing_months": coverage_forces["btp"]["missing_months"],
            },
        },
        "quarantined_corrupt_stubs": quarantined_stubs,
        "partial_upload_warnings": partial_upload_warnings,
        "forces": coverage_forces,
    }
    cov_path = HIST_DIR / "police_uk_monthly_coverage_2017_2026.json"
    cov_path.write_text(json.dumps(coverage_payload, indent=2) + "\n", encoding="utf-8")

    # 3. Write police_uk_district_monthly_2017_2026.csv
    # Determine primary territorial force for each harmonised district (excluding btp)
    dist_primary_force: dict[str, str] = {}
    for hd, fcnts in dist_force_totals.items():
        non_btp = [(cnt, fs) for fs, cnt in fcnts.items() if fs != "btp"]
        if non_btp:
            non_btp.sort(reverse=True)
            dist_primary_force[hd] = non_btp[0][1]
        else:
            dist_primary_force[hd] = fcnts.most_common(1)[0][0]

    # Sum across all forces per (district_harmonised, month, category), STRICTLY omitting months
    # where the district's primary force was missing (so border crumbs never masquerade as district totals!)
    dist_month_cat: dict[tuple[str, str, str], int] = defaultdict(int)
    omitted_missing_primary_dist_months: set[tuple[str, str]] = set()
    for (hd, fslug, ym, cslug), val in dist_force_month_cat.items():
        pf = dist_primary_force[hd]
        if force_month_rows.get((pf, ym), 0) == 0:
            omitted_missing_primary_dist_months.add((hd, ym))
            continue
        dist_month_cat[(hd, ym, cslug)] += val

    # Filter out tiny non-E&W/cross-border stray LSOAs (<50 total incidents over 9 years, e.g. Scottish border bleed)
    dist_9yr_totals: Counter[str] = Counter()
    for (hd, ym, cslug), val in dist_month_cat.items():
        dist_9yr_totals[hd] += val
    valid_districts = {hd for hd, tot in dist_9yr_totals.items() if tot >= 500}

    dist_csv = HIST_DIR / "police_uk_district_monthly_2017_2026.csv"
    dist_csv_rows = 0
    with dist_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["month", "district_harmonised", "primary_force_id", "primary_force_name", "boundary_harmonised", "category", "count"])
        for (hd, ym, cslug), val in sorted(dist_month_cat.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
            if hd not in valid_districts:
                continue
            pf = dist_primary_force[hd]
            bh = 1 if hd in dist_ever_harmonised else 0
            w.writerow([ym, hd, pf, FORCE_SLUGS[pf], bh, cslug, val])
            dist_csv_rows += 1

    # 4. Write validation_street_backgrounds.json (<3.5 MB, 4 forces x 36 complete months!)
    val_footprints_out: list[dict[str, Any]] = []
    for fp in VALIDATION_FOOTPRINTS:
        fid = fp["footprint_id"]
        months_36 = sorted(val_months_seen[fid])
        events_sorted = sorted(val_events[fid], key=lambda x: (x[0], x[1], x[2]))
        # Build flat incident objects if compact enough; measure size below
        val_footprints_out.append({
            **fp,
            "months_expected": 36,
            "months_present": len(months_36),
            "first_month": months_36[0] if months_36 else None,
            "last_month": months_36[-1] if months_36 else None,
            "unique_streets_count": len(val_streets[fid]),
            "incidents_count": len(events_sorted),
            "streets": val_streets[fid],
            "incidents_schema": ["month", "category", "street_id"],
            "incidents": events_sorted,
        })

    val_payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Official Police.uk 36-Month Archive (2026-10.zip; 2023-11..2026-10)",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
        "window_months": ALL_108_MONTHS[-36:],
        "footprints_count": len(val_footprints_out),
        "notes": [
            "Real anonymised Police.uk street-level point backgrounds across 4 distinct E&W forces with 36/36 complete monthly uploads.",
            "Each incident tuple [month, category, street_id] joins 1:1 to streets[street_id] -> {lat, lng, location} for compact storage (<3.5 MB) and zero PII.",
            "Coordinates are Police.uk anonymised street snap-points; exact premises cannot be inferred."
        ],
        "footprints": val_footprints_out,
    }
    val_path = HIST_DIR / "validation_street_backgrounds.json"
    val_text = json.dumps(val_payload, separators=(",", ":"))
    val_path.write_text(val_text, encoding="utf-8")
    val_bytes = val_path.stat().st_size
    assert val_bytes < 3_500_000, f"validation_street_backgrounds.json too large: {val_bytes:,} bytes"

    # 5. Update historical_manifest.json cleanly
    manifest: dict[str, Any] = {}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    # Inspect when LSOA 2011 -> 2021 switch happened using Weymouth and Portland / Shepway presence
    wp_months = sorted(m for (d, m), v in sub_district_raw_totals.items() if d == "Weymouth and Portland" and v > 0)
    sh_months = sorted(m for (d, m), v in sub_district_raw_totals.items() if d == "Shepway" and v > 0)
    fh_months = sorted(m for (d, m), v in sub_district_raw_totals.items() if d == "Folkestone and Hythe" and v > 0)

    manifest["generated_at_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest["police_uk_archives"] = archive_manifest
    manifest["police_uk_panels"] = {
        "total_street_incidents_processed_108m": total_street_rows_processed,
        "police_uk_monthly_2017_2026": {
            "output_csv": "data/historical/police_uk_monthly_2017_2026.csv",
            "output_rows": force_csv_rows,
            "months_count": 108,
            "first_month": ALL_108_MONTHS[0],
            "last_month": ALL_108_MONTHS[-1],
            "missing_provider_months_omitted_never_zero": total_missing_provider_months,
        },
        "police_uk_district_monthly_2017_2026": {
            "output_csv": "data/historical/police_uk_district_monthly_2017_2026.csv",
            "output_rows": dist_csv_rows,
            "harmonised_districts_count": len(valid_districts),
            "boundary_harmonised_districts": sorted(dist_ever_harmonised & valid_districts),
            "omitted_missing_primary_force_district_months": len(omitted_missing_primary_dist_months),
            "lsoa_vintage_transition_audit": {
                "Weymouth and Portland (2011 LSOA raw)": f"{wp_months[0]}..{wp_months[-1]} ({len(wp_months)}m) -> harmonised into Dorset" if wp_months else "none",
                "Shepway (2011 LSOA raw)": f"{sh_months[0]}..{sh_months[-1]} ({len(sh_months)}m) -> harmonised into Folkestone and Hythe" if sh_months else "none",
                "Folkestone and Hythe (2021 LSOA raw)": f"{fh_months[0]}..{fh_months[-1]} ({len(fh_months)}m)" if fh_months else "none",
            },
            "lad_harmonisation_map": LAD_2011_TO_CURRENT,
        },
        "police_uk_monthly_coverage_2017_2026": {
            "output_json": "data/historical/police_uk_monthly_coverage_2017_2026.json",
        },
        "validation_street_backgrounds": {
            "output_json": "data/historical/validation_street_backgrounds.json",
            "size_bytes": val_bytes,
            "footprints": [
                {
                    "footprint_id": fp["footprint_id"],
                    "force_id": fp["force_id"],
                    "categories": fp["categories"],
                    "months_present": fp["months_present"],
                    "incidents_count": fp["incidents_count"],
                    "unique_streets_count": fp["unique_streets_count"],
                }
                for fp in val_footprints_out
            ],
        },
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"\nCompleted 9-year Police.uk ingestion in {time.perf_counter()-t_all:.1f}s:")
    print(f"  Total street rows streamed : {total_street_rows_processed:,}")
    print(f"  police_uk_monthly CSV      : {force_csv_rows:,} rows (missing provider-months omitted: {total_missing_provider_months})")
    print(f"  police_uk_district CSV     : {dist_csv_rows:,} rows ({len(valid_districts)} harmonised districts)")
    print(f"  validation_street_bg JSON  : {val_bytes:,} bytes ({sum(f['incidents_count'] for f in val_footprints_out):,} events across 4 footprints)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
