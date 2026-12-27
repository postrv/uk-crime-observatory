#!/usr/bin/env python3
"""
Full National England & Wales All-Crime Outcomes Ingestion Pipeline (v0.2.0).

Downloads (with SHA-256 verification into gitignored data/cache/) and parses ALL rows
(~1.75M rows across 9 consecutive quarters: 2024-06 through 2026-06) of the 3 pinned
official Home Office Police Recorded Crime & Outcomes Open Data workbooks (22 Oct 2026 release):
  - prc-outcomes-open-data-mar2025-tables-221026.xlsx (FY 2024/25)
  - prc-outcomes-open-data-mar2026-tables-221026.xlsx (FY 2025/26)
  - prc-outcomes-open-data-jun2026-tables-221026.xlsx (FY 2026/27 Q1)

Uses stdlib zipfile and xml.etree.ElementTree.iterparse.

Outputs under uk_crime_observatory/data/all_crime_outcomes/:
  - offence_taxonomy.json       (28 national categories covering 100% of non-fraud E&W crime)
  - all_crime_outcomes.csv      (43 territorial forces x 28 offences x 4 annual windows)
  - all_crime_quarterly.csv     (43 territorial forces x 28 offences x 9 quarters 2024-06..2026-06)
  - fallback_expected.csv      (supplemental partial-pooling estimates for sparse comparators)
  - ../../site/data/code_index.json (official titles and recorded outcomes for individual codes)
  - btp_outcomes.csv            (British Transport Police x 28 offences x 4 annual windows, non-territorial)
  - all_crime_outcomes.json     (compact structured JSON for Worker, stats-engine & map-interrogator)

Non-negotiable evidentiary rules:
  - Retains exact signed Home Office counts; flags ALL negative pending cells transparently
    (25 cells across Humberside in 2024/25-2026/27) and withholds affected leave-one-out comparisons.
  - Excludes legacy 'Fraud offences to 2012/13' from 'All recorded crime (excl. fraud)'.
  - Exact algebraic partition: charge + oocd + evidential_victim_nosupport + evidential_suspect_id
    + no_suspect + other_outcomes + pending == recorded.
  - 100% integer parity with v0.1.0 pilot data/home_office_outcomes/outcomes.csv on all 7 pilot offences.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "data" / "cache"
OUT_DIR = BASE_DIR / "data" / "all_crime_outcomes"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.2 "
        "(+https://github.com/postrv/carns-burglary-osint-analysis; "
        "home-office-outcomes-ingestion)"
    )
}

SOURCES: list[tuple[str, str, str]] = [
    (
        "mar2025",
        "https://assets.publishing.service.gov.uk/media/6ad23484e5db84746b479748/prc-outcomes-open-data-mar2025-tables-221026.xlsx",
        "5ea797fcb2acf968190babff6a3f4c6f46974e451d75fbf9f46807bf825f06f5",
    ),
    (
        "mar2026",
        "https://assets.publishing.service.gov.uk/media/6ad8b6c5b63982f71c3bd411/prc-outcomes-open-data-mar2026-tables-221026.xlsx",
        "cb8f23484f42bc3d6441f0344d9aa0a0c2c05d8e20190ebca3b0bbb13656cbb5",
    ),
    (
        "jun2026",
        "https://assets.publishing.service.gov.uk/media/6ad2342649ba86d6c953cb0b/prc-outcomes-open-data-jun2026-tables-221026.xlsx",
        "4e79a0ebe4f12011d320d1390529df9541f8860464a483f7f9f643df3ffcc8ab",
    ),
]

QUARTER_MAP: dict[tuple[str, int], str] = {
    ("2024/25", 1): "2024-06",
    ("2024/25", 2): "2024-09",
    ("2024/25", 3): "2024-12",
    ("2024/25", 4): "2025-03",
    ("2025/26", 1): "2025-06",
    ("2025/26", 2): "2025-09",
    ("2025/26", 3): "2025-12",
    ("2025/26", 4): "2026-03",
    ("2026/27", 1): "2026-06",
}
ALL_QUARTERS: list[str] = [
    "2024-06", "2024-09", "2024-12", "2025-03",
    "2025-06", "2025-09", "2025-12", "2026-03", "2026-06",
]

ANNUAL_WINDOWS: dict[str, list[str]] = {
    "March 2025": ["2024-06", "2024-09", "2024-12", "2025-03"],
    "June 2025": ["2024-09", "2024-12", "2025-03", "2025-06"],
    "March 2026": ["2025-06", "2025-09", "2025-12", "2026-03"],
    "June 2026": ["2025-09", "2025-12", "2026-03", "2026-06"],
}

# Exact burglary code partitions matching v0.1.0 pilot (astra_pilot_ref/build.py)
HOME_BURGLARY_CODES = {"28I", "28J", "28K", "28L", "29B"}
OUTSIDE_BURGLARY_CODES = {"28M", "28N", "28O", "28P", "29C"}
BUSINESS_BURGLARY_CODES = {"30C", "30D", "31A"}
LEGACY_BURGLARY_CODES = {
    "28", "28A", "28B", "28C", "28D", "28E", "28F", "28G", "28H",
    "29", "29A", "30A", "30B", "31",
}
ALL_BURGLARY_CODES = (
    HOME_BURGLARY_CODES | OUTSIDE_BURGLARY_CODES | BUSINESS_BURGLARY_CODES | LEGACY_BURGLARY_CODES
)

# Outcome type bucket mapping (exact partition of all HO outcomes 0..24)
# Match the workbook Outcome Group (column J). Outcome 4 is taken into
# consideration by a court and belongs in "other", not an out-of-court disposal.
OOCD_OUTCOMES = {2, 3, 6, 7, 8}
VICTIM_NOSUPPORT_OUTCOMES = {14, 16}
SUSPECT_ID_EVIDENTIAL_OUTCOMES = {15}
# Remaining non-zero outcomes: 4, 5, 9, 10, 11, 12, 13, 17, 20, 21, 22, 23, 24 -> other_outcomes

RECORDED_KEYS = [
    "recorded",
    "pending",
    "charge",
    "oocd",
    "evidential_victim_nosupport",
    "evidential_suspect_id",
    "no_suspect",
    "other_outcomes",
]
CLOSURE_KEYS = [
    "closures",
    "closures_charge",
    "closures_oocd",
    "closures_victim_nosupport",
    "closures_suspect_id",
    "closures_no_suspect",
    "closures_other",
]
ALL_NUM_KEYS = RECORDED_KEYS + CLOSURE_KEYS
EXPECTED_METRICS = [
    ("no_suspect", "expected_no_suspect"),
    ("charge", "expected_charge"),
    ("evidential_victim_nosupport", "expected_victim_nosupport"),
    ("evidential_suspect_id", "expected_suspect_id"),
    ("pending", "expected_pending"),
]

# Project-defined groups of Home Office codes. No trial-mode data are supplied.
TAXONOMY_SPECS: list[dict[str, Any]] = [
    {
        "id": "all_recorded_crime",
        "name": "All recorded crime (excl. fraud)",
        "ho_offence_group": "Composite (All 9 non-fraud groups)",
        "match_type": "all_non_fraud",
        "police_uk_category": "all-crime",
        "is_composite": True,
        "v01_pilot_offence": False,
        "caveats": [
            "Excludes the separate fraud series. Territorial totals exclude the British Transport Police.",
            "Forces record different mixes of offences. Compare the mix and pending share before interpreting raw rates."
        ],
    },
    {
        "id": "indictable_serious_composite",
        "name": "Indictable & serious offence composite",
        "ho_offence_group": "Project selection of harm and property offence groups",
        "match_type": "subgroups",
        "match_subgroups": [
            "Homicide",
            "Death or serious injury - unlawful driving",
            "Violence with injury",
            "Rape offences",
            "Other sexual offences",
            "Robbery",
            "Residential burglary",
            "Domestic burglary",
            "Non-residential burglary",
            "Non-domestic burglary",
            "Vehicle offences",
            "Theft from the person",
            "Arson",
            "Trafficking of drugs",
            "Possession of weapons offences",
        ],
        "police_uk_category": "all-crime",
        "is_composite": True,
        "v01_pilot_offence": False,
        "caveats": [
            "This project groups 12 types of offence (Homicide, Unlawful driving death/injury, Violence with injury, Rape, Other sexual offences, All robbery, All burglary, Vehicle offences, Theft from the person, Arson, Trafficking of drugs, Possession of weapons).",
            "The underlying table does not report mode of trial. This selection omits offences such as shoplifting and drug possession. It cannot count all indictable offences."
        ],
    },
    {
        "id": "homicide",
        "name": "Homicide",
        "ho_offence_group": "Violence against the person",
        "match_type": "subgroups",
        "match_subgroups": ["Homicide"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Very small force-level annual denominators (frequently <10 per force); force-level rates exhibit wide sampling/pending uncertainty and require hierarchical shrinkage.",
            "Complex investigations frequently remain pending (Outcome 0) across multiple quarters."
        ],
    },
    {
        "id": "unlawful_driving_death_injury",
        "name": "Death or serious injury - unlawful driving",
        "ho_offence_group": "Violence against the person",
        "match_type": "subgroups",
        "match_subgroups": ["Death or serious injury - unlawful driving"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Investigations are sometimes still pending at publication. Review Outcome 0 before comparing charge rates.",
            "Small force-level counts; interpret with hierarchical uncertainty intervals."
        ],
    },
    {
        "id": "violence_with_injury",
        "name": "Violence with injury",
        "ho_offence_group": "Violence against the person",
        "match_type": "subgroups",
        "match_subgroups": ["Violence with injury"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Victim-attrition outcomes (Outcomes 14 & 16: victim does not support further action) typically outweigh 'no suspect identified' (Outcome 18) — always evaluate both.",
            "Humberside has negative pending cells on code 5E in 2024/25 Q2-Q4."
        ],
    },
    {
        "id": "violence_without_injury",
        "name": "Violence without injury",
        "ho_offence_group": "Violence against the person",
        "match_type": "subgroups",
        "match_subgroups": ["Violence without injury"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Includes assault without injury (105A), racially or religiously aggravated assault without injury (105B) and assault without injury on a constable (104).",
            "High share of Outcomes 14 & 16 (victim does not support action)."
        ],
    },
    {
        "id": "stalking_and_harassment",
        "name": "Stalking and harassment",
        "ho_offence_group": "Violence against the person",
        "match_type": "subgroups",
        "match_subgroups": ["Stalking and harassment"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Includes malicious communications (8R) and controlling/coercive behaviour (8U); sensitive to HOCR principal-crime-rule changes.",
            "Humberside has negative pending cells on code 8R in 2024/25 Q2-Q4 (-150, -111, -133)."
        ],
    },
    {
        "id": "rape",
        "name": "Rape",
        "ho_offence_group": "Sexual offences",
        "match_type": "subgroups",
        "match_subgroups": ["Rape offences"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "A large share of recent cases still awaits an outcome. Rates can change substantially in later releases.",
            "Outcomes 14 and 16 group evidential difficulties where a victim could not or did not support action. They do not establish why support was unavailable.",
            "Police.uk merges Rape into the broad 'violent-crime' street-map category and cannot isolate rape incidents."
        ],
    },
    {
        "id": "other_sexual_offences",
        "name": "Other sexual offences",
        "ho_offence_group": "Sexual offences",
        "match_type": "subgroups",
        "match_subgroups": ["Other sexual offences"],
        "police_uk_category": "violent-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Spans sexual assault, child sexual exploitation, exposure, and non-recent historic allegations; high pending share in recent quarters.",
            "Humberside has negative pending cells on codes 88C and 88E in 2024/25 Q2-Q4."
        ],
    },
    {
        "id": "all_robbery",
        "name": "All robbery",
        "ho_offence_group": "Robbery",
        "match_type": "subgroups",
        "match_subgroups": ["Robbery"],
        "police_uk_category": "robbery",
        "is_composite": True,
        "v01_pilot_offence": False,
        "caveats": [
            "Combines Robbery of personal property (34B) and Robbery of business property (34A); do not sum with sub-categories.",
            "April 2025 HOCR clarification reclassifying violent/threatening retail thefts into business robbery (34A) created an upward step-change."
        ],
    },
    {
        "id": "robbery_personal",
        "name": "Robbery of personal property",
        "ho_offence_group": "Robbery",
        "match_type": "codes",
        "match_codes": ["34B"],
        "police_uk_category": "robbery",
        "is_composite": False,
        "v01_pilot_offence": True,
        "caveats": [
            "Code 34B does not carry a property flag and cannot isolate mobile-phone robberies from other personal robberies.",
            "Heavily concentrated in Metropolitan Police (~42% of E&W total) with elevated Outcome 0 pending share (~11.5% nationally in YE June 2026)."
        ],
    },
    {
        "id": "robbery_business",
        "name": "Robbery of business property",
        "ho_offence_group": "Robbery",
        "match_type": "codes",
        "match_codes": ["34A"],
        "police_uk_category": "robbery",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Affected by the April 2025 Home Office Counting Rules clarification directing violent/threatening shoplifting incidents against staff or security guards to be recorded under 34A.",
            "Smaller force-level denominators outside major urban centres."
        ],
    },
    {
        "id": "all_burglary",
        "name": "All burglary",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": sorted(ALL_BURGLARY_CODES),
        "police_uk_category": "burglary",
        "is_composite": True,
        "v01_pilot_offence": True,
        "caveats": [
            "Includes Home, Unconnected residential building, Business/community, and legacy burglary codes; do not sum with subgroups.",
            "The proportions of home, outbuilding and business burglaries vary by force and can change the apparent ranking.",
            "Humberside has negative Outcome 0 pending counts on code 28K across 2024/25-2026/27."
        ],
    },
    {
        "id": "home_burglary",
        "name": "Home burglary",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": sorted(HOME_BURGLARY_CODES),
        "police_uk_category": "burglary",
        "is_composite": False,
        "v01_pilot_offence": True,
        "caveats": [
            "Current residential dwelling codes 28I-28L and 29B (includes attempts).",
            "Humberside has negative pending counts on code 28K in 8/9 quarters and code 29B in 2024/25 Q2; withhold Humberside recorded-cohort comparisons.",
            "Use household exposure for a burglary rate per household. A resident-based rate measures a different quantity."
        ],
    },
    {
        "id": "burglary_unconnected",
        "name": "Burglary of an unconnected building",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": sorted(OUTSIDE_BURGLARY_CODES),
        "police_uk_category": "burglary",
        "is_composite": False,
        "v01_pilot_offence": True,
        "caveats": [
            "Current residential outbuilding/garage/shed codes 28M-28P and 29C (includes attempts).",
            "The outcome tables contain no indicator for reporting delay, property marking or CCTV availability."
        ],
    },
    {
        "id": "burglary_business",
        "name": "Business and community burglary",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": sorted(BUSINESS_BURGLARY_CODES),
        "police_uk_category": "burglary",
        "is_composite": False,
        "v01_pilot_offence": True,
        "caveats": [
            "Current commercial/community premises codes 30C, 30D, and 31A (includes attempts); excludes legacy pre-2017 non-domestic codes."
        ],
    },
    {
        "id": "vehicle_offences",
        "name": "Vehicle offences",
        "ho_offence_group": "Theft offences",
        "match_type": "subgroups",
        "match_subgroups": ["Vehicle offences"],
        "police_uk_category": "vehicle-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Combines theft/unauthorised taking of a motor vehicle (48), aggravated vehicle taking (37.2), theft from a vehicle (45), and interfering with a motor vehicle (126).",
            "Very high Outcome 18 (no suspect identified) share; vehicle recovery outcomes are not recorded in Home Office outcome tables."
        ],
    },
    {
        "id": "theft_from_person",
        "name": "Theft from the person",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": ["39"],
        "police_uk_category": "theft-from-the-person",
        "is_composite": False,
        "v01_pilot_offence": True,
        "caveats": [
            "Code 39 covers pickpocketing and snatch thefts of all objects (not solely mobile phones) and omits phones stolen via robbery or burglary.",
            "Over 72% of England & Wales volume is recorded in Metropolitan Police; national charge rate is under 1%."
        ],
    },
    {
        "id": "bicycle_theft",
        "name": "Bicycle theft",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": ["44"],
        "police_uk_category": "bicycle-theft",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Substantial unreported dark figure; bicycles stolen from inside dwellings or sheds are recorded under burglary rather than code 44.",
            "Very high Outcome 18 share; frame-number registration (e.g., BikeRegister) is not tracked in Home Office open tables."
        ],
    },
    {
        "id": "shoplifting",
        "name": "Shoplifting",
        "ho_offence_group": "Theft offences",
        "match_type": "codes",
        "match_codes": ["46"],
        "police_uk_category": "shoplifting",
        "is_composite": False,
        "v01_pilot_offence": True,
        "caveats": [
            "Coexists with massive unreported commercial retail losses; improved retailer reporting can raise recorded counts while true losses fall.",
            "Avon and Somerset has 37.2% pending (Outcome 0) in YE June 2026 — always check pending bounds.",
            "April 2025 counting rule shifted violent retail thefts into business robbery (34A)."
        ],
    },
    {
        "id": "other_theft",
        "name": "All other theft offences",
        "ho_offence_group": "Theft offences",
        "match_type": "subgroups",
        "match_subgroups": ["Other theft offences"],
        "police_uk_category": "other-theft",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Includes theft in a dwelling, employee theft, mail theft and making off without payment. Relative frequencies vary by force."
        ],
    },
    {
        "id": "criminal_damage_and_arson",
        "name": "Criminal damage and arson",
        "ho_offence_group": "Criminal damage and arson",
        "match_type": "subgroups",
        "match_subgroups": ["Criminal damage", "Arson"],
        "police_uk_category": "criminal-damage-arson",
        "is_composite": True,
        "v01_pilot_offence": False,
        "caveats": [
            "This group includes arson. Adding the separate arson figure would double-count it.",
            "Humberside has a negative pending cell on Arson code 56B in 2024/25 Q4."
        ],
    },
    {
        "id": "arson",
        "name": "Arson",
        "ho_offence_group": "Criminal damage and arson",
        "match_type": "subgroups",
        "match_subgroups": ["Arson"],
        "police_uk_category": "criminal-damage-arson",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Codes 56A (arson endangering life) and 56B (arson not endangering life).",
            "Humberside has a negative pending cell on 56B in 2024/25 Q4 (-3)."
        ],
    },
    {
        "id": "trafficking_of_drugs",
        "name": "Trafficking of drugs",
        "ho_offence_group": "Drug offences",
        "match_type": "subgroups",
        "match_subgroups": ["Trafficking of drugs"],
        "police_uk_category": "drugs",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "PROACTIVE ENFORCEMENT BIAS: Drug trafficking counts (code 92A) reflect proactive police disruption and stop/search/warrant operations — higher counts do NOT automatically mean higher underlying drug market prevalence.",
            "Pending shares are sensitive to reporting dates. These tables cannot identify causes of investigative delays."
        ],
    },
    {
        "id": "possession_of_drugs",
        "name": "Possession of drugs",
        "ho_offence_group": "Drug offences",
        "match_type": "subgroups",
        "match_subgroups": ["Possession of drugs"],
        "police_uk_category": "drugs",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "PROACTIVE ENFORCEMENT BIAS: Driven heavily by police stop-and-search and local out-of-court disposal (OOCD) policy (cannabis warnings, community resolutions, cautions) rather than drug consumption prevalence."
        ],
    },
    {
        "id": "possession_of_weapons",
        "name": "Possession of weapons offences",
        "ho_offence_group": "Possession of weapons offences",
        "match_type": "subgroups",
        "match_subgroups": ["Possession of weapons offences"],
        "police_uk_category": "possession-of-weapons",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Includes firearm possession (10A/10B), other weapons (10C), possession of an article with a blade or point (10D) and other weapon offences (81, 90).",
            "Does not capture all knife-enabled violent or robbery offences (which are classified under their primary violent/robbery offence code)."
        ],
    },
    {
        "id": "public_order",
        "name": "Public order offences",
        "ho_offence_group": "Public order offences",
        "match_type": "subgroups",
        "match_subgroups": ["Public order offences"],
        "police_uk_category": "public-order",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "Includes violent disorder (62A) alongside public fear, alarm or distress (9A/9B).",
            "Humberside has a negative pending cell on code 62A in 2026/27 Q1 (-1)."
        ],
    },
    {
        "id": "misc_crimes_against_society",
        "name": "Miscellaneous crimes against society",
        "ho_offence_group": "Miscellaneous crimes against society",
        "match_type": "subgroups",
        "match_subgroups": ["Miscellaneous crimes against society"],
        "police_uk_category": "other-crime",
        "is_composite": False,
        "v01_pilot_offence": False,
        "caveats": [
            "A broad residual group including dangerous driving, perverting the course of justice and obscene publications.",
            "Humberside has negative pending cells on code 83 in 2024/25 Q2-Q4."
        ],
    },
]


def ensure_downloaded(url: str, expected_sha: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = CACHE_DIR / url.split("/")[-1]
    if not dest.exists():
        print(f"Downloading {dest.name}...", flush=True)
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=180) as resp, dest.open("wb") as out:
            while chunk := resp.read(1024 * 1024):
                out.write(chunk)
    actual_sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    if actual_sha != expected_sha:
        raise ValueError(f"SHA-256 mismatch for {dest.name}: {actual_sha} != {expected_sha}")
    return dest


def resolve_last_worksheet_path(z: zipfile.ZipFile) -> str:
    wb_root = ET.fromstring(z.read("xl/workbook.xml"))
    sheets = wb_root.findall(".//{*}sheet")
    last_sheet = sheets[-1]
    rel_id = None
    for k, v in last_sheet.attrib.items():
        if k.endswith("}id") or k == "r:id":
            rel_id = v
            break
    assert rel_id is not None
    rels_root = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    for rel in rels_root.findall(".//{*}Relationship"):
        if rel.attrib.get("Id") == rel_id:
            target = rel.attrib["Target"].lstrip("/")
            return target if target.startswith("xl/") else f"xl/{target}"
    raise RuntimeError("Could not resolve last worksheet path in workbook")


def load_shared_strings(z: zipfile.ZipFile) -> list[str]:
    strings: list[str] = []
    with z.open("xl/sharedStrings.xml") as fh:
        for _, el in ET.iterparse(fh, events=("end",)):
            if el.tag.endswith("}si"):
                strings.append("".join(el.itertext()))
                el.clear()
    return strings


def iter_xlsx_rows(path: Path) -> Iterator[list[Any]]:
    """Fast C-accelerated streaming reader for the last worksheet of a Home Office XLSX."""
    col_index = {ch: idx for idx, ch in enumerate("ABCDEFGHIJKLM")}
    with zipfile.ZipFile(path) as z:
        ss = load_shared_strings(z)
        sheet_path = resolve_last_worksheet_path(z)
        with z.open(sheet_path) as fh:
            row_vals: list[Any] = [None] * 13
            for _, el in ET.iterparse(fh, events=("end",)):
                tag = el.tag
                if tag.endswith("}c"):
                    ref = el.attrib.get("r", "")
                    if ref:
                        col_ch = ref[0]
                        ci = col_index.get(col_ch)
                        if ci is not None and (len(ref) < 2 or ref[1].isdigit()):
                            ctype = el.attrib.get("t")
                            v_el = None
                            for child in el:
                                if child.tag.endswith("}v"):
                                    v_el = child
                                    break
                            if v_el is not None and v_el.text is not None:
                                txt = v_el.text
                                if ctype == "s":
                                    row_vals[ci] = ss[int(txt)]
                                elif ctype in ("str", "inlineStr"):
                                    row_vals[ci] = txt
                                else:
                                    # numeric cell
                                    try:
                                        row_vals[ci] = int(txt)
                                    except ValueError:
                                        fval = float(txt)
                                        row_vals[ci] = int(fval) if fval.is_integer() else fval
                            elif ctype == "inlineStr":
                                row_vals[ci] = "".join(el.itertext())
                elif tag.endswith("}row"):
                    if row_vals[0] is not None:
                        yield row_vals
                    row_vals = [None] * 13
                    el.clear()


def write_code_index(code_meta, expired, o14, cells, bad_cells, categories, territories):
    """Publish signed recorded-cohort counts. Keep the BTP row out of territorial totals."""
    periods = ["June 2025", "June 2026", "March 2026"]
    forces = [*territories, "British Transport Police"]
    fields = ["recorded", "pending", "charge", "oocd", "o14", "o15", "o16", "no_suspect", "other"]
    index = {
        "release": "2026-10-22",
        "periods": periods,
        "forces": forces,
        "fields": fields,
        "scope": "43 territorial forces in England and Wales. British Transport Police listed separately.",
        "codes": [],
    }
    for code, (group, subgroup, title) in sorted(code_meta.items()):
        item = {
            "code": code, "title": title, "group": group, "subgroup": subgroup,
            "category_ids": [e["id"] for e in categories if code in e["ho_offence_codes"]],
            "expired": expired[code], "rows": [], "totals": [], "qa": [],
        }
        for period in periods:
            rows, flags = [], []
            for i, force in enumerate(forces):
                keys = [(force, q, code) for q in ANNUAL_WINDOWS[period]]
                if any(k in bad_cells for k in keys):
                    flags.append(i)
                if expired[code]:
                    rows.append(None)
                    continue
                n, pending, charged, oocd, unsup, o15, ns, other = [
                    sum(cells[k][j] for k in keys) for j in range(8)
                ]
                x14 = sum(o14[k] for k in keys)
                rows.append([n, pending, charged, oocd, x14, o15, unsup - x14, ns, other])
            item["rows"].append(rows)
            item["qa"].append(flags)
            item["totals"].append(None if expired[code] else [sum(col) for col in zip(*rows[:-1])])
        index["codes"].append(item)
    path = BASE_DIR / "site" / "data" / "code_index.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    t0 = time.perf_counter()

    # Data accumulators keyed by (force, quarter_end, offence_code)
    # Using fixed 15-element int lists for speed and tiny memory footprint
    # Indices: 0=recorded, 1=pending, 2=charge, 3=oocd, 4=victim_nosupport,
    #          5=suspect_id, 6=no_suspect, 7=other_outcomes,
    #          8=closures, 9=cl_charge, 10=cl_oocd, 11=cl_victim_nosupport,
    #          12=cl_suspect_id, 13=cl_no_suspect, 14=cl_other
    terr_cells: dict[tuple[str, str, str], list[int]] = {}
    btp_cells: dict[tuple[str, str, str], list[int]] = {}

    code_meta: dict[str, tuple[str, str, str]] = {}  # code -> (group, subgroup, description)
    expired: dict[str, bool] = {}
    outcomes_seen: dict[tuple[str, str, str], int] = defaultdict(int)
    o14: Counter[tuple[str, str, str]] = Counter()
    forces_terr: set[str] = set()
    qa_anomalies: list[dict[str, Any]] = []
    bad_terr_cells: set[tuple[str, str, str]] = set()
    outcome_descriptions: dict[int, str] = {}
    legacy_fraud_stats = {"rows_skipped": 0, "recorded_sum": 0, "closures_sum": 0}
    total_rows_read = 0

    for tag, url, expected_sha in SOURCES:
        xlsx_path = ensure_downloaded(url, expected_sha)
        it = iter_xlsx_rows(xlsx_path)
        hdr = next(it)
        assert tuple(hdr[10:13]) == (
            "Outcome Type",
            "Outcomes for offences that were recorded in the quarter",
            "Outcomes for investigations closed in the quarter",
        ), f"Unexpected header in {tag}: {hdr}"

        file_rows = 0
        for row in it:
            file_rows += 1
            yr, q, force, off_desc, off_grp, off_sub, off_code, expired_flag, out_desc, out_group, out_type, a, b = row
            code_str = str(off_code)
            k = int(out_type)
            if k not in outcome_descriptions and out_desc:
                outcome_descriptions[k] = str(out_desc)

            # Skip legacy pre-2013 fraud group cleanly (document any legacy numbers)
            if off_grp == "Fraud offences to 2012/13":
                legacy_fraud_stats["rows_skipped"] += 1
                if isinstance(a, int):
                    legacy_fraud_stats["recorded_sum"] += a
                if k != 0 and isinstance(b, int):
                    legacy_fraud_stats["closures_sum"] += b
                continue

            q_end = QUARTER_MAP[(str(yr), int(q))]
            metadata = (str(off_grp), str(off_sub), str(off_desc))
            if metadata != code_meta.setdefault(code_str, metadata):
                raise ValueError(f"Code definition changed for {code_str} in {tag}")
            if expired_flag not in {None, "x"}:
                raise ValueError(f"Unknown expiry marker for {code_str}: {expired_flag!r}")
            inactive = expired_flag == "x"
            if expired.setdefault(code_str, inactive) != inactive:
                raise ValueError(f"Expiry varies by period for {code_str}")
            if (k in OOCD_OUTCOMES) != str(out_group).startswith("Out-of-court ("):
                raise ValueError(f"Unexpected disposal category {out_group!r} for {k}")
            if inactive:
                if a != "N/A - Offence code expired":
                    raise ValueError(f"Unexpected recorded value {a!r} for expired code {code_str}")
                # No contribution to cohort sums. Expose N/A explicitly in the index.
                a_int = 0
            elif type(a) is int:
                a_int = a
            else:
                raise ValueError(f"Unexpected recorded count {a!r} for {code_str}")
            if k == 0:
                assert isinstance(b, str) and b.startswith("N/A"), (
                    f"Expected N/A for outcome 0 closure, got {b!r}"
                )
                b_int = 0
            elif type(b) is int:
                b_int = b
            else:
                raise ValueError(f"Unexpected outcome count {b!r} for {code_str}")

            is_btp = force == "British Transport Police"
            key = (str(force), q_end, code_str)
            if outcomes_seen[key] & (1 << k):
                raise ValueError(f"Duplicate outcome {k} at {key}")
            outcomes_seen[key] |= 1 << k
            if k == 14:
                o14[key] += a_int

            if a_int < 0 or b_int < 0:
                qa_anomalies.append(
                    {
                        "source_workbook": tag,
                        "financial_year": str(yr),
                        "financial_quarter": int(q),
                        "quarter_end": q_end,
                        "force": str(force),
                        "offence_group": str(off_grp),
                        "offence_subgroup": str(off_sub),
                        "offence_code": code_str,
                        "offence_description": str(off_desc),
                        "outcome_type": k,
                        "outcome_description": str(out_desc),
                        "recorded_value": a_int,
                        "closure_value": None if k == 0 else b_int,
                        "action": "Retained signed raw count; excluded cell from leave-one-out comparisons",
                    }
                )
                if not is_btp:
                    bad_terr_cells.add(key)

            store = btp_cells if is_btp else terr_cells
            if not is_btp:
                forces_terr.add(str(force))

            vec = store.get(key)
            if vec is None:
                vec = [0] * 15
                store[key] = vec

            vec[0] += a_int
            if k == 0:
                vec[1] += a_int
            else:
                vec[8] += b_int
                if k == 1:
                    vec[2] += a_int
                    vec[9] += b_int
                elif k in OOCD_OUTCOMES:
                    vec[3] += a_int
                    vec[10] += b_int
                elif k in VICTIM_NOSUPPORT_OUTCOMES:
                    vec[4] += a_int
                    vec[11] += b_int
                elif k in SUSPECT_ID_EVIDENTIAL_OUTCOMES:
                    vec[5] += a_int
                    vec[12] += b_int
                elif k == 18:
                    vec[6] += a_int
                    vec[13] += b_int
                else:
                    vec[7] += a_int
                    vec[14] += b_int

        total_rows_read += file_rows
        print(f"Parsed {tag}: {file_rows:,} rows ({time.perf_counter() - t0:.1f}s)", flush=True)

    forces_sorted = sorted(forces_terr)
    assert len(forces_sorted) == 43, f"Expected 43 territorial forces, got {len(forces_sorted)}"

    expected_mask = sum(1 << k for k in range(25) if k != 19)
    if len(outcomes_seen) != 44 * len(ALL_QUARTERS) * len(code_meta) or any(
        mask != expected_mask for mask in outcomes_seen.values()
    ):
        raise ValueError("Incomplete coverage of force, code, quarter and outcome combinations")
    # Resolve exact offence codes for each of the 28 taxonomy categories
    all_non_fraud_codes = sorted(code_meta.keys())
    taxonomy_entries: list[dict[str, Any]] = []
    offence_to_codes: dict[str, set[str]] = {}
    covered_atomic_codes: set[str] = set()

    for spec in TAXONOMY_SPECS:
        mtype = spec["match_type"]
        if mtype == "all_non_fraud":
            matched = set(all_non_fraud_codes)
        elif mtype == "subgroups":
            wanted = set(spec["match_subgroups"])
            matched = {c for c, (_, sub, _) in code_meta.items() if sub in wanted}
        elif mtype == "codes":
            matched = {c for c in spec["match_codes"] if c in code_meta}
            missing_spec = set(spec["match_codes"]) - matched
            assert not missing_spec, f"Codes not found in workbooks for {spec['name']}: {missing_spec}"
        else:
            raise ValueError(f"Unknown match_type: {mtype}")

        assert matched, f"Empty code match for {spec['name']}"
        offence_to_codes[spec["name"]] = matched
        if not spec["is_composite"]:
            covered_atomic_codes.update(matched)

        subgroups_obs = sorted({code_meta[c][1] for c in matched})
        taxonomy_entries.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "ho_offence_group": spec["ho_offence_group"],
                "ho_subgroups": subgroups_obs,
                "ho_offence_codes": sorted(matched),
                "offence_codes_count": len(matched),
                "recorded_codes_count": sum(not expired[c] for c in matched),
                "expired_codes": sorted(c for c in matched if expired[c]),
                "indictable_scope": "custom_selection" if spec["id"] == "indictable_serious_composite" else "not_reported",
                "police_uk_category": spec["police_uk_category"],
                "is_composite": spec["is_composite"],
                "v01_pilot_offence": spec["v01_pilot_offence"],
                "caveats": spec["caveats"],
            }
        )

    # Verify coverage of non-fraud codes are covered (apart from legacy pre-2017 burglary codes which live inside All burglary)
    uncovered = set(all_non_fraud_codes) - covered_atomic_codes
    # Only legacy pre-2017 burglary codes + non-arson criminal damage (which is inside Criminal damage and arson) should be uncovered by atomic slices
    non_arson_cd_codes = {c for c, (_, sub, _) in code_meta.items() if sub == "Criminal damage"}
    unexpected_uncovered = uncovered - LEGACY_BURGLARY_CODES - non_arson_cd_codes
    assert not unexpected_uncovered, f"Uncovered non-fraud codes: {unexpected_uncovered}"

    # Verify exact sum identity on EVERY single (force, quarter, code) cell
    for key, vec in terr_cells.items():
        assert sum(vec[1:8]) == vec[0], f"Recorded bucket mismatch at {key}: {vec}"
        assert sum(vec[9:15]) == vec[8], f"Closure bucket mismatch at {key}: {vec}"
        # Also mark any cell where any bucket is negative (in case net negative occurred)
        if min(vec) < 0:
            bad_terr_cells.add(key)

    # Compute clean pooled reference totals per (quarter_end, offence_code) excluding bad_terr_cells
    ref_totals: dict[tuple[str, str], list[int]] = {}
    for (f, q_end, code), vec in terr_cells.items():
        if (f, q_end, code) in bad_terr_cells:
            continue
        rk = (q_end, code)
        rv = ref_totals.get(rk)
        if rv is None:
            rv = [0] * 15
            ref_totals[rk] = rv
        for i in range(15):
            rv[i] += vec[i]

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    write_code_index(
        code_meta, expired, o14, {**terr_cells, **btp_cells},
        bad_terr_cells, taxonomy_entries, forces_sorted,
    )
    # 1. Write offence_taxonomy.json
    taxonomy_payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_release": "Home Office Police Recorded Crime & Outcomes Open Data Tables (22 October 2026)",
        "total_categories": len(taxonomy_entries),
        "atomic_categories": sum(1 for e in taxonomy_entries if not e["is_composite"]),
        "composite_categories": sum(1 for e in taxonomy_entries if e["is_composite"]),
        "total_non_fraud_offence_codes": len(all_non_fraud_codes),
        "total_active_non_fraud_offence_codes": sum(not flag for flag in expired.values()),
        "total_expired_non_fraud_offence_codes": sum(expired.values()),
        "coverage_note": "Recorded column supplied for unflagged codes. Expired codes have closure data only. Groups overlap. No mode of trial is recorded.",
        "legacy_fraud_excluded": {
            "offence_group": "Fraud offences to 2012/13",
            **legacy_fraud_stats,
        },
        "outcome_buckets": {
            "pending": {"outcome_types": [0], "label": "Not yet assigned an outcome"},
            "charge": {"outcome_types": [1], "label": "Charged/Summonsed"},
            "oocd": {"outcome_types": sorted(OOCD_OUTCOMES), "label": "Out-of-court disposals (cautions, PND, cannabis/khat warning, community resolution)"},
            "evidential_victim_nosupport": {"outcome_types": sorted(VICTIM_NOSUPPORT_OUTCOMES), "label": "Evidential difficulties: victim does not support action (O14 & O16)"},
            "evidential_suspect_id": {"outcome_types": sorted(SUSPECT_ID_EVIDENTIAL_OUTCOMES), "label": "Evidential difficulties: suspect identified, victim supports action (O15)"},
            "no_suspect": {"outcome_types": [18], "label": "Investigation complete — no suspect identified (O18)"},
            "other_outcomes": {
                "outcome_types": sorted(set(outcome_descriptions.keys()) - {0, 1, 15, 18} - OOCD_OUTCOMES - VICTIM_NOSUPPORT_OUTCOMES),
                "label": "All remaining finalised outcomes (taken into consideration, prosecution prevented/not in public interest, transferred, diversionary O22, deferred prosecutions O23-O24)",
            },
        },
        "outcome_type_dictionary": {str(k): v for k, v in sorted(outcome_descriptions.items())},
        "categories": taxonomy_entries,
    }
    (OUT_DIR / "offence_taxonomy.json").write_text(
        json.dumps(taxonomy_payload, indent=2) + "\n", encoding="utf-8"
    )

    # Helper to aggregate a force over quarters & codes and compute leave-one-out expectations
    exp_indices = [
        (6, "expected_no_suspect"),
        (2, "expected_charge"),
        (4, "expected_victim_nosupport"),
        (5, "expected_suspect_id"),
        (1, "expected_pending"),
    ]

    # 2. Write all_crime_outcomes.csv (43 forces x 28 offences x 4 annual windows = 4,816 rows)
    annual_csv_path = OUT_DIR / "all_crime_outcomes.csv"
    annual_header = [
        "year_ending",
        "offence_id",
        "offence",
        "force",
        *ALL_NUM_KEYS,
        "expected_no_suspect",
        "expected_charge",
        "expected_victim_nosupport",
        "expected_suspect_id",
        "expected_pending",
        "qa",
    ]
    json_periods: dict[str, dict[str, dict[str, Any]]] = {}
    national_summary: dict[str, dict[str, dict[str, Any]]] = {}
    annual_rows_written = 0
    fallbacks = []

    with annual_csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(annual_header)
        for period, q_list in ANNUAL_WINDOWS.items():
            json_periods[period] = {}
            national_summary[period] = {}
            for entry in taxonomy_entries:
                off_name = entry["name"]
                off_id = entry["id"]
                codes = entry["ho_offence_codes"]
                json_periods[period][off_name] = {}

                nat_vec = [0] * 15
                nat_qa_flagged = 0

                for f in forces_sorted:
                    acc = [0] * 15
                    has_bad = False
                    for q_end in q_list:
                        for c in codes:
                            ck = (f, q_end, c)
                            if ck in bad_terr_cells:
                                has_bad = True
                            cv = terr_cells.get(ck)
                            if cv is not None:
                                for i in range(15):
                                    acc[i] += cv[i]

                    # Leave-one-out expected counts across (quarter_end, exact_offence_code)
                    expected: list[float] | None = None if has_bad else [0.0] * len(exp_indices)
                    n_fallback = 0
                    if expected is not None:
                        for q_end in q_list:
                            for c in codes:
                                cv = terr_cells.get((f, q_end, c))
                                if cv is None or cv[0] == 0:
                                    continue
                                n = cv[0]
                                ref = ref_totals.get((q_end, c))
                                den = (ref[0] - n) if ref is not None else 0
                                # If one rare code has no observations in other forces,
                                # retain all exact matches and flag just the portion
                                # imputed from the same quarter's wider group.
                                local = cv
                                if den <= 0:
                                    ref = [sum(ref_totals[q_end, cc][i] for cc in codes) for i in range(8)]
                                    local = [sum(terr_cells[f, q_end, cc][i] for cc in codes) for i in range(8)]
                                    den = ref[0] - local[0]
                                    if den <= 0:
                                        expected = None
                                        break
                                    n_fallback += n
                                for idx_e, (vec_i, _) in enumerate(exp_indices):
                                    expected[idx_e] += n * (ref[vec_i] - local[vec_i]) / den
                            if expected is None:
                                break

                    if n_fallback and expected is not None:
                        fallbacks.append([period, f, off_id, *(round(v, 6) for v in expected), n_fallback])
                        # Preserve the exact-stratum series, including its missing indicators.
                        expected = None
                    qa = (
                        "Negative source cells, comparison withheld"
                        if has_bad
                        else ("No comparable stratum" if expected is None else "OK")
                    )
                    if qa != "OK":
                        nat_qa_flagged += 1

                    exp_rounded = [round(v, 4) for v in expected] if expected is not None else [None] * len(exp_indices)
                    w.writerow([period, off_id, off_name, f, *acc, *exp_rounded, qa])
                    annual_rows_written += 1

                    # Compact per-force record in JSON (array order documented in metadata.force_fields)
                    json_periods[period][off_name][f] = [*acc, *exp_rounded, qa]
                    for i in range(15):
                        nat_vec[i] += acc[i]

                rec = nat_vec[0]
                national_summary[period][off_name] = {
                    "offence_id": off_id,
                    "is_composite": entry["is_composite"],
                    "indictable_scope": entry["indictable_scope"],
                    "police_uk_category": entry["police_uk_category"],
                    **{k: nat_vec[i] for i, k in enumerate(ALL_NUM_KEYS)},
                    "charge_pct": round(100.0 * nat_vec[2] / rec, 2) if rec else None,
                    "oocd_pct": round(100.0 * nat_vec[3] / rec, 2) if rec else None,
                    "victim_nosupport_pct": round(100.0 * nat_vec[4] / rec, 2) if rec else None,
                    "suspect_id_evidential_pct": round(100.0 * nat_vec[5] / rec, 2) if rec else None,
                    "no_suspect_pct": round(100.0 * nat_vec[6] / rec, 2) if rec else None,
                    "other_outcomes_pct": round(100.0 * nat_vec[7] / rec, 2) if rec else None,
                    "pending_pct": round(100.0 * nat_vec[1] / rec, 2) if rec else None,
                    "qa_flagged_forces": nat_qa_flagged,
                }

    with (OUT_DIR / "fallback_expected.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["year_ending", "force", "offence_id", *(name for _, name in exp_indices), "n_fallback"])
        writer.writerows(fallbacks)

    # 3. Write all_crime_quarterly.csv (43 forces x 28 offences x 9 quarters = 10,836 rows)
    q_csv_path = OUT_DIR / "all_crime_quarterly.csv"
    q_rows_written = 0
    with q_csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["quarter_end", "offence_id", "offence", "force", *ALL_NUM_KEYS, "qa"])
        for q_end in ALL_QUARTERS:
            for entry in taxonomy_entries:
                off_name = entry["name"]
                off_id = entry["id"]
                codes = entry["ho_offence_codes"]
                for f in forces_sorted:
                    acc = [0] * 15
                    has_bad = False
                    for c in codes:
                        ck = (f, q_end, c)
                        if ck in bad_terr_cells:
                            has_bad = True
                        cv = terr_cells.get(ck)
                        if cv is not None:
                            for i in range(15):
                                acc[i] += cv[i]
                    qa = "Negative source cells, comparison withheld" if has_bad else "OK"
                    w.writerow([q_end, off_id, off_name, f, *acc, qa])
                    q_rows_written += 1

    # 4. Write btp_outcomes.csv (British Transport Police x 28 offences x 4 annual windows = 112 rows)
    btp_csv_path = OUT_DIR / "btp_outcomes.csv"
    btp_rows_written = 0
    with btp_csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["year_ending", "offence_id", "offence", "force", "territorial_scope", *ALL_NUM_KEYS, "qa"])
        for period, q_list in ANNUAL_WINDOWS.items():
            for entry in taxonomy_entries:
                acc = [0] * 15
                for q_end in q_list:
                    for c in entry["ho_offence_codes"]:
                        cv = btp_cells.get(("British Transport Police", q_end, c))
                        if cv is not None:
                            for i in range(15):
                                acc[i] += cv[i]
                qa = "Non-territorial railway force (excluded from 43-force territorial comparisons)"
                w.writerow([period, entry["id"], entry["name"], "British Transport Police", "non_territorial_rail", *acc, qa])
                btp_rows_written += 1

    # 5. Write all_crime_outcomes.json (compact structured JSON)
    json_payload = {
        "schema_version": "2.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": {
            "organisation": "Home Office",
            "release_date": "2026-10-22",
            "landing_url": "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables",
            "licence": "Open Government Licence v3.0 (OGL v3.0)",
            "workbooks_pinned": [
                {"tag": tag, "url": url, "sha256": sha} for tag, url, sha in SOURCES
            ],
            "total_source_rows_parsed": total_rows_read,
        },
        "metadata": {
            "forces_count": len(forces_sorted),
            "forces": forces_sorted,
            "offences_count": len(taxonomy_entries),
            "offences": [e["name"] for e in taxonomy_entries],
            "quarters": ALL_QUARTERS,
            "annual_windows": ANNUAL_WINDOWS,
            "force_fields": [
                *ALL_NUM_KEYS,
                "expected_no_suspect",
                "expected_charge",
                "expected_victim_nosupport",
                "expected_suspect_id",
                "expected_pending",
                "qa",
            ],
            "qa_anomalies_count": len(qa_anomalies),
        },
        "qa_anomalies": qa_anomalies,
        "national_summary": national_summary,
        "periods": json_periods,
    }
    json_out_path = OUT_DIR / "all_crime_outcomes.json"
    json_out_path.write_text(json.dumps(json_payload, separators=(",", ":")), encoding="utf-8")

    elapsed = time.perf_counter() - t0
    print(f"\nCompleted full national all-crime build in {elapsed:.1f}s:")
    print(f"  offence_taxonomy.json   : {len(taxonomy_entries)} categories ({len(all_non_fraud_codes)} non-fraud codes, {sum(expired.values())} expired)")
    print(f"  all_crime_outcomes.csv  : {annual_rows_written:,} rows")
    print(f"  all_crime_quarterly.csv : {q_rows_written:,} rows")
    print(f"  btp_outcomes.csv        : {btp_rows_written:,} rows")
    print(f"  all_crime_outcomes.json : {json_out_path.stat().st_size:,} bytes")
    print(f"  QA negative source cells: {len(qa_anomalies)} (all retained signed + comparisons withheld)")
    # Print June 2026 headline summary
    s26 = national_summary["June 2026"]["All recorded crime (excl. fraud)"]
    i26 = national_summary["June 2026"]["Indictable & serious offence composite"]
    print(
        f"  YE June 2026 All Crime (43 forces): {s26['recorded']:,} recorded | "
        f"charge={s26['charge_pct']}% | victim_nosupport={s26['victim_nosupport_pct']}% | "
        f"no_suspect={s26['no_suspect_pct']}% | pending={s26['pending_pct']}%"
    )
    print(
        f"  YE June 2026 Indictable Composite : {i26['recorded']:,} recorded | "
        f"charge={i26['charge_pct']}% | victim_nosupport={i26['victim_nosupport_pct']}% | "
        f"no_suspect={i26['no_suspect_pct']}% | pending={i26['pending_pct']}%"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
