#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory (v0.2.0) — All-Crime Prospective Prediction Register
========================================================================================
Generates an additive, cryptographically SHA-256 hash-chained register at
`data/prospective_predictions_v2.json` containing 10 national-first falsifiable
predictions spanning all major indictable offence classes for upcoming Home Office
YE September 2026 (due Jan 2027), YE December 2026 (due Apr 2027), and disjoint
YE June 2027 (due Oct 2027) releases.

NEVER modifies frozen v0.1.0 `data/prospective_predictions.json`!
Anchored directly to the SHA-256 digests of `results/all_crime_observatory_results.json`
and `data/police_uk_health.json`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_V2_JSON = BASE_DIR / "results" / "all_crime_observatory_results.json"
POLICE_HEALTH_JSON = BASE_DIR / "data" / "police_uk_health.json"
OUT_JSON = BASE_DIR / "data" / "prospective_predictions_v2.json"


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_hash_chain(register: dict[str, Any]) -> bool:
    prev = register["chain_integrity"]["genesis_hash"]
    for entry in register["predictions"]:
        expected_payload = sha256_hex(canonical_json_bytes(entry["prediction_spec"]))
        if entry["payload_sha256"] != expected_payload:
            return False
        if entry["prev_chain_hash"] != prev:
            return False
        expected_chain = sha256_hex((prev + "|" + expected_payload).encode("utf-8"))
        if entry["chain_hash"] != expected_chain:
            return False
        prev = expected_chain
    return prev == register["chain_integrity"]["root_hash"]


