#!/usr/bin/env python3
"""
Build Verified Coarse UK Town Centroids & Arterial Corridor Lookup (v0.9.0).

Strictly 2-decimal (~1 km) coarse town centres ONLY — ZERO street addresses, ZERO PII.
Guarantees 100% coverage of every `place` in `site/data/appeals.json` (all 45 unique places
across 53 appeals) PLUS ~300+ major UK towns, cities, and county seats across England, Wales,
Scotland, and Northern Ireland.

Open sources:
  1. ONS Open Geography Portal Built-Up Areas 2022 GB (BUA_2022_GB ArcGIS FeatureServer)
  2. OS Open Names via api.postcodes.io/places (GB towns & villages)
  3. GeoNames GB extract, CC BY 4.0 (Northern Ireland settlements)
  4. uk_crime_observatory/data/uk_pfa_boundaries.geojson (ray-casting PFA/force resolution)

Output:
  uk_crime_observatory/data/uk_town_centroids.json (<80 KB)
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
APPEALS_PATH = BASE_DIR / "site" / "data" / "appeals.json"
BOUNDARIES_PATH = BASE_DIR / "data" / "uk_pfa_boundaries.geojson"
CACHE_DIR = BASE_DIR / "data" / "cache" / "justice"
OUT_PATH = BASE_DIR / "data" / "uk_town_centroids.json"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.9 "
        "(+https://github.com/postrv/uk-crime-observatory; "
        "coarse-town-centroids-builder)"
    )
}

ONS_BUA_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "BUA_2022_GB/FeatureServer/0/query"
    "?where=1%3D1&outFields=BUA22CD,BUA22NM,LONG,LAT,Shape__Area"
    "&orderByFields=Shape__Area+DESC&resultRecordCount=320&returnGeometry=false&f=json"
)

# GeoNames GB extract, populated places (P), admin1=NIR, 2026-12-28.
# https://download.geonames.org/export/dump/GB.zip (CC BY 4.0).
# Pin the rounded extract by GeoNames ID. No postcode data are used.
# Archive SHA256 c22f88587785878890798780aaf6bd21ddc9cedd4658d788e714819d9e13c2e8
NI_PLACES = {
    "Antrim": (2657255, 54.72, -6.21),
    "Armagh": (2657060, 54.35, -6.67),
    "Ballymena": (2656490, 54.86, -6.28),
    "Banbridge": (2656407, 54.35, -6.28),
    "Bangor (NI)": (2656396, 54.66, -5.67),
    "Belfast": (2655984, 54.6, -5.93),
    "Carrickfergus": (2653680, 54.72, -5.81),
    "Coleraine": (2652586, 55.13, -6.67),
    "Cookstown": (2652417, 54.64, -6.75),
    "Craigavon": (3345440, 54.45, -6.39),
    "Downpatrick": (2651023, 54.33, -5.72),
    "Dungannon": (2650729, 54.5, -6.77),
    "Enniskillen": (2649984, 54.35, -7.64),
    "Holywood": (2646670, 54.64, -5.82),
    "Larne": (2644849, 54.85, -5.82),
    "Limavady": (2644501, 55.05, -6.95),
    "Lisburn": (2644411, 54.52, -6.04),
    "Londonderry": (2643736, 55.0, -7.31),
    "Lurgan": (2643360, 54.46, -6.32),
    "Magherafelt": (2643208, 54.75, -6.61),
    "Newbuildings": (2641693, 54.96, -7.36),
    "Newry": (2641581, 54.18, -6.34),
    "Newtownards": (2641519, 54.59, -5.69),
    "Omagh": (2640967, 54.6, -7.3),
    "Portadown": (2640085, 54.42, -6.44),
    "Strabane": (2636744, 54.82, -7.47),
}

# County-disambiguation hints for appeals.json places & key observatory towns
PLACE_DISAMBIGUATION: dict[str, dict[str, str]] = {
    "Aberdeen": {"county_hint": "Aberdeen", "nation": "Scotland"},
    "Abergavenny": {"county_hint": "Monmouthshire", "nation": "Wales"},
    "Aldershot": {"county_hint": "Hampshire", "nation": "England"},
    "Basingstoke": {"county_hint": "Hampshire", "nation": "England"},
    "Birmingham": {"county_hint": "West Midlands", "nation": "England"},
    "Cinderford": {"county_hint": "Gloucestershire", "nation": "England"},
    "Droxford": {"county_hint": "Hampshire", "nation": "England"},
    "East Kilbride": {"county_hint": "South Lanarkshire", "nation": "Scotland"},
    "Farnborough": {"county_hint": "Hampshire", "nation": "England"},
    "Gloucester": {"county_hint": "Gloucestershire", "nation": "England"},
    "Gullane": {"county_hint": "East Lothian", "nation": "Scotland"},
    "Havant": {"county_hint": "Hampshire", "nation": "England"},
    "Hayling Island": {"query_override": "South Hayling", "county_hint": "Hampshire", "nation": "England"},
    "Hook": {"county_hint": "Hampshire", "nation": "England"},
    "Inverness": {"county_hint": "Highland", "nation": "Scotland"},
    "King's Lynn": {"county_hint": "Norfolk", "nation": "England"},
    "Leicester": {"county_hint": "Leicester", "nation": "England"},
    "Leiston": {"county_hint": "Suffolk", "nation": "England"},
    "Livingston": {"county_hint": "West Lothian", "nation": "Scotland"},
    "Long Melford": {"county_hint": "Suffolk", "nation": "England"},
    "Longniddry": {"county_hint": "East Lothian", "nation": "Scotland"},
    "Lyme Regis": {"county_hint": "Dorset", "nation": "England"},
    "Marlborough": {"county_hint": "Wiltshire", "nation": "England"},
    "Marston Green": {"county_hint": "West Midlands", "nation": "England"},
    "Newport": {"county_hint": "Newport", "nation": "Wales"},
    "Poole": {"county_hint": "Bournemouth", "nation": "England"},
    "Portsmouth": {"county_hint": "Portsmouth", "nation": "England"},
    "Reading": {"county_hint": "Reading", "nation": "England"},
    "Spixworth": {"county_hint": "Norfolk", "nation": "England"},
    "St Albans": {"county_hint": "Hertfordshire", "nation": "England"},
    "Stalbridge": {"county_hint": "Dorset", "nation": "England"},
    "Stone": {"county_hint": "Staffordshire", "nation": "England"},
    "Studley": {"county_hint": "Warwickshire", "nation": "England"},
    "Tacolneston": {"county_hint": "Norfolk", "nation": "England"},
    "Tadley": {"county_hint": "Hampshire", "nation": "England", "force_override": "Hampshire"},
    "Thetford": {"county_hint": "Norfolk", "nation": "England"},
    "Uphill": {"county_hint": "North Somerset", "nation": "England"},
    "Walsall": {"county_hint": "West Midlands", "nation": "England"},
    "Wareham": {"county_hint": "Dorset", "nation": "England"},
    "Wealden": {"query_override": "Hailsham", "county_hint": "East Sussex", "nation": "England"},
    # Additional key county seats & observatory focus towns
    "Dorchester": {"county_hint": "Dorset", "nation": "England"},
    "Blandford Forum": {"county_hint": "Dorset", "nation": "England"},
    "Wimborne Minster": {"county_hint": "Dorset", "nation": "England"},
    "Sherborne": {"county_hint": "Dorset", "nation": "England"},
    "Shaftesbury": {"county_hint": "Dorset", "nation": "England"},
    "Bridport": {"county_hint": "Dorset", "nation": "England"},
    "West Moors": {"county_hint": "Dorset", "nation": "England"},
    "Weymouth": {"county_hint": "Dorset", "nation": "England"},
    "Swanage": {"county_hint": "Dorset", "nation": "England"},
    "Braintree": {"county_hint": "Essex", "nation": "England"},
    "Folkestone": {"county_hint": "Kent", "nation": "England"},
    "Hythe": {"county_hint": "Kent", "nation": "England"},
    "Dover": {"county_hint": "Kent", "nation": "England"},
    "Canterbury": {"county_hint": "Kent", "nation": "England"},
    "Ashford": {"county_hint": "Kent", "nation": "England"},
    "Salisbury": {"county_hint": "Wiltshire", "nation": "England"},
    "Winchester": {"county_hint": "Hampshire", "nation": "England"},
    "Chichester": {"county_hint": "West Sussex", "nation": "England"},
    "Truro": {"county_hint": "Cornwall", "nation": "England"},
    "Taunton": {"county_hint": "Somerset", "nation": "England"},
    "Hereford": {"county_hint": "Herefordshire", "nation": "England"},
    "Shrewsbury": {"county_hint": "Shropshire", "nation": "England"},
    "Carlisle": {"county_hint": "Cumberland", "nation": "England"},
    "Kendal": {"county_hint": "Westmorland", "nation": "England"},
    "Durham": {"county_hint": "County Durham", "nation": "England"},
    "Scarborough": {"county_hint": "North Yorkshire", "nation": "England"},
    "Boston": {"county_hint": "Lincolnshire", "nation": "England"},
    "Bury St Edmunds": {"county_hint": "Suffolk", "nation": "England"},
    "Ely": {"county_hint": "Cambridgeshire", "nation": "England"},
    "Hertford": {"county_hint": "Hertfordshire", "nation": "England"},
    "Lewes": {"county_hint": "East Sussex", "nation": "England"},
    "Aberystwyth": {"county_hint": "Ceredigion", "nation": "Wales"},
    "Carmarthen": {"county_hint": "Carmarthenshire", "nation": "Wales"},
    "Haverfordwest": {"county_hint": "Pembrokeshire", "nation": "Wales"},
    "Bangor": {"county_hint": "Gwynedd", "nation": "Wales"},
    "Stirling": {"county_hint": "Stirling", "nation": "Scotland"},
    "Perth": {"county_hint": "Perth", "nation": "Scotland"},
    "Dumfries": {"county_hint": "Dumfries", "nation": "Scotland"},
    "Fort William": {"county_hint": "Highland", "nation": "Scotland"},
    "Ayr": {"county_hint": "South Ayrshire", "nation": "Scotland"},
    "Wick": {"county_hint": "Highland", "nation": "Scotland"},
    "London": {"query_override": "Westminster", "county_hint": "Greater London", "nation": "England"},
}

# Coarse polyline nodes (lat, lng) for UK strategic arterial road corridors (12–16 km buffers, schematic only)
UK_ARTERIAL_CORRIDORS: dict[str, tuple[float, list[tuple[float, float]]]] = {
    "M1": (16.0, [(51.61, -0.25), (51.75, -0.40), (51.88, -0.43), (52.04, -0.68), (52.23, -0.90), (52.40, -1.16), (52.63, -1.20), (52.95, -1.26), (53.24, -1.33), (53.41, -1.41), (53.68, -1.52), (53.79, -1.52)]),
    "M2": (12.0, [(51.39, 0.49), (51.35, 0.62), (51.30, 0.89)]),
    "M3": (15.0, [(51.41, -0.41), (51.33, -0.60), (51.27, -0.82), (51.25, -1.09), (51.06, -1.30), (50.95, -1.37)]),
    "M4": (16.0, [(51.49, -0.28), (51.49, -0.61), (51.44, -0.97), (51.45, -1.32), (51.54, -1.78), (51.51, -2.12), (51.53, -2.56), (51.59, -2.99), (51.54, -3.20), (51.56, -3.57), (51.67, -3.94), (51.77, -4.10)]),
    "M5": (16.0, [(52.53, -1.97), (52.34, -2.07), (52.19, -2.18), (51.90, -2.14), (51.75, -2.26), (51.53, -2.60), (51.35, -2.92), (51.13, -2.98), (51.02, -3.08), (50.72, -3.48)]),
    "M6": (16.0, [(52.41, -1.18), (52.48, -1.50), (52.51, -1.89), (52.60, -2.01), (52.81, -2.14), (53.02, -2.28), (53.20, -2.35), (53.40, -2.53), (53.55, -2.66), (53.76, -2.66), (54.05, -2.78), (54.33, -2.68), (54.66, -2.75), (54.90, -2.92), (55.00, -3.05)]),
    "M8": (14.0, [(55.93, -3.32), (55.89, -3.52), (55.86, -3.86), (55.86, -4.25), (55.85, -4.43), (55.94, -4.70)]),
    "M9": (12.0, [(55.95, -3.39), (56.01, -3.77), (56.12, -3.95)]),
    "M11": (14.0, [(51.60, 0.03), (51.75, 0.12), (51.89, 0.21), (52.18, 0.09)]),
    "M20": (14.0, [(51.39, 0.19), (51.30, 0.51), (51.15, 0.87), (51.09, 1.15)]),
    "M23": (12.0, [(51.28, -0.14), (51.15, -0.16), (51.07, -0.18)]),
    "M25": (14.0, [(51.68, -0.22), (51.68, 0.14), (51.45, 0.25), (51.27, 0.05), (51.25, -0.25), (51.35, -0.52), (51.55, -0.50), (51.68, -0.22)]),
    "M27": (14.0, [(50.92, -1.55), (50.94, -1.39), (50.86, -1.18), (50.84, -1.03)]),
    "M40": (14.0, [(51.57, -0.51), (51.62, -0.75), (51.75, -1.12), (52.06, -1.32), (52.29, -1.58), (52.38, -1.78)]),
    "M42": (13.0, [(52.34, -2.05), (52.39, -1.78), (52.49, -1.72), (52.63, -1.66), (52.77, -1.43)]),
    "M56": (13.0, [(53.40, -2.25), (53.34, -2.55), (53.26, -2.85)]),
    "M62": (15.0, [(53.41, -2.90), (53.45, -2.55), (53.54, -2.25), (53.63, -1.96), (53.72, -1.65), (53.72, -1.25), (53.74, -0.82), (53.74, -0.35)]),
    "M74": (15.0, [(55.83, -4.18), (55.72, -4.01), (55.55, -3.86), (55.33, -3.45), (55.12, -3.35), (55.00, -3.05)]),
    "M90": (13.0, [(56.01, -3.41), (56.21, -3.42), (56.39, -3.44)]),
    "A1": (15.0, [(51.75, -0.22), (51.90, -0.20), (52.23, -0.26), (52.57, -0.31), (52.91, -0.65), (53.10, -0.81), (53.52, -1.15), (53.85, -1.34), (54.20, -1.52), (54.52, -1.60), (54.78, -1.57), (54.97, -1.62), (55.41, -1.71), (55.77, -2.01), (55.95, -2.78), (55.95, -3.19)]),
    "A11": (12.0, [(52.10, 0.21), (52.24, 0.44), (52.41, 0.75), (52.62, 1.28)]),
    "A12": (12.0, [(51.58, 0.16), (51.73, 0.47), (51.89, 0.90), (52.05, 1.15), (52.22, 1.48), (52.47, 1.75)]),
    "A14": (13.0, [(52.39, -1.16), (52.40, -0.73), (52.33, -0.18), (52.24, 0.12), (52.25, 0.72), (52.04, 1.16), (51.96, 1.35)]),
    "A27": (12.0, [(50.84, -1.03), (50.83, -0.78), (50.82, -0.37), (50.85, -0.13), (50.87, 0.01), (50.80, 0.28)]),
    "A30": (13.0, [(50.72, -3.48), (50.74, -4.00), (50.63, -4.36), (50.47, -4.72), (50.26, -5.05), (50.12, -5.54)]),
    "A31": (12.0, [(51.23, -0.60), (51.21, -0.80), (51.14, -0.97), (51.06, -1.30), (50.90, -1.56), (50.84, -1.79), (50.80, -1.99), (50.75, -2.21)]),
    "A34": (13.0, [(51.06, -1.31), (51.21, -1.34), (51.40, -1.33), (51.75, -1.29), (51.90, -1.18)]),
    "A35": (12.0, [(50.90, -1.43), (50.75, -1.78), (50.72, -1.98), (50.71, -2.44), (50.73, -2.76), (50.74, -2.93), (50.79, -3.19)]),
    "A38": (13.0, [(50.37, -4.14), (50.52, -3.66), (50.72, -3.48), (51.02, -3.09), (51.13, -2.99), (51.46, -2.59), (51.86, -2.24), (52.03, -2.13), (52.19, -2.22), (52.34, -2.05), (52.50, -1.89), (52.68, -1.82), (52.92, -1.47)]),
    "A40": (13.0, [(51.75, -1.26), (51.81, -1.63), (51.89, -2.08), (51.86, -2.24), (51.91, -2.58), (51.82, -3.02), (51.95, -3.39), (51.86, -4.31), (51.80, -4.97)]),
    "A47": (12.0, [(52.63, -1.13), (52.57, -0.24), (52.66, 0.16), (52.75, 0.40), (52.68, 0.94), (52.63, 1.30), (52.61, 1.72)]),
    "A55": (13.0, [(53.19, -2.89), (53.27, -3.15), (53.28, -3.48), (53.28, -3.83), (53.22, -4.13), (53.31, -4.63)]),
    "A303": (13.0, [(51.23, -1.14), (51.21, -1.48), (51.18, -1.78), (51.09, -2.20), (51.05, -2.42), (50.94, -2.78), (50.88, -3.05)]),
    "A9": (14.0, [(56.12, -3.95), (56.39, -3.44), (56.70, -3.73), (57.19, -3.83), (57.48, -4.22), (57.88, -4.02), (58.44, -3.09)]),
    "A90": (14.0, [(56.39, -3.44), (56.46, -2.97), (56.71, -2.88), (56.96, -2.21), (57.15, -2.10), (57.51, -1.78)]),
    "M1 (NI)": (14.0, [(54.59, -5.94), (54.51, -6.04), (54.45, -6.34), (54.49, -6.76)]),
    "M2 (NI)": (14.0, [(54.61, -5.93), (54.71, -6.21), (54.86, -6.27)]),
    "A1 (NI)": (14.0, [(54.51, -6.04), (54.35, -6.27), (54.17, -6.34)]),
    "A5 (NI)": (14.0, [(54.99, -7.32), (54.82, -7.46), (54.60, -7.30), (54.42, -7.02)]),
    "A6 (NI)": (14.0, [(54.72, -6.22), (54.83, -6.68), (54.99, -7.28)]),
}

FORCE_TO_REGION: dict[str, str] = {
    "Avon and Somerset": "South West",
    "Devon and Cornwall": "South West",
    "Dorset": "South West",
    "Gloucestershire": "South West",
    "Wiltshire": "South West",
    "Hampshire": "South East",
    "Kent": "South East",
    "Surrey": "South East",
    "Sussex": "South East",
    "Thames Valley": "South East",
    "Metropolitan Police": "London",
    "London, City of": "London",
    "Bedfordshire": "East of England",
    "Cambridgeshire": "East of England",
    "Essex": "East of England",
    "Hertfordshire": "East of England",
    "Norfolk": "East of England",
    "Suffolk": "East of England",
    "Staffordshire": "West Midlands",
    "Warwickshire": "West Midlands",
    "West Mercia": "West Midlands",
    "West Midlands": "West Midlands",
    "Derbyshire": "East Midlands",
    "Leicestershire": "East Midlands",
    "Lincolnshire": "East Midlands",
    "Northamptonshire": "East Midlands",
    "Nottinghamshire": "East Midlands",
    "Humberside": "Yorkshire and The Humber",
    "North Yorkshire": "Yorkshire and The Humber",
    "South Yorkshire": "Yorkshire and The Humber",
    "West Yorkshire": "Yorkshire and The Humber",
    "Cheshire": "North West",
    "Cumbria": "North West",
    "Greater Manchester": "North West",
    "Lancashire": "North West",
    "Merseyside": "North West",
    "Cleveland": "North East",
    "Durham": "North East",
    "Northumbria": "North East",
    "Dyfed-Powys": "Wales",
    "Gwent": "Wales",
    "North Wales": "Wales",
    "South Wales": "Wales",
    "Police Scotland": "Scotland",
    "Police Service of Northern Ireland": "Northern Ireland",
}


def norm_key(name: str) -> str:
    s = name.replace("\u2019", "'").replace("\u2018", "'").strip().lower()
    s = re.sub(r"[^a-z0-9'\s-]", " ", s)
    return " ".join(s.split())


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp * 0.5) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl * 0.5) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def dist_point_to_segment_km(lat: float, lng: float, a: tuple[float, float], b: tuple[float, float]) -> float:
    # Use the same local tangent projection and great-circle distance as site/corridor.js.
    cos_lat = math.cos(math.radians((lat + a[0] + b[0]) / 3))
    ax, ay = (a[1] - lng) * cos_lat, a[0] - lat
    bx, by = (b[1] - lng) * cos_lat, b[0] - lat
    dx, dy = bx - ax, by - ay
    t = max(0., min(1., -(ax * dx + ay * dy) / (dx * dx + dy * dy))) if dx or dy else 0.
    return haversine_km(lat, lng, a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def compute_corridors(lat: float, lng: float, nation: str) -> list[str]:
    hits: list[tuple[float, str]] = []
    for cname, (thresh_km, pts) in UK_ARTERIAL_CORRIDORS.items():
        if nation == "Northern Ireland" and not cname.endswith("(NI)"):
            continue
        if nation != "Northern Ireland" and cname.endswith("(NI)"):
            continue
        min_d = min(
            dist_point_to_segment_km(lat, lng, pts[i], pts[i + 1])
            for i in range(len(pts) - 1)
        )
        if min_d <= thresh_km:
            hits.append((min_d, cname))
    hits.sort()
    return [c for _, c in hits]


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


def resolve_force_from_geojson(lat: float, lng: float, features: list[dict[str, Any]]) -> str | None:
    cands = []
    for f in features:
        b = f["properties"]["bbox"]
        if b[0] <= lng <= b[2] and b[1] <= lat <= b[3]:
            g = f["geometry"]
            polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in polys:
                if point_in_ring(lng, lat, poly[0]) and not any(point_in_ring(lng, lat, h) for h in poly[1:]):
                    cands.append(((b[2] - b[0]) * (b[3] - b[1]), f["properties"]["force_name"]))
                    break
    if cands:
        cands.sort()
        return cands[0][1]
    # Nearest centroid fallback for coastal points clipped by BUC 500m coastline
    best_d, best_f = 1e9, None
    for f in features:
        clat, clng = f["properties"]["centroid"]
        d = haversine_km(lat, lng, clat, clng)
        if d < best_d:
            best_d, best_f = d, f["properties"]["force_name"]
    return best_f


def fetch_json(url: str) -> Any:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def lookup_gb_place(name: str, spec: dict[str, str]) -> tuple[float, float, str] | None:
    q = spec.get("query_override", name)
    hint = spec.get("county_hint", "").lower()
    url = f"https://api.postcodes.io/places?q={urllib.parse.quote(q)}&limit=10"
    try:
        res = fetch_json(url).get("result") or []
    except Exception:
        return None
    if not res:
        return None
    # Score candidates by exact name match + county_hint match + town/city preference
    scored = []
    q_low = q.lower()
    for r in res:
        score = 0
        nm1 = (r.get("name_1") or "").lower()
        cty = " ".join(
            str(r.get(k) or "") for k in ("county_unitary", "district_borough", "region", "country")
        ).lower()
        ltype = (r.get("local_type") or "").lower()
        if nm1 == q_low:
            score += 50
        elif q_low in nm1:
            score += 20
        if hint and hint in cty:
            score += 100
        if ltype in ("city", "town"):
            score += 15
        elif ltype in ("village", "suburban area"):
            score += 5
        scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    top = scored[0][1]
    return round(float(top["latitude"]), 2), round(float(top["longitude"]), 2), "os_open_names_postcodes_io"


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    gj_features = json.loads(BOUNDARIES_PATH.read_text(encoding="utf-8"))["features"]
    appeals_items = json.loads(APPEALS_PATH.read_text(encoding="utf-8"))["items"]
    appeal_places_raw = sorted({it["place"].strip() for it in appeals_items if it.get("place")})

    towns_by_norm: dict[str, dict[str, Any]] = {}

    def register_town(name: str, lat: float, lng: float, source_tag: str, nation_override: str | None = None, force_override: str | None = None):
        lat2, lng2 = round(lat, 2), round(lng, 2)
        force = force_override or resolve_force_from_geojson(lat2, lng2, gj_features) or "Unknown"
        region = FORCE_TO_REGION.get(force, "Unknown")
        if nation_override:
            nation = nation_override
        elif force == "Police Scotland":
            nation = "Scotland"
        elif force == "Police Service of Northern Ireland":
            nation = "Northern Ireland"
        elif region == "Wales":
            nation = "Wales"
        else:
            nation = "England"
        corridors = compute_corridors(lat2, lng2, nation)
        nk = norm_key(name)
        towns_by_norm[nk] = {
            "name": name,
            "lat": lat2,
            "lng": lng2,
            "nation": nation,
            "region": region,
            "force": force,
            "corridors": corridors,
            "src": source_tag,
        }

    # 1. Load ONS BUA 2022 GB top 320 major towns & cities
    bua_cache = CACHE_DIR / "ons_bua_2022_top320.json"
    if bua_cache.exists():
        bua_data = json.loads(bua_cache.read_text(encoding="utf-8"))
    else:
        bua_data = fetch_json(ONS_BUA_URL)
        bua_cache.write_text(json.dumps(bua_data), encoding="utf-8")

    for feat in bua_data.get("features", []):
        a = feat["attributes"]
        raw_nm = (a.get("BUA22NM") or "").strip()
        if not raw_nm or raw_nm.endswith(")"):
            # Keep clean town names; strip parenthetical county disambiguator only if unambiguous
            clean_nm = re.sub(r"\s*\([^)]+\)$", "", raw_nm).strip()
        else:
            clean_nm = raw_nm
        if not clean_nm or norm_key(clean_nm) in towns_by_norm:
            continue
        register_town(clean_nm, float(a["LAT"]), float(a["LONG"]), "ons_bua_2022_gb")

    # 2. Northern Ireland settlements, from the pinned open gazetteer extract
    for town_nm, (gid, lat2, lng2) in NI_PLACES.items():
        register_town(town_nm, lat2, lng2, f"geonames:{gid}", nation_override="Northern Ireland", force_override="Police Service of Northern Ireland")

    # 3. Resolve EVERY disambiguated place (all GB appeal places + key county seats) cleanly via OS Open Names
    gb_cache = CACHE_DIR / "gb_places_postcodes_io.json"
    gb_resolved: dict[str, list[Any]] = json.loads(gb_cache.read_text()) if gb_cache.exists() else {}
    for town_nm, spec in PLACE_DISAMBIGUATION.items():
        if town_nm not in gb_resolved:
            hit = lookup_gb_place(town_nm, spec)
            assert hit is not None, f"Failed to resolve GB place via OS Open Names: {town_nm}"
            gb_resolved[town_nm] = list(hit)
            time.sleep(0.08)
        lat2, lng2, stag = gb_resolved[town_nm]
        register_town(town_nm, lat2, lng2, stag, nation_override=spec.get("nation"), force_override=spec.get("force_override"))
    gb_cache.write_text(json.dumps(gb_resolved, indent=2), encoding="utf-8")

    # 4. Build explicit aliases map (curly apostrophes, historical/variant names)
    aliases: dict[str, str] = {
        "king's lynn": "king's lynn",
        "kings lynn": "king's lynn",
        "derry": "londonderry",
        "derry/londonderry": "londonderry",
        "wimborne": "wimborne minster",
        "bristol, city of": "bristol",
        "newcastle": "newcastle upon tyne",
        "hull": "kingston upon hull",
        "westminster": "city of westminster",
        "st. albans": "st albans",
        "new buildings": "newbuildings",
    }

    # Verify 100% of appeals.json places resolve cleanly!
    missing_appeals = []
    for p in appeal_places_raw:
        nk = norm_key(p)
        resolved_k = aliases.get(nk, nk)
        if resolved_k not in towns_by_norm:
            missing_appeals.append((p, nk))
    assert not missing_appeals, f"Unresolved appeals.json places: {missing_appeals}"

    # Sort towns alphabetically by name; keep compact keys so file stays strictly <80 KB
    towns_sorted = sorted(towns_by_norm.values(), key=lambda x: x["name"].lower())
    compact_towns = {
        norm_key(t["name"]): {
            "name": t["name"],
            "lat": t["lat"],
            "lng": t["lng"],
            "nation": t["nation"],
            "region": t["region"],
            "force": t["force"],
            "corridors": [] if t["name"] == "Wealden" else t["corridors"],
            "source": t["src"],
            **({"proxy": PLACE_DISAMBIGUATION[t["name"]]["query_override"]} if PLACE_DISAMBIGUATION.get(t["name"], {}).get("query_override") else {}),
        }
        for t in towns_sorted
    }

    payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "precision": "coarse_2dp_approx_1km_town_centre_only",
        "privacy_and_epistemic_notice": (
            "Settlement points rounded to 0.01°, with selected area proxies. No street addresses, "
            "zero postcodes, zero personal data. Coarse inter-town distances cannot establish exact "
            "premises proximity or a common offender. The 40 schematic road lines are hand-drawn approximations with 12–16 km buffers, unsuitable for route inference. Appeal coverage refers to the frozen fixture."
        ),
        "sources": [
            {
                "name": "ONS Built-Up Areas (December 2022) GB",
                "url": "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/BUA_2022_GB/FeatureServer",
                "licence": "Open Government Licence v3.0 (OGL v3.0). Contains National Statistics and Ordnance Survey data © Crown copyright and database right 2022.",
            },
            {
                "name": "OS Open Names via Postcodes.io, GB only",
                "url": "https://api.postcodes.io/places",
                "licence": "Open Government Licence v3.0. Contains OS data © Crown copyright and database right 2026.",
            },
            {
                "name": "GeoNames, Northern Ireland settlement points rounded to 0.01 degrees",
                "url": "https://www.geonames.org/export/",
                "licence": "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/",
            },
        ],
        "towns_count": len(compact_towns),
        "appeals_places_covered": len(appeal_places_raw),
        "corridor_definitions": sorted(UK_ARTERIAL_CORRIDORS.keys()),
        "aliases": aliases,
        "towns": compact_towns,
    }

    # Use the same 40 lines and buffers in the browser as in the API and offline kit.
    js_path = BASE_DIR / "site" / "corridor.js"
    js = js_path.read_text(encoding="utf-8")
    start = js.index("    const UK_ARTERIAL_CORRIDORS = [")
    end = js.index("    ];", start)
    lines = ["    const UK_ARTERIAL_CORRIDORS = ["]
    for code, (radius, points) in UK_ARTERIAL_CORRIDORS.items():
        row = {"code":code, "name":code, "thresholdKm":radius, "points":points}
        lines.append("      " + json.dumps(row, separators=(",", ":")) + ",")
    js_path.write_text(js[:start] + "\n".join(lines) + "\n" + js[end:], encoding="utf-8")
    OUT_PATH.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    sz = OUT_PATH.stat().st_size
    assert sz < 80_000, f"uk_town_centroids.json too large: {sz:,} bytes (limit 80,000)"
    print(f"Wrote {OUT_PATH}: {sz:,} bytes (<80 KB), {len(compact_towns)} UK towns, {len(appeal_places_raw)}/{len(appeal_places_raw)} appeals.json places covered 100%!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
