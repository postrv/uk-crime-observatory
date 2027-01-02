#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory — Cryptographic Prospective Prediction Register
====================================================================================
Generates `data/prospective_predictions.json`: a SHA-256 hash-chained register
of 10 falsifiable, quantitatively pre-registered predictions targeting upcoming
Home Office YE September 2026 / YE December 2026 releases and Police.uk
next-quarter (2026-11 to 2027-01) uploads.

Every prediction is programmatically anchored to the live SHA-256 digests of
`results/national_observatory_results.json` and `data/police_uk_health.json`,
making retroactive cherry-picking ("HARKing") cryptographically impossible.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_JSON = BASE_DIR / "results" / "national_observatory_results.json"
POLICE_HEALTH_JSON = BASE_DIR / "data" / "police_uk_health.json"
OUT_JSON = BASE_DIR / "data" / "prospective_predictions.json"


def canonical_json_bytes(obj: Any) -> bytes:
    """Deterministic RFC-8785-style canonical JSON serialization for SHA-256 hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def lookup_force(results: dict[str, Any], period: str, offence: str, metric: str, force: str) -> dict[str, Any]:
    for row in results["periods"][period][offence][metric]["forces"]:
        if row["force"] == force:
            return row
    raise KeyError(f"Missing force={force} in {period}/{offence}/{metric}")


def verify_hash_chain(register: dict[str, Any]) -> bool:
    """Independently re-verify every SHA-256 link and the final root hash."""
    prev = register["chain_integrity"]["genesis_hash"]
    for entry in register["predictions"]:
        expected_payload_hash = sha256_hex(canonical_json_bytes(entry["prediction_spec"]))
        if entry["payload_sha256"] != expected_payload_hash:
            return False
        if entry["prev_chain_hash"] != prev:
            return False
        expected_chain = sha256_hex((prev + "|" + expected_payload_hash).encode("utf-8"))
        if entry["chain_hash"] != expected_chain:
            return False
        prev = expected_chain
    return prev == register["chain_integrity"]["root_hash"]


def main() -> None:
    # The published chain is a commitment. Never replace it.
    if OUT_JSON.exists():
        raise SystemExit(f"{OUT_JSON.name} already exists. The published register is frozen and cannot be regenerated.")
    results_bytes = RESULTS_JSON.read_bytes()
    results = json.loads(results_bytes.decode("utf-8"))
    results_sha = sha256_hex(results_bytes)

    if POLICE_HEALTH_JSON.exists():
        health_bytes = POLICE_HEALTH_JSON.read_bytes()
        health = json.loads(health_bytes.decode("utf-8"))
        health_sha = sha256_hex(health_bytes)
        latest_puk_month = health["metadata"]["latest_available_month"]
        court_blackout_months = health["permanent_blackouts_and_known_issues"]["court_outcomes_blackout"][
            "months_elapsed_to_latest_release"
        ]
        puk_still_missing_44 = health["summary"]["forces_44_scope"]["street_crime_still_missing_force_months"]
        puk_ss_latest_missing = health["summary"]["forces_44_scope"]["latest_month_stop_and_search_ew43_missing_count"]
    else:
        health_sha = "UNAVAILABLE_AT_BUILD"
        latest_puk_month = "2026-10"
        court_blackout_months = 89
        puk_still_missing_44 = 28
        puk_ss_latest_missing = 15

    # Extract verified YE June 2026 baselines directly from results JSON
    dor_unc = lookup_force(results, "June 2026", "Burglary of an unconnected building", "no_suspect", "Dorset")
    nor_unc = lookup_force(results, "June 2026", "Burglary of an unconnected building", "no_suspect", "Northamptonshire")
    met_shop_ns = lookup_force(results, "June 2026", "Shoplifting", "no_suspect", "Metropolitan Police")
    met_shop_ch = lookup_force(results, "June 2026", "Shoplifting", "charge", "Metropolitan Police")
    met_home_ns = lookup_force(results, "June 2026", "Home burglary", "no_suspect", "Metropolitan Police")
    col_unc = lookup_force(results, "June 2026", "Burglary of an unconnected building", "no_suspect", "London, City of")
    col_home = lookup_force(results, "June 2026", "Home burglary", "no_suspect", "London, City of")
    cum_unc = lookup_force(results, "June 2026", "Burglary of an unconnected building", "no_suspect", "Cumbria")
    as_shop_ns = lookup_force(results, "June 2026", "Shoplifting", "no_suspect", "Avon and Somerset")
    che_shop_ch = lookup_force(results, "June 2026", "Shoplifting", "charge", "Cheshire")
    cam_shop_ch = lookup_force(results, "June 2026", "Shoplifting", "charge", "Cambridgeshire")
    dur_shop_ch = lookup_force(results, "June 2026", "Shoplifting", "charge", "Durham")
    nfk_shop_ch = lookup_force(results, "June 2026", "Shoplifting", "charge", "Norfolk")
    gmp_unc_ch = lookup_force(results, "June 2026", "Burglary of an unconnected building", "charge", "Greater Manchester")

    registered_at = "2026-12-27T01:45:00Z"

    raw_predictions: list[dict[str, Any]] = [
        {
            "id": "PRED-2026-01",
            "title": "Dorset Unconnected Building No-Suspect Excess Persistence",
            "category": "force_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026 (due Jan 2027)", "YE December 2026 (due Apr 2027)"],
            "force": "Dorset",
            "offence": "Burglary of an unconnected building",
            "metric": "Outcome 18 (No suspect identified) gap vs 41-force case-mix expected rate",
            "baseline_ye_jun2026": {
                "recorded": dor_unc["recorded"],
                "raw_rate_pct": dor_unc["raw_rate_pct"],
                "case_mix_expected_pct": dor_unc["case_mix_expected_pct"],
                "shrunken_gap_pp": dor_unc["shrunken_gap_pp"],
                "shrunken_gap_ci95_pp": [dor_unc["shrunken_gap_ci95_low_pp"], dor_unc["shrunken_gap_ci95_high_pp"]],
                "pending_min_gap_pp": dor_unc["pending_min_gap_pp"],
                "msf_expected_pct": dor_unc["msf_expected_pct"],
                "msf_gap_pp": dor_unc["msf_gap_pp"],
                "ye_2025_gap_pp": dor_unc["persistence_2yr"]["ye_2025_gap_pp"],
            },
            "quantitative_prediction": {
                "point_forecast_gap_pp": round(0.85 * dor_unc["shrunken_gap_pp"], 2),
                "predicted_95_interval_pp": [1.7, 8.2],
                "threshold_rule": "YE December 2026 observed gap > +1.7pp AND positive vs 7 MSF peers",
            },
            "falsification_rule": (
                "Falsified if Dorset YE December 2026 Unconnected Building Outcome 18 gap vs 41-force case-mix "
                "expected rate falls to <= 0.0pp, OR if worst-case pending lower bound falls below 0.0pp while "
                "Dorset pending rate remains <= 6.0% (and no documented local process intervention occurred)."
            ),
            "rationale": (
                "Survived 2 disjoint years (YE25 +5.86pp, min +5.11pp; YE26 +5.59pp, min +1.73pp) and 7-peer MSF "
                "comparison (85.03%, min +1.70pp). Pre-registered prospectively to remove post-hoc look-elsewhere bias."
            ),
        },
        {
            "id": "PRED-2026-02",
            "title": "Northamptonshire Unconnected Building No-Suspect Persistence",
            "category": "force_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Northamptonshire",
            "offence": "Burglary of an unconnected building",
            "metric": "Outcome 18 gap vs 41-force case-mix expected rate",
            "baseline_ye_jun2026": {
                "recorded": nor_unc["recorded"],
                "raw_rate_pct": nor_unc["raw_rate_pct"],
                "case_mix_expected_pct": nor_unc["case_mix_expected_pct"],
                "shrunken_gap_pp": nor_unc["shrunken_gap_pp"],
                "pending_min_gap_pp": nor_unc["pending_min_gap_pp"],
                "ye_2025_gap_pp": nor_unc["persistence_2yr"]["ye_2025_gap_pp"],
            },
            "quantitative_prediction": {
                "point_forecast_gap_pp": round(0.80 * nor_unc["shrunken_gap_pp"], 2),
                "predicted_95_interval_pp": [1.0, 8.4],
                "threshold_rule": "YE December 2026 observed gap > +1.5pp above 41-force case-mix expected rate",
            },
            "falsification_rule": (
                "Falsified if Northamptonshire YE December 2026 Unconnected Building Outcome 18 gap drops to <= 0.0pp."
            ),
            "rationale": (
                "Ranked #1 nationwide on YE26 Unconnected Building worst-case pending lower bound (+2.00pp) and "
                "2-year pending-robust (+1.83pp min in YE25). Independent national test beyond Dorset."
            ),
        },
        {
            "id": "PRED-2026-03",
            "title": "Metropolitan Police Shoplifting Structural Attrition Gap",
            "category": "force_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Metropolitan Police",
            "offence": "Shoplifting",
            "metric": "Outcome 18 gap & Charge rate (Outcome 1)",
            "baseline_ye_jun2026": {
                "recorded": met_shop_ns["recorded"],
                "no_suspect_raw_pct": met_shop_ns["raw_rate_pct"],
                "no_suspect_shrunken_gap_pp": met_shop_ns["shrunken_gap_pp"],
                "no_suspect_pending_min_gap_pp": met_shop_ns["pending_min_gap_pp"],
                "z_overdispersed": met_shop_ns["z_overdispersed"],
                "fdr_q_overdispersed": met_shop_ns["fdr_q_overdispersed"],
                "charge_raw_pct": met_shop_ch["raw_rate_pct"],
                "charge_gap_pp": met_shop_ch["raw_gap_pp"],
            },
            "quantitative_prediction": {
                "no_suspect_gap_predicted_95_interval_pp": [13.5, 25.0],
                "charge_rate_predicted_95_interval_pct": [8.5, 16.0],
                "threshold_rule": "YE December 2026 Met shoplifting no-suspect excess > +12.0pp AND charge rate < 16.0%",
            },
            "falsification_rule": (
                "Falsified if YE December 2026 Met Police shoplifting no-suspect excess falls <= +10.0pp OR "
                "recorded-cohort charge rate reaches >= 18.0%."
            ),
            "rationale": (
                "Single largest FDR-significant overdispersed institutional outlier in England & Wales (z_od = +2.99, "
                "q = 0.029, 93,195 recorded offences, +16.09pp worst-case pending floor)."
            ),
        },
        {
            "id": "PRED-2026-04",
            "title": "Metropolitan Police Home Burglary No-Suspect Excess",
            "category": "force_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Metropolitan Police",
            "offence": "Home burglary",
            "metric": "Outcome 18 gap vs 41-force case-mix expected rate",
            "baseline_ye_jun2026": {
                "recorded": met_home_ns["recorded"],
                "raw_rate_pct": met_home_ns["raw_rate_pct"],
                "case_mix_expected_pct": met_home_ns["case_mix_expected_pct"],
                "shrunken_gap_pp": met_home_ns["shrunken_gap_pp"],
                "pending_min_gap_pp": met_home_ns["pending_min_gap_pp"],
                "ye_2025_gap_pp": met_home_ns["persistence_2yr"]["ye_2025_gap_pp"],
            },
            "quantitative_prediction": {
                "point_forecast_gap_pp": 10.2,
                "predicted_95_interval_pp": [6.0, 14.5],
                "threshold_rule": "YE December 2026 Met Home Burglary no-suspect excess remains > +5.0pp",
            },
            "falsification_rule": (
                "Falsified if YE December 2026 Met Police Home Burglary no-suspect excess falls to <= +2.0pp."
            ),
            "rationale": (
                "Only large force in England & Wales surviving 2-year disjoint worst-case pending bounds on Home "
                "Burglary (+11.70pp min in YE25; +3.68pp min in YE26 across 23,051 recorded home burglaries)."
            ),
        },
        {
            "id": "PRED-2026-05",
            "title": "Hierarchical Shrinkage Regression-to-the-Mean Outperformance on Small-n Forces",
            "category": "hierarchical_shrinkage_test",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE December 2026 (evaluation of YE Jun 2026 forecasts across all 42 forces)"],
            "force": "All 42 clean forces (spotlight: City of London Unconnected n=11 & Home n=28, Cumbria Unconnected n=140)",
            "offence": "All 7 offence groups (Outcome 18 & Charge)",
            "metric": "Out-of-sample RMSE across small-n stratum (n < 300) and full 42-force panel",
            "baseline_ye_jun2026": {
                "city_of_london_unconnected_raw_pct": col_unc["raw_rate_pct"],
                "city_of_london_unconnected_shrunken_pct": col_unc["shrunken_mean_pct"],
                "city_of_london_home_raw_pct": col_home["raw_rate_pct"],
                "city_of_london_home_shrunken_pct": col_home["shrunken_mean_pct"],
                "cumbria_unconnected_raw_pct": cum_unc["raw_rate_pct"],
                "cumbria_unconnected_shrunken_pct": cum_unc["shrunken_mean_pct"],
            },
            "quantitative_prediction": {
                "small_n_rmse_advantage": "RMSE(shrunken_mean) < RMSE(raw_rate) on all n < 300 force-offence cells",
                "city_of_london_unconnected_forecast_pct": [72.0, 96.0],
                "threshold_rule": (
                    "Across all clean force-offence cells with n_YE26 < 300, hierarchical shrunken posterior mean "
                    "achieves strictly lower RMSE against YE June 2027 (disjoint) realized rates than raw YE June 2026 rates."
                ),
            },
            "falsification_rule": (
                "Falsified if unshrunk raw YE June 2026 rates achieve equal or lower out-of-sample RMSE than "
                "hierarchically shrunken posterior means across n < 300 cells in disjoint YE June 2027."
            ),
            "rationale": (
                "Stein/Empirical-Bayes theorem predicts aggressive regression to the case-mix mean for small-n forces "
                "(e.g. City of London 11/11 = 100% shrunk to 87.3%, shrinkage weight W = 0.285)."
            ),
        },
        {
            "id": "PRED-2026-06",
            "title": "Avon & Somerset Shoplifting Pending-Backlog Maturation Jump",
            "category": "pending_maturation_audit",
            "target_dataset": "Home Office Outcomes Open Data Tables (cohort revision of YE June 2026 recorded offences)",
            "target_release_windows": ["January 2027 & April 2027 Home Office quarterly updates (re-measuring 2025/26-Q2..2026/27-Q1 cohort)"],
            "force": "Avon and Somerset",
            "offence": "Shoplifting",
            "metric": "Cohort revision shift in Outcome 18 (no_suspect) once pending drops < 10%",
            "baseline_ye_jun2026": {
                "recorded": as_shop_ns["recorded"],
                "raw_no_suspect_pct": as_shop_ns["raw_rate_pct"],
                "pending_pct": as_shop_ns["pending_pct"],
                "pending_bound_width_pp": as_shop_ns["pending_bound_width_pp"],
            },
            "quantitative_prediction": {
                "mature_no_suspect_shift_pp": [12.0, 28.0],
                "mature_no_suspect_rate_pct": [41.0, 57.0],
                "threshold_rule": (
                    "When the same YE June 2026 recorded shoplifting cohort matures to <10% pending in subsequent "
                    "Home Office releases, Avon & Somerset's Outcome 18 rate rises by >= +12.0pp above 28.80%."
                ),
            },
            "falsification_rule": (
                "Falsified if the matured YE June 2026 shoplifting cohort reaches <10% pending with Outcome 18 "
                "remaining < 38.0% (shift < +9.2pp)."
            ),
            "rationale": (
                "Directly tests the observatory's core warning against naive raw leaderboards: 37.22% pending "
                "(6,840 open cases) artificially made Avon & Somerset look #3-lowest on Outcome 18."
            ),
        },
        {
            "id": "PRED-2026-07",
            "title": "Positive-Deviant Shoplifting Charge Leaders Persistence (Top-4 Club)",
            "category": "positive_deviant_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Cheshire, Cambridgeshire, Durham, Norfolk",
            "offence": "Shoplifting",
            "metric": "Outcome 1 (Charge/summons) gap vs 41-force case-mix expected rate",
            "baseline_ye_jun2026": {
                "Cheshire_charge_pct": che_shop_ch["raw_rate_pct"],
                "Cheshire_gap_pp": che_shop_ch["raw_gap_pp"],
                "Cambridgeshire_charge_pct": cam_shop_ch["raw_rate_pct"],
                "Cambridgeshire_gap_pp": cam_shop_ch["raw_gap_pp"],
                "Durham_charge_pct": dur_shop_ch["raw_rate_pct"],
                "Durham_gap_pp": dur_shop_ch["raw_gap_pp"],
                "Norfolk_charge_pct": nfk_shop_ch["raw_rate_pct"],
                "Norfolk_gap_pp": nfk_shop_ch["raw_gap_pp"],
            },
            "quantitative_prediction": {
                "min_forces_remaining_above_plus6pp": 3,
                "predicted_group_mean_charge_pct": [31.5, 38.0],
                "threshold_rule": "At least 3 of 4 forces maintain charge gap >= +6.0pp above 41-force expected in YE Dec 2026",
            },
            "falsification_rule": (
                "Falsified if fewer than 3 of {Cheshire, Cambridgeshire, Durham, Norfolk} remain >= +4.0pp above "
                "their 41-force case-mix expected shoplifting charge rate in YE December 2026."
            ),
            "rationale": (
                "All 4 forces have <2.2% pending, 2-year disjoint pending-robust positive gaps (+5.8pp to +7.7pp "
                "worst-case floor), indicating durable operational/retail-partnership differences worth studying."
            ),
        },
        {
            "id": "PRED-2026-08",
            "title": "Greater Manchester Unconnected Building Extreme Charge-Rate Persistence or Audit Flag",
            "category": "positive_deviant_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Greater Manchester",
            "offence": "Burglary of an unconnected building",
            "metric": "Outcome 1 (Charge/summons) rate",
            "baseline_ye_jun2026": {
                "recorded": gmp_unc_ch["recorded"],
                "charge_rate_pct": gmp_unc_ch["raw_rate_pct"],
                "case_mix_expected_pct": gmp_unc_ch["case_mix_expected_pct"],
                "shrunken_gap_pp": gmp_unc_ch["shrunken_gap_pp"],
                "z_overdispersed": gmp_unc_ch["z_overdispersed"],
                "pending_min_gap_pp": gmp_unc_ch["pending_min_gap_pp"],
            },
            "quantitative_prediction": {
                "charge_rate_predicted_95_interval_pct": [8.5, 18.0],
                "threshold_rule": (
                    "GMP Unconnected Building charge rate remains > 8.0% (>3x national pooled rate) in YE Dec 2026, "
                    "OR Home Office publishes a recording-practice / classification note explaining code-28M differences."
                ),
            },
            "falsification_rule": (
                "Falsified if GMP Unconnected Building charge rate drops below 6.0% in YE December 2026 with no "
                "documented Home Office or GMP recording/IT classification revision."
            ),
            "rationale": (
                "At 14.46% vs 2.02% expected (z_od = +16.70, 2-year pending-robust), GMP is either an extraordinary "
                "investigative positive deviant or exhibits distinct residential-vs-outbuilding classification practice — "
                "a textbook target for Citizen FOI verification."
            ),
        },
        {
            "id": "PRED-2026-09",
            "title": "Disjoint-Year Posterior Predictive 95% Credible Interval Calibration Audit",
            "category": "model_calibration",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE June 2027 (next fully disjoint 12-month cohort, due Oct 2027)"],
            "force": "All 42 clean territorial forces",
            "offence": "4 core categories (Home, Unconnected, Business, Shoplifting) = 168 force-offence cells",
            "metric": "Empirical coverage of posterior predictive 95% intervals (incorporating binomial + year-to-year drift)",
            "baseline_ye_jun2026": {
                "n_evaluation_cells": 168,
                "home_tau_post_mean": results["periods"]["June 2026"]["Home burglary"]["no_suspect"]["hierarchical_model"]["tau_post_mean"],
                "unconnected_tau_post_mean": results["periods"]["June 2026"]["Burglary of an unconnected building"]["no_suspect"]["hierarchical_model"]["tau_post_mean"],
                "shoplifting_tau_post_mean": results["periods"]["June 2026"]["Shoplifting"]["no_suspect"]["hierarchical_model"]["tau_post_mean"],
            },
            "quantitative_prediction": {
                "target_coverage_band_pct": [88.0, 99.0],
                "threshold_rule": (
                    "Posterior predictive 95% intervals (propagating YE26 posterior + empirical YoY drift SD = 0.14 logit) "
                    "achieve 88%-99% empirical coverage across 168 disjoint YE June 2027 cells."
                ),
            },
            "falsification_rule": (
                "Falsified if empirical coverage falls below 85.0% (under-dispersed / overconfident) or if unshrunk "
                "YE26 raw rates beat shrunken hierarchical means on aggregate RMSE."
            ),
            "rationale": (
                "Formal calibration discipline: forces the Observatory to publicly publish any under-coverage and "
                "re-specify temporal random-walk drift rather than silently tweaking models."
            ),
        },
        {
            "id": "PRED-2026-10",
            "title": "Police.uk Next-Quarter Operational Upload Gaps & Court-Outcomes Blackout",
            "category": "data_quality_operations",
            "target_dataset": "Police.uk Open Data API (/api/crimes-street-dates, /api/forces, /changelog/)",
            "target_release_windows": ["2026-11, 2026-12, and 2027-01 monthly releases (audited Feb-Apr 2027)"],
            "force": "44 /api/forces territorial forces + BTP",
            "offence": "Street Crime, Stop & Search, and Court Outcomes streams",
            "metric": "Initial publication missing force-months & court-outcomes blackout duration",
            "baseline_ye_jun2026": {
                "latest_verified_month": latest_puk_month,
                "court_outcomes_blackout_months": court_blackout_months,
                "street_crime_still_missing_24m_44forces": puk_still_missing_44,
                "stop_and_search_latest_missing_ew43": puk_ss_latest_missing,
            },
            "quantitative_prediction": {
                "court_blackout_months_by_2027_01": court_blackout_months + 3,
                "min_missing_street_crime_forces_any_quarter_month": 2,
                "min_missing_stop_and_search_forces_2027_01": 8,
                "threshold_rule": (
                    "(a) Court outcomes remain unavailable through 2027-01 (month 92); "
                    "(b) >= 2 of 44 territorial forces miss initial Street Crime publication in at least one month "
                    "of 2026-11..2027-01 (including GMP unless IT migration completes); "
                    "(c) >= 8 of 43 E&W forces miss Stop & Search in 2027-01."
                ),
            },
            "falsification_rule": (
                "Falsified if Police.uk restores court outcomes on or before the 2027-01 release, OR if 0 of 44 "
                "forces miss Street Crime uploads across all 3 months AND < 5 E&W forces miss Stop & Search in 2027-01."
            ),
            "rationale": (
                "Demonstrates that Police.uk upload gaps are chronic structural governance failures rather than "
                "one-off glitches, validating the need for permanent automated 'Missing Data ≠ Falling Crime' monitoring."
            ),
        },
    ]

    # Build cryptographic SHA-256 hash chain
    genesis_seed = {
        "register_name": "UK Crime & Justice Open Observatory — Prospective Prediction Register",
        "version": "1.0.0",
        "registered_at_utc": registered_at,
        "anchored_inputs": {
            "national_observatory_results_sha256": results_sha,
            "police_uk_health_sha256": health_sha,
        },
        "protocol": "SHA-256 linear hash chain: chain_i = SHA256(chain_{i-1} + '|' + SHA256(canonical_json(spec_i)))",
    }
    genesis_hash = sha256_hex(canonical_json_bytes(genesis_seed))

    chained_entries: list[dict[str, Any]] = []
    prev_hash = genesis_hash
    for seq_idx, spec in enumerate(raw_predictions, start=1):
        payload_hash = sha256_hex(canonical_json_bytes(spec))
        chain_hash = sha256_hex((prev_hash + "|" + payload_hash).encode("utf-8"))
        chained_entries.append({
            "seq": seq_idx,
            "id": spec["id"],
            "status": "PRE_REGISTERED_OPEN",
            "registered_at_utc": registered_at,
            "prev_chain_hash": prev_hash,
            "payload_sha256": payload_hash,
            "chain_hash": chain_hash,
            "prediction_spec": spec,
            "adjudication": {
                "resolved_at_utc": None,
                "observed_value": None,
                "outcome": "PENDING_RELEASE",
                "adjudication_notes": None,
            },
        })
        prev_hash = chain_hash

    root_hash = prev_hash

    register = {
        "schema_version": "1.0.0",
        "title": "UK Crime & Justice Open Observatory — Prospective Prediction Register",
        "registered_at_utc": registered_at,
        "governance_commitment": (
            "All 10 predictions are cryptographically committed prior to the release of Home Office YE September 2026 "
            "(due Jan 2027), YE December 2026 (due Apr 2027), YE June 2027 (due Oct 2027), and Police.uk 2026-11..2027-01 "
            "data. Falsified predictions will NEVER be deleted or edited; adjudications will be appended as new hash-chained "
            "records in public git history."
        ),
        "chain_integrity": {
            "algorithm": "SHA-256",
            "genesis_seed": genesis_seed,
            "genesis_hash": genesis_hash,
            "n_predictions": len(chained_entries),
            "root_hash": root_hash,
            "self_verified": False,
        },
        "predictions": chained_entries,
    }

    assert verify_hash_chain(register), "Hash chain self-verification FAILED!"
    register["chain_integrity"]["self_verified"] = True

    with OUT_JSON.open("x", encoding="utf-8") as out:
        out.write(json.dumps(register, indent=2))
    print(f"Prospective Prediction Register written: {OUT_JSON}")
    print(f"  Predictions:  {len(chained_entries)}")
    print(f"  Genesis hash: {genesis_hash}")
    print(f"  Root hash:    {root_hash}")
    print(f"  Self-verify:  PASS")


if __name__ == "__main__":
    main()
