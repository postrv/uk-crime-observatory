#!/usr/bin/env python3
"""
Fetch Real Live-Verified Multi-Month Police.uk Showcase Fixtures for the
Map Interrogation Workbench & Deterministic Unit Tests.

Queries official live Police.uk API endpoints politely (spaced requests, zero hammering):
  - https://data.police.uk/api/locate-neighbourhood?q={lat},{lng}
  - https://data.police.uk/api/crimes-street/{category}?lat={lat}&lng={lng}&date={month}
  - https://data.police.uk/api/crimes-street/all-crime?lat={lat}&lng={lng}&date={month}

Window: 6 months (2026-05 through 2026-10; target_month = 2026-10).
6 diverse UK showcase locations covering different offence classes & GMP missing-data gate:
  1. Westminster / Oxford Circus (Metropolitan Police) — theft-from-the-person
  2. Birmingham City / Digbeth (West Midlands) — vehicle-crime
  3. Leeds City Centre (West Yorkshire) — violent-crime
  4. Bristol Broadmead (Avon and Somerset) — shoplifting
  5. Newcastle City Centre (Northumbria) — robbery
  6. Manchester Piccadilly (Greater Manchester) — burglary (LIVE GMP missing-data gate demo!)

Outputs:
  uk_crime_observatory/data/interrogate_showcase_fixtures.json
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
OUT_PATH = BASE_DIR / "data" / "interrogate_showcase_fixtures.json"

HEADERS = {
    "User-Agent": (
        "UK-Crime-Observatory/0.2 "
        "(+https://github.com/postrv/carns-burglary-osint-analysis; "
        "polite-showcase-fixture-snapshot)"
    )
}

MONTHS_6 = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
TARGET_MONTH = "2026-10"

SHOWCASES: list[dict[str, Any]] = [
    {
        "fixture_id": "westminster_oxford_st_theft_person",
        "title": "Westminster / Oxford Circus — Theft from the Person",
        "subtitle": "London West End phone & personal theft hotspot (Metropolitan Police)",
        "postcode": "W1B 3AG",
        "lat": 51.5152,
        "lng": -0.1419,
        "force_name": "Metropolitan Police",
        "police_uk_force_id": "metropolitan",
        "police_uk_category": "theft-from-the-person",
        "home_office_offence": "Theft from the person",
        "recommended_foi_campaign": "CAMP-03",
        "expected_data_health_gate": "ok",
    },
    {
        "fixture_id": "birmingham_digbeth_vehicle_crime",
        "title": "Birmingham City / Digbeth — Vehicle Crime",
        "subtitle": "Urban vehicle theft & interference cluster (West Midlands Police)",
        "postcode": "B5 6DR",
        "lat": 52.4760,
        "lng": -1.8895,
        "force_name": "West Midlands",
        "police_uk_force_id": "west-midlands",
        "police_uk_category": "vehicle-crime",
        "home_office_offence": "Vehicle offences",
        "recommended_foi_campaign": "CAMP-09",
        "expected_data_health_gate": "ok",
    },
    {
        "fixture_id": "leeds_centre_violent_crime",
        "title": "Leeds City Centre — Violence & Sexual Offences",
        "subtitle": "Night-time economy violence & victim-attrition profile (West Yorkshire Police)",
        "postcode": "LS1 5DL",
        "lat": 53.7997,
        "lng": -1.5492,
        "force_name": "West Yorkshire",
        "police_uk_force_id": "west-yorkshire",
        "police_uk_category": "violent-crime",
        "home_office_offence": "Violence with injury",
        "recommended_foi_campaign": "CAMP-07",
        "expected_data_health_gate": "ok",
    },
    {
        "fixture_id": "bristol_broadmead_shoplifting",
        "title": "Bristol Broadmead — Shoplifting",
        "subtitle": "Retail theft corridor & high-pending cohort caveat (Avon and Somerset)",
        "postcode": "BS1 3EA",
        "lat": 51.4584,
        "lng": -2.5879,
        "force_name": "Avon and Somerset",
        "police_uk_force_id": "avon-and-somerset",
        "police_uk_category": "shoplifting",
        "home_office_offence": "Shoplifting",
        "recommended_foi_campaign": "CAMP-02",
        "expected_data_health_gate": "caveat_missing_geocoding_and_high_pending",
    },
    {
        "fixture_id": "newcastle_centre_robbery",
        "title": "Newcastle City Centre — Robbery",
        "subtitle": "Urban personal/business robbery attrition & survival curve (Northumbria Police)",
        "postcode": "NE1 5DL",
        "lat": 54.9738,
        "lng": -1.6132,
        "force_name": "Northumbria",
        "police_uk_force_id": "northumbria",
        "police_uk_category": "robbery",
        "home_office_offence": "All robbery",
        "recommended_foi_campaign": "CAMP-03",
        "expected_data_health_gate": "ok",
    },
    {
        "fixture_id": "manchester_piccadilly_gmp_missing_gate",
        "title": "Manchester Piccadilly — Missing-Data Gate Demo (GMP)",
        "subtitle": "Demonstrates why 0/near-0 Police.uk rows ≠ zero crime (GMP 24/24 months missing)",
        "postcode": "M1 2PB",
        "lat": 53.4774,
        "lng": -2.2309,
        "force_name": "Greater Manchester",
        "police_uk_force_id": "greater-manchester",
        "police_uk_category": "burglary",
        "home_office_offence": "All burglary",
        "recommended_foi_campaign": "CAMP-01",
        "expected_data_health_gate": "missing_chronic_blackout_gmp",
    },
]


def fetch_json_polite(url: str, retries: int = 4) -> tuple[int, Any]:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            return e.code, None
        except Exception:
            if attempt < retries - 1:
                time.sleep(1.0)
                continue
            return -1, None
    return -1, None


def slim_incident(raw: dict[str, Any]) -> dict[str, Any]:
    loc = raw.get("location") or {}
    st = loc.get("street") or {}
    out = raw.get("outcome_status")
    return {
        "id": raw.get("id"),
        "category": raw.get("category"),
        "month": raw.get("month"),
        "location": {
            "latitude": loc.get("latitude"),
            "longitude": loc.get("longitude"),
            "street": {"id": st.get("id"), "name": st.get("name")},
        },
        "outcome_status": (
            {"category": out.get("category"), "date": out.get("date")}
            if isinstance(out, dict)
            else None
        ),
    }


def main() -> int:
    fixtures_out: list[dict[str, Any]] = []
    now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for spec in SHOWCASES:
        lat, lng = spec["lat"], spec["lng"]
        cat = spec["police_uk_category"]
        print(f"Fetching showcase: {spec['fixture_id']} ({cat} @ {lat},{lng})...", flush=True)

        # 1. Locate neighbourhood
        st_nb, nb = fetch_json_polite(
            f"https://data.police.uk/api/locate-neighbourhood?q={lat},{lng}"
        )
        time.sleep(0.25)

        target_incidents: list[dict[str, Any]] = []
        all_crime_monthly: dict[str, dict[str, Any]] = {}
        other_crimes_outcome_totals: Counter[str] = Counter()
        category_mix_6m: Counter[str] = Counter()
        total_all_crime_6m = 0
        total_other_crime_6m = 0

        for m in MONTHS_6:
            # Fetch all-crime once per month (includes target category + all other crimes -> halves API calls!)
            url_all = f"https://data.police.uk/api/crimes-street/all-crime?lat={lat}&lng={lng}&date={m}"
            st_a, rows_all = fetch_json_polite(url_all)
            time.sleep(0.30)

            if st_a != 200 or not isinstance(rows_all, list):
                all_crime_monthly[m] = {
                    "http_status": st_a,
                    "all_crime_count": 0,
                    "target_count": 0,
                    "other_crimes_count": 0,
                    "other_crimes_outcomes": {},
                }
                continue

            m_target = []
            m_other_outcomes: Counter[str] = Counter()
            for r in rows_all:
                rcat = r.get("category", "unknown")
                category_mix_6m[rcat] += 1
                if rcat == cat:
                    m_target.append(slim_incident(r))
                else:
                    os_obj = r.get("outcome_status")
                    os_lbl = os_obj.get("category") if isinstance(os_obj, dict) and os_obj.get("category") else "No outcome recorded"
                    m_other_outcomes[os_lbl] += 1
                    other_crimes_outcome_totals[os_lbl] += 1

            target_incidents.extend(m_target)
            n_all = len(rows_all)
            n_tgt = len(m_target)
            n_oth = n_all - n_tgt
            total_all_crime_6m += n_all
            total_other_crime_6m += n_oth

            all_crime_monthly[m] = {
                "http_status": st_a,
                "all_crime_count": n_all,
                "target_count": n_tgt,
                "other_crimes_count": n_oth,
                "other_crimes_outcomes": dict(m_other_outcomes),
            }

        print(
            f"  -> {spec['fixture_id']}: target={len(target_incidents):,}, "
            f"all_crime={total_all_crime_6m:,}, other={total_other_crime_6m:,}, nb={nb}",
            flush=True,
        )

        fixtures_out.append(
            {
                **spec,
                "window_months": MONTHS_6,
                "target_month": TARGET_MONTH,
                "query_radius_mode": "police_uk_default_1_mile_circle",
                "neighbourhood": nb if st_nb == 200 else None,
                "fetched_at_utc": now_utc,
                "summary": {
                    "target_incidents_6m": len(target_incidents),
                    "target_incidents_target_month": all_crime_monthly[TARGET_MONTH]["target_count"],
                    "all_crime_6m": total_all_crime_6m,
                    "other_crimes_6m": total_other_crime_6m,
                    "other_crimes_outcomes_6m": dict(other_crimes_outcome_totals),
                    "category_mix_6m": dict(category_mix_6m.most_common()),
                },
                "all_crime_monthly": all_crime_monthly,
                "target_incidents": target_incidents,
            }
        )

    payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": now_utc,
        "source": "Live Police.uk Street-Level Crime API (https://data.police.uk/api/crimes-street/all-crime)",
        "licence": "Open Government Licence v3.0 (OGL v3.0)",
        "window_months": MONTHS_6,
        "target_month": TARGET_MONTH,
        "fixtures_count": len(fixtures_out),
        "caveats": [
            "Police.uk snaps coordinates to anonymised approximate street/location points; exact premises cannot be inferred.",
            "Manchester Piccadilly demonstrates Greater Manchester Police's ongoing Police.uk blackout (24/24 months missing): any tiny stray count reflects neighbouring/BTP boundary crumbs, NOT actual Manchester crime.",
            "Fetching all-crime once per month yields both exact target-category incidents and exact matched-control baseline counts at identical coordinates and time window."
        ],
        "fixtures": fixtures_out,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
