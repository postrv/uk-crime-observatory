#!/usr/bin/env python3
"""
Fetch & Simplify Official ONS UK Police Force Area Boundaries + Mid-2025 Populations.

Official OGL v3.0 Sources:
  1. ONS Open Geography Portal: Police_Force_Areas_December_2023_EW_BUC (43 E&W PFAs)
     https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/Police_Force_Areas_December_2023_EW_BUC/FeatureServer/0/query
  2. ONS Open Geography Portal: Countries_December_2023_Boundaries_UK_BUC (Scotland & NI)
     https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/Countries_December_2023_Boundaries_UK_BUC/FeatureServer/0/query
  3. ONS Crime in England & Wales: Police Force Area Data Tables (YE June 2026, Table P3)
     https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables/yearendingjune2026/pfatablesyejune2026.xlsx

Outputs:
  - uk_crime_observatory/data/uk_pfa_boundaries.geojson  (<200 KB uncompressed, <70 KB gzipped)
  - uk_crime_observatory/data/all_crime_outcomes/force_populations.json
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import io
import json
import math
import sys
import urllib.request
from pathlib import Path
from typing import Any

import openpyxl

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "data" / "cache"
OUT_GEOJSON = BASE_DIR / "data" / "uk_pfa_boundaries.geojson"
OUT_POPS = BASE_DIR / "data" / "all_crime_outcomes" / "force_populations.json"
WDTK_PATH = BASE_DIR / "data" / "wdtk_authorities.json"
HEALTH_PATH = BASE_DIR / "data" / "police_uk_health.json"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.2 "
        "(+https://github.com/postrv/carns-burglary-osint-analysis; "
        "ons-open-geography-ingestion)"
    )
}

PFA_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Police_Force_Areas_December_2023_EW_BUC/FeatureServer/0/query"
    "?where=1%3D1&outFields=*&f=geojson"
)
COUNTRIES_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Countries_December_2023_Boundaries_UK_BUC/FeatureServer/0/query"
    "?where=1%3D1&outFields=*&f=geojson"
)
ONS_PFA_XLSX_URL = (
    "https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/crimeandjustice/"
    "datasets/policeforceareadatatables/yearendingjune2026/pfatablesyejune2026.xlsx"
)
ONS_PFA_LANDING_URL = (
    "https://www.ons.gov.uk/peoplepopulationandcommunity/crimeandjustice/"
    "datasets/policeforceareadatatables"
)

# Home Office Force Name -> Police.uk force slug
HO_TO_POLICE_UK_ID: dict[str, str | None] = {
    "Avon and Somerset": "avon-and-somerset",
    "Bedfordshire": "bedfordshire",
    "Cambridgeshire": "cambridgeshire",
    "Cheshire": "cheshire",
    "Cleveland": "cleveland",
    "Cumbria": "cumbria",
    "Derbyshire": "derbyshire",
    "Devon and Cornwall": "devon-and-cornwall",
    "Dorset": "dorset",
    "Durham": "durham",
    "Dyfed-Powys": "dyfed-powys",
    "Essex": "essex",
    "Gloucestershire": "gloucestershire",
    "Greater Manchester": "greater-manchester",
    "Gwent": "gwent",
    "Hampshire": "hampshire",
    "Hertfordshire": "hertfordshire",
    "Humberside": "humberside",
    "Kent": "kent",
    "Lancashire": "lancashire",
    "Leicestershire": "leicestershire",
    "Lincolnshire": "lincolnshire",
    "London, City of": "city-of-london",
    "Merseyside": "merseyside",
    "Metropolitan Police": "metropolitan",
    "Norfolk": "norfolk",
    "North Wales": "north-wales",
    "North Yorkshire": "north-yorkshire",
    "Northamptonshire": "northamptonshire",
    "Northumbria": "northumbria",
    "Nottinghamshire": "nottinghamshire",
    "South Wales": "south-wales",
    "South Yorkshire": "south-yorkshire",
    "Staffordshire": "staffordshire",
    "Suffolk": "suffolk",
    "Surrey": "surrey",
    "Sussex": "sussex",
    "Thames Valley": "thames-valley",
    "Warwickshire": "warwickshire",
    "West Mercia": "west-mercia",
    "West Midlands": "west-midlands",
    "West Yorkshire": "west-yorkshire",
    "Wiltshire": "wiltshire",
    "Police Scotland": None,
    "Police Service of Northern Ireland": "northern-ireland",
}


def fetch_cached(url: str, cache_name: str) -> bytes:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = CACHE_DIR / cache_name
    if dest.exists() and dest.stat().st_size > 0:
        return dest.read_bytes()
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read()
    dest.write_bytes(raw)
    return raw


def normalise_ho_name(raw: str) -> str:
    s = " ".join(raw.strip().split())
    if s == "Devon & Cornwall":
        return "Devon and Cornwall"
    if s == "City of London":
        return "London, City of"
    return s


def ring_area_deg2(ring: list[list[float]]) -> float:
    area = 0.0
    n = len(ring)
    if n < 3:
        return 0.0
    for i in range(n - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def point_seg_dist(p: list[float], a: list[float], b: list[float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0.0 and dy == 0.0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    proj_x = a[0] + t * dx
    proj_y = a[1] + t * dy
    return math.hypot(p[0] - proj_x, p[1] - proj_y)


def rdp(points: list[list[float]], eps: float) -> list[list[float]]:
    if len(points) <= 2 or eps <= 0:
        return points
    # Iterative RDP to avoid recursion depth limits on huge coastlines
    keep = [False] * len(points)
    keep[0] = True
    keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue
        max_d = -1.0
        max_idx = -1
        a, b = points[start], points[end]
        for i in range(start + 1, end):
            d = point_seg_dist(points[i], a, b)
            if d > max_d:
                max_d = d
                max_idx = i
        if max_d > eps and max_idx != -1:
            keep[max_idx] = True
            stack.append((start, max_idx))
            stack.append((max_idx, end))
    return [p for p, k in zip(points, keep) if k]


def simplify_ring(ring: list[list[float]], eps: float, decimals: int) -> list[list[float]] | None:
    if len(ring) < 4:
        return None
    pts = ring[:-1] if ring[0] == ring[-1] else list(ring)
    if len(pts) < 3:
        return None
    # Split closed ring at farthest point from start so RDP preserves closed shape cleanly
    p0 = pts[0]
    far_idx = max(range(1, len(pts)), key=lambda i: (pts[i][0] - p0[0]) ** 2 + (pts[i][1] - p0[1]) ** 2)
    h1 = rdp(pts[: far_idx + 1], eps)
    h2 = rdp(pts[far_idx:] + [p0], eps)
    merged = h1[:-1] + h2
    rounded: list[list[float]] = []
    for pt in merged:
        rp = [round(pt[0], decimals), round(pt[1], decimals)]
        if not rounded or rounded[-1] != rp:
            rounded.append(rp)
    if len(rounded) < 3:
        return None
    if rounded[0] != rounded[-1]:
        rounded.append(rounded[0])
    if len(rounded) < 4:
        return None
    return rounded


def simplify_geometry(
    geom: dict[str, Any], eps: float, min_ring_area: float, decimals: int = 4
) -> dict[str, Any]:
    gtype = geom["type"]
    polys = [geom["coordinates"]] if gtype == "Polygon" else list(geom["coordinates"])

    # Compute areas to guarantee we NEVER drop the largest polygon of a feature
    poly_areas = [ring_area_deg2(poly[0]) for poly in polys]
    max_area = max(poly_areas) if poly_areas else 0.0

    kept_polys: list[list[list[list[float]]]] = []
    for poly, area in zip(polys, poly_areas):
        if area < min_ring_area and area < max_area * 0.99:
            continue
        # Preserve small enclave/City of London cleanly with finer tolerance if small
        local_eps = min(eps, 0.0005) if area < 0.005 else eps
        outer = simplify_ring(poly[0], local_eps, decimals)
        if not outer:
            # Fallback without RDP if tiny polygon collapsed
            outer = [[round(p[0], decimals), round(p[1], decimals)] for p in poly[0]]
            if outer[0] != outer[-1]:
                outer.append(outer[0])
        rings = [outer]
        for hole in poly[1:]:
            if ring_area_deg2(hole) >= min_ring_area or area < 0.05:
                sh = simplify_ring(hole, local_eps, decimals)
                if sh:
                    rings.append(sh)
        kept_polys.append(rings)

    if len(kept_polys) == 1:
        return {"type": "Polygon", "coordinates": kept_polys[0]}
    return {"type": "MultiPolygon", "coordinates": kept_polys}


def compute_bbox(geom: dict[str, Any]) -> list[float]:
    xs: list[float] = []
    ys: list[float] = []
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    for poly in polys:
        for ring in poly:
            for pt in ring:
                xs.append(pt[0])
                ys.append(pt[1])
    return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


def point_in_ring(lng: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (
            lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def point_in_geom(lat: float, lng: float, geom: dict[str, Any]) -> bool:
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    for poly in polys:
        if point_in_ring(lng, lat, poly[0]):
            in_hole = any(point_in_ring(lng, lat, hole) for hole in poly[1:])
            if not in_hole:
                return True
    return False


def parse_ons_populations() -> dict[str, Any]:
    raw = fetch_cached(ONS_PFA_XLSX_URL, "pfatablesyejune2026.xlsx")
    sha = hashlib.sha256(raw).hexdigest()
    wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    ws = wb["Table P3"]

    forces_pop: dict[str, dict[str, Any]] = {}
    ew_total_pop = None
    ew_total_hh = None
    eng_pop = None
    wales_pop = None

    for r in ws.iter_rows(values_only=True):
        code = str(r[0]).strip() if r[0] is not None else ""
        name_raw = str(r[1]).strip() if r[1] is not None else ""
        if code == "K04000001":
            ew_total_pop = int(round(r[2]))
            ew_total_hh = int(round(r[3]))
        elif code == "E92000001":
            eng_pop = int(round(r[2]))
        elif code == "W92000004":
            wales_pop = int(round(r[2]))
        elif code.startswith(("E23", "W15")):
            ho_name = normalise_ho_name(name_raw)
            pop = int(round(r[2]))
            hh = int(round(r[3]))
            caveat = None
            if ho_name == "London, City of":
                caveat = (
                    "City of London has a very small permanent resident population (15,600 mid-2025) "
                    "compared with >500,000 daytime commuters, workers, and visitors. ONS suppresses "
                    "per-1,000 resident crime rates ([u1]); never compare City of London per-100k "
                    "resident rates directly against residential forces without this warning."
                )
            forces_pop[ho_name] = {
                "force_name": ho_name,
                "pfa_code": code,
                "police_uk_id": HO_TO_POLICE_UK_ID[ho_name],
                "jurisdiction": "England & Wales",
                "population_mid2025": pop,
                "households_2025_proj": hh,
                "suppress_per_capita_default": ho_name == "London, City of",
                "denominator_caveat": caveat,
            }

    wb.close()
    assert len(forces_pop) == 43, f"Expected 43 E&W PFAs, got {len(forces_pop)}"
    sum_pop = sum(v["population_mid2025"] for v in forces_pop.values())
    sum_hh = sum(v["households_2025_proj"] for v in forces_pop.values())
    assert abs(sum_pop - ew_total_pop) <= 500, f"Sum mismatch: {sum_pop} vs {ew_total_pop}"

    return {
        "schema_version": "1.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": {
            "organisation": "Office for National Statistics (ONS)",
            "dataset": "Crime in England and Wales: Police Force Area data tables (Year ending June 2026, Table P3)",
            "landing_url": ONS_PFA_LANDING_URL,
            "xlsx_url": ONS_PFA_XLSX_URL,
            "xlsx_sha256": sha,
            "release_date": "2026-10-22",
            "licence": "Open Government Licence v3.0 (OGL v3.0)",
            "population_vintage": "ONS Mid-2025 population estimates (rounded to nearest 100)",
            "households_vintage": "ONS 2025 household projections (rounded to nearest 100)",
        },
        "totals": {
            "england_and_wales_population_mid2025": ew_total_pop,
            "england_and_wales_sum_43_forces": sum_pop,
            "england_population_mid2025": eng_pop,
            "wales_population_mid2025": wales_pop,
            "england_and_wales_households_2025": ew_total_hh,
            "england_and_wales_households_sum_43_forces": sum_hh,
            "forces_count": len(forces_pop),
        },
        "notes": [
            "City of London resident population (15,600) severely understates its daytime commuter/financial-district exposure (>500k workers); ONS suppresses City of London per-capita rates ([u1]).",
            "Use households_2025_proj rather than resident population as the exposure denominator for domestic/residential burglary rates.",
            "British Transport Police has no territorial resident population and is excluded from per-capita force denominators.",
            "Scotland and Northern Ireland operate under separate statistical authorities (NRS / NISRA) and separate crime counting rules; do not pool into E&W per-capita rankings."
        ],
        "forces": dict(sorted(forces_pop.items())),
    }


def main() -> int:
    # 1. Load WDTK slugs (authoritative 1:1 mapping from @foi-flywheel)
    wdtk = json.loads(WDTK_PATH.read_text(encoding="utf-8"))
    wdtk_by_ho: dict[str, str] = {}
    for auth in wdtk["authorities"]:
        ho = auth.get("home_office_force_name")
        if ho:
            wdtk_by_ho[ho] = auth["wdtk_slug"]
        elif auth["id"] == "police_scotland":
            wdtk_by_ho["Police Scotland"] = auth["wdtk_slug"]
        elif auth["id"] == "psni":
            wdtk_by_ho["Police Service of Northern Ireland"] = auth["wdtk_slug"]

    # 2. Populations
    pops_payload = parse_ons_populations()
    OUT_POPS.parent.mkdir(parents=True, exist_ok=True)
    OUT_POPS.write_text(json.dumps(pops_payload, indent=2) + "\n", encoding="utf-8")

    # 3. Official ONS GeoJSON boundaries
    pfa_raw = fetch_cached(PFA_URL, "ons_pfa_dec2023_ew_buc.geojson")
    ctry_raw = fetch_cached(COUNTRIES_URL, "ons_countries_dec2023_uk_buc.geojson")
    pfa_gj = json.loads(pfa_raw)
    ctry_gj = json.loads(ctry_raw)

    features: list[dict[str, Any]] = []

    # Process all 43 E&W Police Force Areas
    for feat in pfa_gj["features"]:
        props = feat["properties"]
        ho_name = normalise_ho_name(props["PFA23NM"])
        pfa_code = props["PFA23CD"]
        pop_entry = pops_payload["forces"][ho_name]
        # Gentle simplification: keep E&W crisp, City of London extra sharp
        eps = 0.0004 if ho_name == "London, City of" else 0.0055
        min_area = 0.00001 if ho_name == "London, City of" else 0.0012
        simp_geom = simplify_geometry(feat["geometry"], eps=eps, min_ring_area=min_area, decimals=4)
        bbox = compute_bbox(simp_geom)
        centroid = [round(float(props["LAT"]), 4), round(float(props["LONG"]), 4)]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "force_name": ho_name,
                    "pfa_code": pfa_code,
                    "wdtk_slug": wdtk_by_ho[ho_name],
                    "police_uk_id": HO_TO_POLICE_UK_ID[ho_name],
                    "jurisdiction": "England & Wales",
                    "centroid": centroid,
                    "bbox": bbox,
                    "population_mid2025": pop_entry["population_mid2025"],
                    "households_2025_proj": pop_entry["households_2025_proj"],
                    "suppress_per_capita_default": pop_entry["suppress_per_capita_default"],
                },
                "geometry": simp_geom,
            }
        )

    # Add Scotland & Northern Ireland outlines from Countries Dec 2023 UK BUC
    country_map = {
        "Scotland": ("Police Scotland", "Scotland", "S92000003"),
        "Northern Ireland": ("Police Service of Northern Ireland", "Northern Ireland", "N92000002"),
    }
    for feat in ctry_gj["features"]:
        cname = feat["properties"]["CTRY23NM"]
        if cname not in country_map:
            continue
        ho_name, jur, ccode = country_map[cname]
        # Scotland has hundreds of tiny skerries in BUC; keep mainland + major islands (Hebrides/Orkney/Shetland) crisp
        eps = 0.015 if cname == "Scotland" else 0.008
        min_area = 0.018 if cname == "Scotland" else 0.003
        simp_geom = simplify_geometry(feat["geometry"], eps=eps, min_ring_area=min_area, decimals=4)
        bbox = compute_bbox(simp_geom)
        centroid = [round(float(feat["properties"]["LAT"]), 4), round(float(feat["properties"]["LONG"]), 4)]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "force_name": ho_name,
                    "pfa_code": ccode,
                    "wdtk_slug": wdtk_by_ho[ho_name],
                    "police_uk_id": HO_TO_POLICE_UK_ID[ho_name],
                    "jurisdiction": jur,
                    "centroid": centroid,
                    "bbox": bbox,
                    "population_mid2025": None,
                    "households_2025_proj": None,
                    "suppress_per_capita_default": False,
                },
                "geometry": simp_geom,
            }
        )

    features.sort(key=lambda f: f["properties"]["force_name"])
    assert len(features) == 45, f"Expected 45 UK features (43 E&W + Scotland + NI), got {len(features)}"

    geojson_out = {
        "type": "FeatureCollection",
        "name": "uk_pfa_boundaries",
        "metadata": {
            "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "licence": "Contains National Statistics data © Crown copyright and database right 2026; Contains OS data © Crown copyright and database right 2026 (OGL v3.0)",
            "sources": [PFA_URL, COUNTRIES_URL],
            "features_count": len(features),
            "ew_forces_count": 43,
            "devolved_nations_count": 2,
        },
        "features": features,
    }

    compact_json = json.dumps(geojson_out, separators=(",", ":"))
    OUT_GEOJSON.write_text(compact_json, encoding="utf-8")
    raw_size = OUT_GEOJSON.stat().st_size
    gz_size = len(gzip.compress(compact_json.encode("utf-8"), compresslevel=9))

    assert raw_size < 200_000, f"GeoJSON too large: {raw_size:,} bytes (limit 200,000)"
    assert gz_size < 70_000, f"GeoJSON gzip too large: {gz_size:,} bytes (limit 70,000)"

    # Spatial ray-casting sanity test on 10 known UK coordinates (check City of London before Met!)
    # Notice City of London is an enclave inside Metropolitan Police, so check smallest bbox area first.
    def resolve_point(lat: float, lng: float) -> str | None:
        candidates = []
        for f in features:
            b = f["properties"]["bbox"]
            if b[0] <= lng <= b[2] and b[1] <= lat <= b[3]:
                if point_in_geom(lat, lng, f["geometry"]):
                    area_proxy = (b[2] - b[0]) * (b[3] - b[1])
                    candidates.append((area_proxy, f["properties"]["force_name"]))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][1]

    test_points = [
        ("Bank / City of London", 51.5136, -0.0890, "London, City of"),
        ("Westminster / Oxford Circus", 51.5152, -0.1419, "Metropolitan Police"),
        ("Manchester Piccadilly", 53.4774, -2.2309, "Greater Manchester"),
        ("Birmingham Digbeth", 52.4760, -1.8895, "West Midlands"),
        ("Leeds City Centre", 53.7997, -1.5492, "West Yorkshire"),
        ("Bristol Broadmead", 51.4584, -2.5879, "Avon and Somerset"),
        ("Newcastle City Centre", 54.9738, -1.6132, "Northumbria"),
        ("Dorchester / Dorset", 50.7112, -2.4412, "Dorset"),
        ("Edinburgh", 55.9533, -3.1883, "Police Scotland"),
        ("Belfast", 54.5973, -5.9301, "Police Service of Northern Ireland"),
    ]
    for lbl, lat, lng, exp in test_points:
        got = resolve_point(lat, lng)
        assert got == exp, f"Point-in-polygon mismatch for {lbl} ({lat},{lng}): got {got!r}, expected {exp!r}"

    print(f"Wrote {OUT_GEOJSON}: {raw_size:,} bytes uncompressed, {gz_size:,} bytes gzipped (45 features)")
    print(f"Wrote {OUT_POPS}: 43 E&W forces, E&W mid-2025 pop = {pops_payload['totals']['england_and_wales_population_mid2025']:,}")
    print("Point-in-polygon verification: 10/10 UK test coordinates PASS (incl. City of London enclave!)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
