#!/usr/bin/env python3
"""
Home Office Multi-Decade Official Historical Panels Builder (v0.3.0).

Downloads (with SHA-256 verification into gitignored data/cache/) and streams via lxml:
  1. prc-pfa-mar2013-onwards-tables-221026.ods
     -> data/historical/pfa_quarterly_2012_2026.csv (57 quarters: 2012-06..2026-06, 43 E&W forces + BTP)
  2. prc-csp-mar16-mar20-tables-221026.ods + prc-csp-mar21-jun26-tables-221026.ods
     -> data/historical/csp_quarterly_2015_2026.csv (45 quarters: 2015-06..2026-06, ~314 territorial CSPs + unassigned residuals)
  3. prc-knife-open-data-march2009-onwards-tables-221026.ods
     -> data/historical/knife_quarterly_2009_2026.csv (73 quarters: 2008-06..2026-06, 43 E&W forces + BTP)
  4. Writes/updates data/historical/historical_manifest.json with exact URLs, SHA-256 digests,
     unitary-merger continuity map, unassigned-CSP diagnostics (incl. Kent), and NDQIS break flags.

Zero Police.uk upload gaps — gold-standard donor pool for Synthetic Controls and Callaway-Sant'Anna Event Studies.
Licence: Open Government Licence v3.0 (OGL v3.0).
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from lxml import etree

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "data" / "cache"
HIST_DIR = BASE_DIR / "data" / "historical"
MANIFEST_PATH = HIST_DIR / "historical_manifest.json"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.3 "
        "(+https://github.com/postrv/carns-burglary-osint-analysis; "
        "home-office-historical-panels)"
    )
}

ODS_SOURCES: dict[str, dict[str, str]] = {
    "pfa_2013_2026": {
        "filename": "prc-pfa-mar2013-onwards-tables-221026.ods",
        "url": "https://assets.publishing.service.gov.uk/media/6ad234c767af5c09d047971d/prc-pfa-mar2013-onwards-tables-221026.ods",
        "sha256": "1c8f5b8718f2841c43d208c66726c69260f2f0248122d3cc741a9c678a525cd6",
        "description": "Home Office Police Recorded Crime Police Force Area Open Data Tables (YE March 2013 to YE June 2026, released 22 Oct 2026)",
    },
    "csp_2016_2020": {
        "filename": "prc-csp-mar16-mar20-tables-221026.ods",
        "url": "https://assets.publishing.service.gov.uk/media/6ad230c2dfa45fcb6753cb28/prc-csp-mar16-mar20-tables-221026.ods",
        "sha256": "fccf9ffc7f8f5b79aa5515c6ea1062753cc27c9370a409c0e74530cac14e0426",
        "description": "Home Office Police Recorded Crime Community Safety Partnership Open Data Tables (YE March 2016 to YE March 2020, released 22 Oct 2026)",
    },
    "csp_2021_2026": {
        "filename": "prc-csp-mar21-jun26-tables-221026.ods",
        "url": "https://assets.publishing.service.gov.uk/media/6ad230f3a89985bb970267f2/prc-csp-mar21-jun26-tables-221026.ods",
        "sha256": "0f4393751d8e058a0dca0819a86fb2f36fdc58eee8fd0213e93610d59605b72d",
        "description": "Home Office Police Recorded Crime Community Safety Partnership Open Data Tables (YE March 2021 to YE June 2026, released 22 Oct 2026)",
    },
    "knife_2009_2026": {
        "filename": "prc-knife-open-data-march2009-onwards-tables-221026.ods",
        "url": "https://assets.publishing.service.gov.uk/media/6ad2314a67af5c09d047971a/prc-knife-open-data-march2009-onwards-tables-221026.ods",
        "sha256": "94808ecfd37313c8da29e0cd37a280eb915943d687118a201cf04092afcac450",
        "description": "Home Office Offences Involving Knives or Sharp Instruments Open Data Tables (YE March 2009 to YE June 2026, released 22 Oct 2026)",
    },
}

FRAUD_BODIES = {
    "Action Fraud",
    "CIFAS",
    "Cifas",
    "Financial Fraud Action UK",
    "UK Finance",
}

TABLE_NS = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
ROW_TAG = f"{TABLE_NS}table-row"
CELL_TAG = f"{TABLE_NS}table-cell"
TBL_TAG = f"{TABLE_NS}table"
REP_ATTR = f"{TABLE_NS}number-columns-repeated"

# Clean CSP merger harmonisation rules (Home Office already back-casted almost all English unitary mergers
# across 2015/16..2026/27; only Cwm Taf [South Wales] and City of London changed labels mid-series in 2018/19!)
CSP_HARMONISE_MAP: dict[tuple[str, str], tuple[str, str]] = {
    ("South Wales", "Merthyr Tydfil"): ("Cwm Taf", "Merthyr Tydfil + Rhondda Cynon Taf (pre-2018 merger into Cwm Taf CSP)"),
    ("South Wales", "Rhondda Cynon Taf"): ("Cwm Taf", "Merthyr Tydfil + Rhondda Cynon Taf (pre-2018 merger into Cwm Taf CSP)"),
    ("London, City of", "City of London"): ("London, City of", "City of London (pre-2018 label rename to London, City of)"),
}


def ensure_ods(spec: dict[str, str]) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = CACHE_DIR / spec["filename"]
    if not dest.exists():
        print(f"Downloading {spec['filename']}...", flush=True)
        req = urllib.request.Request(spec["url"], headers=HEADERS)
        with urllib.request.urlopen(req, timeout=180) as r, dest.open("wb") as out:
            while chunk := r.read(1024 * 1024):
                out.write(chunk)
    actual_sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    if actual_sha != spec["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {dest.name}: {actual_sha} != {spec['sha256']}")
    return dest


def fy_q_to_quarter_end(fy: str, q_raw: str) -> tuple[str, int]:
    """Convert ('2015/16', '1' or 'Q1') -> ('2015-06', 1)."""
    q = int(q_raw.strip().upper().lstrip("Q"))
    start_yr = int(fy.strip().split("/")[0])
    if q == 1:
        return f"{start_yr:04d}-06", 1
    if q == 2:
        return f"{start_yr:04d}-09", 2
    if q == 3:
        return f"{start_yr:04d}-12", 3
    if q == 4:
        return f"{start_yr + 1:04d}-03", 4
    raise ValueError(f"Invalid quarter: {fy} {q_raw}")


def parse_count(raw: str) -> int:
    s = raw.strip().replace(",", "")
    if not s or s.upper().startswith("N/A") or s in ("-", "..", "[x]", "[z]"):
        return 0
    try:
        return int(s)
    except ValueError:
        f = float(s)
        return int(round(f))


def normalise_force_name(raw: str) -> str:
    s = " ".join(raw.strip().split())
    if s == "City of London":
        return "London, City of"
    if s == "Devon & Cornwall":
        return "Devon and Cornwall"
    return s


def map_offence_buckets(off_grp: str, off_sub: str) -> list[str]:
    """
    Map a Home Office (Offence Group, Offence Subgroup) to clean harmonised categories
    that stay 100% continuous across 2012-2026 (handling pre-2017 Domestic/Non-domestic burglary).
    Returns list of category labels (always includes 'All recorded crime (excl. fraud)' + group/subgroup).
    """
    if off_grp == "Fraud offences" or off_sub.startswith("Fraud"):
        return []
    cats = ["All recorded crime (excl. fraud)"]

    if off_grp == "Violence against the person":
        cats.append("Violence against the person")
        if off_sub in ("Homicide", "Violence with injury", "Violence without injury", "Stalking and harassment", "Death or serious injury - unlawful driving"):
            cats.append(off_sub)
    elif off_grp == "Sexual offences":
        cats.append("Sexual offences")
        if off_sub == "Rape offences":
            cats.append("Rape")
        elif off_sub == "Other sexual offences":
            cats.append("Other sexual offences")
    elif off_grp == "Robbery":
        cats.append("All robbery")
        if off_sub in ("Robbery of personal property", "Robbery of business property"):
            cats.append(off_sub)
    elif off_grp == "Theft offences":
        if off_sub in ("Domestic burglary", "Residential burglary"):
            cats.extend(["All burglary", "Residential burglary (incl. legacy domestic)"])
        elif off_sub in ("Non-domestic burglary", "Non-residential burglary"):
            cats.extend(["All burglary", "Non-residential burglary (incl. legacy non-domestic)"])
        elif off_sub in ("Vehicle offences", "Theft from the person", "Bicycle theft", "Shoplifting"):
            cats.append(off_sub)
        elif off_sub == "Other theft offences":
            cats.append("All other theft offences")
    elif off_grp == "Criminal damage and arson":
        cats.append("Criminal damage and arson")
        if off_sub == "Arson":
            cats.append("Arson")
    elif off_grp == "Drug offences":
        cats.append("Drug offences")
        if off_sub in ("Trafficking of drugs", "Possession of drugs"):
            cats.append(off_sub)
    elif off_grp == "Possession of weapons offences":
        cats.append("Possession of weapons offences")
    elif off_grp == "Public order offences":
        cats.append("Public order offences")
    elif off_grp == "Miscellaneous crimes against society":
        cats.append("Miscellaneous crimes against society")
    return cats


def map_csp_categories(off_grp: str, off_sub: str) -> list[str]:
    """Compact 18-category CSP taxonomy (all major causal/donor series continuously 2015-2026)."""
    if off_grp == "Fraud offences" or off_sub.startswith("Fraud"):
        return []
    cats = ["All recorded crime (excl. fraud)"]
    if off_grp == "Violence against the person":
        cats.append("Violence against the person")
        if off_sub in ("Violence with injury", "Stalking and harassment"):
            cats.append(off_sub)
    elif off_grp == "Sexual offences":
        cats.append("Sexual offences")
        if off_sub == "Rape offences":
            cats.append("Rape")
    elif off_grp == "Robbery":
        cats.append("All robbery")
    elif off_grp == "Theft offences":
        if off_sub in ("Domestic burglary", "Residential burglary", "Non-domestic burglary", "Non-residential burglary"):
            cats.append("All burglary")
        elif off_sub in ("Vehicle offences", "Theft from the person", "Bicycle theft", "Shoplifting"):
            cats.append(off_sub)
        elif off_sub == "Other theft offences":
            cats.append("All other theft offences")
    elif off_grp == "Criminal damage and arson":
        cats.append("Criminal damage and arson")
    elif off_grp == "Drug offences":
        cats.append("Drug offences")
    elif off_grp == "Possession of weapons offences":
        cats.append("Possession of weapons offences")
    elif off_grp == "Public order offences":
        cats.append("Public order offences")
    elif off_grp == "Miscellaneous crimes against society":
        cats.append("Miscellaneous crimes against society")
    return cats


def build_pfa_panel(ods_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    counts: dict[tuple[str, str, int, str, str], int] = defaultdict(int)
    quarters_seen: set[str] = set()
    forces_seen: set[str] = set()
    rows_read = 0

    with zipfile.ZipFile(ods_path) as z, z.open("content.xml") as fh:
        ctx = etree.iterparse(fh, events=("start", "end"), tag=(TBL_TAG, ROW_TAG))
        cur_tbl = None
        row_idx = 0
        for ev, el in ctx:
            if ev == "start" and el.tag == TBL_TAG:
                cur_tbl = el.attrib.get(f"{TABLE_NS}name")
                row_idx = 0
            elif ev == "end" and el.tag == ROW_TAG:
                if cur_tbl and cur_tbl[:4].isdigit() and row_idx > 0:
                    vals = []
                    for c in el:
                        if c.tag == CELL_TAG:
                            rep = int(c.attrib.get(REP_ATTR, "1"))
                            if rep > 20:
                                break
                            vals.extend(["".join(c.itertext()).strip()] * rep)
                            if len(vals) >= 8:
                                break
                    if len(vals) >= 8 and vals[0] and vals[2]:
                        rows_read += 1
                        force_raw = vals[2]
                        if force_raw in FRAUD_BODIES:
                            row_idx += 1
                            el.clear()
                            continue
                        cats = map_offence_buckets(vals[4], vals[5])
                        if not cats:
                            row_idx += 1
                            el.clear()
                            continue
                        force = normalise_force_name(force_raw)
                        q_end, q_num = fy_q_to_quarter_end(vals[0], vals[1])
                        cnt = parse_count(vals[7])
                        quarters_seen.add(q_end)
                        forces_seen.add(force)
                        for cat in cats:
                            counts[(q_end, vals[0], q_num, force, cat)] += cnt
                row_idx += 1
                el.clear()
            elif ev == "end" and el.tag == TBL_TAG:
                el.clear()

    out_path = HIST_DIR / "pfa_quarterly_2012_2026.csv"
    out_rows = 0
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["quarter_end", "financial_year", "financial_quarter", "force", "territorial_scope", "offence_category", "recorded"])
        for (q_end, fy, q_num, force, cat), val in sorted(counts.items()):
            scope = "non_territorial_rail" if force == "British Transport Police" else "territorial_ew"
            w.writerow([q_end, fy, q_num, force, scope, cat, val])
            out_rows += 1

    qs_sorted = sorted(quarters_seen)
    print(f"PFA panel: {out_rows:,} rows ({len(qs_sorted)} quarters {qs_sorted[0]}..{qs_sorted[-1]}, {len(forces_seen)} forces) in {time.perf_counter()-t0:.1f}s", flush=True)
    return {
        "output_csv": "data/historical/pfa_quarterly_2012_2026.csv",
        "source_rows_parsed": rows_read,
        "output_rows": out_rows,
        "quarters_count": len(qs_sorted),
        "first_quarter": qs_sorted[0],
        "last_quarter": qs_sorted[-1],
        "forces_count": len(forces_seen),
        "territorial_forces_count": len(forces_seen - {"British Transport Police"}),
    }


def build_csp_panel(ods_paths: list[Path]) -> dict[str, Any]:
    t0 = time.perf_counter()
    # key: (q_end, fy, q_num, force, csp_harmonised, merger_harmonised, is_unassigned, cat) -> count
    counts: dict[tuple[str, str, int, str, str, int, int, str], int] = defaultdict(int)
    raw_label_notes: dict[tuple[str, str, str], str] = {}
    quarters_seen: set[str] = set()
    csps_all: set[tuple[str, str]] = set()
    csps_territorial: set[tuple[str, str]] = set()
    unassigned_by_force_fy: dict[tuple[str, str], int] = defaultdict(int)
    total_by_force_fy: dict[tuple[str, str], int] = defaultdict(int)
    rows_read = 0

    for ods_path in ods_paths:
        with zipfile.ZipFile(ods_path) as z, z.open("content.xml") as fh:
            ctx = etree.iterparse(fh, events=("start", "end"), tag=(TBL_TAG, ROW_TAG))
            cur_tbl = None
            row_idx = 0
            for ev, el in ctx:
                if ev == "start" and el.tag == TBL_TAG:
                    cur_tbl = el.attrib.get(f"{TABLE_NS}name")
                    row_idx = 0
                elif ev == "end" and el.tag == ROW_TAG:
                    if cur_tbl and cur_tbl[:4].isdigit() and row_idx > 0:
                        vals = []
                        for c in el:
                            if c.tag == CELL_TAG:
                                rep = int(c.attrib.get(REP_ATTR, "1"))
                                if rep > 20:
                                    break
                                vals.extend(["".join(c.itertext()).strip()] * rep)
                                if len(vals) >= 9:
                                    break
                        if len(vals) >= 9 and vals[0] and vals[2] and vals[3]:
                            rows_read += 1
                            cats = map_csp_categories(vals[5], vals[6])
                            if not cats:
                                row_idx += 1
                                el.clear()
                                continue
                            force = normalise_force_name(vals[2])
                            csp_raw = " ".join(vals[3].strip().split())
                            is_unassigned = 1 if csp_raw.lower().startswith("unassigned") else 0
                            if (force, csp_raw) in CSP_HARMONISE_MAP:
                                csp_harm, note_lbl = CSP_HARMONISE_MAP[(force, csp_raw)]
                                merger_flag = 1
                                raw_label_notes[(vals[0], force, csp_harm)] = note_lbl
                            else:
                                csp_harm = csp_raw
                                merger_flag = 0

                            q_end, q_num = fy_q_to_quarter_end(vals[0], vals[1])
                            cnt = parse_count(vals[8])
                            quarters_seen.add(q_end)
                            csps_all.add((force, csp_harm))
                            if not is_unassigned:
                                csps_territorial.add((force, csp_harm))
                            total_by_force_fy[(force, vals[0])] += cnt
                            if is_unassigned:
                                unassigned_by_force_fy[(force, vals[0])] += cnt
                            for cat in cats:
                                counts[(q_end, vals[0], q_num, force, csp_harm, merger_flag, is_unassigned, cat)] += cnt
                    row_idx += 1
                    el.clear()
                elif ev == "end" and el.tag == TBL_TAG:
                    el.clear()

    out_path = HIST_DIR / "csp_quarterly_2015_2026.csv"
    out_rows = 0
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([
            "quarter_end", "financial_year", "financial_quarter", "force",
            "csp_name_raw", "csp_harmonised", "merger_harmonised", "is_unassigned_csp",
            "offence_category", "recorded",
        ])
        for (q_end, fy, q_num, force, csp_harm, mflag, uflag, cat), val in sorted(counts.items()):
            raw_lbl = raw_label_notes.get((fy, force, csp_harm), csp_harm) if mflag else csp_harm
            w.writerow([q_end, fy, q_num, force, raw_lbl, csp_harm, mflag, uflag, cat, val])
            out_rows += 1

    # Compute FY 2025/26 unassigned CSP share warnings (>5% unassigned in force!)
    unassigned_warnings = []
    for (force, fy), tot in sorted(total_by_force_fy.items()):
        if fy == "2025/26" and tot > 0:
            un = unassigned_by_force_fy.get((force, fy), 0)
            share = round(100.0 * un / tot, 2)
            if share >= 5.0:
                unassigned_warnings.append({
                    "force": force,
                    "financial_year": fy,
                    "unassigned_offences": un,
                    "force_total_offences": tot,
                    "unassigned_share_pct": share,
                    "impact": "Elevated unassigned CSP residual depresses named CSP counts in this force; cross-check against Police.uk district panel or force-level PFA totals.",
                })
    unassigned_warnings.sort(key=lambda x: -x["unassigned_share_pct"])

    qs_sorted = sorted(quarters_seen)
    print(f"CSP panel: {out_rows:,} rows ({len(qs_sorted)} quarters {qs_sorted[0]}..{qs_sorted[-1]}, {len(csps_territorial)} territorial CSPs) in {time.perf_counter()-t0:.1f}s", flush=True)
    return {
        "output_csv": "data/historical/csp_quarterly_2015_2026.csv",
        "source_rows_parsed": rows_read,
        "output_rows": out_rows,
        "quarters_count": len(qs_sorted),
        "first_quarter": qs_sorted[0],
        "last_quarter": qs_sorted[-1],
        "territorial_csps_count": len(csps_territorial),
        "total_csps_incl_unassigned": len(csps_all),
        "unitary_and_merger_continuity": {
            "home_office_backcasted_english_unitaries": [
                "Dorset (back-casted 2015/16-2026/27; Bournemouth and Poole remain distinct continuous CSPs)",
                "Somerset (back-casted 2015/16-2026/27)",
                "North Yorkshire (back-casted 2015/16-2026/27; City of York distinct)",
                "Braintree (continuous 2015/16-2026/27 in Essex)",
                "Folkestone and Hythe (back-casted 2015/16-2026/27 in Kent)",
                "Cumbria districts (Allerdale, Barrow-in-Furness, Carlisle, Copeland, Eden, South Lakeland kept continuous 2015/16-2026/27)",
            ],
            "pipeline_harmonised_mid_series_changes": [
                {
                    "force": "South Wales",
                    "pre_2018_csps": ["Merthyr Tydfil", "Rhondda Cynon Taf"],
                    "harmonised_csp": "Cwm Taf",
                    "effective_financial_year": "2018/19",
                    "flag": "merger_harmonised=1",
                },
                {
                    "force": "London, City of",
                    "pre_2018_csps": ["City of London"],
                    "harmonised_csp": "London, City of",
                    "effective_financial_year": "2018/19",
                    "flag": "merger_harmonised=1",
                },
            ],
        },
        "high_unassigned_csp_warnings_fy2025_26": unassigned_warnings,
    }


def build_knife_panel(ods_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    counts: dict[tuple[str, str, int, str, str], int] = defaultdict(int)
    totals: dict[tuple[str, str, int, str], int] = defaultdict(int)
    quarters_seen: set[str] = set()
    forces_seen: set[str] = set()
    rows_read = 0

    with zipfile.ZipFile(ods_path) as z, z.open("content.xml") as fh:
        ctx = etree.iterparse(fh, events=("start", "end"), tag=(TBL_TAG, ROW_TAG))
        cur_tbl = None
        row_idx = 0
        for ev, el in ctx:
            if ev == "start" and el.tag == TBL_TAG:
                cur_tbl = el.attrib.get(f"{TABLE_NS}name")
                row_idx = 0
            elif ev == "end" and el.tag == ROW_TAG:
                if cur_tbl and cur_tbl[:4].isdigit() and row_idx > 0:
                    vals = []
                    for c in el:
                        if c.tag == CELL_TAG:
                            rep = int(c.attrib.get(REP_ATTR, "1"))
                            if rep > 20:
                                break
                            vals.extend(["".join(c.itertext()).strip()] * rep)
                            if len(vals) >= 6:
                                break
                    if len(vals) >= 6 and vals[0] and vals[2]:
                        rows_read += 1
                        force = normalise_force_name(vals[2])
                        q_end, q_num = fy_q_to_quarter_end(vals[0], vals[1])
                        desc = " ".join(vals[4].strip().split())
                        cnt = parse_count(vals[5])
                        quarters_seen.add(q_end)
                        forces_seen.add(force)
                        counts[(q_end, vals[0], q_num, force, desc)] += cnt
                        totals[(q_end, vals[0], q_num, force)] += cnt
                row_idx += 1
                el.clear()
            elif ev == "end" and el.tag == TBL_TAG:
                el.clear()

    for (q_end, fy, q_num, force), tot in totals.items():
        counts[(q_end, fy, q_num, force, "All selected knife or sharp instrument offences")] = tot

    out_path = HIST_DIR / "knife_quarterly_2009_2026.csv"
    out_rows = 0
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([
            "quarter_end", "financial_year", "financial_quarter", "force",
            "territorial_scope", "ndqis_methodology_era", "offence_description", "recorded",
        ])
        for (q_end, fy, q_num, force, desc), val in sorted(counts.items()):
            scope = "non_territorial_rail" if force == "British Transport Police" else "territorial_ew"
            if force in ("Gloucestershire", "British Transport Police"):
                era = "non_ndqis_aggregate_return"
            elif q_end >= "2019-06":
                era = "ndqis_2019_onwards"
            else:
                era = "pre_ndqis_revised"
            w.writerow([q_end, fy, q_num, force, scope, era, desc, val])
            out_rows += 1

    qs_sorted = sorted(quarters_seen)
    print(f"Knife panel: {out_rows:,} rows ({len(qs_sorted)} quarters {qs_sorted[0]}..{qs_sorted[-1]}, {len(forces_seen)} forces) in {time.perf_counter()-t0:.1f}s", flush=True)
    return {
        "output_csv": "data/historical/knife_quarterly_2009_2026.csv",
        "source_rows_parsed": rows_read,
        "output_rows": out_rows,
        "quarters_count": len(qs_sorted),
        "first_quarter": qs_sorted[0],
        "last_quarter": qs_sorted[-1],
        "forces_count": len(forces_seen),
        "methodology_break_note": (
            "From April 2019 (quarter_end >= 2019-06), forces transitioned to the National Data Quality "
            "Improvement Service (NDQIS) automated flagging methodology; Gloucestershire and British "
            "Transport Police continue submitting aggregate returns. Do not compare pre-2019 and post-2019 "
            "levels without accounting for the April 2019 methodology break."
        ),
    }


def main() -> int:
    HIST_DIR.mkdir(parents=True, exist_ok=True)
    paths = {k: ensure_ods(v) for k, v in ODS_SOURCES.items()}

    pfa_meta = build_pfa_panel(paths["pfa_2013_2026"])
    csp_meta = build_csp_panel([paths["csp_2016_2020"], paths["csp_2021_2026"]])
    knife_meta = build_knife_panel(paths["knife_2009_2026"])

    # Load existing manifest if police_uk section already populated
    manifest: dict[str, Any] = {}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    manifest.update({
        "schema_version": "1.0.0",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
        "home_office_sources": {
            k: {
                **v,
                "size_bytes": paths[k].stat().st_size,
            }
            for k, v in ODS_SOURCES.items()
        },
        "home_office_panels": {
            "pfa_quarterly_2012_2026": pfa_meta,
            "csp_quarterly_2015_2026": csp_meta,
            "knife_quarterly_2009_2026": knife_meta,
        },
    })
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
