#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory — Justice & Institutional Pipeline Ingestion (v0.9.0).

Reproducibly downloads (into gitignored `data/cache/justice/`), verifies SHA-256 digests,
parses, reconciles, and exports six official OGL v3.0 UK Government datasets into
`uk_crime_observatory/data/justice/`:

  1. ONS Crime Severity Score (CSS, Year ending March 2025):
     - ons_css_pfa.csv       (43 standardised E&W PFAs + E&W/England/Regions × 7 offence groups × 23 years)
     - ons_css_csp.csv       (CSPs × 7 offence groups × 10 financial years 2015-16..2024-25)
     - ons_css_weights.csv   (Official offence-code severity weights + fraud weights)
  2. MoJ Criminal Court Statistics Quarterly (CCSQ Q3 2026, published 10 Dec 2026):
     - moj_crown_court_quarterly.csv  (Q1 2016..Q3 2026: receipts, disposals, backlog, trials, timeliness, open age)
     - moj_court_areas.csv            (HMCTS Region / LCJB Area / Offence Group breakdowns from cc_rdos_tool.xlsx)
  3. CPS Quarterly Data Summary (Q1 2026-27 + Q4 2024-25..Q4 2025-26 + Monthly Caseload 2019-04..2026-06):
     - cps_area_quarterly.csv         (14 CPS Areas + CCD + National: 29 quarters live Crown caseload + 6 rolling-year performance snapshots + 4 exact national single-quarter victim-attrition rows)
     - cps_pfa_latest.csv             (43 E&W territorial forces + BTP: rolling-year pre-charge & prosecution outcomes)
     - pfa_to_cps_area_map.json       (Geographic 43 E&W territorial forces <-> 14 CPS Areas crosswalk)
  4. Home Office Asset Recovery Statistics (POCA, FY 2020-21..2025-26, updated 15 Sep 2026):
     - poca_asset_recovery.csv        (6-year non-additive pipeline stages + agency ARIS distributions)
  5. Home Office Immigration System Statistics — Returns / FNOs (YE Sep 2026, published 26 Nov 2026):
     - fno_returns_quarterly.csv      (Aggregate quarterly FNO returns 2010 Q1..2026 Q3 + UK all-returns type context + aggregate offence-group × sentence-length bands; ZERO PII, ZERO nationality profiling)
  6. HMPPS Prison Population & Usable Operational Capacity + MoJ OMSQ Historical Custody Split:
     - hmpps_prison_capacity.csv      (47 weekly 2026 HMPPS estate snapshots + 2025 prior-year Mondays + 136 consecutive monthly OMSQ Remand/Sentenced/Non-criminal series 2015-06..2026-09)
  7. Machine-readable audit manifest:
     - justice_manifest.json          (Primary URLs, HTTP status, release dates, raw/output SHA-256, row counts, statistical units, denominators, unit_boundary_warning)

Strict non-negotiables:
  - ZERO fabricated numbers; ZERO Google/search redirect URLs; ZERO PII; ZERO nationality profiling.
  - Explicit unit_boundary_warning on every dataset (never mix offences with defendants, flows with stocks, or POCA freezes with cash recovered).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
import xlrd
from lxml import etree

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "data" / "cache" / "justice"
OUT_DIR = BASE_DIR / "data" / "justice"
CANON_OUTCOMES_CSV = BASE_DIR / "data" / "all_crime_outcomes" / "all_crime_outcomes.csv"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.9 "
        "(+https://github.com/postrv/uk-crime-observatory; "
        "open-government-data-pipeline)"
    )
}

