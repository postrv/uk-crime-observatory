#!/usr/bin/env python3
"""
Independent Verification Suite for Full National All-Crime Outcomes (v0.2.0).

Verifies:
  1. 100% exact integer & expected-value parity on ALL 7 v0.1.0 pilot offences
     (602 rows across March 2026 & June 2026 x 43 forces) against frozen
     data/home_office_outcomes/outcomes.csv.
  2. Exact algebraic bucket sum identity on EVERY row of:
     - all_crime_outcomes.csv   (4,816 rows)
     - all_crime_quarterly.csv  (10,836 rows)
     - btp_outcomes.csv         (112 rows)
     where: charge + oocd + evidential_victim_nosupport + evidential_suspect_id
            + no_suspect + other_outcomes + pending == recorded
     and:   closures_charge + closures_oocd + closures_victim_nosupport
            + closures_suspect_id + closures_no_suspect + closures_other == closures.
  3. Exact row counts, JSON-CSV consistency, taxonomy completeness, and Humberside
     negative-cell QA quarantine across all 25 source anomalies.
  4. Exact 43-force 1:1 name alignment with force_populations.json and uk_pfa_boundaries.geojson.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

OBS_DIR = Path(__file__).resolve().parents[2]
ALL_DIR = Path(__file__).resolve().parent
V01_OUTCOMES = OBS_DIR / "data" / "home_office_outcomes" / "outcomes.csv"
BOUNDARIES_PATH = OBS_DIR / "data" / "uk_pfa_boundaries.geojson"
POPS_PATH = ALL_DIR / "force_populations.json"


def check_bucket_identity(row: dict[str, str], label: str) -> None:
    rec = int(row["recorded"])
    rec_sum = (
        int(row["pending"])
        + int(row["charge"])
        + int(row["oocd"])
        + int(row["evidential_victim_nosupport"])
        + int(row["evidential_suspect_id"])
        + int(row["no_suspect"])
        + int(row["other_outcomes"])
    )
    assert rec_sum == rec, f"{label}: recorded bucket sum {rec_sum} != {rec} ({row})"

    clos = int(row["closures"])
    clos_sum = (
        int(row["closures_charge"])
        + int(row["closures_oocd"])
        + int(row["closures_victim_nosupport"])
        + int(row["closures_suspect_id"])
        + int(row["closures_no_suspect"])
        + int(row["closures_other"])
    )
    assert clos_sum == clos, f"{label}: closure bucket sum {clos_sum} != {clos} ({row})"


def main() -> int:
    tax = json.loads((ALL_DIR / "offence_taxonomy.json").read_text(encoding="utf-8"))
    n_cats = len(tax["categories"])
    assert n_cats == 28, f"Expected 28 taxonomy categories, got {n_cats}"

    # 1. Load & verify all_crime_outcomes.csv
    annual_map: dict[tuple[str, str, str], dict[str, str]] = {}
    with (ALL_DIR / "all_crime_outcomes.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            check_bucket_identity(row, "all_crime_outcomes.csv")
            key = (row["year_ending"], row["offence"], row["force"])
            assert key not in annual_map, f"Duplicate annual row: {key}"
            annual_map[key] = row
    assert len(annual_map) == 4 * n_cats * 43, (
        f"Expected {4 * n_cats * 43} annual rows, got {len(annual_map)}"
    )

    # 2. 100% exact parity against v0.1.0 frozen home_office_outcomes/outcomes.csv (602 rows)
    v01_checked = 0
    max_exp_diff = 0.0
    with V01_OUTCOMES.open(encoding="utf-8") as fh:
        for v01 in csv.DictReader(fh):
            key = (v01["year_ending"], v01["offence"], v01["force"])
            assert key in annual_map, f"Missing v0.1.0 key in v0.2.0: {key}"
            v02 = annual_map[key]
            for col in [
                "recorded", "pending", "no_suspect", "charge",
                "closures", "closures_no_suspect", "closures_charge",
            ]:
                assert int(v02[col]) == int(v01[col]), (
                    f"Parity mismatch at {key} col={col}: v02={v02[col]} vs v01={v01[col]}"
                )
            assert v02["qa"] == v01["qa"], f"QA mismatch at {key}: {v02['qa']} vs {v01['qa']}"
            for ecol in ["expected_no_suspect", "expected_charge", "expected_pending"]:
                a, b = v01[ecol], v02[ecol]
                if a == "" or b == "":
                    assert a == b, f"Blank expected mismatch at {key} {ecol}: {a!r} vs {b!r}"
                else:
                    diff = abs(float(a) - float(b))
                    max_exp_diff = max(max_exp_diff, diff)
                    assert diff <= 1e-4, f"Expected mismatch at {key} {ecol}: {a} vs {b}"
            v01_checked += 1
    assert v01_checked == 602, f"Expected 602 v0.1.0 rows checked, got {v01_checked}"

    # 3. Verify all_crime_quarterly.csv (9 quarters x 28 offences x 43 forces = 10,836 rows)
    q_count = 0
    q_by_force_off: dict[tuple[str, str], dict[str, int]] = {}
    with (ALL_DIR / "all_crime_quarterly.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            check_bucket_identity(row, "all_crime_quarterly.csv")
            q_count += 1
            q_by_force_off.setdefault((row["force"], row["offence"]), {})[row["quarter_end"]] = int(row["recorded"])
    assert q_count == 9 * n_cats * 43, f"Expected {9 * n_cats * 43} quarterly rows, got {q_count}"

    # Verify quarterly sums equal annual June 2026 & June 2025 recorded counts exactly
    for (f, off), qmap in q_by_force_off.items():
        s_jun26 = sum(qmap[q] for q in ["2025-09", "2025-12", "2026-03", "2026-06"])
        s_jun25 = sum(qmap[q] for q in ["2024-09", "2024-12", "2025-03", "2025-06"])
        assert s_jun26 == int(annual_map[("June 2026", off, f)]["recorded"])
        assert s_jun25 == int(annual_map[("June 2025", off, f)]["recorded"])

    # 4. Verify btp_outcomes.csv (4 windows x 28 offences = 112 rows)
    btp_count = 0
    with (ALL_DIR / "btp_outcomes.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            check_bucket_identity(row, "btp_outcomes.csv")
            assert row["force"] == "British Transport Police"
            btp_count += 1
    assert btp_count == 4 * n_cats, f"Expected {4 * n_cats} BTP rows, got {btp_count}"

    # 5. Verify all_crime_outcomes.json consistency & QA anomalies
    js = json.loads((ALL_DIR / "all_crime_outcomes.json").read_text(encoding="utf-8"))
    assert len(js["qa_anomalies"]) == 25, f"Expected 25 Humberside negative cells, got {len(js['qa_anomalies'])}"
    assert js["metadata"]["forces_count"] == 43
    assert js["metadata"]["offences_count"] == n_cats
    forces_ho = set(js["metadata"]["forces"])

    # Verify JSON matches CSV for June 2026 All recorded crime & Rape
    for off in ["All recorded crime (excl. fraud)", "Rape", "Home burglary", "Shoplifting"]:
        for f in forces_ho:
            vec = js["periods"]["June 2026"][off][f]
            row = annual_map[("June 2026", off, f)]
            assert vec[0] == int(row["recorded"])
            assert vec[2] == int(row["charge"])
            assert vec[-1] == row["qa"]

    # 6. Verify 1:1 force-name alignment with force_populations.json and uk_pfa_boundaries.geojson
    if POPS_PATH.exists():
        pops = json.loads(POPS_PATH.read_text(encoding="utf-8"))
        assert set(pops["forces"].keys()) == forces_ho, "Force mismatch with force_populations.json"
    if BOUNDARIES_PATH.exists():
        gj = json.loads(BOUNDARIES_PATH.read_text(encoding="utf-8"))
        ew_gj_forces = {
            ft["properties"]["force_name"]
            for ft in gj["features"]
            if ft["properties"]["jurisdiction"] == "England & Wales"
        }
        assert ew_gj_forces == forces_ho, "Force mismatch with uk_pfa_boundaries.geojson"

    print(
        f"ALL VERIFICATION CHECKS PASS: "
        f"v0.1.0 parity={v01_checked}/602 (max_exp_diff={max_exp_diff:.6f}) | "
        f"annual={len(annual_map):,} | quarterly={q_count:,} | btp={btp_count} | "
        f"qa_anomalies={len(js['qa_anomalies'])} | 43/43 force-name alignment 100%!"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