def main() -> None:
    # The published chain is a commitment. Never replace it.
    if OUT_JSON.exists():
        raise SystemExit(f"{OUT_JSON.name} already exists. The published register is frozen and cannot be regenerated.")
    res_bytes = RESULTS_V2_JSON.read_bytes()
    res = json.loads(res_bytes.decode("utf-8"))
    res_sha = sha256_hex(res_bytes)

    health_bytes = POLICE_HEALTH_JSON.read_bytes()
    health_sha = sha256_hex(health_bytes)

    jun = res["periods"]["June 2026"]
    anat = {a["offence_id"]: a for a in res["national_outcome_anatomy_ye_jun2026"]}

    def fget(oid: str, metric: str, force: str) -> dict[str, Any]:
        return jun[oid][metric]["forces"][force]

    registered_at = "2026-12-27T12:22:00Z"

    rape_nat = anat["rape"]
    veh_nat = anat["vehicle_offences"]
    tft_nat = anat["theft_from_person"]
    wep_nat = anat["possession_of_weapons"]
    trf_nat = anat["trafficking_of_drugs"]
    vwo_nat = anat["violence_without_injury"]
    stk_nat = anat["stalking_and_harassment"]
    brob_nat = anat["robbery_business"]

    specs: list[dict[str, Any]] = [
        {
            "id": "PRED-V2-01",
            "title": "Rape Victim-Attrition Dominance (O14+16) & YE26 Cohort Maturation Lift",
            "category": "sexual_offences_attrition",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026 (Jan 2027)", "YE December 2026 (Apr 2027)"],
            "force": "England & Wales (43 forces) + Bedfordshire / Met Police benchmarks",
            "offence_id": "rape",
            "metric": "Outcomes 14+16 (victim non-support) share & Outcome 1 (charge) cohort maturation",
            "baseline_ye_jun2026": {
                "national_recorded": rape_nat["territorial_43_recorded"],
                "national_charge_pct": rape_nat["buckets_pct"]["charge_pct"],
                "national_o14_16_pct": rape_nat["buckets_pct"]["evidential_victim_nosupport_pct"],
                "national_o15_pct": rape_nat["buckets_pct"]["evidential_suspect_id_pct"],
                "national_pending_pct": rape_nat["buckets_pct"]["pending_pct"],
                "bedfordshire_o14_16_pct": fget("rape", "victim_attrition", "Bedfordshire")["raw_pct"],
            },
            "quantitative_prediction": {
                "ye_dec2026_national_o14_16_interval_pct": [36.0, 46.0],
                "ye_jun2026_cohort_matured_charge_lift_pp": [1.5, 4.5],
                "threshold_rule": (
                    "(a) National YE Dec 2026 Rape O14+16 share remains > 36.0% (and > 3x O18 no-suspect share); "
                    "(b) As the YE June 2026 Rape cohort matures (pending dropping from 34.1% to < 15%), its "
                    "recorded-cohort charge rate rises by >= +1.5pp above 3.40%."
                ),
            },
            "falsification_rule": (
                "Falsified if YE Dec 2026 national Rape O14+16 drops <= 33.0%, OR if the matured YE June 2026 "
                "Rape cohort reaches < 15% pending with charge rate staying <= 4.5%."
            ),
            "rationale": (
                "Exposes both the structural dominance of victim withdrawal (40.7%) over O18 (8.8%) and the "
                "mandatory pending-maturation warning on 34.1%-pending Rape cohorts."
            ),
        },
        {
            "id": "PRED-V2-02",
            "title": "Vehicle Offences National Outcome 18 Collapse & Met/Sussex >88% Persistence",
            "category": "acquisitive_attrition",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "England & Wales (43 forces); spotlight Metropolitan Police & Sussex",
            "offence_id": "vehicle_offences",
            "metric": "Outcome 18 (No suspect identified) & Outcome 1 (Charge) rates",
            "baseline_ye_jun2026": {
                "national_recorded": veh_nat["territorial_43_recorded"],
                "national_o18_pct": veh_nat["buckets_pct"]["no_suspect_pct"],
                "national_charge_pct": veh_nat["buckets_pct"]["charge_pct"],
                "met_o18_pct": fget("vehicle_offences", "no_suspect", "Metropolitan Police")["raw_pct"],
                "met_pend_min_pp": fget("vehicle_offences", "no_suspect", "Metropolitan Police")["pend_min_pp"],
                "sussex_o18_pct": fget("vehicle_offences", "no_suspect", "Sussex")["raw_pct"],
                "sussex_pend_min_pp": fget("vehicle_offences", "no_suspect", "Sussex")["pend_min_pp"],
            },
            "quantitative_prediction": {
                "national_o18_interval_pct": [79.5, 86.0],
                "national_charge_interval_pct": [2.0, 4.0],
                "threshold_rule": (
                    "National YE Dec 2026 Vehicle Offences O18 remains >= 80.0% (charge <= 4.0%) AND both "
                    "Metropolitan Police and Sussex remain >= 88.0% O18."
                ),
            },
            "falsification_rule": (
                "Falsified if national Vehicle Offences O18 drops < 78.0% or charge rises > 4.5% in YE Dec 2026."
            ),
            "rationale": (
                "Second-largest acquisitive volume (310,913 offences) with low pending (3.3%) and 2-year "
                "pending-robust Met (+6.21pp floor) and Sussex (+3.24pp floor) excesses."
            ),
        },
        {
            "id": "PRED-V2-03",
            "title": "Theft from the Person Sub-1.5% National Charge Ceiling",
            "category": "acquisitive_attrition",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "England & Wales (43 forces; 72.7% in Metropolitan Police)",
            "offence_id": "theft_from_person",
            "metric": "Outcome 1 (Charge) & Outcome 18 (No suspect) rates",
            "baseline_ye_jun2026": {
                "national_recorded": tft_nat["territorial_43_recorded"],
                "national_charge_pct": tft_nat["buckets_pct"]["charge_pct"],
                "national_o18_pct": tft_nat["buckets_pct"]["no_suspect_pct"],
                "met_charge_pct": fget("theft_from_person", "charge", "Metropolitan Police")["raw_pct"],
            },
            "quantitative_prediction": {
                "national_charge_interval_pct": [0.55, 1.45],
                "threshold_rule": "YE Dec 2026 E&W pooled Theft from the Person charge rate remains < 1.50%",
            },
            "falsification_rule": (
                "Falsified if YE Dec 2026 pooled E&W Theft from the Person charge rate reaches >= 1.75%."
            ),
            "rationale": (
                "Tests whether urban street snatch-theft enforcement lifts national code 39 charge rates off "
                "their 0.93% floor (while tracking CAMP-03 FOI requests for a dedicated mobile-phone flag)."
            ),
        },
        {
            "id": "PRED-V2-04",
            "title": "Metropolitan Police Intra-Force Divergence: Weapons Leader vs Shoplifting & Drug Trafficking Deficit",
            "category": "intra_force_divergence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Metropolitan Police",
            "offence_id": "possession_of_weapons / shoplifting / trafficking_of_drugs",
            "metric": "Outcome 1 (Charge) shrunken gaps across three contrasting Met offence portfolios",
            "baseline_ye_jun2026": {
                "met_weapons_charge_pct": fget("possession_of_weapons", "charge", "Metropolitan Police")["raw_pct"],
                "met_weapons_shrunk_gap_pp": fget("possession_of_weapons", "charge", "Metropolitan Police")["shrunk_gap_pp"],
                "met_shoplifting_charge_pct": fget("shoplifting", "charge", "Metropolitan Police")["raw_pct"],
                "met_shoplifting_shrunk_gap_pp": fget("shoplifting", "charge", "Metropolitan Police")["shrunk_gap_pp"],
                "met_trafficking_charge_pct": fget("trafficking_of_drugs", "charge", "Metropolitan Police")["raw_pct"],
                "met_trafficking_shrunk_gap_pp": fget("trafficking_of_drugs", "charge", "Metropolitan Police")["shrunk_gap_pp"],
            },
            "quantitative_prediction": {
                "met_weapons_gap_interval_pp": [12.0, 27.0],
                "met_trafficking_gap_interval_pp": [-14.0, -4.0],
                "threshold_rule": (
                    "In YE Dec 2026, Met Police remains >= +12.0pp above expected on Weapons Possession charge "
                    "while simultaneously remaining <= -5.0pp below expected on BOTH Shoplifting and Drug Trafficking."
                ),
            },
            "falsification_rule": (
                "Falsified if Met Police Weapons charge excess drops < +8.0pp OR if EITHER Shoplifting or "
                "Drug Trafficking charge deficit narrows to > -3.0pp in YE Dec 2026."
            ),
            "rationale": (
                "Tests our core anti-caricature discovery: the same force can be #1 positive deviant in one "
                "indictable domain (+22.1pp Weapons) and #1 adverse outlier in another (-16.3pp Shoplifting)."
            ),
        },
        {
            "id": "PRED-V2-05",
            "title": "Cheshire Cross-Offence Positive-Deviant Charge Leadership",
            "category": "positive_deviant_persistence",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Cheshire",
            "offence_id": "indictable_serious_composite / violence_with_injury / shoplifting / home_burglary",
            "metric": "Outcome 1 (Charge) shrunken gap & national rank across 42/43 forces",
            "baseline_ye_jun2026": {
                "indictable_charge_pct": fget("indictable_serious_composite", "charge", "Cheshire")["raw_pct"],
                "indictable_shrunk_gap_pp": fget("indictable_serious_composite", "charge", "Cheshire")["shrunk_gap_pp"],
                "violence_injury_charge_pct": fget("violence_with_injury", "charge", "Cheshire")["raw_pct"],
                "home_burglary_charge_pct": fget("home_burglary", "charge", "Cheshire")["raw_pct"],
                "shoplifting_charge_pct": fget("shoplifting", "charge", "Cheshire")["raw_pct"],
            },
            "quantitative_prediction": {
                "indictable_charge_gap_interval_pp": [3.0, 8.0],
                "threshold_rule": (
                    "Cheshire ranks in the Top 3 territorial forces nationwide on Indictable & Serious Composite "
                    "charge rate AND maintains >= +3.0pp gap on Violence with Injury in YE Dec 2026."
                ),
            },
            "falsification_rule": (
                "Falsified if Cheshire falls outside the Top 6 forces on Indictable Composite charge rate OR "
                "its Violence with Injury charge excess drops < +1.5pp in YE Dec 2026."
            ),
            "rationale": (
                "Cheshire ranks #1 nationally on All Recorded Crime charge (14.3%), Indictable Composite (14.2%), "
                "Violence with Injury (14.0%), Home Burglary (12.8%), and Shoplifting (36.7%) with low pending (5.1%)."
            ),
        },
        {
            "id": "PRED-V2-06",
            "title": "Interpersonal Violence & Stalking Evidential/Victim Attrition Persistence",
            "category": "violence_attrition",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "England & Wales + Merseyside / Warwickshire / North Yorkshire O14+16 spotlights",
            "offence_id": "violence_without_injury / stalking_and_harassment",
            "metric": "Combined O14+16 + O15 share nationally & force-level O14+16 gaps",
            "baseline_ye_jun2026": {
                "vwo_o14_16_plus_o15_pct": round(
                    vwo_nat["buckets_pct"]["evidential_victim_nosupport_pct"]
                    + vwo_nat["buckets_pct"]["evidential_suspect_id_pct"], 2
                ),
                "stalking_o14_16_plus_o15_pct": round(
                    stk_nat["buckets_pct"]["evidential_victim_nosupport_pct"]
                    + stk_nat["buckets_pct"]["evidential_suspect_id_pct"], 2
                ),
                "merseyside_vwo_o14_16_pct": fget("violence_without_injury", "victim_attrition", "Merseyside")["raw_pct"],
                "warwickshire_vwo_o14_16_pct": fget("violence_without_injury", "victim_attrition", "Warwickshire")["raw_pct"],
            },
            "quantitative_prediction": {
                "national_stalking_evidential_interval_pct": [60.0, 70.0],
                "threshold_rule": (
                    "National combined O14+16+O15 remains >= 58% for BOTH Violence without Injury and Stalking, "
                    "AND both Merseyside and Warwickshire remain >= +8.0pp above expected on Violence without Injury O14+16."
                ),
            },
            "falsification_rule": (
                "Falsified if national combined O14+16+O15 drops < 55% on either offence OR both Merseyside "
                "and Warwickshire O14+16 gaps fall < +5.0pp in YE Dec 2026."
            ),
            "rationale": (
                "Covers 1.44 million annual recorded offences where evidential/victim attrition (61%–66%) "
                "dwarfs O18 no-suspect closures (~15%)."
            ),
        },
        {
            "id": "PRED-V2-07",
            "title": "Business Robbery High-Dispersion Persistence Post-April 2025 HOCR Shift",
            "category": "robbery_dispersion",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Humberside, Norfolk, North Yorkshire, Cheshire vs Staffordshire & Metropolitan Police",
            "offence_id": "robbery_business",
            "metric": "Outcome 1 (Charge) dispersion & cross-force gap persistence",
            "baseline_ye_jun2026": {
                "national_recorded": brob_nat["territorial_43_recorded"],
                "national_charge_pct": brob_nat["buckets_pct"]["charge_pct"],
                "humberside_charge_pct": fget("robbery_business", "charge", "Humberside")["raw_pct"],
                "cheshire_charge_pct": fget("robbery_business", "charge", "Cheshire")["raw_pct"],
                "staffordshire_charge_pct": fget("robbery_business", "charge", "Staffordshire")["raw_pct"],
                "met_charge_pct": fget("robbery_business", "charge", "Metropolitan Police")["raw_pct"],
            },
            "quantitative_prediction": {
                "leaders_vs_laggards_spread_pp": [15.0, 35.0],
                "threshold_rule": (
                    "At least 3 of {Humberside, Norfolk, North Yorkshire, Cheshire} retain >= +10.0pp Business "
                    "Robbery charge excess while Staffordshire and Met remain <= -5.0pp below expected in YE Dec 2026."
                ),
            },
            "falsification_rule": (
                "Falsified if fewer than 2 of the 4 leaders stay >= +8.0pp OR both Staffordshire and Met rise "
                "within 3.0pp of expected in YE Dec 2026."
            ),
            "rationale": (
                "Tests whether post-April 2025 retail-violence reclassification into code 34A produces "
                "persistent 3x–4x charge-rate dispersion across forces."
            ),
        },
        {
            "id": "PRED-V2-08",
            "title": "Possession of Weapons Charge-Rate Deficit Persistence (Cambridgeshire & Hampshire)",
            "category": "weapons_enforcement",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Cambridgeshire & Hampshire (vs national 31.4% benchmark)",
            "offence_id": "possession_of_weapons",
            "metric": "Outcome 1 (Charge) shrunken gap",
            "baseline_ye_jun2026": {
                "national_recorded": wep_nat["territorial_43_recorded"],
                "national_charge_pct": wep_nat["buckets_pct"]["charge_pct"],
                "cambridgeshire_charge_pct": fget("possession_of_weapons", "charge", "Cambridgeshire")["raw_pct"],
                "cambridgeshire_shrunk_gap_pp": fget("possession_of_weapons", "charge", "Cambridgeshire")["shrunk_gap_pp"],
                "hampshire_charge_pct": fget("possession_of_weapons", "charge", "Hampshire")["raw_pct"],
                "hampshire_shrunk_gap_pp": fget("possession_of_weapons", "charge", "Hampshire")["shrunk_gap_pp"],
            },
            "quantitative_prediction": {
                "deficit_interval_pp": [-14.5, -5.0],
                "threshold_rule": (
                    "Both Cambridgeshire and Hampshire remain <= -5.0pp below their 42-force case-mix expected "
                    "Possession of Weapons charge rate in YE Dec 2026."
                ),
            },
            "falsification_rule": (
                "Falsified if either Cambridgeshire or Hampshire narrows its Weapons Possession charge deficit "
                "to > -3.0pp in YE Dec 2026 (which would merit positive case-study follow-up)."
            ),
            "rationale": (
                "Both forces exhibited 2-year pending-robust Weapons charge deficits (-11.0pp and -10.9pp) "
                "despite moderate pending (~8–11%), pairing directly with Citizen FOI CAMP-08."
            ),
        },
        {
            "id": "PRED-V2-09",
            "title": "Drug Trafficking Positive-Deviant Persistence (Suffolk & Merseyside) & Pending Maturation",
            "category": "drugs_enforcement",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE September 2026", "YE December 2026"],
            "force": "Suffolk, Merseyside & England & Wales (43 forces)",
            "offence_id": "trafficking_of_drugs",
            "metric": "Outcome 1 (Charge) shrunken gap & YE26 cohort pending maturation",
            "baseline_ye_jun2026": {
                "national_recorded": trf_nat["territorial_43_recorded"],
                "national_charge_pct": trf_nat["buckets_pct"]["charge_pct"],
                "national_pending_pct": trf_nat["buckets_pct"]["pending_pct"],
                "suffolk_charge_pct": fget("trafficking_of_drugs", "charge", "Suffolk")["raw_pct"],
                "merseyside_charge_pct": fget("trafficking_of_drugs", "charge", "Merseyside")["raw_pct"],
            },
            "quantitative_prediction": {
                "leaders_gap_floor_pp": 12.0,
                "national_matured_charge_lift_pp": [3.0, 9.0],
                "threshold_rule": (
                    "(a) Both Suffolk and Merseyside remain >= +12.0pp above case-mix expected Drug Trafficking "
                    "charge rate in YE Dec 2026; (b) National YE June 2026 cohort charge rate rises >= +3.0pp "
                    "as 20.4% forensic/phone-download pending backlog clears."
                ),
            },
            "falsification_rule": (
                "Falsified if either Suffolk or Merseyside drops < +8.0pp above expected in YE Dec 2026 OR "
                "the matured YE June 2026 national cohort charge rate rises < +2.0pp once pending drops < 8%."
            ),
            "rationale": (
                "Pairs directly with CAMP-10 (Drug Trafficking & County Lines) while explicitly separating "
                "proactive policing yields from community prevalence."
            ),
        },
        {
            "id": "PRED-V2-10",
            "title": "Full 23-Atomic-Offence INLA-AGHQ Out-of-Sample Calibration & Small-n Shrinkage Audit",
            "category": "model_calibration",
            "target_dataset": "Home Office Police Recorded Crime & Outcomes Open Data Tables",
            "target_release_windows": ["YE June 2027 (next fully disjoint 12-month cohort, due Oct 2027)"],
            "force": "All 43 territorial forces (excluding QA-withheld / zero-denominator cells)",
            "offence_id": "all_23_atomic_offences",
            "metric": "Out-of-sample RMSE (shrunk vs raw) on small-n cells (<300, incl. Homicide & Unlawful Driving) & 95% predictive coverage",
            "baseline_ye_jun2026": {
                "n_atomic_offences": 23,
                "n_models_fitted": res["metadata"]["n_hierarchical_models_fitted"],
                "max_mcmc_split_rhat": res["verification"]["max_mcmc_split_rhat"],
                "homicide_tau": jun["homicide"]["charge"]["hierarchical_model"]["tau_post_mean"],
                "unlawful_driving_tau": jun["unlawful_driving_death_injury"]["charge"]["hierarchical_model"]["tau_post_mean"],
            },
            "quantitative_prediction": {
                "target_coverage_band_pct": [88.0, 99.0],
                "threshold_rule": (
                    "(a) Across all small-n atomic force-offence cells (n_YE26 < 300), INLA-AGHQ shrunken posterior "
                    "means achieve strictly lower out-of-sample RMSE against disjoint YE June 2027 realized rates "
                    "than raw YE26 rates; (b) Posterior predictive 95% intervals (propagating empirical YoY logit drift "
                    "SD = 0.16) achieve 88%–99% empirical coverage across all ~960 atomic cells."
                ),
            },
            "falsification_rule": (
                "Falsified if unshrunk raw YE26 rates achieve equal or lower RMSE on n < 300 cells, OR if "
                "empirical coverage across atomic cells falls below 85.0%."
            ),
            "rationale": (
                "Strict national-scale scientific accountability across all 23 atomic offences: commits the "
                "Observatory to publish calibration errors publicly rather than silently tuning models."
            ),
        },
    ]

    genesis_seed = {
        "register_name": "UK Crime & Justice Open Observatory (v0.2.0) — National All-Crime Prospective Prediction Register",
        "version": "2.0.0",
        "registered_at_utc": registered_at,
        "companion_frozen_v01_register": "data/prospective_predictions.json",
        "anchored_inputs": {
            "all_crime_observatory_results_sha256": res_sha,
            "police_uk_health_sha256": health_sha,
        },
        "protocol": "SHA-256 linear hash chain: chain_i = SHA256(chain_{i-1} + '|' + SHA256(canonical_json(spec_i)))",
    }
    genesis_hash = sha256_hex(canonical_json_bytes(genesis_seed))

    chained: list[dict[str, Any]] = []
    prev_hash = genesis_hash
    for seq_idx, spec in enumerate(specs, start=1):
        payload_hash = sha256_hex(canonical_json_bytes(spec))
        chain_hash = sha256_hex((prev_hash + "|" + payload_hash).encode("utf-8"))
        chained.append({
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

    register = {
        "schema_version": "2.0.0",
        "title": "UK Crime & Justice Open Observatory (v0.2.0) — National All-Crime Prospective Prediction Register",
        "registered_at_utc": registered_at,
        "governance_commitment": (
            "Additive v0.2.0 national register (leaving v0.1.0 data/prospective_predictions.json frozen and untouched). "
            "All 10 predictions span major England & Wales indictable offences and are cryptographically committed prior "
            "to Home Office YE September 2026 (Jan 2027), YE December 2026 (Apr 2027), and YE June 2027 (Oct 2027) releases. "
            "Falsified predictions are never deleted or edited; adjudications are appended as hash-chained records."
        ),
        "chain_integrity": {
            "algorithm": "SHA-256",
            "genesis_seed": genesis_seed,
            "genesis_hash": genesis_hash,
            "n_predictions": len(chained),
            "root_hash": prev_hash,
            "self_verified": False,
        },
        "predictions": chained,
    }

    assert verify_hash_chain(register), "v0.2.0 Hash chain self-verification FAILED!"
    register["chain_integrity"]["self_verified"] = True

    with OUT_JSON.open("x", encoding="utf-8") as out:
        out.write(json.dumps(register, indent=2))
    print(f"v0.2.0 Prospective Prediction Register written: {OUT_JSON}")
    print(f"  Predictions:  {len(chained)}")
    print(f"  Genesis hash: {genesis_hash}")
    print(f"  Root hash:    {prev_hash}")
    print(f"  Self-verify:  PASS")


if __name__ == "__main__":
    main()