# Verified primary OGL v3.0 URLs (all checked HTTP 200 live on 2026-12-27/28)
SOURCES: dict[str, dict[str, str]] = {
    "ons_css_datatool": {
        "landing_url": "https://www.ons.gov.uk/peoplepopulationandcommunity/crimeandjustice/datasets/crimeseverityscoreexperimentalstatistics/current",
        "url": "https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/crimeandjustice/datasets/crimeseverityscoreexperimentalstatistics/current/datatool.xls",
        "filename": "ons_css_datatool_mar2025.xls",
        "release_date": "2025-12-09",
        "period": "Financial years 2002-03 to 2024-25 (Year ending March 2025)",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "moj_ccsq_tables": {
        "landing_url": "https://www.gov.uk/government/statistics/criminal-court-statistics-quarterly-july-to-september-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6b1939909155be4b7811ec2e/ccsq_publication_tables_2026_Q3.ods",
        "filename": "ccsq_publication_tables_2026_Q3.ods",
        "release_date": "2026-12-10",
        "period": "Q1 2016 to Q3 2026 (July to September 2026)",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "moj_cc_rdos_tool": {
        "landing_url": "https://www.gov.uk/government/statistics/criminal-court-statistics-quarterly-july-to-september-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6b1a7b4a984d0a9fa8f8b312/cc_rdos_tool.xlsx",
        "filename": "cc_rdos_tool.xlsx",
        "release_date": "2026-12-10",
        "period": "Q1 2016 to Q3 2026 (Crown Court Receipts, Disposals, Open Cases by Region/LCJB/Offence)",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_area_q1_26_27": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-1-2026-2027",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Area-Level-Data-Tables-Q1-26-27.xlsx",
        "filename": "CPS-Area-Level-Data-Tables-Q1-26-27.xlsx",
        "release_date": "2026-10-22",
        "period": "Rolling year Q2 25-26 to Q1 26-27",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_precharge_q1_26_27": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-1-2026-2027",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/Pre-Charge-Data-Tables-Q1-26-27.xlsx",
        "filename": "Pre-Charge-Data-Tables-Q1-26-27.xlsx",
        "release_date": "2026-10-22",
        "period": "Q2 25-26 to Q1 26-27",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_prosecution_q1_26_27": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-1-2026-2027",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/Prosecution-Data-Tables-Q1-26-27.xlsx",
        "filename": "Prosecution-Data-Tables-Q1-26-27.xlsx",
        "release_date": "2026-10-22",
        "period": "Q2 25-26 to Q1 26-27",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_caseload_q1_26_27": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-1-2026-2027",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Court-Caseload-Tables-Q1-26-27.xlsx",
        "filename": "CPS-Court-Caseload-Tables-Q1-26-27.xlsx",
        "release_date": "2026-10-22",
        "period": "Monthly April 2019 to June 2026",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_area_q4_25_26": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-4-2025-2026",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Area-Level-Data-Tables-Q4-25-26.xlsx",
        "filename": "CPS-Area-Level-Data-Tables-Q4-25-26.xlsx",
        "release_date": "2026-07-23",
        "period": "Rolling year Q1 25-26 to Q4 25-26",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_area_q3_25_26": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-3-2025-2026",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Area-Level-Data-Tables-Q3-25-26.xlsx",
        "filename": "CPS-Area-Level-Data-Tables-Q3-25-26.xlsx",
        "release_date": "2026-04-23",
        "period": "Rolling year Q4 24-25 to Q3 25-26",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_area_q2_25_26": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-2-2025-2026",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Area-Level-Data-Tables-Q2-25-26.xlsx",
        "filename": "CPS-Area-Level-Data-Tables-Q2-25-26.xlsx",
        "release_date": "2026-01-15",
        "period": "Rolling year Q3 24-25 to Q2 25-26",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_area_q1_25_26": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-1-2025-2026",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Area-Level-Data-Tables-Q1-25-26-updated.xlsx",
        "filename": "CPS-Area-Level-Data-Tables-Q1-25-26-updated.xlsx",
        "release_date": "2025-10-16",
        "period": "Rolling year Q2 24-25 to Q1 25-26",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "cps_area_q4_24_25": {
        "landing_url": "https://www.cps.gov.uk/publication/cps-data-summary-quarter-4-2024-2025",
        "url": "https://www.cps.gov.uk/sites/default/files/documents/publications/CPS-Area-Level-Data-Tables-Q4-24-25-updated.xlsx",
        "filename": "CPS-Area-Level-Data-Tables-Q4-24-25-updated.xlsx",
        "release_date": "2025-07-17",
        "period": "Rolling year Q1 24-25 to Q4 24-25",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "ho_poca_tables": {
        "landing_url": "https://www.gov.uk/government/statistics/asset-recovery-statistics-financial-years-ending-2021-to-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6aa7d2006d3764db169045a9/asset-recovery-financial-years-2021-to-2026-tables.ods",
        "filename": "asset-recovery-financial-years-2021-to-2026-tables.ods",
        "release_date": "2026-09-10",
        "updated_date": "2026-09-15",
        "period": "Financial years 2020-21 to 2025-26",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "ho_returns_summary": {
        "landing_url": "https://www.gov.uk/government/statistics/immigration-system-statistics-year-ending-september-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6b0473d3992d28898996bcb3/returns-summary-sep-2026-tables.ods",
        "filename": "returns-summary-sep-2026-tables.ods",
        "release_date": "2026-11-26",
        "period": "2004 to Year ending September 2026",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "ho_returns_datasets": {
        "landing_url": "https://www.gov.uk/government/statistics/immigration-system-statistics-year-ending-september-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6afd7f5160771543f4a44e5f/returns-datasets-sep-2026.xlsx",
        "filename": "returns-datasets-sep-2026.xlsx",
        "release_date": "2026-11-26",
        "period": "Quarterly 2004 Q1 to 2026 Q3",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "moj_omsq_prison_sep2026": {
        "landing_url": "https://www.gov.uk/government/statistics/offender-management-statistics-quarterly-april-to-june-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6ae1403fee0b648ce360628c/prison-population-30-Sept-2026.ods",
        "filename": "prison-population-30-Sept-2026.ods",
        "release_date": "2026-10-29",
        "period": "Monthly 30 September 2025 to 30 September 2026",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
    "moj_omsq_prison_annual_2026": {
        "landing_url": "https://www.gov.uk/government/statistics/offender-management-statistics-quarterly-january-to-march-2026",
        "url": "https://assets.publishing.service.gov.uk/media/6a69e0e116bc92f51e1a4310/prison-population-2026.ods",
        "filename": "prison-population-2026.ods",
        "release_date": "2026-07-30",
        "period": "Monthly 30 June 2015 to 30 June 2026",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
    },
}

HMPPS_WEEKLY_API_URL = (
    "https://www.gov.uk/api/content/government/publications/"
    "prison-population-weekly-estate-figures-2026"
)
HMPPS_WEEKLY_LANDING_URL = (
    "https://www.gov.uk/government/publications/prison-population-weekly-estate-figures-2026"
)

# Canonical 43 E&W territorial police force name normalisation (matching all_crime_outcomes.csv)
FORCE_ALIASES: dict[str, str] = {
    "City of London": "London, City of",
    "City of London Police": "London, City of",
    "Avon & Somerset": "Avon and Somerset",
    "Avon & Somerset Constabulary": "Avon and Somerset",
    "Devon & Cornwall": "Devon and Cornwall",
    "Devon & Cornwall Police": "Devon and Cornwall",
    "Metropolitan Police Service": "Metropolitan Police",
    "Greater Manchester Police": "Greater Manchester",
    "West Midlands Police": "West Midlands",
    "West Yorkshire Police": "West Yorkshire",
    "South Yorkshire Police": "South Yorkshire",
    "North Yorkshire Police": "North Yorkshire",
    "South Wales Police": "South Wales",
    "North Wales Police": "North Wales",
    "Thames Valley Police": "Thames Valley",
    "West Mercia Police": "West Mercia",
    "Hampshire & Isle of Wight Constabulary": "Hampshire",
    "Hampshire Constabulary": "Hampshire",
}

# Geographic 43 E&W territorial forces -> 14 CPS Areas mapping
# Area and referring force are distinct classifications. These are geographic associations only.
PFA_TO_CPS_AREA: dict[str, dict[str, Any]] = {
    "Dyfed-Powys": {"cps_area": "Cymru Wales", "cps_areas": ["Cymru Wales"]},
    "Gwent": {"cps_area": "Cymru Wales", "cps_areas": ["Cymru Wales"]},
    "North Wales": {"cps_area": "Cymru Wales", "cps_areas": ["Cymru Wales"]},
    "South Wales": {"cps_area": "Cymru Wales", "cps_areas": ["Cymru Wales"]},
    "Derbyshire": {"cps_area": "East Midlands", "cps_areas": ["East Midlands"]},
    "Leicestershire": {"cps_area": "East Midlands", "cps_areas": ["East Midlands"]},
    "Lincolnshire": {"cps_area": "East Midlands", "cps_areas": ["East Midlands"]},
    "Northamptonshire": {"cps_area": "East Midlands", "cps_areas": ["East Midlands"]},
    "Nottinghamshire": {"cps_area": "East Midlands", "cps_areas": ["East Midlands"]},
    "Cambridgeshire": {"cps_area": "East of England", "cps_areas": ["East of England"]},
    "Essex": {"cps_area": "East of England", "cps_areas": ["East of England"]},
    "Norfolk": {"cps_area": "East of England", "cps_areas": ["East of England"]},
    "Suffolk": {"cps_area": "East of England", "cps_areas": ["East of England"]},
    "London, City of": {
        "cps_area": "London North",
        "cps_areas": ["London North"],
        "note": "City of London Police cases are prosecuted primarily within CPS London North (and Central Casework Divisions for specialist fraud).",
    },
    "Metropolitan Police": {
        "cps_area": "London North / London South",
        "cps_areas": ["London North", "London South"],
        "note": "Metropolitan Police spans BOTH CPS London North and CPS London South; do not assign 100% of Met caseload to a single London CPS Area.",
    },
    "Cheshire": {"cps_area": "Merseyside & Cheshire", "cps_areas": ["Merseyside & Cheshire"]},
    "Merseyside": {"cps_area": "Merseyside & Cheshire", "cps_areas": ["Merseyside & Cheshire"]},
    "Cleveland": {"cps_area": "North East", "cps_areas": ["North East"]},
    "Durham": {"cps_area": "North East", "cps_areas": ["North East"]},
    "Northumbria": {"cps_area": "North East", "cps_areas": ["North East"]},
    "Cumbria": {"cps_area": "North West", "cps_areas": ["North West"]},
    "Greater Manchester": {"cps_area": "North West", "cps_areas": ["North West"]},
    "Lancashire": {"cps_area": "North West", "cps_areas": ["North West"]},
    "Kent": {"cps_area": "South East", "cps_areas": ["South East"]},
    "Surrey": {"cps_area": "South East", "cps_areas": ["South East"]},
    "Sussex": {"cps_area": "South East", "cps_areas": ["South East"]},
    "Avon and Somerset": {"cps_area": "South West", "cps_areas": ["South West"]},
    "Devon and Cornwall": {"cps_area": "South West", "cps_areas": ["South West"]},
    "Gloucestershire": {"cps_area": "South West", "cps_areas": ["South West"]},
    "Bedfordshire": {"cps_area": "Thames and Chiltern", "cps_areas": ["Thames and Chiltern"]},
    "Hertfordshire": {"cps_area": "Thames and Chiltern", "cps_areas": ["Thames and Chiltern"]},
    "Thames Valley": {"cps_area": "Thames and Chiltern", "cps_areas": ["Thames and Chiltern"]},
    "Dorset": {"cps_area": "Wessex", "cps_areas": ["Wessex"]},
    "Hampshire": {"cps_area": "Wessex", "cps_areas": ["Wessex"]},
    "Wiltshire": {"cps_area": "Wessex", "cps_areas": ["Wessex"]},
    "Staffordshire": {"cps_area": "West Midlands", "cps_areas": ["West Midlands"]},
    "Warwickshire": {"cps_area": "West Midlands", "cps_areas": ["West Midlands"]},
    "West Mercia": {"cps_area": "West Midlands", "cps_areas": ["West Midlands"]},
    "West Midlands": {"cps_area": "West Midlands", "cps_areas": ["West Midlands"]},
    "Humberside": {"cps_area": "Yorkshire & Humberside", "cps_areas": ["Yorkshire & Humberside"]},
    "North Yorkshire": {"cps_area": "Yorkshire & Humberside", "cps_areas": ["Yorkshire & Humberside"]},
    "South Yorkshire": {"cps_area": "Yorkshire & Humberside", "cps_areas": ["Yorkshire & Humberside"]},
    "West Yorkshire": {"cps_area": "Yorkshire & Humberside", "cps_areas": ["Yorkshire & Humberside"]},
}

NS_T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
NS_O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
NS_TX = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_cached(url: str, dst: Path, expected: str, *, offline: bool = False) -> Path:
    """Reject changed data, including cache hits, before parsing the release inputs."""
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError(f"Missing digest for {dst.name}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size > 0:
        if sha256_file(dst) != expected:
            raise ValueError(f"Cached SHA-256 mismatch for {dst.name}")
        return dst
    if offline:
        raise FileNotFoundError(f"Offline input unavailable: {dst.name}")
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        if resp.status != 200:
            raise ValueError(f"HTTP {resp.status} for {dst.name}")
        data = resp.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Source changed for {dst.name}. Review the new release before updating the manifest.")
    dst.write_bytes(data)
    return dst


def read_ods_sheets(path: Path, target_sheets: set[str] | None = None) -> dict[str, list[list[Any]]]:
    """Pure-stdlib + lxml ODS reader supporting column/row repeats without odfpy."""
    with zipfile.ZipFile(path) as zf:
        root = etree.fromstring(zf.read("content.xml"))
    sheets: dict[str, list[list[Any]]] = {}
    for tbl in root.iter(f"{NS_T}table"):
        name = tbl.get(f"{NS_T}name")
        if target_sheets is not None and name not in target_sheets:
            continue
        rows: list[list[Any]] = []
        for tr in tbl.findall(f"{NS_T}table-row"):
            rep_r = int(tr.get(f"{NS_T}number-rows-repeated", "1"))
            row: list[Any] = []
            for cell in tr:
                if cell.tag not in (f"{NS_T}table-cell", f"{NS_T}covered-table-cell"):
                    continue
                rep_c = int(cell.get(f"{NS_T}number-columns-repeated", "1"))
                vtype = cell.get(f"{NS_O}value-type")
                if vtype in ("float", "percentage", "currency"):
                    val: Any = float(cell.get(f"{NS_O}value"))
                else:
                    ps = ["".join(p.itertext()) for p in cell.findall(f"{NS_TX}p")]
                    val = "\n".join(ps).strip() if ps else ""
                if rep_c > 80 and val == "":
                    break
                row.extend([val] * min(rep_c, 200))
            while row and row[-1] == "":
                row.pop()
            if any(x != "" for x in row):
                for _ in range(min(rep_r, 5)):
                    rows.append(row)
        sheets[name] = rows
    return sheets


def load_canonical_forces() -> list[str]:
    forces: set[str] = set()
    with CANON_OUTCOMES_CSV.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("force"):
                forces.add(row["force"].strip())
    out = sorted(forces)
    assert len(out) == 43, f"Expected 43 canonical E&W forces, got {len(out)}"
    return out


def norm_force(raw: str) -> str:
    s = " ".join(str(raw).strip().split())
    if s in FORCE_ALIASES:
        return FORCE_ALIASES[s]
    # Handle POCA ARIS full legal force titles (e.g. 'Bedfordshire Police', 'Cumbria Constabulary')
    if s not in ("Metropolitan Police", "British Transport Police", "Police Scotland", "Police Service of Northern Ireland"):
        stripped = re.sub(r"\s+(Constabulary|Police Service|Police)$", "", s).strip()
        if stripped in FORCE_ALIASES:
            return FORCE_ALIASES[stripped]
        if stripped and stripped != s:
            return stripped
    return s


def parse_num(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        if v != v:  # NaN check
            return None
        return float(v)
    s = str(v).strip()
    if not s or s.lower() in ("nan", "none", "null", "n/a", "..", ":", "-", "[..]", "[x]", "[no data]", "[z]", "[c]"):
        return None
    s = s.replace(",", "").replace("%", "").replace("£", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def fmt_float(v: float | None, ndigits: int = 2) -> str:
    if v is None:
        return ""
    return f"{round(v, ndigits):.{ndigits}f}"


def fmt_int(v: float | None) -> str:
    if v is None:
        return ""
    return str(int(round(v)))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fieldnames})
    return {
        "path": str(path.relative_to(BASE_DIR)),
        "rows": len(rows),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "columns": fieldnames,
    }


def parse_css_fy_label(raw: str) -> tuple[str, str]:
    """Convert "Apr '02 to \nMar '03" -> ("2002-03", "2003-03")."""
    s = " ".join(str(raw).replace("\n", " ").split())
    m = re.search(r"Apr\s*'(\d{2})\s*to\s*Mar\s*'(\d{2})", s)
    assert m, f"Unexpected ONS CSS FY header: {raw!r}"
    y1, y2 = int(m.group(1)), int(m.group(2))
    fy = f"20{y1:02d}-{y2:02d}"
    ye = f"20{y2:02d}-03"
    return fy, ye


# =============================================================================
# 1. ONS CRIME SEVERITY SCORE (CSS)
# =============================================================================
def build_ons_css(xls_path: Path, canon_forces: set[str]) -> dict[str, Any]:
    wb = xlrd.open_workbook(str(xls_path))

    # --- 1A. PFA + National + Regions ---
    sh_pfa = wb.sheet_by_name("Data - reg + pfa")
    fy_cols: list[tuple[int, int, str, str]] = []
    # Cols 3..25 = CSS score, Cols 26..48 = Rate per 1,000 population
    n_years = 23
    for i in range(n_years):
        c_css = 3 + i
        c_rate = 26 + i
        fy, ye = parse_css_fy_label(sh_pfa.cell_value(1, c_css))
        fy2, _ = parse_css_fy_label(sh_pfa.cell_value(1, c_rate))
        assert fy == fy2, f"CSS/rate FY mismatch: {fy} vs {fy2}"
        fy_cols.append((c_css, c_rate, fy, ye))

    pfa_rows: list[dict[str, Any]] = []
    seen_pfas: set[str] = set()
    for r in range(2, sh_pfa.nrows):
        og = str(sh_pfa.cell_value(r, 0)).strip()
        code = str(sh_pfa.cell_value(r, 1)).strip()
        raw_name = str(sh_pfa.cell_value(r, 2)).strip()
        if not og or not code or not raw_name:
            continue
        if code.startswith(("E23", "W15")):
            gtype = "pfa"
            force = norm_force(raw_name)
            seen_pfas.add(force)
        elif code == "K04000001":
            gtype = "national"
            force = "England and Wales"
        elif code == "E92000001":
            gtype = "country"
            force = "England"
        elif code.startswith(("E12", "W92")):
            gtype = "region"
            force = "Wales" if raw_name.upper() == "WALES" else raw_name
        else:
            continue

        for c_css, c_rate, fy, ye in fy_cols:
            css_val = parse_num(sh_pfa.cell_value(r, c_css))
            rate_val = parse_num(sh_pfa.cell_value(r, c_rate))
            caveats: list[str] = []
            if force == "London, City of":
                caveats.append("non_resident_daytime_denominator_distortion")
            if force == "Humberside":
                caveats.append("historical_recording_and_outcomes_qa_caveat")
            if force == "Greater Manchester" and fy in ("2019-20", "2020-21"):
                caveats.append("gmp_iops_it_recording_disruption_missing_or_partial")
            if css_val is None and rate_val is None:
                caveats.append("suppressed_or_unavailable_in_ons_source")
            pfa_rows.append(
                {
                    "financial_year": fy,
                    "year_ending": ye,
                    "geography_type": gtype,
                    "geography_code": code,
                    "force": force,
                    "offence_group": og,
                    "css_score": fmt_float(css_val, 3),
                    "offence_rate_per_1000": fmt_float(rate_val, 3),
                    "caveat_flag": ";".join(caveats),
                }
            )

    assert seen_pfas == canon_forces, f"ONS CSS PFA mismatch: {seen_pfas ^ canon_forces}"
    pfa_meta = write_csv(
        OUT_DIR / "ons_css_pfa.csv",
        [
            "financial_year",
            "year_ending",
            "geography_type",
            "geography_code",
            "force",
            "offence_group",
            "css_score",
            "offence_rate_per_1000",
            "caveat_flag",
        ],
        pfa_rows,
    )

    # --- 1B. CSP table (last 10 financial years: 2015-16..2024-25 across all 7 offence groups) ---
    sh_csp = wb.sheet_by_name("Data - csp")
    csp_fy_cols: list[tuple[int, int, str, str]] = []
    for i in range(n_years):
        c_css = 4 + i
        c_rate = 27 + i
        fy, ye = parse_css_fy_label(sh_csp.cell_value(1, c_css))
        if fy >= "2015-16":
            csp_fy_cols.append((c_css, c_rate, fy, ye))

    csp_rows: list[dict[str, Any]] = []
    for r in range(2, sh_csp.nrows):
        og = str(sh_csp.cell_value(r, 0)).strip()
        csp_code = str(sh_csp.cell_value(r, 1)).strip()
        csp_name = str(sh_csp.cell_value(r, 2)).strip()
        raw_pfa = str(sh_csp.cell_value(r, 3)).strip()
        if not og or not csp_code or not csp_name:
            continue
        force = norm_force(raw_pfa)
        for c_css, c_rate, fy, ye in csp_fy_cols:
            css_val = parse_num(sh_csp.cell_value(r, c_css))
            rate_val = parse_num(sh_csp.cell_value(r, c_rate))
            if css_val is None and rate_val is None:
                continue
            caveat = ""
            if force == "London, City of":
                caveat = "non_resident_daytime_denominator_distortion"
            elif force == "Greater Manchester" and fy in ("2019-20", "2020-21"):
                caveat = "gmp_iops_it_recording_disruption"
            csp_rows.append(
                {
                    "financial_year": fy,
                    "year_ending": ye,
                    "csp_code": csp_code,
                    "csp_name": csp_name,
                    "force": force,
                    "offence_group": og,
                    "css_score": fmt_float(css_val, 3),
                    "offence_rate_per_1000": fmt_float(rate_val, 3),
                    "caveat_flag": caveat,
                }
            )
    csp_meta = write_csv(
        OUT_DIR / "ons_css_csp.csv",
        [
            "financial_year",
            "year_ending",
            "csp_code",
            "csp_name",
            "force",
            "offence_group",
            "css_score",
            "offence_rate_per_1000",
            "caveat_flag",
        ],
        csp_rows,
    )

    # --- 1C. Offence Severity Weights ---
    wt_rows: list[dict[str, Any]] = []
    for sheet_nm, tbl_tag in (("List of weights", "police_recorded_crime"), ("List of weights - fraud", "fraud")):
        if sheet_nm not in wb.sheet_names():
            continue
        sh_w = wb.sheet_by_name(sheet_nm)
        broad_grp = "GENERAL"
        for r in range(6, sh_w.nrows):
            c0 = str(sh_w.cell_value(r, 0)).strip()
            c1 = sh_w.cell_value(r, 1)
            c2 = str(sh_w.cell_value(r, 2)).strip()
            c3 = str(sh_w.cell_value(r, 3)).strip()
            c4 = parse_num(sh_w.cell_value(r, 4))
            if c0 and c4 is None:
                broad_grp = c0
                continue
            if c4 is None or not str(c1).strip():
                continue
            if isinstance(c1, float) and c1.is_integer():
                code_str = str(int(c1))
            else:
                code_str = str(c1).strip()
            wt_rows.append(
                {
                    "weight_table": tbl_tag,
                    "broad_group": broad_grp,
                    "offence_code": code_str,
                    "offence_name": c2,
                    "offence_category": c3,
                    "css_weight": fmt_float(c4, 4),
                }
            )
    wt_meta = write_csv(
        OUT_DIR / "ons_css_weights.csv",
        ["weight_table", "broad_group", "offence_code", "offence_name", "offence_category", "css_weight"],
        wt_rows,
    )
    return {"ons_css_pfa": pfa_meta, "ons_css_csp": csp_meta, "ons_css_weights": wt_meta}


# =============================================================================
# 2. MoJ CRIMINAL COURT STATISTICS QUARTERLY (CCSQ Q3 2026)
# =============================================================================
def build_moj_ccsq(ods_path: Path, rdos_xlsx_path: Path) -> dict[str, Any]:
    sheets = read_ods_sheets(ods_path, {"Table_C1", "Table_C2", "Table_T4", "Table_O1"})

    def index_by_yq(rows: list[list[Any]]) -> dict[tuple[int, str], list[Any]]:
        out: dict[tuple[int, str], list[Any]] = {}
        for row in rows:
            if len(row) < 3:
                continue
            yr = parse_num(row[0])
            q = str(row[1]).strip()
            if yr is not None and 2014 <= yr <= 2030 and q in ("Q1", "Q2", "Q3", "Q4"):
                out[(int(yr), q)] = row
        return out

    c1 = index_by_yq(sheets["Table_C1"])
    c2 = index_by_yq(sheets["Table_C2"])
    t4 = index_by_yq(sheets["Table_T4"])
    o1 = index_by_yq(sheets["Table_O1"])

    all_keys = sorted(set(c1.keys()) | set(c2.keys()) | set(o1.keys()))
    q_rows: list[dict[str, Any]] = []
    for yr, q in all_keys:
        if yr < 2016:
            continue
        r_c1 = c1.get((yr, q), [])
        r_c2 = c2.get((yr, q), [])
        r_t4 = t4.get((yr, q), [])
        r_o1 = o1.get((yr, q), [])

        def get_n(arr: list[Any], idx: int) -> float | None:
            return parse_num(arr[idx]) if idx < len(arr) else None

        q_rows.append(
            {
                "year": yr,
                "quarter": q,
                "period": f"{yr}-{q}",
                "receipts_all": fmt_int(get_n(r_c1, 2)),
                "disposals_all": fmt_int(get_n(r_c1, 3)),
                "open_cases_all": fmt_int(get_n(r_c1, 4)),
                "receipts_trials": fmt_int(get_n(r_c1, 5)),
                "disposals_trials": fmt_int(get_n(r_c1, 6)),
                "open_cases_trials": fmt_int(get_n(r_c1, 7)),
                "open_cases_tew_trials": fmt_int(get_n(r_c1, 10)),
                "open_cases_indictable_trials": fmt_int(get_n(r_c1, 13)),
                "open_cases_sentence": fmt_int(get_n(r_c1, 16)),
                "open_cases_appeals": fmt_int(get_n(r_c1, 19)),
                "trials_total": fmt_int(get_n(r_c2, 2)),
                "trials_effective": fmt_int(get_n(r_c2, 3)),
                "trials_effective_pct": fmt_float((get_n(r_c2, 4) or 0.0) * 100.0 if get_n(r_c2, 4) is not None else None, 2),
                "trials_cracked": fmt_int(get_n(r_c2, 5)),
                "trials_cracked_pct": fmt_float((get_n(r_c2, 6) or 0.0) * 100.0 if get_n(r_c2, 6) is not None else None, 2),
                "trials_ineffective": fmt_int(get_n(r_c2, 7)),
                "trials_ineffective_pct": fmt_float((get_n(r_c2, 8) or 0.0) * 100.0 if get_n(r_c2, 8) is not None else None, 2),
                "trials_vacated": fmt_int(get_n(r_c2, 9)),
                "timeliness_completed_defendants": fmt_int(get_n(r_t4, 2)),
                "timeliness_valid_defendants": fmt_int(get_n(r_t4, 3)),
                "median_days_offence_to_charge": fmt_float(get_n(r_t4, 5), 1),
                "median_days_charge_to_first_listing": fmt_float(get_n(r_t4, 7), 1),
                "median_days_sending_to_main_hearing": fmt_float(get_n(r_t4, 11), 1),
                "median_days_main_hearing_to_completion": fmt_float(get_n(r_t4, 13), 1),
                "median_days_offence_to_completion": fmt_float(get_n(r_t4, 15), 1),
                "mean_days_offence_to_completion": fmt_float(get_n(r_t4, 14), 1),
                "median_days_pre_court": fmt_float(get_n(r_t4, 17), 1),
                "median_days_at_court": fmt_float(get_n(r_t4, 19), 1),
                "open_caseload_valid_cases": fmt_int(get_n(r_o1, 3)),
                "open_caseload_median_days": fmt_float(get_n(r_o1, 4), 1),
                "open_caseload_mean_days": fmt_float(get_n(r_o1, 5), 1),
                "open_trials_median_days": fmt_float(get_n(r_o1, 8), 1),
                "open_trials_mean_days": fmt_float(get_n(r_o1, 9), 1),
            }
        )

    q_meta = write_csv(
        OUT_DIR / "moj_crown_court_quarterly.csv",
        list(q_rows[0].keys()),
        q_rows,
    )

    # --- 2B. HMCTS Region / LCJB Area / Offence Group from cc_rdos_tool.xlsx pivotCache ---
    with zipfile.ZipFile(rdos_xlsx_path) as zf:
        def_root = etree.fromstring(zf.read("xl/pivotCache/pivotCacheDefinition1.xml"))
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        fields = def_root.findall(".//s:cacheField", ns)
        field_names = [f.get("name") for f in fields]
        shared_tables: list[list[str] | None] = []
        for f in fields:
            sh = f.find("s:sharedItems", ns)
            if sh is not None and len(sh) > 0:
                shared_tables.append([ch.get("v", "") for ch in sh])
            else:
                shared_tables.append(None)

        idx_year = field_names.index("year")
        idx_qtr = field_names.index("quarter")
        idx_reg = field_names.index("region")
        idx_lcjb = field_names.index("lcjb_area")
        idx_rdos = field_names.index("rdos")
        idx_off = field_names.index("offence_group")
        idx_val = field_names.index("value")

        # Keep recent 4 quarters + Q3 historical snapshots (2019, 2021, 2023, 2024, 2025, 2026)
        keep_periods = {
            ("2019", "Q3"),
            ("2021", "Q3"),
            ("2023", "Q3"),
            ("2024", "Q3"),
            ("2025", "Q3"),
            ("2025", "Q4"),
            ("2026", "Q1"),
            ("2026", "Q2"),
            ("2026", "Q3"),
        }
        agg_region: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
        agg_lcjb: dict[tuple[str, str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
        agg_off: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
        agg_reg_off: dict[tuple[str, str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])

        rdos_slot = {"1. Receipts": 0, "2. Disposals": 1, "3. Open": 2}
        with zf.open("xl/pivotCache/pivotCacheRecords1.xml") as rec_f:
            for _, elem in etree.iterparse(rec_f, events=("end",), tag="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}r"):
                children = list(elem)
                yr = shared_tables[idx_year][int(children[idx_year].get("v"))]
                qt = shared_tables[idx_qtr][int(children[idx_qtr].get("v"))]
                if (yr, qt) in keep_periods:
                    reg = shared_tables[idx_reg][int(children[idx_reg].get("v"))]
                    lcjb = shared_tables[idx_lcjb][int(children[idx_lcjb].get("v"))]
                    rdos_lbl = shared_tables[idx_rdos][int(children[idx_rdos].get("v"))]
                    off = shared_tables[idx_off][int(children[idx_off].get("v"))]
                    v_el = children[idx_val]
                    val = int(round(float(v_el.get("v", "0")))) if v_el.get("v") is not None else 0
                    slot = rdos_slot.get(rdos_lbl)
                    if slot is not None:
                        if off == "00: All offences":
                            agg_region[(yr, qt, reg)][slot] += val
                            agg_lcjb[(yr, qt, reg, lcjb)][slot] += val
                        else:
                            agg_off[(yr, qt, off)][slot] += val
                            if (yr, qt) == ("2026", "Q3"):
                                agg_reg_off[(yr, qt, reg, off)][slot] += val
                elem.clear()

    area_rows: list[dict[str, Any]] = []
    for (yr, qt, reg), vals in sorted(agg_region.items()):
        area_rows.append(
            {
                "year": int(yr),
                "quarter": qt,
                "period": f"{yr}-{qt}",
                "breakdown_type": "hmcts_region",
                "region": reg,
                "lcjb_area": "All LCJB areas",
                "offence_group": "00: All offences",
                "receipts": vals[0],
                "disposals": vals[1],
                "open_cases": vals[2],
            }
        )
    for (yr, qt, reg, lcjb), vals in sorted(agg_lcjb.items()):
        area_rows.append(
            {
                "year": int(yr),
                "quarter": qt,
                "period": f"{yr}-{qt}",
                "breakdown_type": "lcjb_area",
                "region": reg,
                "lcjb_area": lcjb,
                "offence_group": "00: All offences",
                "receipts": vals[0],
                "disposals": vals[1],
                "open_cases": vals[2],
            }
        )
    for (yr, qt, off), vals in sorted(agg_off.items()):
        area_rows.append(
            {
                "year": int(yr),
                "quarter": qt,
                "period": f"{yr}-{qt}",
                "breakdown_type": "offence_group",
                "region": "England and Wales",
                "lcjb_area": "All LCJB areas",
                "offence_group": off,
                "receipts": vals[0],
                "disposals": vals[1],
                "open_cases": vals[2],
            }
        )
    for (yr, qt, reg, off), vals in sorted(agg_reg_off.items()):
        area_rows.append(
            {
                "year": int(yr),
                "quarter": qt,
                "period": f"{yr}-{qt}",
                "breakdown_type": "region_x_offence_group",
                "region": reg,
                "lcjb_area": "All LCJB areas",
                "offence_group": off,
                "receipts": vals[0],
                "disposals": vals[1],
                "open_cases": vals[2],
            }
        )

    # Exact reconciliation check against Table_C1 2026-Q3 open cases (83,055)
    q3_26_reg_open = sum(r["open_cases"] for r in area_rows if r["period"] == "2026-Q3" and r["breakdown_type"] == "hmcts_region")
    assert q3_26_reg_open == 83055, f"MoJ Q3 2026 region open cases sum mismatch: {q3_26_reg_open} != 83055"

    # All-offence totals already include these two nested rows.
    for row in area_rows:
        row["included_in_offence_group"] = (
            "02: Sexual offences" if row["offence_group"].startswith("02: Sexual offences - ") else ""
        )
    area_meta = write_csv(
        OUT_DIR / "moj_court_areas.csv",
        ["year", "quarter", "period", "breakdown_type", "region", "lcjb_area", "offence_group", "receipts", "disposals", "open_cases", "included_in_offence_group"],
        area_rows,
    )
    return {"moj_crown_court_quarterly": q_meta, "moj_court_areas": area_meta}


# =============================================================================
# 3. CPS QUARTERLY DATA SUMMARY & PFA CROSSWALK
# =============================================================================
def parse_cps_area_workbook(xlsx_path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], str]:
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws11 = wb["1.1"]
    ws12 = wb["1.2"]

    def extract_blocks(ws) -> tuple[dict[str, list[Any]], dict[str, list[Any]], str]:
        area_tbl: dict[str, list[Any]] = {}
        pfa_tbl: dict[str, list[Any]] = {}
        mode = ""
        window_lbl = ""
        for row in ws.iter_rows(values_only=True):
            vals = [v for v in row if v is not None]
            if not vals:
                continue
            first = str(vals[0]).strip()
            if "By CPS Area" in first:
                mode = "area"
                m = re.search(r"(Q\d\s+\d{2}-\d{2}\s+to\s+Q\d\s+\d{2}-\d{2})", first)
                if m:
                    window_lbl = m.group(1)
                continue
            if "By Police Force" in first:
                mode = "pfa"
                continue
            if first in ("Area", "Police force area") or first.startswith("England & Wales") or first.startswith("Note"):
                continue
            if len(vals) >= 6 and parse_num(vals[1]) is not None:
                if mode == "area":
                    area_tbl[first] = vals
                elif mode == "pfa":
                    pfa_tbl[first] = vals
        return area_tbl, pfa_tbl, window_lbl

    a11, p11, win = extract_blocks(ws11)
    a12, p12, _ = extract_blocks(ws12)
    wb.close()

    areas: dict[str, dict[str, Any]] = {}
    for nm, r11 in a11.items():
        r12 = a12.get(nm, [])
        areas[nm] = {
            "referrals": parse_num(r11[1]),
            "pre_charge_decisions": parse_num(r11[2]),
            "legal_decisions": parse_num(r11[3]),
            "charged": parse_num(r11[4]),
            "charge_rate_pct": (parse_num(r11[5]) * 100.0) if parse_num(r11[5]) is not None else None,
            "avg_days_referral_to_charge": parse_num(r11[6]) if len(r11) > 6 else None,
            "total_prosecutions": parse_num(r12[1]) if len(r12) > 1 else None,
            "convictions": parse_num(r12[2]) if len(r12) > 2 else None,
            "conviction_rate_pct": (parse_num(r12[3]) * 100.0) if (len(r12) > 3 and parse_num(r12[3]) is not None) else None,
            "non_convictions": parse_num(r12[4]) if len(r12) > 4 else None,
            "non_conviction_rate_pct": (parse_num(r12[5]) * 100.0) if (len(r12) > 5 and parse_num(r12[5]) is not None) else None,
            "avg_days_charge_to_finalisation": parse_num(r12[6]) if len(r12) > 6 else None,
        }

    pfas: dict[str, dict[str, Any]] = {}
    for nm, r11 in p11.items():
        r12 = p12.get(nm, [])
        pfas[nm] = {
            "referrals": parse_num(r11[1]),
            "pre_charge_decisions": parse_num(r11[2]),
            "legal_decisions": parse_num(r11[3]),
            "charged": parse_num(r11[4]),
            "charge_rate_pct": (parse_num(r11[5]) * 100.0) if parse_num(r11[5]) is not None else None,
            "avg_days_referral_to_charge": parse_num(r11[6]) if len(r11) > 6 else None,
            "total_prosecutions": parse_num(r12[1]) if len(r12) > 1 else None,
            "convictions": parse_num(r12[2]) if len(r12) > 2 else None,
            "conviction_rate_pct": (parse_num(r12[3]) * 100.0) if (len(r12) > 3 and parse_num(r12[3]) is not None) else None,
            "non_convictions": parse_num(r12[4]) if len(r12) > 4 else None,
            "non_conviction_rate_pct": (parse_num(r12[5]) * 100.0) if (len(r12) > 5 and parse_num(r12[5]) is not None) else None,
            "avg_days_charge_to_finalisation": parse_num(r12[6]) if len(r12) > 6 else None,
        }
    return areas, pfas, win


def build_cps(paths: dict[str, Path], canon_forces: set[str]) -> dict[str, Any]:
    # 1. Extract live Crown Court caseload (carried forward = Table 2 of sheet 1.3) by CPS Area across 87 months (19-04..26-06)
    wb_cl = openpyxl.load_workbook(paths["cps_caseload_q1_26_27"], read_only=True, data_only=True)
    ws_cl = wb_cl["1.3"]
    in_live = False
    cl_months: list[str] = []
    # Map (cps_area, 'YY-MM') -> live_caseload
    live_cc: dict[tuple[str, str], int] = {}
    for row in ws_cl.iter_rows(values_only=True):
        c1 = row[1] if len(row) > 1 else None
        s1 = str(c1).strip() if c1 is not None else ""
        if "Table 2" in s1 and "carried forward" in s1.lower():
            in_live = True
            continue
        if in_live and ("table 3" in s1.lower() or "finalised" in s1.lower() or (s1 == "CPS Area" and cl_months)):
            break
        if not in_live:
            continue
        if s1 == "CPS Area":
            cl_months = [str(x).strip() for x in row[2:] if x is not None and re.match(r"^\d{2}-\d{2}$", str(x).strip())]
            continue
        if s1 and cl_months and parse_num(row[2]) is not None:
            area_nm = "TOTAL" if s1 == "National" else s1
            for idx, ym in enumerate(cl_months):
                v = parse_num(row[2 + idx])
                if v is not None:
                    live_cc[(area_nm, ym)] = int(round(v))
    wb_cl.close()

    # Check exact Q1 26-27 (26-06) Crown Court live caseload == 92,571
    assert live_cc.get(("TOTAL", "26-06")) == 92571, f"CPS live CC caseload mismatch: {live_cc.get(('TOTAL', '26-06'))}"

    # 2. Extract exact national single-quarter prosecution & victim attrition metrics (25/26-Q2..26/27-Q1)
    wb_pr = openpyxl.load_workbook(paths["cps_prosecution_q1_26_27"], read_only=True, data_only=True)
    ws_31a = wb_pr["3.1a"]
    nat_q_headers: list[str] = []
    nat_q_metrics: dict[str, dict[str, float]] = defaultdict(dict)
    in_t1 = True
    for row in ws_31a.iter_rows(values_only=True):
        vals = [v for v in row if v is not None]
        if not vals:
            continue
        lbl = str(vals[0]).strip()
        if "Table 2:" in lbl:
            in_t1 = False
            break
        if lbl == "Quarter" and in_t1:
            nat_q_headers = [str(x).strip() for x in vals[1:5]]
            continue
        if nat_q_headers and in_t1 and len(vals) >= 5:
            for i, qh in enumerate(nat_q_headers):
                v = parse_num(vals[1 + i])
                if v is not None:
                    nat_q_metrics[qh][lbl] = v
    wb_pr.close()

    wb_pc = openpyxl.load_workbook(paths["cps_precharge_q1_26_27"], read_only=True, data_only=True)
    ws_pc11 = wb_pc["1.1"]
    pc_q_headers: list[str] = []
    for row in ws_pc11.iter_rows(values_only=True):
        vals = [v for v in row if v is not None]
        if not vals:
            continue
        lbl = str(vals[0]).strip()
        if lbl == "Quarter":
            pc_q_headers = [str(x).strip() for x in vals[1:5]]
            continue
        if lbl == "Pre-charge receipts" and pc_q_headers:
            for i, qh in enumerate(pc_q_headers):
                v = parse_num(vals[1 + i])
                if v is not None:
                    nat_q_metrics[qh]["Pre-charge receipts"] = v
            break
    wb_pc.close()

    # 3. Parse all 6 historical CPS Area-Level quarterly releases (Q4 24-25 through Q1 26-27)
    cps_releases = [
        ("cps_area_q4_24_25", "2024/25-Q4", "25-03"),
        ("cps_area_q1_25_26", "2025/26-Q1", "25-06"),
        ("cps_area_q2_25_26", "2025/26-Q2", "25-09"),
        ("cps_area_q3_25_26", "2025/26-Q3", "25-12"),
        ("cps_area_q4_25_26", "2025/26-Q4", "26-03"),
        ("cps_area_q1_26_27", "2026/27-Q1", "26-06"),
    ]
    area_rows: list[dict[str, Any]] = []
    latest_pfas: dict[str, dict[str, Any]] = {}
    latest_window = ""

    # First add quarter-end live Crown Court caseload history (2019/20-Q1..2024/25-Q3) for long-run trend
    quarter_end_months = [
        ("2019/20-Q1", "19-06"), ("2019/20-Q2", "19-09"), ("2019/20-Q3", "19-12"), ("2019/20-Q4", "20-03"),
        ("2020/21-Q1", "20-06"), ("2020/21-Q2", "20-09"), ("2020/21-Q3", "20-12"), ("2020/21-Q4", "21-03"),
        ("2021/22-Q1", "21-06"), ("2021/22-Q2", "21-09"), ("2021/22-Q3", "21-12"), ("2021/22-Q4", "22-03"),
        ("2022/23-Q1", "22-06"), ("2022/23-Q2", "22-09"), ("2022/23-Q3", "22-12"), ("2022/23-Q4", "23-03"),
        ("2023/24-Q1", "23-06"), ("2023/24-Q2", "23-09"), ("2023/24-Q3", "23-12"), ("2023/24-Q4", "24-03"),
        ("2024/25-Q1", "24-06"), ("2024/25-Q2", "24-09"), ("2024/25-Q3", "24-12"),
    ]
    all_cl_areas = sorted({a for (a, _) in live_cc.keys()})
    for fq, ym in quarter_end_months:
        for area_nm in all_cl_areas:
            cc_val = live_cc.get((area_nm, ym))
            if cc_val is None:
                continue
            area_rows.append(
                {
                    "cps_quarter": fq,
                    "quarter_end_month": f"20{ym}",
                    "metric_window": "quarter_end_caseload_snapshot",
                    "cps_area": area_nm,
                    "referrals": "",
                    "pre_charge_decisions": "",
                    "legal_decisions": "",
                    "charged": "",
                    "charge_rate_pct": "",
                    "avg_days_referral_to_charge": "",
                    "total_prosecutions": "",
                    "convictions": "",
                    "conviction_rate_pct": "",
                    "non_convictions": "",
                    "non_conviction_rate_pct": "",
                    "victim_attrition_stops": "",
                    "victim_attrition_pct": "",
                    "avg_days_charge_to_finalisation": "",
                    "live_crown_court_caseload": str(cc_val),
                }
            )

    for key, fq, ym in cps_releases:
        areas_d, pfas_d, win = parse_cps_area_workbook(paths[key])
        if key == "cps_area_q1_26_27":
            latest_pfas = pfas_d
            latest_window = win
        for area_nm in sorted(areas_d.keys()):
            d = areas_d[area_nm]
            cc_val = live_cc.get((area_nm, ym))
            area_rows.append(
                {
                    "cps_quarter": fq,
                    "quarter_end_month": f"20{ym}",
                    "metric_window": f"rolling_4q ({win})",
                    "cps_area": area_nm,
                    "referrals": fmt_int(d["referrals"]),
                    "pre_charge_decisions": fmt_int(d["pre_charge_decisions"]),
                    "legal_decisions": fmt_int(d["legal_decisions"]),
                    "charged": fmt_int(d["charged"]),
                    "charge_rate_pct": fmt_float(d["charge_rate_pct"], 2),
                    "avg_days_referral_to_charge": fmt_float(d["avg_days_referral_to_charge"], 1),
                    "total_prosecutions": fmt_int(d["total_prosecutions"]),
                    "convictions": fmt_int(d["convictions"]),
                    "conviction_rate_pct": fmt_float(d["conviction_rate_pct"], 2),
                    "non_convictions": fmt_int(d["non_convictions"]),
                    "non_conviction_rate_pct": fmt_float(d["non_conviction_rate_pct"], 2),
                    "victim_attrition_stops": "",
                    "victim_attrition_pct": "",
                    "avg_days_charge_to_finalisation": fmt_float(d["avg_days_charge_to_finalisation"], 1),
                    "live_crown_court_caseload": str(cc_val) if cc_val is not None else "",
                }
            )

    # Append 4 exact national single-quarter rows (25/26-Q2..26/27-Q1) with victim attrition stops
    qh_to_meta = {
        "25/26-Q2": ("2025/26-Q2", "25-09"),
        "25/26-Q3": ("2025/26-Q3", "25-12"),
        "25/26-Q4": ("2025/26-Q4", "26-03"),
        "26/27-Q1": ("2026/27-Q1", "26-06"),
    }
    for qh, (fq, ym) in qh_to_meta.items():
        m = nat_q_metrics.get(qh, {})
        tot_p = m.get("Total Prosecutions")
        conv = m.get("Convictions")
        vic = m.get("Victim reasons")
        non_c = (tot_p - conv) if (tot_p is not None and conv is not None) else None
        area_rows.append(
            {
                "cps_quarter": fq,
                "quarter_end_month": f"20{ym}",
                "metric_window": "single_quarter_national",
                "cps_area": "TOTAL",
                "referrals": fmt_int(m.get("Pre-charge receipts")),
                "pre_charge_decisions": "",
                "legal_decisions": "",
                "charged": "",
                "charge_rate_pct": "",
                "avg_days_referral_to_charge": "",
                "total_prosecutions": fmt_int(tot_p),
                "convictions": fmt_int(conv),
                "conviction_rate_pct": fmt_float((conv / tot_p) * 100.0 if (tot_p and conv is not None) else None, 2),
                "non_convictions": fmt_int(non_c),
                "non_conviction_rate_pct": fmt_float((non_c / tot_p) * 100.0 if (tot_p and non_c is not None) else None, 2),
                "victim_attrition_stops": fmt_int(vic),
                "victim_attrition_pct": fmt_float((vic / tot_p) * 100.0 if (tot_p and vic is not None) else None, 2),
                "avg_days_charge_to_finalisation": "",
                "live_crown_court_caseload": str(live_cc.get(("TOTAL", ym), "")),
            }
        )

    area_meta = write_csv(
        OUT_DIR / "cps_area_quarterly.csv",
        list(area_rows[0].keys()),
        area_rows,
    )

    # 4. Latest PFA-level CPS table (43 territorial forces + BTP)
    pfa_rows: list[dict[str, Any]] = []
    seen_ew43: set[str] = set()
    for raw_nm, d in sorted(latest_pfas.items()):
        if raw_nm.upper() == "TOTAL":
            continue
        force = norm_force(raw_nm)
        is_ew43 = force in canon_forces
        if is_ew43:
            seen_ew43.add(force)
            cps_area = PFA_TO_CPS_AREA[force]["cps_area"]
        else:
            cps_area = "National / Cross-Area"
        pfa_rows.append(
            {
                "rolling_period": latest_window or "Q2 25-26 to Q1 26-27",
                "force": force,
                "cps_source_force_name": raw_nm,
                "is_territorial_ew43": "true" if is_ew43 else "false",
                "cps_area": cps_area,
                "referrals": fmt_int(d["referrals"]),
                "pre_charge_decisions": fmt_int(d["pre_charge_decisions"]),
                "legal_decisions": fmt_int(d["legal_decisions"]),
                "charged": fmt_int(d["charged"]),
                "charge_rate_pct": fmt_float(d["charge_rate_pct"], 2),
                "avg_days_referral_to_charge": fmt_float(d["avg_days_referral_to_charge"], 1),
                "total_prosecutions": fmt_int(d["total_prosecutions"]),
                "convictions": fmt_int(d["convictions"]),
                "conviction_rate_pct": fmt_float(d["conviction_rate_pct"], 2),
                "non_convictions": fmt_int(d["non_convictions"]),
                "non_conviction_rate_pct": fmt_float(d["non_conviction_rate_pct"], 2),
                "avg_days_charge_to_finalisation": fmt_float(d["avg_days_charge_to_finalisation"], 1),
            }
        )
    assert seen_ew43 == canon_forces, f"CPS PFA mismatch: {seen_ew43 ^ canon_forces}"
    pfa_meta = write_csv(OUT_DIR / "cps_pfa_latest.csv", list(pfa_rows[0].keys()), pfa_rows)

    # 5. Geographic 43 E&W PFA <-> 14 CPS Area JSON crosswalk
    rev_map: dict[str, list[str]] = defaultdict(list)
    for f, info in sorted(PFA_TO_CPS_AREA.items()):
        for ca in info["cps_areas"]:
            rev_map[ca].append(f)
    map_payload = {
        "schema_version": "1.0.0",
        "jurisdiction": "England & Wales",
        "territorial_forces_count": len(PFA_TO_CPS_AREA),
        "cps_areas_count": len(rev_map),
        "source_verification": "Observatory geographic crosswalk using the force and area labels in CPS Q1 2026-27 Table 1.1. It cannot allocate individual referrals to CPS Areas.",
        "unit_boundary_warning": (
            "Metropolitan Police spans BOTH CPS London North and CPS London South. "
            "CPS Area totals include cross-boundary and specialist casework and can be higher or lower "
            "than the sum of territorial force referrals. Keep Area and force statistics separate."
        ),
        "pfa_to_cps_area": {k: PFA_TO_CPS_AREA[k] for k in sorted(PFA_TO_CPS_AREA)},
        "cps_area_to_pfas": {k: sorted(v) for k, v in sorted(rev_map.items())},
    }
    map_path = OUT_DIR / "pfa_to_cps_area_map.json"
    map_path.write_text(json.dumps(map_payload, indent=2), encoding="utf-8")
    map_meta = {
        "path": str(map_path.relative_to(BASE_DIR)),
        "bytes": map_path.stat().st_size,
        "sha256": sha256_file(map_path),
        "territorial_forces_count": len(PFA_TO_CPS_AREA),
        "cps_areas_count": len(rev_map),
    }
    return {"cps_area_quarterly": area_meta, "cps_pfa_latest": pfa_meta, "pfa_to_cps_area_map": map_meta}


# =============================================================================
# 4. HOME OFFICE ASSET RECOVERY (POCA, FY 2020-21..2025-26)
# =============================================================================
def build_poca(ods_path: Path) -> dict[str, Any]:
    sh = read_ods_sheets(ods_path, {"1", "2", "3", "4", "5", "12"})
    fys = ["2020-21", "2021-22", "2022-23", "2023-24", "2024-25", "2025-26"]
    non_add_warn = (
        "NEVER sum assets_denied_frozen with orders_imposed or cash_recovered: "
        "these are sequential pipeline stages, NOT additive recovery totals."
    )

    rows: list[dict[str, Any]] = []

    def add_pipe(fy: str, juris: str, stage: str, metric: str, gbp_m: float | None, vol: float | None, tbl: str):
        if gbp_m is None:
            return
        rows.append(
            {
                "record_type": "national_pipeline",
                "financial_year": fy,
                "jurisdiction": juris,
                "agency": "All POCA Agencies",
                "sector": "National Total",
                "pipeline_stage": stage,
                "metric": metric,
                "value_gbp_millions": fmt_float(gbp_m, 4),
                "volume_orders": fmt_int(vol),
                "source_table": tbl,
                "non_additive_warning": non_add_warn,
            }
        )

    # Table 1: Total cash recovered (nominal & real)
    for r in sh["1"]:
        if r and str(r[0]).strip() in fys:
            fy = str(r[0]).strip()
            add_pipe(fy, "England, Wales and Northern Ireland", "cash_recovered", "total_proceeds_recovered_nominal", parse_num(r[1]), None, "Table 1")
            add_pipe(fy, "England, Wales and Northern Ireland", "cash_recovered", "total_proceeds_recovered_real_2025_26_prices", parse_num(r[2]), None, "Table 1")

    # Table 2: Restraint orders, Confiscation impositions, Confiscation receipts, Victim compensation
    restraint_by_fy: dict[tuple[str, str], float] = {}
    for r in sh["2"]:
        if len(r) >= 8 and str(r[1]).strip() in fys:
            jur = str(r[0]).strip().replace("England and Wales and Northern Ireland", "England, Wales and Northern Ireland")
            fy = str(r[1]).strip()
            rest = parse_num(r[2])
            if rest is not None:
                restraint_by_fy[(jur, fy)] = rest
            add_pipe(fy, jur, "assets_denied_frozen", "restraint_orders_granted", rest, parse_num(r[3]), "Table 2")
            add_pipe(fy, jur, "orders_imposed", "confiscation_orders_imposed", parse_num(r[4]), parse_num(r[5]), "Table 2")
            add_pipe(fy, jur, "cash_recovered", "confiscation_order_receipts", parse_num(r[6]), None, "Table 2")
            add_pipe(fy, jur, "redistribution", "victim_compensation_paid", parse_num(r[7]), None, "Table 2")

    # Table 3: Seizures/freezes (Cash, AFOs, Listed assets) + derived total assets denied (restraint + seizures)
    for r in sh["3"]:
        if len(r) >= 9 and str(r[1]).strip() in fys:
            jur = str(r[0]).strip().replace("England and Wales and Northern Ireland", "England, Wales and Northern Ireland")
            fy = str(r[1]).strip()
            seiz_tot = parse_num(r[2])
            add_pipe(fy, jur, "assets_denied_frozen", "forfeiture_seizures_and_afo_freezes_total", seiz_tot, parse_num(r[3]), "Table 3")
            add_pipe(fy, jur, "assets_denied_frozen", "cash_seizures", parse_num(r[4]), parse_num(r[5]), "Table 3")
            add_pipe(fy, jur, "assets_denied_frozen", "account_freezing_orders_frozen", parse_num(r[6]), parse_num(r[7]), "Table 3")
            add_pipe(fy, jur, "assets_denied_frozen", "listed_asset_seizures", parse_num(r[8]), parse_num(r[9]) if len(r) > 9 else None, "Table 3")
            if seiz_tot is not None and (jur, fy) in restraint_by_fy:
                add_pipe(fy, jur, "assets_denied_frozen", "total_assets_denied_restraint_plus_seizures", restraint_by_fy[(jur, fy)] + seiz_tot, None, "Tables 2+3")

    # Table 4: Forfeiture receipts
    for r in sh["4"]:
        if len(r) >= 9 and str(r[1]).strip() in fys:
            jur = str(r[0]).strip().replace("England and Wales and Northern Ireland", "England, Wales and Northern Ireland")
            fy = str(r[1]).strip()
            add_pipe(fy, jur, "cash_recovered", "forfeiture_order_receipts_total", parse_num(r[2]), parse_num(r[3]), "Table 4")
            add_pipe(fy, jur, "cash_recovered", "cash_forfeiture_receipts", parse_num(r[4]), parse_num(r[5]), "Table 4")
            add_pipe(fy, jur, "cash_recovered", "bank_afo_forfeiture_receipts", parse_num(r[6]), parse_num(r[7]), "Table 4")
            add_pipe(fy, jur, "cash_recovered", "listed_asset_forfeiture_receipts", parse_num(r[8]), parse_num(r[9]) if len(r) > 9 else None, "Table 4")

    # Table 5: Civil recovery orders & UWOs / civil freezes
    for r in sh["5"]:
        if len(r) >= 7 and str(r[0]).strip() in fys:
            fy = str(r[0]).strip()
            add_pipe(fy, "England, Wales and Northern Ireland", "assets_denied_frozen", "unexplained_wealth_orders_investigated", parse_num(r[1]), None, "Table 5")
            add_pipe(fy, "England, Wales and Northern Ireland", "assets_denied_frozen", "civil_interim_freezing_orders", parse_num(r[3]), parse_num(r[2]), "Table 5")
            add_pipe(fy, "England, Wales and Northern Ireland", "assets_denied_frozen", "civil_property_freezing_orders", parse_num(r[5]), parse_num(r[4]), "Table 5")
            add_pipe(fy, "England, Wales and Northern Ireland", "cash_recovered", "civil_recovery_order_receipts", parse_num(r[6]), None, "Table 5")

    # Table 12a: ARIS distributions (nominal GBP -> GBP millions) for Total + Police forces + major national agencies
    header_found = False
    for r in sh["12"]:
        if not r:
            continue
        if str(r[0]).strip() == "Agency":
            header_found = True
            continue
        if not header_found or len(r) < 8:
            continue
        ag = str(r[0]).strip()
        sec = str(r[1]).strip()
        # Keep Total, Local Police (43 E&W forces + BTP + PSNI), Regional Police (ROCUs),
        # Local Authority subtotal, and key Departments/Agencies
        keep = (
            ag == "Total ARIS Allocations"
            or sec in ("Total", "Local Police", "Regional Police")
            or ag in (
                "Local Authority",
                "Departments, agencies and public bodies",
                "Crown Prosecution Service (CPS)",
                "HM Revenue & Customs (HMRC)",
                "Serious Fraud Office (SFO)",
                "Home Office",
                "Financial Conduct Authority (FCA)",
                "National Crime Agency (NCA)",
            )
        )
        if not keep:
            continue
        for idx, fy in enumerate(fys):
            gbp = parse_num(r[2 + idx])
            if gbp is None:
                continue
            stage = "redistribution"
            if ag == "Total ARIS Allocations":
                add_pipe(fy, "England, Wales and Northern Ireland", stage, "aris_allocations_total", gbp / 1_000_000.0, None, "Table 12a")
            else:
                rows.append(
                    {
                        "record_type": "aris_agency",
                        "financial_year": fy,
                        "jurisdiction": "England, Wales and Northern Ireland",
                        "agency": norm_force(ag) if (sec == "Local Police" and ag != "Local Police") else ag,
                        "sector": sec,
                        "pipeline_stage": stage,
                        "metric": "aris_allocation_received",
                        "value_gbp_millions": fmt_float(gbp / 1_000_000.0, 4),
                        "volume_orders": "",
                        "source_table": "Table 12a",
                        "non_additive_warning": non_add_warn,
                    }
                )

    return {"poca_asset_recovery": write_csv(OUT_DIR / "poca_asset_recovery.csv", list(rows[0].keys()), rows)}


# =============================================================================
# 5. HOME OFFICE IMMIGRATION RETURNS / FNO AGGREGATE SERIES
# =============================================================================
def build_fno_returns(summary_ods: Path, datasets_xlsx: Path) -> dict[str, Any]:
    missing_denom_note = (
        "Home Office publishes completed FNO returns (enforced, voluntary/ERS/FRS, and port — deportations are a subset) "
        "with NO legally eligible FNO cohort denominator. Never divide annual returns by point-in-time prison stock "
        "or infer demographic criminality from aggregate returns counts."
    )

    # 1. Quarterly aggregate UK all-returns by type (Data_Ret_D01) & quarterly aggregate FNO returns (Data_Ret_D03)
    # STRICTLY aggregate across all nationalities — ZERO nationality rows emitted!
    wb = openpyxl.load_workbook(datasets_xlsx, read_only=True, data_only=True)
    uk_by_q: dict[str, dict[str, int]] = defaultdict(lambda: {"enforced": 0, "voluntary": 0, "port": 0})
    ws_d01 = wb["Data_Ret_D01"]
    for i, r in enumerate(ws_d01.iter_rows(values_only=True)):
        if i < 2 or not r[1]:
            continue
        q = str(r[1]).strip()
        yr = int(r[0]) if r[0] is not None else 0
        if yr < 2010:
            continue
        rtype = str(r[4] or "").strip().lower()
        n = int(r[9]) if r[9] is not None else 0
        if "enforced" in rtype:
            uk_by_q[q]["enforced"] += n
        elif "voluntary" in rtype:
            uk_by_q[q]["voluntary"] += n
        elif "port" in rtype or "refused" in rtype:
            uk_by_q[q]["port"] += n

    fno_by_q: dict[str, int] = defaultdict(int)
    ws_d03 = wb["Data_Ret_D03"]
    for i, r in enumerate(ws_d03.iter_rows(values_only=True)):
        if i < 2 or not r[1]:
            continue
        q = str(r[1]).strip()
        n = int(r[5]) if r[5] is not None else 0
        fno_by_q[q] += n
    wb.close()

    # Exact YE Sep 2026 verification (2025 Q4..2026 Q3 == 5,995)
    ye_sep26_fno = sum(fno_by_q.get(q, 0) for q in ("2025 Q4", "2026 Q1", "2026 Q2", "2026 Q3"))
    assert ye_sep26_fno == 5995, f"FNO YE Sep 2026 mismatch: {ye_sep26_fno} != 5995"

    rows: list[dict[str, Any]] = []
    for q in sorted(fno_by_q.keys()):
        yr_str, q_str = q.split()
        uk = uk_by_q.get(q, {"enforced": 0, "voluntary": 0, "port": 0})
        rows.append(
            {
                "table_section": "quarterly_aggregate",
                "period": f"{yr_str}-{q_str}",
                "year": yr_str,
                "quarter": q_str,
                "offence_group": "All offences (aggregate)",
                "sentence_length_band": "All sentences (aggregate)",
                "fno_returns_count": str(fno_by_q[q]),
                "uk_all_enforced_returns": str(uk["enforced"]),
                "uk_all_voluntary_returns": str(uk["voluntary"]),
                "uk_all_port_returns": str(uk["port"]),
                "source_table": "Ret_D03 + Ret_D01",
                "missing_denominator_note": missing_denom_note,
            }
        )

    # 2. Aggregate offence-group × sentence-length band (Ret_02d, YE June 2026, n=5,962)
    ret_ods = read_ods_sheets(summary_ods, {"Ret_02d"})
    bands: list[str] = []
    off_total_check = 0
    for r in ret_ods["Ret_02d"]:
        if not r:
            continue
        if str(r[0]).strip() == "Offence group":
            bands = [str(x).strip() for x in r[1:]]
            continue
        if bands and len(r) >= len(bands) + 1:
            og = str(r[0]).strip()
            if not og:
                continue
            for idx, bname in enumerate(bands):
                val = parse_num(r[1 + idx])
                if val is None:
                    continue
                if og == "Total" and bname == "Total":
                    off_total_check = int(round(val))
                rows.append(
                    {
                        "table_section": "offence_x_sentence_band",
                        "period": "YE-2026-06",
                        "year": "2026",
                        "quarter": "YE-Jun",
                        "offence_group": og,
                        "sentence_length_band": bname,
                        "fno_returns_count": fmt_int(val),
                        "uk_all_enforced_returns": "",
                        "uk_all_voluntary_returns": "",
                        "uk_all_port_returns": "",
                        "source_table": "Ret_02d",
                        "missing_denominator_note": missing_denom_note,
                    }
                )
    assert off_total_check == 5962, f"Ret_02d total mismatch: {off_total_check} != 5962"

    return {"fno_returns_quarterly": write_csv(OUT_DIR / "fno_returns_quarterly.csv", list(rows[0].keys()), rows)}


# =============================================================================
# 6. HMPPS WEEKLY PRISON CAPACITY + MoJ OMSQ HISTORICAL CUSTODY SPLIT
# =============================================================================
def parse_uk_date_str(raw: str) -> str | None:
    s = " ".join(str(raw).strip().split())
    s = s.replace("Sept ", "Sep ").replace("June ", "Jun ").replace("July ", "Jul ")
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_weekly_hmpps_ods(path: Path) -> list[dict[str, Any]]:
    sh = read_ods_sheets(path, {"Data"})
    rows = sh.get("Data", [])
    records: list[dict[str, Any]] = []
    i = 0
    while i < len(rows):
        row = rows[i]
        joined = " ".join(str(x) for x in row if x != "")
        m_cur = re.search(r"Briefing for\s+\w+\s+(\d{1,2}\s+\w+\s+\d{4})", joined)
        m_prev = re.search(r"(?:Last Week|12 Months Ago):\s*(\d{1,2}\s+\w+\s+\d{4})", joined)
        snap_date: str | None = None
        src_kind = ""
        if m_cur:
            snap_date = parse_uk_date_str(m_cur.group(1))
            src_kind = "weekly_primary"
        elif m_prev:
            snap_date = parse_uk_date_str(m_prev.group(1))
            src_kind = "weekly_comparison"

        if snap_date:
            block: dict[str, list[Any]] = {}
            for j in range(i + 1, min(i + 9, len(rows))):
                r2 = rows[j]
                lbl = " ".join(str(x).strip() for x in r2[:4] if isinstance(x, str) and x.strip()).lower()
                if "population and capacity" in lbl or "last week" in lbl or "12 months ago" in lbl or "definitions" in lbl:
                    break
                nums = [parse_num(x) for x in r2[3:] if parse_num(x) is not None]
                if "population" in lbl and "useable" not in lbl and "operational" not in lbl:
                    block["pop"] = nums
                elif "useable operational capacity" in lbl or "usable operational capacity" in lbl:
                    block["cap"] = nums
                elif "headroom" in lbl:
                    block["head"] = nums
                elif "home detention curfew" in lbl:
                    block["hdc"] = nums

            if "pop" in block and "cap" in block and len(block["pop"]) >= 1 and len(block["cap"]) >= 1:
                tot_pop = block["pop"][0]
                tot_cap = block["cap"][0]
                head = block["head"][0] if block.get("head") else (tot_cap - tot_pop)
                am_pop = block["pop"][1] if len(block["pop"]) > 1 else None
                fem_pop = block["pop"][2] if len(block["pop"]) > 2 else None
                ycs_pop = block["pop"][3] if len(block["pop"]) > 3 else None
                am_cap = block["cap"][1] if len(block["cap"]) > 1 else None
                fem_cap = block["cap"][2] if len(block["cap"]) > 2 else None
                ycs_cap = block["cap"][3] if len(block["cap"]) > 3 else None
                hdc = block["hdc"][0] if block.get("hdc") else None
                records.append(
                    {
                        "snapshot_date": snap_date,
                        "src_kind": src_kind,
                        "total_population": tot_pop,
                        "usable_operational_capacity": tot_cap,
                        "headroom_places": head,
                        "occupancy_pct": (tot_pop / tot_cap * 100.0) if tot_cap else None,
                        "adult_male_population": am_pop,
                        "adult_male_capacity": am_cap,
                        "female_population": fem_pop,
                        "female_capacity": fem_cap,
                        "ycs_population": ycs_pop,
                        "ycs_capacity": ycs_cap,
                        "hdc_caseload": hdc,
                    }
                )
        i += 1
    return records


def build_prison_capacity(omsq_ann: Path, omsq_sep26: Path, wk_atts: list[dict[str, Any]],
                          *, offline: bool = False) -> dict[str, Any]:
    # 1. Fetch & cache all 2026 weekly HMPPS estate ODS files
    wk_dir = CACHE_DIR / "hmpps_weekly"
    wk_dir.mkdir(parents=True, exist_ok=True)
    # The GOV.UK index is mutable. Replay the exact bulletin list recorded at release.
    if len(wk_atts) != 47 or len({a["url"] for a in wk_atts}) != 47:
        raise ValueError("Incomplete HMPPS bulletin manifest")
    weekly_by_date: dict[str, dict[str, Any]] = {}
    for att in wk_atts:
        url = att["url"]
        fname = url.rsplit("/", 1)[-1]
        if not url.startswith("https://assets.publishing.service.gov.uk/media/") or not fname.lower().endswith(".ods"):
            raise ValueError("Unexpected HMPPS bulletin URL")
        dst = wk_dir / fname
        existed = dst.exists() and dst.stat().st_size > 0
        ensure_cached(url, dst, att["sha256"], offline=offline)
        if not existed:
            time.sleep(0.05)
        recs = parse_weekly_hmpps_ods(dst)
        for rec in recs:
            d = rec["snapshot_date"]
            # Prefer primary briefing record over secondary "Last Week / 12 Months Ago" record if same date
            if d not in weekly_by_date or rec["src_kind"] == "weekly_primary":
                weekly_by_date[d] = rec

    # 2. Parse MoJ OMSQ monthly historical series (2015-06-30..2026-09-30) with Remand / Sentenced / Non-criminal split
    monthly_by_date: dict[str, dict[str, float]] = defaultdict(dict)
    for ods_p, sheet_nm in ((omsq_ann, "Table_1_A_1"), (omsq_sep26, "Table_1_Q_1")):
        rows = read_ods_sheets(ods_p, {sheet_nm})[sheet_nm]
        date_cols: list[tuple[int, str]] = []
        for r in rows:
            if len(r) >= 4 and str(r[0]).strip() == "Sex" and str(r[2]).strip() == "Custody type group":
                for c_idx in range(3, len(r)):
                    ds = parse_uk_date_str(str(r[c_idx]))
                    if ds:
                        date_cols.append((c_idx, ds))
                continue
            if date_cols and len(r) >= 4 and str(r[0]).strip() == "Male and female" and str(r[1]).strip() == "All ages":
                ctype = str(r[2]).strip().lower()
                key = None
                if ctype == "all custody types":
                    key = "total"
                elif ctype == "remand":
                    key = "remand"
                elif ctype == "sentenced":
                    key = "sentenced"
                elif "non criminal" in ctype:
                    key = "non_criminal"
                if key:
                    for c_idx, ds in date_cols:
                        if c_idx < len(r):
                            v = parse_num(r[c_idx])
                            if v is not None:
                                monthly_by_date[ds][key] = v

    # 3. Combine into unified clean CSV distinguished by `series_granularity`
    out_rows: list[dict[str, Any]] = []
    for ds in sorted(monthly_by_date.keys()):
        m = monthly_by_date[ds]
        tot = m.get("total")
        rem = m.get("remand")
        out_rows.append(
            {
                "series_granularity": "monthly_omsq_custody_split",
                "snapshot_date": ds,
                "total_population": fmt_int(tot),
                "usable_operational_capacity": "",
                "headroom_places": "",
                "occupancy_pct": "",
                "adult_male_population": "",
                "adult_male_capacity": "",
                "female_population": "",
                "female_capacity": "",
                "ycs_population": "",
                "ycs_capacity": "",
                "hdc_caseload": "",
                "remand_population": fmt_int(rem),
                "remand_share_pct": fmt_float((rem / tot * 100.0) if (tot and rem is not None) else None, 2),
                "sentenced_population": fmt_int(m.get("sentenced")),
                "non_criminal_population": fmt_int(m.get("non_criminal")),
                "source_series": "MoJ OMSQ Prison Population Tables (Table 1.A.1 & 1.Q.1)",
            }
        )
    for ds in sorted(weekly_by_date.keys()):
        w = weekly_by_date[ds]
        out_rows.append(
            {
                "series_granularity": "weekly_hmpps_estate",
                "snapshot_date": ds,
                "total_population": fmt_int(w["total_population"]),
                "usable_operational_capacity": fmt_int(w["usable_operational_capacity"]),
                "headroom_places": fmt_int(w["headroom_places"]),
                "occupancy_pct": fmt_float(w["occupancy_pct"], 2),
                "adult_male_population": fmt_int(w["adult_male_population"]),
                "adult_male_capacity": fmt_int(w["adult_male_capacity"]),
                "female_population": fmt_int(w["female_population"]),
                "female_capacity": fmt_int(w["female_capacity"]),
                "ycs_population": fmt_int(w["ycs_population"]),
                "ycs_capacity": fmt_int(w["ycs_capacity"]),
                "hdc_caseload": fmt_int(w["hdc_caseload"]),
                "remand_population": "",
                "remand_share_pct": "",
                "sentenced_population": "",
                "non_criminal_population": "",
                "source_series": "HMPPS Weekly Prison Population & Capacity Figures 2026",
            }
        )

    # Exact 21 Dec 2026 reconciliation check
    dec21 = weekly_by_date.get("2026-12-21")
    assert dec21 is not None, "Missing HMPPS 2026-12-21 weekly snapshot"
    assert int(round(dec21["total_population"])) == 86160, f"21 Dec 2026 pop mismatch: {dec21['total_population']}"
    assert int(round(dec21["usable_operational_capacity"])) == 89086, f"21 Dec 2026 cap mismatch: {dec21['usable_operational_capacity']}"
    assert int(round(dec21["headroom_places"])) == 2926, f"21 Dec 2026 headroom mismatch: {dec21['headroom_places']}"
    assert int(round(dec21["hdc_caseload"])) == 1979, f"21 Dec 2026 HDC mismatch: {dec21['hdc_caseload']}"

    csv_meta = write_csv(OUT_DIR / "hmpps_prison_capacity.csv", list(out_rows[0].keys()), out_rows)
    csv_meta["weekly_bulletins_ingested"] = len(wk_atts)
    csv_meta["weekly_snapshots_total"] = len(weekly_by_date)
    csv_meta["monthly_omsq_snapshots_total"] = len(monthly_by_date)
    return csv_meta


# =============================================================================
# MAIN ORCHESTRATION
# =============================================================================
def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    parser = argparse.ArgumentParser(description="Replay the pinned v0.9 justice release.")
    parser.add_argument("--offline", action="store_true", help="Require cached copies of all 64 verified inputs.")
    args = parser.parse_args()
    # The versioned manifest doubles as the source lock. Its HTTP observations
    # and release timestamp describe the original acquisition, not this replay.
    manifest_path = OUT_DIR / "justice_manifest.json"
    lock = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_inputs = lock["raw_sources"]
    weekly = raw_inputs["hmpps_weekly_estate_2026"]
    canon_forces = set(load_canonical_forces())
    paths: dict[str, Path] = {}
    raw_manifest: dict[str, Any] = {}
    for key, spec in SOURCES.items():
        dst = CACHE_DIR / spec["filename"]
        pinned = raw_inputs[key]
        if pinned["download_url"] != spec["url"] or pinned["cache_filename"] != spec["filename"]:
            raise ValueError(f"Source metadata changed for {key}")
        p = ensure_cached(spec["url"], dst, pinned["sha256"], offline=args.offline)
        paths[key] = p
        raw_manifest[key] = {
            "landing_url": spec["landing_url"],
            "download_url": spec["url"],
            "http_verified_status": pinned["http_verified_status"],
            "release_date": spec["release_date"],
            **({"updated_date": spec["updated_date"]} if "updated_date" in spec else {}),
            "period": spec["period"],
            "licence": spec["licence"],
            "cache_filename": spec["filename"],
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        }
        print(f"  [raw] {key}: {p.name} ({p.stat().st_size:,} B, SHA-256 verified)")

    print("1/6 Building ONS Crime Severity Score (CSS)...")
    css_out = build_ons_css(paths["ons_css_datatool"], canon_forces)
    print(f"    -> pfa={css_out['ons_css_pfa']['rows']:,}, csp={css_out['ons_css_csp']['rows']:,}, weights={css_out['ons_css_weights']['rows']:,}")

    print("2/6 Building MoJ Criminal Court Statistics Quarterly (CCSQ Q3 2026)...")
    moj_out = build_moj_ccsq(paths["moj_ccsq_tables"], paths["moj_cc_rdos_tool"])
    print(f"    -> quarterly={moj_out['moj_crown_court_quarterly']['rows']:,}, areas={moj_out['moj_court_areas']['rows']:,}")

    print("3/6 Building CPS Quarterly Data Summary & 43-Force Crosswalk...")
    cps_out = build_cps(paths, canon_forces)
    print(f"    -> area_q={cps_out['cps_area_quarterly']['rows']:,}, pfa_latest={cps_out['cps_pfa_latest']['rows']:,}, map=43->14")

    print("4/6 Building Home Office Asset Recovery (POCA FY 2020-21..2025-26)...")
    poca_out = build_poca(paths["ho_poca_tables"])
    print(f"    -> poca={poca_out['poca_asset_recovery']['rows']:,}")

    print("5/6 Building Home Office Immigration Returns / FNO Aggregate Series...")
    fno_out = build_fno_returns(paths["ho_returns_summary"], paths["ho_returns_datasets"])
    print(f"    -> fno={fno_out['fno_returns_quarterly']['rows']:,}")

    print("6/6 Building HMPPS Weekly Prison Capacity (47 bulletins) + MoJ OMSQ Custody Split...")
    prison_out = build_prison_capacity(paths["moj_omsq_prison_annual_2026"], paths["moj_omsq_prison_sep2026"],
                                      weekly["sample_bulletins"], offline=args.offline)
    print(f"    -> prison_capacity={prison_out['rows']:,} ({prison_out['weekly_snapshots_total']} weekly + {prison_out['monthly_omsq_snapshots_total']} monthly)")

    raw_manifest["hmpps_weekly_estate_2026"] = weekly

    manifest = {
        "schema_version": "1.0.0",
        "generated_at_utc": lock["generated_at_utc"],
        "provenance": "All raw input links and hashes were checked against publisher downloads when this release was assembled. Historical HTTP statuses and the release timestamp remain fixed on replay. The sample_bulletins field lists all 47 bulletins in source order.",
        "pipeline_script": "pipeline/ingest_justice_observatory.py",
        "observatory": "UK Crime & Justice Open Observatory (v0.9.0)",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
        "global_unit_boundary_warning": (
            "CRITICAL STATISTICAL BOUNDARY: Police-recorded offences (Home Office / ONS CSS), "
            "CPS suspect pre-charge decisions & defendant prosecutions (CPS MI), Crown Court cases & completed defendants (MoJ CCSQ), "
            "point-in-time prison stock (HMPPS/OMSQ), completed immigration returns (Home Office), and sequential POCA stages "
            "(assets denied vs orders imposed vs cash recovered) use DIFFERENT statistical units, timeframes, and denominators. "
            "NEVER divide court convictions by police-recorded offences, NEVER divide annual FNO returns by prison stock, "
            "and NEVER add POCA freezes/restraints to POCA cash recovered."
        ),
        "datasets": {
            "ons_crime_severity_score": {
                "jurisdiction": "England & Wales (43 territorial PFAs + Regions + CSPs)",
                "comparability_tag": "exact_within_ew",
                "statistical_unit": "Sentence-weighted police-recorded offences per resident population (ONS CSS experimental statistics)",
                "denominator": "ONS mid-year resident population estimates (NOTE: distorts City of London due to tiny ~10k resident base vs high daytime workforce)",
                "unit_boundary_warning": "ONS CSS weights offences by mean custodial sentence length/fine equivalents. Exclude City of London from raw per-capita rankings; note GMP iOPS recording disruption in 2019-20/2020-21 and Humberside outcomes QA caveat.",
                "outputs": css_out,
            },
            "moj_crown_court_ccsq": {
                "jurisdiction": "England & Wales",
                "comparability_tag": "incompatible_with_recorded_offences",
                "statistical_unit": "Crown Court cases (receipts/disposals/open stock in C1/O1/RDOS), scheduled trials (C2), and completed defendants (T4)",
                "denominator": "Open Crown Court caseload stock (cases); scheduled trials excluding vacated (trial effectiveness %); valid completed defendants (timeliness median/mean days)",
                "unit_boundary_warning": "Crown Court open cases are a point-in-time stock; receipts/disposals are quarterly flows; timeliness counts completed defendants (not offences). Never divide court disposals by Home Office recorded crime.",
                "outputs": moj_out,
            },
            "cps_quarterly_data_summary": {
                "jurisdiction": "England & Wales (14 CPS Areas + Central Casework Divisions; 43 territorial PFAs + BTP)",
                "comparability_tag": "incompatible_with_recorded_offences",
                "statistical_unit": "CPS suspect pre-charge decisions & finalised defendant prosecutions (CPS management information)",
                "denominator": "CPS legal charging decisions (charge rate %); completed CPS prosecutions (conviction rate % and victim-related stops as a share of completions)",
                "unit_boundary_warning": "CPS conviction rate (~81.2%) applies ONLY to completed CPS prosecutions, NOT all police-recorded offences. Metropolitan Police spans BOTH CPS London North and London South.",
                "outputs": cps_out,
            },
            "home_office_poca_asset_recovery": {
                "jurisdiction": "England, Wales and Northern Ireland (excludes Scotland)",
                "comparability_tag": "exact_within_ew_ni_non_additive_stages",
                "statistical_unit": "GBP millions (nominal & real) and order counts across sequential POCA 2002 stages (JARD & NCA)",
                "denominator": "England, Wales & Northern Ireland agency returns; ARIS allocations reflect statutory revenue-sharing formula",
                "unit_boundary_warning": "NEVER add Assets Denied/Frozen (£1,053.4m in FY25-26) to Cash Recovered (£345.3m) or Confiscation Orders Imposed (£367.3m). Receipts include multi-year collections on prior orders. Table 1 note 3 identifies 2025-26 prices, yet the published 2025-26 real and nominal amounts differ. Both source amounts are preserved. Use nominal amounts for reconciliation.",
                "outputs": poca_out,
            },
            "home_office_fno_returns": {
                "jurisdiction": "UK-wide",
                "comparability_tag": "incompatible_missing_eligible_denominator",
                "statistical_unit": "Completed immigration returns events (aggregate counts ONLY; zero PII, zero nationality profiling)",
                "denominator": "The source tables do not provide a legally eligible deportation cohort denominator",
                "unit_boundary_warning": "Deportations are a subset of FNO returns (which include enforced, voluntary/ERS/FRS, and port returns). Home Office does NOT publish an enforced/voluntary split inside Ret_D03; UK-wide enforced/voluntary/port totals come from Ret_D01. Never divide annual returns by prison stock or infer demographic criminality.",
                "outputs": fno_out,
            },
            "hmpps_prison_capacity_and_omsq": {
                "jurisdiction": "England & Wales custody estate (excludes Scotland & Northern Ireland)",
                "comparability_tag": "exact_within_ew_stock",
                "statistical_unit": "Point-in-time prisoners held & usable operational capacity places (stock)",
                "denominator": "Usable Operational Capacity = sum of establishment operational capacities minus HMPPS Operating Margin (1,490 overall / 1,310 adult male as of Dec 2026)",
                "unit_boundary_warning": "Prison population is a point-in-time stock, not an annual flow. Weekly HMPPS operational capacity rows and monthly MoJ OMSQ custody-type rows (remand/sentenced/non-criminal) are separated via `series_granularity`.",
                "outputs": {"hmpps_prison_capacity": prison_out},
            },
        },
        "raw_sources": raw_manifest,
    }

    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nWrote {manifest_path} ({manifest_path.stat().st_size:,} B). ALL 6 JUSTICE DATASETS BUILT & RECONCILED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
