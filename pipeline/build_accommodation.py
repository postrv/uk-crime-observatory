#!/usr/bin/env python3
"""Extract the inputs for the area-level accommodation study.

  python pipeline/build_accommodation.py            # download if needed and write extracts
  python pipeline/build_accommodation.py --offline  # use data/cache/accommodation only

Sources are official statistics published under the Open Government Licence.
The extracts hold local-authority totals only. The study publishes pooled results.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/cache/accommodation"
OUT = ROOT / "data/accommodation"
CRIME = ROOT / "data/historical/csp_quarterly_2015_2026.csv"
NOMIS = "https://www.nomisweb.co.uk/api/v01/dataset/"
SELECT = "&measures=20100&select=date_name,geography_name,geography_code"

SOURCES = {
    "asylum": {
        "file": "support-local-authority-datasets-sep-2026.xlsx",
        "title": "Home Office, Asylum seekers in receipt of Home Office support by local authority (Asy_D11), year ending September 2026",
        "published": "2026-11-26",
        "page": "https://www.gov.uk/government/statistical-data-sets/immigration-system-statistics-data-tables",
        "url": "https://assets.publishing.service.gov.uk/media/6afd7fa1de9fa70eb8b5700d/support-local-authority-datasets-sep-2026.xlsx",
    },
    "hmo": {
        "file": "LAHS_open_data_1978-79_to_2024-25.csv",
        "title": "MHCLG, Local Authority Housing Statistics open data, 1978-79 to 2024-25",
        "published": "2026-06-25",
        "page": "https://www.gov.uk/government/statistical-data-sets/local-authority-housing-statistics-open-data",
        "url": "https://assets.publishing.service.gov.uk/media/6a2bf079c39255c595b507d2/LAHS_open_data_1978-79_to_2024-25.csv",
    },
    "population": {
        "file": "population.csv",
        "title": "ONS mid-year population estimates, 2024 (Nomis NM_2002_1)",
        "page": "https://www.nomisweb.co.uk/datasets/pestsyoala",
        "url": NOMIS + "NM_2002_1.data.csv?geography=TYPE424,TYPE480,TYPE499&date=2024&gender=0&c_age=200" + SELECT + ",obs_value",
    },
    "density": {
        "file": "density.csv",
        "title": "ONS Census 2021 TS006 population density (Nomis NM_2026_1)",
        "page": "https://www.nomisweb.co.uk/sources/census_2021",
        "url": NOMIS + "NM_2026_1.data.csv?geography=TYPE154" + SELECT + ",obs_value",
    },
    "residents": {
        "file": "residents.csv",
        "title": "ONS Census 2021 TS001 usual residents (Nomis NM_2021_1)",
        "page": "https://www.nomisweb.co.uk/sources/census_2021",
        "url": NOMIS + "NM_2021_1.data.csv?geography=TYPE154&c2021_restype_3=0" + SELECT + ",obs_value",
    },
    "activity": {
        "file": "activity.csv",
        "title": "ONS Census 2021 TS066 economic activity status (Nomis NM_2083_1)",
        "page": "https://www.nomisweb.co.uk/sources/census_2021",
        "url": NOMIS + "NM_2083_1.data.csv?geography=TYPE154&c2021_eastat_20=0,7,1006,16" + SELECT + ",c2021_eastat_20,obs_value",
    },
}

# Nomis keeps the earlier codes for these two authorities.
RECODE = {"E08000038": "E08000016", "E08000039": "E08000019"}
EXCLUDED = {"City of London", "Isles of Scilly"}
REGION_CODES = {"E12000006": "East of England", "K02000001": "United Kingdom", "W92000004": "Wales", "S92000003": "Scotland", "N92000002": "Northern Ireland"}

# Analysis area -> (local authorities, community safety partnerships) wherever they differ.
GROUPS = {
    "Buckinghamshire": (["Buckinghamshire"], ["Aylesbury Vale", "Chiltern", "South Bucks", "Wycombe"]),
    "Cumberland": (["Cumberland"], ["Allerdale", "Carlisle", "Copeland"]),
    "Westmorland and Furness": (["Westmorland and Furness"], ["Barrow-in-Furness", "Eden", "South Lakeland"]),
    "North Northamptonshire": (["North Northamptonshire"], ["Corby", "East Northamptonshire", "Kettering", "Wellingborough"]),
    "West Northamptonshire": (["West Northamptonshire"], ["Daventry and South Northamptonshire", "Northampton"]),
    "East Suffolk": (["East Suffolk"], ["Suffolk Coastal", "Waveney"]),
    "Dorset and Bournemouth, Christchurch and Poole": (
        ["Dorset", "Bournemouth, Christchurch and Poole"], ["Dorset", "Bournemouth", "Poole"]),
    "Western Suffolk": (["Babergh", "Mid Suffolk", "West Suffolk"], ["Western Suffolk"]),
    "North Hampshire": (["Basingstoke and Deane", "Hart", "Rushmoor"], ["North Hampshire"]),
    "North Worcestershire": (["Bromsgrove", "Redditch", "Wyre Forest"], ["North Worcestershire"]),
    "South Worcestershire": (["Malvern Hills", "Worcester", "Wychavon"], ["South Worcester"]),
    "South Nottinghamshire": (["Broxtowe", "Gedling", "Rushcliffe"], ["South Nottinghamshire"]),
    "Dartford and Gravesham": (["Dartford", "Gravesham"], ["Dartford and Gravesham"]),
    "East and Mid Devon": (["East Devon", "Mid Devon"], ["East and Mid Devon"]),
    "Northern Devon": (["North Devon", "Torridge"], ["Northern Devon"]),
    "South Devon and Dartmoor": (["South Hams", "Teignbridge", "West Devon"], ["South Devon and Dartmoor"]),
    "South Warwickshire": (["Stratford-on-Avon", "Warwick"], ["South Warwickshire"]),
    "Cwm Taf": (["Merthyr Tydfil", "Rhondda Cynon Taf"], ["Cwm Taf"]),
    "Manchester": (["Manchester"], ["Manchester", "Manchester Airport"]),
    "King's Lynn and West Norfolk": (["King's Lynn and West Norfolk"], ["Kings Lynn and West Norfolk"]),
    "York": (["York"], ["City of York"]),
}

ACCOMMODATION = {
    "Contingency Accommodation - Hotel": "hotel",
    "Dispersal Accommodation": "dispersal",
    "Contingency Accommodation - Other": "other",
    "Initial Accommodation": "other",
    "Other Accommodation": "other",
    "Subsistence Only": "subsistence",
    "Subsistence only": "subsistence",
}
FIRST_QUARTER = "2022-12"


def fetch(key, offline):
    spec = SOURCES[key]
    path = CACHE / spec["file"]
    receipt = CACHE / (spec["file"] + ".receipt.json")
    if not path.exists():
        if offline:
            raise SystemExit(f"Missing cached source {path}")
        CACHE.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(spec["url"], headers={"User-Agent": "uk-crime-observatory/0.10 (research build)"})
        with urllib.request.urlopen(request, timeout=180) as response:
            path.write_bytes(response.read())
            receipt.write_text(json.dumps({"http_status": response.status,
                                           "retrieved": datetime.now().astimezone().date().isoformat()}))
    return path, json.loads(receipt.read_text()) if receipt.exists() else {}


def rows(path):
    text = path.read_bytes().decode("utf-8-sig", errors="strict")
    return list(csv.DictReader(io.StringIO(text)))


def number(value):
    value = (value or "").replace(",", "").strip()
    return float(value) if re.fullmatch(r"\d+(\.\d+)?", value) else None


def write(name, header, records):
    with (OUT / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(records)
    return len(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "sources.json"
    paths, sources = {}, {}
    for key, spec in SOURCES.items():
        paths[key], receipt = fetch(key, args.offline)
        body = paths[key].read_bytes()
        sources[key] = {**spec, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                        "http_status": receipt.get("http_status"), "retrieved": receipt.get("retrieved")}

    # Population and names on April 2023 boundaries.
    population, names, regional_population = {}, {}, {}
    for r in rows(paths["population"]):
        code, value = r["GEOGRAPHY_CODE"], int(r["OBS_VALUE"])
        if code.startswith("E12") and code not in REGION_CODES:
            regional_population[r["GEOGRAPHY_NAME"]] = value
        elif code in REGION_CODES:
            regional_population[REGION_CODES[code]] = value
        elif re.fullmatch(r"[EW]0[6-9]\d{6}", code):
            population[code], names[code] = value, r["GEOGRAPHY_NAME"]
    assert len(population) == 318, len(population)

    # Housing statistics supply the mapping from abolished districts and English regions.
    housing = [r for r in rows(paths["hmo"]) if r["Year"] >= "2015-16"]
    successor, region = {}, {c: "Wales" for c in population if c.startswith("W")}
    for r in housing:
        code = RECODE.get(r["LAD24CD"], r["LAD24CD"])
        successor[r["local_authority_code"]] = successor[r["LAD24CD"]] = code
        region[code] = r["region_name"]
    assert set(region) == set(population), set(population) ^ set(region)

    # Census covariates, summed so merged areas can be rebuilt.
    census = defaultdict(lambda: defaultdict(float))
    current = lambda code: successor.get(code, code)
    density = {r["GEOGRAPHY_CODE"]: float(r["OBS_VALUE"]) for r in rows(paths["density"])}
    for r in rows(paths["residents"]):
        people = float(r["OBS_VALUE"])
        census[current(r["GEOGRAPHY_CODE"])]["residents"] += people
        census[current(r["GEOGRAPHY_CODE"])]["km2"] += people / density[r["GEOGRAPHY_CODE"]]
    field = {"0": "adults", "7": "unemployed", "1006": "students", "16": "students"}
    for r in rows(paths["activity"]):
        census[current(r["GEOGRAPHY_CODE"])][field[r["C2021_EASTAT_20"]]] += float(r["OBS_VALUE"])
    assert set(census) == set(population)

    # Match crime partnerships to local authorities.
    force_of = {}
    with CRIME.open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            if r["is_unassigned_csp"] == "0":
                force_of[r["csp_harmonised"]] = r["force"]
    by_name = {n: c for c, n in names.items()}
    groups = dict(GROUPS)
    grouped = {n for lads, _ in GROUPS.values() for n in lads}
    for name in names.values():
        if name not in grouped and name not in EXCLUDED:
            groups[name] = ([name], [name])
    area_of, areas = {}, []
    used = set()
    for area, (lads, csps) in sorted(groups.items()):
        codes = [by_name[n] for n in lads]
        forces = {force_of[c] for c in csps}
        regions = {region[c] for c in codes}
        assert len(forces) == 1 and len(regions) == 1, area
        used.update(csps)
        for c in codes:
            area_of[c] = area
        total = lambda k: sum(census[c][k] for c in codes)
        areas.append([area, forces.pop(), regions.pop(), "|".join(sorted(codes)), "|".join(csps),
                      sum(population[c] for c in codes),
                      f"{total('residents') / total('km2'):.1f}",
                      f"{100 * total('unemployed') / total('adults'):.3f}",
                      f"{100 * total('students') / total('adults'):.3f}"])
    assert set(force_of) - used == {"London, City of", "Isles of Scilly"}, set(force_of) - used

    # Asylum support.
    book = openpyxl.load_workbook(paths["asylum"], read_only=True, data_only=True)
    sheet = book["Data_Asy_D11"].iter_rows(min_row=2, max_col=7, values_only=True)
    header = next(sheet)
    assert header[4] == "LAD Code" and header[6] == "People", header
    local, national = defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int))
    kinds = ["hotel", "dispersal", "other", "subsistence"]
    spelling = {name.lower(): name for name in regional_population}
    for date, _support, reg, _name, code, kind, people in sheet:
        if not date:
            continue
        quarter = (date if isinstance(date, datetime) else datetime.strptime(date, "%d %b %Y")).strftime("%Y-%m")
        if quarter < FIRST_QUARTER:
            continue
        kind = ACCOMMODATION[kind]
        national[(quarter, "United Kingdom")][kind] += people
        place = spelling.get(str(reg).lower())
        assert place or not re.fullmatch(r"[EWSN]\d{8}", code or ""), reg
        national[(quarter, place or "Not allocated")][kind] += people
        code = current(code or "")
        if code in area_of:
            if kind != "subsistence":
                local[(area_of[code], quarter)][kind] += people
        elif re.fullmatch(r"[EW]\d{8}", code):
            assert names.get(code) in EXCLUDED, code

    # HMO estimates. A zero estimate is treated as missing, and a group needs every member.
    hmo_local, hmo_national = defaultdict(dict), defaultdict(lambda: [0, 0, 0])
    for r in housing:
        code = successor[r["local_authority_code"]]
        estimate, licensed = number(r["f8a"]), number(r["f10a"])
        for place in ("England", r["region_name"]):
            cell = hmo_national[(r["Year"], place)]
            cell[0] += estimate or 0
            cell[1] += licensed or 0
            cell[2] += 1
        if r["Year"] == "2024-25" and code in area_of:
            hmo_local[area_of[code]][code] = (estimate or None, licensed)

    def combined(area, i):
        values = [v[i] for v in hmo_local[area].values()]
        return "" if any(v is None for v in values) else int(sum(values))

    outputs = {
        "areas.csv": write("areas.csv", ["area", "force", "region", "lad_codes", "csps", "population", "density",
                                         "unemployed_pct", "students_pct"], areas),
        "asylum_support.csv": write("asylum_support.csv", ["area", "quarter", "hotel", "dispersal", "other"],
                                    [[a, q, v["hotel"], v["dispersal"], v["other"]] for (a, q), v in sorted(local.items())]),
        "asylum_totals.csv": write("asylum_totals.csv", ["quarter", "place", *kinds, "population"],
                                   [[q, p, *(v[k] for k in kinds), regional_population.get(p, "")]
                                    for (q, p), v in sorted(national.items())]),
        "hmo.csv": write("hmo.csv", ["area", "estimated", "licensed"],
                         [[a, combined(a, 0), combined(a, 1)] for a in sorted(hmo_local)]),
        "hmo_totals.csv": write("hmo_totals.csv", ["year", "place", "estimated", "licensed", "returns"],
                                [[y, p, int(v[0]), int(v[1]), v[2]] for (y, p), v in sorted(hmo_national.items())]),
    }
    manifest = {
        "licence": "Open Government Licence v3.0",
        "attribution": "Contains public sector information licensed under the Open Government Licence v3.0. "
                       "Source: Office for National Statistics licensed under the Open Government Licence v.3.0.",
        "crime": {"path": "data/historical/csp_quarterly_2015_2026.csv",
                  "sha256": hashlib.sha256(CRIME.read_bytes()).hexdigest()},
        "sources": sources,
        "extracts": {n: {"rows": k, "sha256": hashlib.sha256((OUT / n).read_bytes()).hexdigest()} for n, k in outputs.items()},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(outputs))


if __name__ == "__main__":
    main()
