"""Extract six v0.4 assessment areas from the pinned monthly Police.uk archive."""
from __future__ import annotations

import argparse
import csv
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

from ingest_police_uk_history import CAT_TO_SLUG, FORCE_SLUGS, STREET_FILE_RE, haversine_km, sha256_streaming

BASE = Path(__file__).resolve().parents[1] / "data" / "historical"
# Deliberate geographic sample, not an official settlement classification.
# id, place, provider, setting, centre latitude, longitude, radius in km, third category
AREAS = [
    ("bala", "Bala and surrounding villages", "north-wales", "rural", 52.910, -3.598, 18, "criminal-damage-arson"),
    ("fakenham", "Fakenham and surrounding villages", "norfolk", "rural", 52.829, 0.849, 13, "criminal-damage-arson"),
    ("woodley", "Woodley, Reading", "thames-valley", "suburban", 51.453, -0.901, 2.5, "other-theft"),
    ("hillsborough", "Hillsborough, Sheffield", "south-yorkshire", "suburban", 53.405, -1.502, 1.8, "public-order"),
    ("cambridge", "Cambridge centre", "cambridgeshire", "city", 52.205, 0.119, 1.25, "bicycle-theft"),
    ("liverpool", "Liverpool centre", "merseyside", "city", 53.405, -2.985, 1.1, "shoplifting"),
]


def build(archive: Path) -> dict:
    ref = json.loads((BASE / "historical_manifest.json").read_text())["police_uk_archives"]["archive_2026_10"]
    if archive.stat().st_size != ref["size_bytes"] or sha256_streaming(archive) != ref["sha256"]:
        raise ValueError("This release requires the exact October 2026 archive in historical_manifest.json")
    months = json.loads((BASE / "validation_street_backgrounds.json").read_text())["window_months"]
    cover = json.loads((BASE / "police_uk_monthly_coverage_2017_2026.json").read_text())
    partial = {(w["force_id"], w["month"]) for w in cover["partial_upload_warnings"]}
    output = []
    with zipfile.ZipFile(archive) as z:
        members = {m.groups(): n for n in z.namelist() if (m := STREET_FILE_RE.match(n))}
        for fid, label, force, setting, lat, lon, radius, extra in AREAS:
            categories = ["burglary", "vehicle-crime", extra]
            points, incidents = {}, []
            for month in months:
                if (force, month) in partial:
                    raise ValueError(f"Incomplete {force} {month}")
                with z.open(members[month, force]) as f:
                    rows = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
                    header = next(rows)
                    c, x, y, loc, date = [header.index(k) for k in ("Crime type", "Longitude", "Latitude", "Location", "Month")]
                    n = 0
                    for row in rows:
                        n += 1
                        category = CAT_TO_SLUG[row[c]]
                        if row[date] != month:
                            raise ValueError(f"Unexpected month in {force} {month}")
                        if category not in categories or not row[x] or not row[y]:
                            continue
                        a, b = float(row[y]), float(row[x])
                        if abs(a-lat) > radius/110 or haversine_km(a, b, lat, lon) > radius:
                            continue
                        # Match the original grouping by published point + location. Omit location text.
                        key = (a, b, row[loc])
                        code = points.setdefault(key, str(len(points) + 1))
                        incidents.append([month, category, code])
                    expected = cover["forces"][force]["monthly_totals"][month]
                    if n != expected:
                        raise ValueError(f"Provider reconciliation failed for {force} {month}: {n} vs {expected}")
            streets = {code: {"lat": a, "lng": b} for (a, b, _), code in points.items()}
            print(label, len(streets), Counter(i[1] for i in incidents), flush=True)
            output.append(dict(footprint_id=fid, label=label, setting=setting, force_id=force,
                               force_name=FORCE_SLUGS[force], center_lat=lat, center_lng=lon,
                               radius_km=radius, categories=categories, months_expected=len(months),
                               months_present=len(months), first_month=months[0], last_month=months[-1],
                               unique_streets_count=len(points), incidents_count=len(incidents),
                               streets=streets, incidents=sorted(incidents)))
    return dict(schema_version="1.0.0", source=ref["url"], archive_sha256=ref["sha256"],
                licence="Open Government Licence v3.0", window_months=months,
                footprints_count=len(output), footprints=output,
                notes=["Selected circles, not administrative boundaries. Settings are descriptive.",
                       "Only reports with published approximate coordinates from the named provider are included.",
                       "Complete upload months verified against provider totals. Locations are anonymised by Police.uk."])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    target = BASE / "validation_extension.json"
    content = (json.dumps(build(opts.archive), ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    if opts.check:
        if content != target.read_bytes():
            raise SystemExit("Archive replay differs from the frozen extension")
    else:
        target.write_bytes(content)
