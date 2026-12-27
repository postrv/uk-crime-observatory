#!/usr/bin/env python3
"""
Live Police.uk Open-Data Availability & Missing-Upload Health Monitor.

Queries official live endpoints politely (4 HTTP GET requests total, zero aggressive scraping):
  1. https://data.police.uk/api/crime-last-updated
  2. https://data.police.uk/api/forces
  3. https://data.police.uk/api/crimes-street-dates
  4. https://data.police.uk/changelog/

Outputs:
  build/police_uk_health.json (the published prediction input is kept frozen)

Purpose:
  Builds a verified 44-force (+ British Transport Police = 45 Police.uk providers) x 24-month
  availability, late-backfill, and missing-upload matrix for both Street Crime and Stop & Search,
  and documents the June 2019 court-outcomes gap and active force Known Issues.
  Prevents the classic "Missing Data = Falling Crime" analytical error.
"""

from __future__ import annotations

import calendar
import datetime as dt
import json
import re
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parents[1]
OUT_PATH = BASE_DIR / "build" / "police_uk_health.json"

USER_AGENT = (
    "UK-Crime-Observatory/1.0 "
    "(+https://github.com/postrv/uk-crime-observatory; "
    "polite-open-data-health-check)"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json,text/html;q=0.9,*/*;q=0.8"}

ENDPOINTS = {
    "crime_last_updated": "https://data.police.uk/api/crime-last-updated",
    "forces": "https://data.police.uk/api/forces",
    "crimes_street_dates": "https://data.police.uk/api/crimes-street-dates",
    "changelog": "https://data.police.uk/changelog/",
}

MONTH_NAMES = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

# Canonical aliases for changelog force labels -> Police.uk force slug
FORCE_NAME_ALIASES: dict[str, str] = {
    "avon and somerset constabulary": "avon-and-somerset",
    "avon and somerset police": "avon-and-somerset",
    "bedfordshire police": "bedfordshire",
    "british transport police": "btp",
    "cambridgeshire constabulary": "cambridgeshire",
    "cheshire constabulary": "cheshire",
    "cheshire police": "cheshire",
    "city of london police": "city-of-london",
    "city of london": "city-of-london",
    "cleveland police": "cleveland",
    "cumbria constabulary": "cumbria",
    "derbyshire constabulary": "derbyshire",
    "devon & cornwall police": "devon-and-cornwall",
    "devon and cornwall police": "devon-and-cornwall",
    "devon & cornwall": "devon-and-cornwall",
    "devon and cornwall": "devon-and-cornwall",
    "dorset police": "dorset",
    "durham constabulary": "durham",
    "dyfed-powys police": "dyfed-powys",
    "dyfed powys police": "dyfed-powys",
    "essex police": "essex",
    "gloucestershire constabulary": "gloucestershire",
    "greater manchester police": "greater-manchester",
    "gwent police": "gwent",
    "hampshire constabulary": "hampshire",
    "hampshire & isle of wight constabulary": "hampshire",
    "hampshire and isle of wight constabulary": "hampshire",
    "hertfordshire constabulary": "hertfordshire",
    "hertfordshire police": "hertfordshire",
    "humberside police": "humberside",
    "humberside constabulary": "humberside",
    "kent police": "kent",
    "lancashire constabulary": "lancashire",
    "leicestershire police": "leicestershire",
    "lincolnshire police": "lincolnshire",
    "merseyside police": "merseyside",
    "metropolitan police service": "metropolitan",
    "metropolitan police": "metropolitan",
    "norfolk constabulary": "norfolk",
    "north wales police": "north-wales",
    "north yorkshire police": "north-yorkshire",
    "northamptonshire police": "northamptonshire",
    "northumbria police": "northumbria",
    "nottinghamshire police": "nottinghamshire",
    "police service of northern ireland": "northern-ireland",
    "psni": "northern-ireland",
    "south wales police": "south-wales",
    "south yorkshire police": "south-yorkshire",
    "staffordshire police": "staffordshire",
    "suffolk constabulary": "suffolk",
    "surrey police": "surrey",
    "sussex police": "sussex",
    "thames valley police": "thames-valley",
    "warwickshire police": "warwickshire",
    "west mercia police": "west-mercia",
    "west midlands police": "west-midlands",
    "west yorkshire police": "west-yorkshire",
    "wiltshire police": "wiltshire",
}


def fetch_url(url: str, timeout: int = 25) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.geturl(), resp.read().decode("utf-8", errors="replace")


def ym_to_int(ym: str) -> int:
    y, m = ym.split("-")
    return int(y) * 12 + (int(m) - 1)


def int_to_ym(val: int) -> str:
    y, m0 = divmod(val, 12)
    return f"{y:04d}-{m0 + 1:02d}"


def expand_month_range(start_ym: str, end_ym: str) -> list[str]:
    a, b = ym_to_int(start_ym), ym_to_int(end_ym)
    if b < a:
        return []
    return [int_to_ym(v) for v in range(a, b + 1)]


def resolve_force_id(prefix: str, api_forces_by_name: dict[str, str]) -> str | None:
    key = " ".join(prefix.strip().lower().replace("&amp;", "&").split())
    if key in FORCE_NAME_ALIASES:
        return FORCE_NAME_ALIASES[key]
    if key in api_forces_by_name:
        return api_forces_by_name[key]
    # Substring fallback on canonical aliases
    for alias, fid in FORCE_NAME_ALIASES.items():
        if key == alias or key.startswith(alias):
            return fid
    return None


def parse_months_from_clause(clause: str) -> set[str]:
    """
    Parse Police.uk changelog date clauses such as:
      - 'for October 2026.'
      - 'from February 2026 to September 2026.'
      - 'from January - May 2025, January to December 2024 and August to December 2023.'
      - 'for June 2024, October 2024 and November 2024.'
      - 'from January and March to April 2024, January to December 2023'
    Returns a set of 'YYYY-MM' strings.
    """
    cleaned = clause.strip().rstrip(".")
    # Normalise hyphenated ranges between months to 'to'
    cleaned = re.sub(r"\s*[-–—]\s*", " to ", cleaned)
    months_found: set[str] = set()

    # Split on commas or ' and ' when preceded by a 4-digit year, to isolate year-anchored segments
    segments = re.split(r",\s*|\s+and\s+(?=[A-Za-z]+\s+(?:to\s+)?(?:[A-Za-z]+\s+)?20\d{2})", cleaned)
    month_pat = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"

    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        # Pattern A: MonthA YearA to MonthB YearB
        m_full = re.search(
            rf"({month_pat})\s+(20\d{{2}})\s+to\s+({month_pat})\s+(20\d{{2}})",
            seg,
            re.I,
        )
        if m_full:
            m1, y1, m2, y2 = m_full.groups()
            s = f"{int(y1):04d}-{MONTH_NAMES[m1.lower()]:02d}"
            e = f"{int(y2):04d}-{MONTH_NAMES[m2.lower()]:02d}"
            months_found.update(expand_month_range(s, e))
            continue

        # Pattern B: MonthA to MonthB Year (same year)
        m_same_yr = re.search(
            rf"({month_pat})\s+to\s+({month_pat})\s+(20\d{{2}})",
            seg,
            re.I,
        )
        if m_same_yr:
            m1, m2, yr = m_same_yr.groups()
            s = f"{int(yr):04d}-{MONTH_NAMES[m1.lower()]:02d}"
            e = f"{int(yr):04d}-{MONTH_NAMES[m2.lower()]:02d}"
            months_found.update(expand_month_range(s, e))
            # Check if an earlier single month preceded 'and MonthA to MonthB Year' (e.g., 'January and March to April 2024')
            prefix = seg[: m_same_yr.start()]
            for pm in re.findall(rf"\b({month_pat})\b", prefix, re.I):
                months_found.add(f"{int(yr):04d}-{MONTH_NAMES[pm.lower()]:02d}")
            continue

        # Pattern C: Single Month Year (one or more in segment)
        for m_single in re.finditer(rf"\b({month_pat})\s+(20\d{{2}})\b", seg, re.I):
            mon, yr = m_single.groups()
            months_found.add(f"{int(yr):04d}-{MONTH_NAMES[mon.lower()]:02d}")

    return months_found


def parse_changelog(
    html: str, api_forces_by_name: dict[str, str]
) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main") or soup

    current_section: str | None = None
    sections: dict[str, list[str]] = {}
    section_order: list[str] = []

    for el in main.find_all(["h2", "h3", "li"]):
        txt = " ".join(el.get_text(" ", strip=True).split())
        if el.name in ("h2", "h3"):
            if txt == "Known Issues":
                current_section = "Known Issues"
                if current_section not in sections:
                    sections[current_section] = []
                    section_order.append(current_section)
            else:
                m = re.match(
                    r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+(20\d{2})$",
                    txt,
                )
                if m:
                    ym = f"{int(m.group(2)):04d}-{MONTH_NAMES[m.group(1).lower()]:02d}"
                    current_section = ym
                    if ym not in sections:
                        sections[ym] = []
                        section_order.append(ym)
        elif el.name == "li" and current_section:
            sections[current_section].append(txt)

    known_issues_raw = sections.get("Known Issues", [])
    known_issues_structured: list[dict[str, Any]] = []
    force_known_issues: dict[str, list[dict[str, str]]] = defaultdict(list)
    court_outcomes_notice = None

    for item in known_issues_raw:
        if "court outcomes" in item.lower() and "june 2019" in item.lower():
            court_outcomes_notice = item
            known_issues_structured.append(
                {
                    "scope": "all_forces_england_wales_ni",
                    "force_id": None,
                    "issue_type": "permanent_court_outcomes_blackout",
                    "since": "2019-06",
                    "notice": item,
                }
            )
            continue
        if ":" in item:
            prefix, rest = item.split(":", 1)
            fid = resolve_force_id(prefix, api_forces_by_name)
            issue_type = "general_known_issue"
            low = rest.lower()
            if "no crime, outcome or stop and search" in low:
                issue_type = "chronic_total_blackout"
            elif "outcomes data is unreliable" in low:
                issue_type = "unreliable_outcomes"
            elif "latitude and longitude" in low:
                issue_type = "missing_geocoding"
            elif "asb data has not been provided" in low:
                issue_type = "missing_asb_stream"
            elif "stop and search" in low:
                issue_type = "stop_and_search_disruption"

            entry = {
                "scope": "force",
                "force_id": fid,
                "force_label": prefix.strip(),
                "issue_type": issue_type,
                "notice": item,
            }
            known_issues_structured.append(entry)
            if fid:
                force_known_issues[fid].append({"issue_type": issue_type, "notice": rest.strip()})

    # Walk monthly changelog sections chronologically (oldest -> newest)
    # Track crime missing notices and subsequent crime refreshes
    monthly_sections = sorted(k for k in sections if re.match(r"^20\d{2}-\d{2}$", k))
    crime_not_provided: dict[tuple[str, str], str] = {}  # (fid, target_ym) -> release_ym
    crime_refreshed: dict[tuple[str, str], list[str]] = defaultdict(list)  # (fid, target_ym) -> [release_yms]
    unparsed_crime_lines: list[str] = []

    for release_ym in monthly_sections:
        for line in sections[release_ym]:
            low = line.lower()
            if "stop and search" in low:
                continue
            if ":" not in line:
                continue
            prefix, rest = line.split(":", 1)
            fid = resolve_force_id(prefix, api_forces_by_name)
            if not fid:
                continue
            rlow = rest.lower()
            if "crime" not in rlow and "street" not in rlow:
                continue

            if "not provided" in rlow:
                target_months = parse_months_from_clause(rest)
                if not target_months:
                    target_months = {release_ym}
                for tm in target_months:
                    crime_not_provided[(fid, tm)] = release_ym
            elif "refresh" in rlow:
                target_months = parse_months_from_clause(rest)
                if target_months:
                    for tm in target_months:
                        crime_refreshed[(fid, tm)].append(release_ym)
                else:
                    unparsed_crime_lines.append(f"[{release_ym}] {line}")

    return {
        "court_outcomes_notice": court_outcomes_notice,
        "known_issues": known_issues_structured,
        "force_known_issues": dict(force_known_issues),
        "crime_not_provided": crime_not_provided,
        "crime_refreshed": dict(crime_refreshed),
        "unparsed_crime_lines": unparsed_crime_lines,
        "monthly_sections_parsed": len(monthly_sections),
        "monthly_sections": monthly_sections,
    }


def main(output: Path = OUT_PATH) -> int:
    now_utc = dt.datetime.now(dt.timezone.utc)
    endpoint_statuses: dict[str, dict[str, Any]] = {}

    # Space requests and propagate rate limits to the availability check.
    st_lu, url_lu, body_lu = fetch_url(ENDPOINTS["crime_last_updated"])
    endpoint_statuses["crime_last_updated"] = {"url": url_lu, "http_status": st_lu}
    last_updated_raw = json.loads(body_lu)["date"]  # e.g. "2026-10-01"
    latest_month = last_updated_raw[:7]

    time.sleep(2)
    st_f, url_f, body_f = fetch_url(ENDPOINTS["forces"])
    endpoint_statuses["forces"] = {"url": url_f, "http_status": st_f}
    api_forces = json.loads(body_f)

    time.sleep(2)
    st_d, url_d, body_d = fetch_url(ENDPOINTS["crimes_street_dates"])
    endpoint_statuses["crimes_street_dates"] = {"url": url_d, "http_status": st_d}
    street_dates_raw = json.loads(body_d)

    time.sleep(2)
    st_cl, url_cl, body_cl = fetch_url(ENDPOINTS["changelog"])
    endpoint_statuses["changelog"] = {"url": url_cl, "http_status": st_cl}

    # Build chronological 24-month window ending at latest_month
    all_api_months = sorted(d["date"] for d in street_dates_raw)
    window_months = all_api_months[-24:]
    assert len(window_months) == 24, f"Expected 24 window months, got {len(window_months)}"
    assert window_months[-1] == latest_month, (
        f"Latest month mismatch: {window_months[-1]} vs {latest_month}"
    )

    # Reporting lag calculation (days from end of latest published month to run date)
    ly, lm = map(int, latest_month.split("-"))
    last_day_of_latest_month = dt.date(ly, lm, calendar.monthrange(ly, lm)[1])
    reporting_lag_days_from_month_end = (now_utc.date() - last_day_of_latest_month).days
    months_since_court_blackout = ym_to_int(latest_month) - ym_to_int("2019-06") + 1

    # Map Stop & Search availability by month directly from /api/crimes-street-dates
    ss_by_month: dict[str, set[str]] = {
        d["date"]: set(d.get("stop-and-search", [])) for d in street_dates_raw
    }

    # Build canonical 45-provider list: 44 from /api/forces + btp (tracked on /data/, changelog & S&S)
    api_forces_by_name = {f["name"].strip().lower(): f["id"] for f in api_forces}
    providers: list[dict[str, Any]] = []
    for f in sorted(api_forces, key=lambda x: x["id"]):
        jurisdiction = (
            "Northern Ireland" if f["id"] == "northern-ireland" else "England & Wales"
        )
        providers.append(
            {
                "id": f["id"],
                "name": f["name"],
                "jurisdiction": jurisdiction,
                "in_api_forces": True,
                "provider_scope": "territorial_police_force",
            }
        )
    # Add British Transport Police explicitly (appears in crimes-street-dates, /data/, and changelog)
    if not any(p["id"] == "btp" for p in providers):
        providers.append(
            {
                "id": "btp",
                "name": "British Transport Police",
                "jurisdiction": "Great Britain (Railways; Police.uk feed covers E&W/GB rail)",
                "in_api_forces": False,
                "provider_scope": "non_territorial_rail",
            }
        )
    providers.sort(key=lambda x: x["id"])

    cl = parse_changelog(body_cl, api_forces_by_name)
    crime_not_provided = cl["crime_not_provided"]
    crime_refreshed = cl["crime_refreshed"]
    force_known_issues = cl["force_known_issues"]

    # Determine chronic street-crime blackout forces from Known Issues (GMP)
    chronic_crime_blackout_forces = {
        fid
        for fid, issues in force_known_issues.items()
        if any(i["issue_type"] == "chronic_total_blackout" for i in issues)
    }
    street_crime_caveat_forces = {
        fid
        for fid, issues in force_known_issues.items()
        if any(
            i["issue_type"] in ("unreliable_outcomes", "missing_geocoding")
            for i in issues
        )
    }

    # Build full 45-provider x 24-month matrix
    force_records: list[dict[str, Any]] = []
    monthly_summary_map: dict[str, dict[str, Any]] = {
        m: {
            "month": m,
            "forces_44_street_crime_available": 0,
            "forces_44_street_crime_caveat": 0,
            "forces_44_street_crime_backfilled_late": 0,
            "forces_44_street_crime_still_missing": 0,
            "providers_45_street_crime_still_missing": 0,
            "providers_45_street_crime_backfilled_late": 0,
            "ew43_stop_and_search_available": 0,
            "ew43_stop_and_search_missing": 0,
            "providers_44_with_btp_stop_and_search_available": 0,
            "providers_44_with_btp_stop_and_search_missing": 0,
            "missing_street_crime_forces": [],
            "backfilled_street_crime_forces": [],
            "missing_stop_and_search_forces_ew43": [],
        }
        for m in window_months
    }

    for p in providers:
        fid = p["id"]
        in_44 = p["in_api_forces"]
        is_ni = fid == "northern-ireland"
        months_cells: dict[str, dict[str, Any]] = {}
        sc_still_missing: list[str] = []
        sc_backfilled: list[dict[str, Any]] = []
        ss_missing: list[str] = []
        ss_available: list[str] = []

        for m in window_months:
            # --- Street crime status ---
            was_initially_missing = (fid, m) in crime_not_provided
            # Check if any refresh occurred strictly in or after the missing release month
            refreshes_for_m = sorted(
                r for r in crime_refreshed.get((fid, m), [])
                if r > m  # backfilled in a subsequent monthly publication
            )
            # Special case: Police.uk sometimes refreshes a month in the same release when correcting an earlier draft;
            # only count as backfilled_late if it was initially missing AND a later release refreshed it.
            backfilled_in: str | None = None
            delay_months: int | None = None

            if fid in chronic_crime_blackout_forces and not refreshes_for_m:
                sc_status = "missing"
                sc_still_missing.append(m)
            elif was_initially_missing:
                if refreshes_for_m:
                    sc_status = "backfilled_late"
                    backfilled_in = refreshes_for_m[0]
                    delay_months = ym_to_int(backfilled_in) - ym_to_int(m)
                    sc_backfilled.append(
                        {
                            "month": m,
                            "backfilled_in": backfilled_in,
                            "delay_months": delay_months,
                        }
                    )
                else:
                    sc_status = "missing"
                    sc_still_missing.append(m)
            elif fid in street_crime_caveat_forces:
                sc_status = "available_with_caveat"
            else:
                sc_status = "available"

            # --- Stop & Search status (directly from live /api/crimes-street-dates) ---
            if is_ni:
                ss_status = "not_applicable_ni"
            elif fid in ss_by_month.get(m, set()):
                ss_status = "available"
                ss_available.append(m)
            else:
                ss_status = "missing"
                ss_missing.append(m)

            months_cells[m] = {
                "street_crime": sc_status,
                "stop_and_search": ss_status,
                "backfilled_in": backfilled_in,
                "delay_months": delay_months,
            }

            # Accumulate monthly stats
            ms = monthly_summary_map[m]
            if sc_status == "missing":
                ms["providers_45_street_crime_still_missing"] += 1
                ms["missing_street_crime_forces"].append(fid)
                if in_44:
                    ms["forces_44_street_crime_still_missing"] += 1
            elif sc_status == "backfilled_late":
                ms["providers_45_street_crime_backfilled_late"] += 1
                ms["backfilled_street_crime_forces"].append(fid)
                if in_44:
                    ms["forces_44_street_crime_backfilled_late"] += 1
            elif sc_status == "available_with_caveat":
                if in_44:
                    ms["forces_44_street_crime_caveat"] += 1
            else:
                if in_44:
                    ms["forces_44_street_crime_available"] += 1

            if not is_ni:
                if ss_status == "available":
                    ms["providers_44_with_btp_stop_and_search_available"] += 1
                    if in_44:
                        ms["ew43_stop_and_search_available"] += 1
                else:
                    ms["providers_44_with_btp_stop_and_search_missing"] += 1
                    if in_44:
                        ms["ew43_stop_and_search_missing"] += 1
                        ms["missing_stop_and_search_forces_ew43"].append(fid)

        force_records.append(
            {
                "id": fid,
                "name": p["name"],
                "jurisdiction": p["jurisdiction"],
                "in_api_forces": in_44,
                "provider_scope": p["provider_scope"],
                "known_issues": force_known_issues.get(fid, []),
                "street_crime_still_missing_count": len(sc_still_missing),
                "street_crime_backfilled_late_count": len(sc_backfilled),
                "street_crime_initial_gap_count": len(sc_still_missing) + len(sc_backfilled),
                "street_crime_still_missing_months": sc_still_missing,
                "street_crime_backfilled_late_months": sc_backfilled,
                "stop_and_search_available_count": len(ss_available),
                "stop_and_search_missing_count": len(ss_missing),
                "stop_and_search_missing_months": ss_missing,
                "stop_and_search_applicable": not is_ni,
                "months": months_cells,
            }
        )

    # Aggregate summary metrics for both 44 /api/forces and 45 total Police.uk providers
    f44 = [r for r in force_records if r["in_api_forces"]]
    ew43 = [r for r in f44 if r["stop_and_search_applicable"]]

    summary_44 = {
        "forces_count": len(f44),
        "months_count": len(window_months),
        "total_force_months": len(f44) * len(window_months),
        "street_crime_still_missing_force_months": sum(
            r["street_crime_still_missing_count"] for r in f44
        ),
        "street_crime_backfilled_late_force_months": sum(
            r["street_crime_backfilled_late_count"] for r in f44
        ),
        "street_crime_total_initial_gap_force_months": sum(
            r["street_crime_initial_gap_count"] for r in f44
        ),
        "street_crime_forces_with_still_missing": [
            r["id"] for r in f44 if r["street_crime_still_missing_count"] > 0
        ],
        "street_crime_forces_with_any_initial_gap": [
            r["id"] for r in f44 if r["street_crime_initial_gap_count"] > 0
        ],
        "street_crime_forces_with_known_caveats": [
            r["id"] for r in f44 if r["id"] in street_crime_caveat_forces
        ],
        "latest_month_street_crime_missing_forces": [
            r["id"] for r in f44 if r["months"][latest_month]["street_crime"] == "missing"
        ],
        "stop_and_search_ew43_total_force_months": len(ew43) * len(window_months),
        "stop_and_search_ew43_missing_force_months": sum(
            r["stop_and_search_missing_count"] for r in ew43
        ),
        "stop_and_search_ew43_available_force_months": sum(
            r["stop_and_search_available_count"] for r in ew43
        ),
        "latest_month_stop_and_search_ew43_missing_count": monthly_summary_map[
            latest_month
        ]["ew43_stop_and_search_missing"],
        "latest_month_stop_and_search_ew43_missing_forces": monthly_summary_map[
            latest_month
        ]["missing_stop_and_search_forces_ew43"],
    }

    summary_45 = {
        "providers_count": len(force_records),
        "months_count": len(window_months),
        "total_provider_months": len(force_records) * len(window_months),
        "street_crime_still_missing_provider_months": sum(
            r["street_crime_still_missing_count"] for r in force_records
        ),
        "street_crime_backfilled_late_provider_months": sum(
            r["street_crime_backfilled_late_count"] for r in force_records
        ),
        "street_crime_total_initial_gap_provider_months": sum(
            r["street_crime_initial_gap_count"] for r in force_records
        ),
        "street_crime_providers_with_still_missing": [
            r["id"] for r in force_records if r["street_crime_still_missing_count"] > 0
        ],
        "street_crime_providers_with_any_initial_gap": [
            r["id"] for r in force_records if r["street_crime_initial_gap_count"] > 0
        ],
        "latest_month_street_crime_missing_providers": [
            r["id"]
            for r in force_records
            if r["months"][latest_month]["street_crime"] == "missing"
        ],
        "stop_and_search_44_with_btp_missing_provider_months": sum(
            r["stop_and_search_missing_count"]
            for r in force_records
            if r["stop_and_search_applicable"]
        ),
    }

    payload = {
        "schema_version": "1.0.0",
        "metadata": {
            "generated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "script": "uk_crime_observatory/pipeline/check_police_uk_gaps.py",
            "endpoints_queried": endpoint_statuses,
            "crime_last_updated_api": last_updated_raw,
            "latest_available_month": latest_month,
            "earliest_api_month": all_api_months[0],
            "total_api_months_available": len(all_api_months),
            "window_months": window_months,
            "reporting_lag_days_from_month_end": reporting_lag_days_from_month_end,
            "api_forces_count": len(api_forces),
            "total_providers_tracked": len(force_records),
            "excluded_uk_jurisdictions": [
                {
                    "force": "Police Scotland",
                    "jurisdiction": "Scotland",
                    "reason": "Separate statutory regime and Scottish Crime Recording Standard; never published on Police.uk. Use Scottish Government Recorded Crime releases instead (tagged incompatible with raw E&W totals).",
                }
            ],
            "anti_double_count_warning": (
                "Police Service of Northern Ireland (northern-ireland) appears in Police.uk "
                "alongside the 43 England & Wales territorial forces. NEVER sum Police.uk "
                "records with standalone PSNI statistics or treat Police.uk totals as England & Wales only."
            ),
        },
        "permanent_blackouts_and_known_issues": {
            "court_outcomes_blackout": {
                "status": "unavailable_at_check",
                "unavailable_since": "2019-06",
                "months_elapsed_to_latest_release": months_since_court_blackout,
                "official_changelog_notice": cl["court_outcomes_notice"],
                "analytical_consequence": (
                    "Police.uk cannot measure post-charge convictions, acquittals, discontinuances, "
                    "or court attrition. Use MoJ Criminal Justice Statistics Quarterly and CPS "
                    "Quarterly Data Summaries (noting separate statistical units)."
                ),
            },
            "gmp_total_blackout": {
                "force_id": "greater-manchester",
                "status": ("ongoing_chronic_blackout" if "greater-manchester" in chronic_crime_blackout_forces else "check_monthly_matrix"),
                "missing_months_in_24m_window": next(
                    r["street_crime_still_missing_count"] for r in force_records if r["id"] == "greater-manchester"
                ),
                "official_changelog_notice": next(
                    (
                        i["notice"]
                        for i in force_known_issues.get("greater-manchester", [])
                    ),
                    None,
                ),
                "analytical_consequence": (
                    "Check the monthly matrix for current Greater Manchester gaps. "
                    "Use Home Office quarterly Open Data Tables for GMP counts and outcomes."
                ),
            },
            "btp_street_crime_outage": {
                "force_id": "btp",
                "status": ("ongoing_street_crime_gap" if "btp" in summary_45["latest_month_street_crime_missing_providers"] else "check_monthly_matrix"),
                "in_api_forces": False,
                "missing_months_in_24m_window": next(
                    (
                        r["street_crime_still_missing_count"]
                        for r in force_records
                        if r["id"] == "btp"
                    ),
                    0,
                ),
                "analytical_consequence": (
                    "British Transport Police has a distinct rail remit. Check the monthly matrix for current gaps."
                ),
            },
            "all_official_known_issues": cl["known_issues"],
        },
        "summary": {
            "forces_44_scope": summary_44,
            "providers_45_scope": summary_45,
            "key_finding_banner": (
                f"Missing Data ≠ Falling Crime: As of {latest_month} (lag {reporting_lag_days_from_month_end} days from month-end), "
                f"{summary_45['street_crime_total_initial_gap_provider_months']} provider-months across the last 24 months "
                f"({summary_44['street_crime_total_initial_gap_force_months']} across the 44 /api/forces forces) were missing at initial "
                f"publication on Police.uk — {summary_45['street_crime_still_missing_provider_months']} remain unresolved "
                f"({summary_44['street_crime_still_missing_force_months']} in 44 forces) and "
                f"{summary_45['street_crime_backfilled_late_provider_months']} were backfilled late. "
                f"Stop & Search has {summary_44['stop_and_search_ew43_missing_force_months']}/{summary_44['stop_and_search_ew43_total_force_months']} "
                f"missing E&W force-months ({summary_44['latest_month_stop_and_search_ew43_missing_count']}/43 missing in {latest_month}). "
                f"Court outcomes have been blacked out since June 2019 ({months_since_court_blackout} months)."
            ),
        },
        "monthly_completeness": [monthly_summary_map[m] for m in window_months],
        "home_office_companion_qa_flags": [
            {
                "force": "Humberside",
                "dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables (22 Oct 2026 release)",
                "offence_code": "28K",
                "severity": "critical_withhold_comparison",
                "detail": (
                    "Negative pending-investigation cell counts on offence code 28K (residential home burglary) "
                    "in all 5 quarters (2025-06 through 2026-06) plus comparability flag in 2024/25 workbook. "
                    "Signed raw values must be retained transparently and affected force comparisons withheld."
                ),
            },
            {
                "force": "Avon and Somerset",
                "dataset": "Home Office Outcomes Open Data Tables (YE June 2026) & Police.uk Known Issues",
                "offence_code": "46 (Shoplifting) / Street-level geocoding",
                "severity": "high_caveat",
                "detail": (
                    "37.2% of YE June 2026 shoplifting offences remain pending (Outcome 0), distorting naive "
                    "recorded-cohort rates; separately on Police.uk, ~2,000 crimes/month lack lat/lon since Oct 2015."
                ),
            },
            {
                "force": "Devon and Cornwall",
                "dataset": "Police.uk Known Issues",
                "offence_code": "All street-level outcomes",
                "severity": "high_caveat",
                "detail": (
                    "Police.uk explicitly flags outcomes data as unreliable following the November 2022 "
                    "records management system transition; use Home Office quarterly tables with QA checks."
                ),
            },
            {
                "force": "London, City of",
                "dataset": "Home Office Most Similar Forces (July 2026 Annex B)",
                "offence_code": "All offences",
                "severity": "structural_exclusion",
                "detail": (
                    "No Most Similar Forces peer group assigned because tiny resident population (~8,600) vs "
                    "huge daytime commuter/financial-district denominator makes standard demographic peers invalid."
                ),
            },
        ],
        "forces": force_records,
        "diagnostics": {
            "changelog_monthly_sections_parsed": cl["monthly_sections_parsed"],
            "unparsed_crime_changelog_lines": cl["unparsed_crime_lines"],
        },
    }


    # Self-checks
    assert len(f44) == 44
    assert len(force_records) == 45
    assert payload["permanent_blackouts_and_known_issues"]["court_outcomes_blackout"]["official_changelog_notice"] is not None
    assert len(set(window_months)) == 24
    assert expand_month_range(window_months[0], latest_month) == window_months
    assert cl["monthly_sections_parsed"] >= 24
    assert latest_month in cl["monthly_sections"], "Changelog does not yet cover the API month"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(payload["summary"]["key_finding_banner"])
    print("Latest month missing street crime (45 providers):", summary_45["latest_month_street_crime_missing_providers"])
    print("All forces with still-missing street crime (24m):", [
        (r["id"], r["street_crime_still_missing_count"])
        for r in force_records if r["street_crime_still_missing_count"] > 0
    ])
    print("All forces with backfilled-late street crime (24m):", [
        (r["id"], r["street_crime_backfilled_late_count"])
        for r in force_records if r["street_crime_backfilled_late_count"] > 0
    ])
    print("Unparsed crime lines:", len(cl["unparsed_crime_lines"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
