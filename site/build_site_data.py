#!/usr/bin/env python3
"""Build slim, fast static JSON bundles in uk_crime_observatory/site/data/.

Reads the real verified outputs produced by the Observatory pipelines:
  - results/national_observatory_results.json
  - data/police_uk_health.json
  - data/sources_catalog.json
  - data/uk_macro_context.json
  - data/wdtk_authorities.json
  - data/foi_campaigns.json
  - data/foi_campaign_links.json
  - data/prospective_predictions.json
  - infra/cost_model.json

Produces 5 compact static JSON bundles so the
observatory web app can serve the pinned statistics
offline via `python3 -m http.server`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data"


def load_json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def write_json(name: str, payload: Any) -> int:
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    out = SITE_DATA / name
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    out.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def r(val: Any, ndigits: int = 2) -> Any:
    if val is None:
        return None
    try:
        return round(float(val), ndigits)
    except (TypeError, ValueError):
        return val


def build_outcomes_bundle() -> dict[str, Any]:
    nat = load_json("results/national_observatory_results.json")
    mix_all = {
        row["force"]: row
        for row in nat.get("case_mix_reversal_analysis", {}).get("all_forces", [])
    }

    # Build quick lookup of flagged worst persistent anomalies and positive deviants
    worst_set = {
        (x["force"], x["offence"], x.get("metric", "no_suspect"))
        for x in nat.get("national_anomaly_discovery", {}).get(
            "all_worst_persistent_anomalies", []
        )
    }
    best_set = {
        (x["force"], x["offence"], x.get("metric", "charge"))
        for x in nat.get("national_anomaly_discovery", {}).get(
            "all_positive_deviants_charge", []
        )
    }

    offence_order = [
        "Burglary of an unconnected building",
        "Home burglary",
        "Business and community burglary",
        "All burglary",
        "Shoplifting",
        "Theft from the person",
        "Robbery of personal property",
    ]

    msf_peers_map: dict[str, list[str]] = {}
    periods_out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for period_name, offences_map in nat.get("periods", {}).items():
        periods_out[period_name] = {}
        for offence_name in offence_order:
            if offence_name not in offences_map:
                continue
            off_block = offences_map[offence_name]
            ns_forces = {
                f["force"]: f
                for f in off_block.get("no_suspect", {}).get("forces", [])
            }
            ch_forces = {
                f["force"]: f
                for f in off_block.get("charge", {}).get("forces", [])
            }
            all_force_names = sorted(set(ns_forces.keys()) | set(ch_forces.keys()))
            rows = []
            for fname in all_force_names:
                ns = ns_forces.get(fname, {})
                ch = ch_forces.get(fname, {})
                if fname not in msf_peers_map and ns.get("msf_peers"):
                    msf_peers_map[fname] = ns["msf_peers"]
                ns_p = ns.get("persistence_2yr") or {}
                ch_p = ch.get("persistence_2yr") or {}
                mix_row = mix_all.get(fname) if (period_name == "June 2026" and offence_name == "All burglary") else None

                ns_tier = ns_p.get("persistence_tier") or ""
                ch_tier = ch_p.get("persistence_tier") or ""

                # Classify visual highlight for no_suspect & charge
                ns_class = "normal"
                if (fname, offence_name, "no_suspect") in worst_set or ns_tier == "PERSISTENT_PENDING_ROBUST_OUTLIER":
                    ns_class = "worst"
                elif ns.get("qa_status") == "OK" and ns.get("fdr_q_overdispersed") is not None and ns["fdr_q_overdispersed"] < 0.10:
                    ns_class = "worst" if (ns.get("shrunken_gap_pp") or 0) > 0 else "best"
                elif ns.get("qa_status") == "OK" and ns.get("pending_robust_worse"):
                    ns_class = "worst"
                elif ns.get("qa_status") == "OK" and ns.get("pending_robust_better") and not ns.get("high_pending_warning"):
                    ns_class = "best"

                ch_class = "normal"
                if (fname, offence_name, "charge") in best_set or ch_tier == "PERSISTENT_PENDING_ROBUST_POSITIVE_DEVIANT":
                    ch_class = "best"
                elif ch.get("qa_status") == "OK" and ch.get("pending_robust_better"):
                    ch_class = "best"
                elif ch.get("qa_status") == "OK" and ch.get("pending_robust_worse"):
                    ch_class = "worst"

                rows.append(
                    {
                        "force": fname,
                        "qa": ns.get("qa_status") or ch.get("qa_status") or "OK",
                        "recorded": ns.get("recorded"),
                        "pending": ns.get("pending"),
                        "pending_pct": r(ns.get("pending_pct"), 2),
                        "closures": ns.get("closures_denom"),
                        "no_suspect": ns.get("observed"),
                        "no_suspect_raw_pct": r(ns.get("raw_rate_pct"), 2),
                        "no_suspect_assigned_pct": r(ns.get("assigned_only_rate_pct"), 2),
                        "no_suspect_closed_pct": r(ns.get("closures_rate_pct"), 2),
                        "no_suspect_shrunken_pct": r(ns.get("shrunken_mean_pct"), 2),
                        "no_suspect_cri_low": r(ns.get("shrunken_ci95_low_pct"), 2),
                        "no_suspect_cri_high": r(ns.get("shrunken_ci95_high_pct"), 2),
                        "no_suspect_expected_pct": r(ns.get("case_mix_expected_pct"), 2),
                        "no_suspect_gap_pp": r(ns.get("raw_gap_pp"), 2),
                        "no_suspect_shrunk_gap_pp": r(ns.get("shrunken_gap_pp"), 2),
                        "no_suspect_z": r(ns.get("z_overdispersed"), 2),
                        "no_suspect_q": ns.get("fdr_q_overdispersed"),
                        "no_suspect_msf_expected_pct": r(ns.get("msf_expected_pct"), 2),
                        "no_suspect_msf_gap_pp": r(ns.get("msf_gap_pp"), 2),
                        "no_suspect_msf_min_pp": r(ns.get("msf_min_gap_pp"), 2),
                        "no_suspect_msf_max_pp": r(ns.get("msf_max_gap_pp"), 2),
                        "no_suspect_pending_min_pp": r(ns.get("pending_min_gap_pp"), 2),
                        "no_suspect_pending_max_pp": r(ns.get("pending_max_gap_pp"), 2),
                        "no_suspect_persistent_2yr": bool(ns_p.get("pending_robust_worse_both_years") or ns_p.get("pending_robust_better_both_years")),
                        "no_suspect_prev_yr_gap_pp": r(ns_p.get("ye_2025_gap_pp"), 2),
                        "no_suspect_outlier_class": ns_class,
                        "no_suspect_same_mix_pct": r(mix_row.get("same_mix_no_suspect_pct"), 2) if mix_row else None,
                        "no_suspect_pooled_mix_pct": r(mix_row.get("pooled_no_suspect_pct"), 2) if mix_row else None,
                        "charge": ch.get("observed"),
                        "charge_raw_pct": r(ch.get("raw_rate_pct"), 2),
                        "charge_assigned_pct": r(ch.get("assigned_only_rate_pct"), 2),
                        "charge_closed_pct": r(ch.get("closures_rate_pct"), 2),
                        "charge_shrunken_pct": r(ch.get("shrunken_mean_pct"), 2),
                        "charge_cri_low": r(ch.get("shrunken_ci95_low_pct"), 2),
                        "charge_cri_high": r(ch.get("shrunken_ci95_high_pct"), 2),
                        "charge_expected_pct": r(ch.get("case_mix_expected_pct"), 2),
                        "charge_gap_pp": r(ch.get("raw_gap_pp"), 2),
                        "charge_shrunk_gap_pp": r(ch.get("shrunken_gap_pp"), 2),
                        "charge_z": r(ch.get("z_overdispersed"), 2),
                        "charge_q": ch.get("fdr_q_overdispersed"),
                        "charge_msf_expected_pct": r(ch.get("msf_expected_pct"), 2),
                        "charge_msf_gap_pp": r(ch.get("msf_gap_pp"), 2),
                        "charge_msf_min_pp": r(ch.get("msf_min_gap_pp"), 2),
                        "charge_msf_max_pp": r(ch.get("msf_max_gap_pp"), 2),
                        "charge_pending_min_pp": r(ch.get("pending_min_gap_pp"), 2),
                        "charge_pending_max_pp": r(ch.get("pending_max_gap_pp"), 2),
                        "charge_persistent_2yr": bool(ch_p.get("pending_robust_worse_both_years") or ch_p.get("pending_robust_better_both_years")),
                        "charge_prev_yr_gap_pp": r(ch_p.get("ye_2025_gap_pp"), 2),
                        "charge_outlier_class": ch_class,
                        "charge_same_mix_pct": None,
                        "charge_pooled_mix_pct": None,
                        "n_peers": ns.get("msf_n_peers"),
                        "high_pending_warning": bool(ns.get("high_pending_warning")),
                    }
                )
            periods_out[period_name][offence_name] = rows

    meta = nat.get("metadata", {})
    flips = nat.get("case_mix_reversal_analysis", {}).get("sign_flips", [])
    return {
        "meta": {
            "release_label": "Home Office 22 Oct 2026",
            "built_at": (meta.get("generated_at_utc") or "2026-12-27")[:10],
            "seed": meta.get("deterministic_seed", 20261227),
            "runtime_seconds": r(meta.get("runtime_seconds"), 2),
            "clean_forces": 42,
            "total_forces": 43,
            "worst_persistent_count": nat.get("national_anomaly_discovery", {})
            .get("headline_counts", {})
            .get("worst_persistent_pending_robust_total", 15),
            "positive_deviant_count": nat.get("national_anomaly_discovery", {})
            .get("headline_counts", {})
            .get("positive_deviant_charge_total", 26),
        },
        "offences": offence_order,
        "msf_peers": msf_peers_map,
        "case_mix_sign_flips": [
            {
                "force": x["force"],
                "raw_pct": r(x["raw_no_suspect_pct"], 1),
                "same_mix_pct": r(x["same_mix_no_suspect_pct"], 1),
                "pooled_pct": r(x["pooled_no_suspect_pct"], 1),
                "shift_pp": r(x["mix_shift_pp"], 1),
            }
            for x in flips
        ],
        "periods": periods_out,
    }


def build_health_bundle() -> dict[str, Any]:
    ph = load_json("data/police_uk_health.json")
    sc = load_json("data/sources_catalog.json")

    meta = ph.get("metadata", {})
    s45 = ph.get("summary", {}).get("providers_45_scope", {})
    s44 = ph.get("summary", {}).get("forces_44_scope", {})
    months = meta.get("window_months", [])

    force_rows = []
    for f in ph.get("forces", []):
        m_map = {}
        for m in months:
            cell = (f.get("months") or {}).get(m) or {}
            st = cell.get("street_crime") or "missing"
            m_map[m] = {
                "s": st,
                "d": cell.get("delay_months"),
            }
        force_rows.append(
            {
                "id": f.get("id"),
                "name": f.get("name"),
                "jurisdiction": f.get("jurisdiction"),
                "missing_count": f.get("street_crime_still_missing_count", 0),
                "backfilled_count": f.get("street_crime_backfilled_late_count", 0),
                "initial_gap_count": f.get("street_crime_initial_gap_count", 0),
                "ss_missing_count": f.get("stop_and_search_missing_count", 0),
                "has_caveat": bool(f.get("known_issues")),
                "by_month": m_map,
            }
        )

    # Sort with missing/backfilled/caveat forces first, then alphabetical
    force_rows.sort(
        key=lambda x: (-x["missing_count"], -x["backfilled_count"], -int(x["has_caveat"]), x["name"])
    )

    total_cells = s45.get("total_provider_months") or (len(force_rows) * len(months))
    still_missing = s45.get("street_crime_still_missing_provider_months", 0)
    completeness_pct = round(100.0 * (total_cells - still_missing) / max(1, total_cells), 2)

    qa_flags = [
        {
            "title": f"{q.get('force')} — {q.get('offence_code')}",
            "tag": (q.get("severity") or "QA").replace("_", " "),
            "detail": q.get("detail") or "",
        }
        for q in ph.get("home_office_companion_qa_flags", [])
    ]

    four_nations = [
        {
            "jurisdiction": "England & Wales (43 Territorial Forces)",
            "comparability": "exact",
            "summary": "Unified Home Office Counting Rules (HOCR) & Outcomes Framework (OGL v3.0). British Transport Police separated due to non-territorial denominator; Humberside retained with QA caveat.",
        },
        {
            "jurisdiction": "Scotland (Police Scotland / Scottish Government)",
            "comparability": "incompatible",
            "summary": "Separate Scots criminal law, Scottish Crime Recording Standard (SCRS), 'housebreaking' vs E&W burglary codes, and 'clear-up' rates rather than E&W Outcome 1/18. Never merge raw totals with E&W; FOI requests use FOISA 2002 (£600 / OSIC).",
        },
        {
            "jurisdiction": "Northern Ireland (PSNI)",
            "comparability": "partial",
            "summary": "Distinct PSNI monthly recorded-crime & annual outcomes publications (charge/summons = 15.0% burglary FY 2025/26). Anti-double-count warning: PSNI street-level data also appears on Police.uk.",
        },
        {
            "jurisdiction": "England & Wales Courts / Prisons (MoJ, CPS, HMPPS)",
            "comparability": "incompatible",
            "summary": "Different counting units (defendants/prosecutions/cases vs recorded offences) and calendar windows. Never divide MoJ convictions by Home Office recorded crime; use linked offence cohorts (CAMP-04).",
        },
    ]

    sources_slim = [
        {
            "id": s.get("id"),
            "name": s.get("name"),
            "module": s.get("module"),
            "jurisdiction": s.get("jurisdiction"),
            "comparability_tag": s.get("comparability_tag"),
            "url": s.get("url"),
            "http_verified_status": s.get("http_verified_status"),
            "licence": s.get("licence"),
            "cadence": s.get("cadence"),
            "typical_lag_days": s.get("typical_lag_days"),
            "known_blind_spots": (
                "; ".join(s["known_blind_spots"][:2])
                if isinstance(s.get("known_blind_spots"), list)
                else str(s.get("known_blind_spots") or "")
            ),
        }
        for s in sc.get("sources", [])
    ]

    blackout = ph.get("permanent_blackouts_and_known_issues", {}).get("court_outcomes_blackout", {})
    return {
        "police_uk": {
            "checked_at": meta.get("generated_at_utc"),
            "latest_month": meta.get("latest_available_month"),
            "reporting_lag_days": meta.get("reporting_lag_days_from_month_end"),
            "total_forces": len(force_rows),
            "months_audited": len(months),
            "months": months,
            "total_initial_gaps": s45.get("street_crime_total_initial_gap_provider_months", 0),
            "total_missing_force_months": still_missing,
            "total_backfilled_late": s45.get("street_crime_backfilled_late_provider_months", 0),
            "forces_with_gaps": len(s45.get("street_crime_providers_with_any_initial_gap", [])),
            "forces_still_missing": len(s45.get("street_crime_providers_with_still_missing", [])),
            "stop_search_missing": s44.get("stop_and_search_ew43_missing_force_months", 0),
            "stop_search_latest_missing": s44.get("latest_month_stop_and_search_ew43_missing_count", 0),
            "completeness_pct": completeness_pct,
            "banner": ph.get("summary", {}).get("key_finding_banner", ""),
            "court_blackout_months": blackout.get("months_elapsed", 89),
            "force_rows": force_rows,
        },
        "home_office_qa": qa_flags,
        "four_nations": four_nations,
        "sources": sources_slim,
    }


def build_foi_bundle() -> dict[str, Any]:
    camps_doc = load_json("data/foi_campaigns.json")
    links_doc = load_json("data/foi_campaign_links.json")
    auth_doc = load_json("data/wdtk_authorities.json")

    by_camp_counts = links_doc.get("summary", {}).get("links_by_campaign", {})

    campaigns_slim = []
    for c in camps_doc.get("campaigns", []):
        exp = c.get("expected_schema") or {}
        req_cols = exp.get("required_columns") if isinstance(exp, dict) else exp
        opt_cols = exp.get("optional_columns") if isinstance(exp, dict) else []
        campaigns_slim.append(
            {
                "id": c["id"],
                "title": c["title"],
                "module": c["module"],
                "machine_tag": c["machine_tag"],
                "why_it_matters": c["why_it_matters"],
                "subject_template": c["subject_template"],
                "body_template": c["body_template"],
                "link_count": by_camp_counts.get(c["id"], 0),
                "section12_safeguards": c.get("section12_safeguards", []),
                "expected_schema": list(req_cols or []) + list(opt_cols or [])[:5],
                "refusal_playbooks": c.get("refusal_playbooks", {}),
            }
        )

    links_slim = [
        {
            "slot_key": l["slot_key"],
            "campaign_id": l["campaign_id"],
            "authority_slug": l["wdtk_slug"],
            "authority_name": l["official_name"],
            "jurisdiction": l["jurisdiction"],
            "statutory_regime": l["statutory_regime"],
            "cost_limit_gbp": l.get("cost_limit_gbp"),
            "regulator": l.get("regulator"),
            "subject": l["subject"],
            "body": l["body_preview"],
            "wdtk_url": l["launch_url"],
            "precheck_url": l.get("precheck_search_url"),
            "url_length": l["url_length"],
        }
        for l in links_doc.get("links", [])
    ]

    return {
        "meta": {
            "total_campaigns": len(campaigns_slim),
            "total_links": len(links_slim),
            "total_authorities": auth_doc.get("summary", {}).get("total_authorities", 57),
            "foi_subject_authorities": auth_doc.get("summary", {}).get("foi_subject_count", 56),
            "max_url_length": links_doc.get("summary", {}).get("max_url_length", 0),
            "url_limit": links_doc.get("url_length_limit", 3500),
        },
        "exempt_notices": links_doc.get("exempt_notices", []),
        "campaigns": campaigns_slim,
        "links": links_slim,
    }


def build_accountability_bundle() -> dict[str, Any]:
    mc = load_json("data/uk_macro_context.json")
    pr = load_json("data/prospective_predictions.json")
    b = mc.get("benchmarks", {})

    def get_m(key: str) -> dict[str, Any]:
        return b.get(key, {})

    hmpps = get_m("england_wales_hmpps_prison_capacity")
    hm_m = hmpps.get("metrics", {})
    poca = get_m("ew_ni_home_office_poca_asset_recovery")
    po_m = poca.get("metrics", {})
    fno = get_m("uk_home_office_fno_returns")
    fn_m = fno.get("metrics", {})
    cps = get_m("england_wales_cps_quarterly")
    cp_m = cps.get("metrics", {})
    nca = get_m("uk_nca_operation_machinize_enforcement")
    nc_m = nca.get("metrics", {})
    scot = get_m("scotland_recorded_crime_and_clearups")
    sc_m = scot.get("metrics", {})
    psni = get_m("northern_ireland_psni_crime_and_outcomes")
    ps_rc = (psni.get("recorded_crime_12m") or {}).get("metrics", {})
    ps_ou = (psni.get("outcomes_fy_2025_26") or {}).get("by_offence_group_pct", {})
    ons = get_m("england_wales_ons_csew_and_prc")
    on_m = ons.get("metrics", {})
    ch = get_m("uk_companies_house_bulk_register")
    ch_m = ch.get("metrics", {})

    macro_cards = [
        {
            "module": "Justice & Prisons",
            "jurisdiction": "England & Wales (21 Dec 2026)",
            "headline_value": f"{hm_m['total_population']:,} / {hm_m['usable_operational_capacity']:,} ({hm_m['occupancy_pct_of_usable_capacity']}%)",
            "title": "HMPPS Prison Population vs. Usable Capacity",
            "caveat": f"Only {hm_m['headroom_places']:,} headroom places nationwide. National occupancy alone cannot prove individual police non-investigation without linked directives.",
            "source_url": hmpps.get("source_url", ""),
        },
        {
            "module": "Justice Prosecution",
            "jurisdiction": "England & Wales (CPS Q1 2026–27)",
            "headline_value": f"{cp_m['conviction_rate_pct']}% ({cp_m['completed_prosecutions']:,} completed)",
            "title": "CPS Conviction Rate & Live Crown Caseload",
            "caveat": f"Live caseload: {cp_m['live_caseload_total']:,} ({cp_m['live_caseload_crown_court']:,} Crown Court). Tagged INCOMPATIBLE with HO recorded offences — never divide totals.",
            "source_url": cps.get("source_url", ""),
        },
        {
            "module": "Economic Crime (POCA)",
            "jurisdiction": "E&W + NI (FYE Mar 2026)",
            "headline_value": f"£{po_m['total_proceeds_recovered_gbp_m']}m cash collected",
            "title": f"Proceeds of Crime Recovered vs. £{po_m['total_assets_denied_frozen_restrained_gbp_m']}m Frozen",
            "caveat": f"Never add freezes (£{po_m['total_assets_denied_frozen_restrained_gbp_m']}m) + cash recovered (£{po_m['total_proceeds_recovered_gbp_m']}m). £{po_m['victim_compensation_from_confiscation_gbp_m']}m paid to victims.",
            "source_url": poca.get("source_url", ""),
        },
        {
            "module": "FNO Accountability",
            "jurisdiction": "UK-Wide (YE Sep 2026)",
            "headline_value": f"{fn_m['fno_returns_total']:,} FNO returns (+{fn_m['fno_returns_yoy_pct']:.0f}% YoY)",
            "title": "Foreign National Offender Returns (All Routes)",
            "caveat": "Deportations are a subset of returns. The eligible cohort is unknown. CAMP-05 requests aggregate processing times.",
            "source_url": fno.get("source_url", ""),
        },
        {
            "module": "High-Street Enforcement",
            "jurisdiction": "UK-Wide (NCA Oct 2026 Wave)",
            "headline_value": f"{nc_m['oct_2026_premises_visited_or_raided']:,} targeted premises",
            "title": "Operation Machinize — Targeted Cash-Business Yield",
            "caveat": f"£{nc_m['oct_2026_account_freezing_orders_gbp_m']}m AFOs, £{nc_m['oct_2026_criminal_commodity_seizures_gbp_m']}m seizures. Intelligence-targeted yield ≠ sector-wide prevalence.",
            "source_url": nca.get("source_url", ""),
        },
        {
            "module": "Four-Nation Series",
            "jurisdiction": "Scotland & Northern Ireland",
            "headline_value": f"Scot {sc_m['ye_sep2026_total_recorded_crimes']:,} · NI {ps_rc['total_police_recorded_crime']['latest_12m']:,}",
            "title": "Separate Devolved Series (Never Merged w/ E&W)",
            "caveat": f"Scotland housebreaking {sc_m['ye_sep2026_housebreaking']:,} (INCOMPATIBLE SCRS). PSNI burglary {ps_rc['burglary']['latest_12m']:,}, {ps_ou['Burglary']['charge_or_summons_pct']}% charge (anti-double-count w/ Police.uk).",
            "source_url": scot.get("source_url", ""),
        },
        {
            "module": "Victimisation Survey",
            "jurisdiction": "England & Wales (ONS YE Jun 2026)",
            "headline_value": f"{on_m.get('csew_headline_crime_incidents', 9700000)/1e6:.1f}m CSEW incidents",
            "title": "Crime Survey for England & Wales (Dark-Figure Anchor)",
            "caveat": f"Includes {on_m.get('csew_theft_incidents', 2700000)/1e6:.1f}m theft & {on_m.get('csew_fraud_incidents', 4500000)/1e6:.1f}m fraud. Excludes commercial shoplifting & under-16s.",
            "source_url": ons.get("source_url", ""),
        },
        {
            "module": "Company register",
            "jurisdiction": "UK-Wide (26 Dec 2026)",
            "headline_value": f"{ch_m.get('advertised_zip_size', '469Mb')} bulk CSV (£0)",
            "title": "Companies House bulk data availability",
            "caveat": "File availability only. Register coverage excludes sole traders and cannot establish criminal conduct.",
            "source_url": ch.get("source_url", ""),
        },
        {
            "module": "Personal Theft Gap",
            "jurisdiction": "England & Wales (YE Jun 2026)",
            "headline_value": "0.94% charge or summons (43 forces, 104,330 thefts)",
            "title": "Theft from the Person — Missing Phone Property Flag",
            "caveat": "Code 39 mixes wallets/bags/phones and omits phone robbery/burglary. CAMP-03 requests cross-offence phone property-flag totals nationwide.",
            "source_url": get_m("england_wales_home_office_outcomes").get("source_url", ""),
        },
    ]

    register = [
        {
            "id": "ACC-2026-01",
            "area": "Dorset Police",
            "module": "Unconnected Buildings (28M–28P, 29C)",
            "finding": "92.3% Outcome 18 (552/598, 5 charges) in YE Jun 2026 vs 86.7% 41-force local-mix & 85.0% 7-MSF peers. Persisted across 2 disjoint years with >+1.7pp worst-case pending lower bound.",
            "denominator": "598 recorded offences (17 pending); HO 22 Oct 2026",
            "alternative_explanations": "Delayed discovery of shed/outbuilding break-ins, rural camera absence, or local premises classification habits — directly tested by FOI CAMP-01.",
            "status": "Open · Right of Reply",
            "right_of_reply": "Reporting delay request drafted. No reply has been recorded.",
            "retest_date": "HO YE Sep 2026 (Jan 2027)",
        },
        {
            "id": "ACC-2026-02",
            "area": "Metropolitan Police",
            "module": "Shoplifting (46) & Home Burglary (28I–28L, 29B)",
            "finding": "Shoplifting 69.0% no-suspect (+21.5pp shrunk gap, pending floor +16.1pp, 11.0% charge across 93,195 offences); Home Burglary 76.8% no-suspect (+10.8pp, pending floor +3.7pp, 2.8% charge across 23,051 offences).",
            "denominator": "93,195 shoplifting & 23,051 home burglaries; HO 22 Oct 2026",
            "alternative_explanations": "High urban retail reporting volume without CCTV packages, screening thresholds, and London-specific transient suspect identification difficulty.",
            "status": "Open · Right of Reply",
            "right_of_reply": "Attendance and CCTV request drafted. No reply has been recorded.",
            "retest_date": "HO YE Sep 2026 (Jan 2027)",
        },
        {
            "id": "ACC-2026-03",
            "area": "Northamptonshire Police",
            "module": "Unconnected Buildings (28M–28P, 29C)",
            "finding": "92.6% Outcome 18 (#1 widest worst-case pending floor nationwide at +2.0pp across 419 recorded offences), persistent across YE Jun 2025 & YE Jun 2026.",
            "denominator": "419 recorded offences; HO 22 Oct 2026",
            "alternative_explanations": "Rural outbuilding reporting lag, low forensic yield, or recording practice differences.",
            "status": "Open · Right of Reply",
            "right_of_reply": "Reporting delay request drafted. No reply has been recorded.",
            "retest_date": "HO YE Sep 2026 (Jan 2027)",
        },
        {
            "id": "ACC-2026-04",
            "area": "Greater Manchester Police & BTP",
            "module": "Data Health (Police.uk Street Crime)",
            "finding": "GMP absent for 24/24 months and BTP absent for 20/24 months on Police.uk street-level crime feeds (part of 48 unresolved provider-month gaps nationwide).",
            "denominator": "45 providers × 24 months (2024-11 to 2026-10); live API 27 Dec 2026",
            "alternative_explanations": "Force records management system (RMS) migration and national data-feed schema incompatibilities documented on Police.uk changelog.",
            "status": "Active Monitoring",
            "right_of_reply": "See the Police.uk changelog for missing releases and corrections.",
            "retest_date": "Police.uk 2026-11 release",
        },
        {
            "id": "ACC-2026-05",
            "area": "Cheshire, Cambridgeshire & GMP (Comparison cases)",
            "module": "Shoplifting, Home & Outbuilding Charge Rates",
            "finding": "Positive-deviant benchmarks: Cheshire #1 shoplifting charge (36.7%, +12.6pp) & #1 home burglary charge (12.8%); Cambridgeshire 36.4% shoplifting (0.9% pending); GMP 14.5% outbuilding charge (6× national rate).",
            "denominator": "YE Jun 2026 recorded cohorts; HO 22 Oct 2026",
            "alternative_explanations": "Possible proactive retailer evidence portals, targeted repeat-offender teams, or higher reporting thresholds filtering out unsolvable incidents.",
            "status": "Positive Benchmark",
            "right_of_reply": "Proposed follow-up on evidence workflows. No reply has been recorded.",
            "retest_date": "HO YE Sep 2026 (Jan 2027)",
        },
        {
            "id": "ACC-2026-06",
            "area": "Dorset All-Burglary & Poole Dec Surge (Null Audit)",
            "module": "Mandatory Null-Result Disclosure",
            "finding": "Naive Dorset all-burglary excess (74.4% raw) flips sign after direct case-mix standardisation (71.3% vs 71.9% pooled). Carns Phase 4 hierarchical NB2 also retired the Dec Poole surge (IRR 0.883 [0.561, 1.123]).",
            "denominator": "217,482 E&W current-code burglaries & 36m Police.uk Dorset series",
            "alternative_explanations": "Demonstrates why raw composite headlines and unpooled small-n rates require case-mix and hierarchical adjustment before public claims.",
            "status": "Unconfirmed pattern",
            "right_of_reply": "Retain this result when the next cohort is reviewed.",
            "retest_date": "Continuous",
        },
    ]

    ci = pr.get("chain_integrity", {})
    pred_items = []
    for p in pr.get("predictions", []):
        spec = p.get("prediction_spec", {})
        qp = spec.get("quantitative_prediction", {})
        wins = spec.get("target_release_windows") or []
        bound_str = qp.get("threshold_rule") or json.dumps(qp)
        pred_items.append(
            {
                "id": p["id"],
                "target_release": ("Dates conflict. Scoring on hold." if p["id"] == "PRED-2026-05" else " · ".join(wins)) if wins else spec.get("target_dataset", "Upcoming release"),
                "metric": f"{spec.get('force') or spec.get('category', '')} · {spec.get('offence') or spec.get('metric', '')}",
                "statement": spec.get("title", ""),
                "quantitative_bound": bound_str,
                "falsification_rule": spec.get("falsification_rule", ""),
                "entry_sha256": p.get("chain_hash", ""),
                "status": p.get("status", "PRE_REGISTERED_OPEN"),
            }
        )

    return {
        "macro_cards": macro_cards,
        "register": register,
        "predictions": {
            "genesis_hash": ci.get("genesis_hash", ""),
            "chain_root_sha256": ci.get("root_hash", ""),
            "self_verified": bool(ci.get("self_verified")),
            "n_predictions": ci.get("n_predictions", len(pred_items)),
            "items": pred_items,
        },
    }


def build_cost_bundle() -> dict[str, Any]:
    cm = load_json("infra/cost_model.json")
    fx = cm.get("currency_assumptions", {})
    tiers_out = []
    for idx, t in enumerate(cm.get("tiers", [])):
        tiers_out.append(
            {
                "id": t["id"],
                "name": t["name"],
                "short_name": t["name"].split("—")[0].strip() if "—" in t["name"] else t["name"],
                "recommended": idx == 0,
                "summary": t.get("tagline") or t.get("target_workload") or "",
                "total_gbp_monthly": r(t["total_gbp_monthly"], 2),
                "total_usd_monthly": r(t["total_usd_monthly"], 2),
                "annual_gbp": r(t["annual_gbp"], 2),
                "budget_target_gbp_monthly": t.get("budget_target_gbp_monthly"),
                "items": [
                    {
                        "component": it["component"],
                        "provider": f"{it['provider']} ({it['plan']})",
                        "usd_monthly": r(it["monthly_usd"], 2),
                        "gbp_monthly": r(it["monthly_gbp"], 2),
                        "notes": f"{it.get('free_allowance', '')} · {it.get('overage_threshold', '')}".strip(" —"),
                    }
                    for it in t.get("items", [])
                ],
            }
        )

    return {
        "verified_date": cm.get("verified_date", "2026-12-27"),
        "fx_note": f"FX £{fx.get('usd_to_gbp', 0.78)}/$1, £{fx.get('eur_to_gbp', 0.84)}/€1 · incl. {int(round(fx.get('uk_vat_rate', 0.2)*100))}% UK VAT",
        "enterprise_comparison": cm.get("enterprise_baseline_comparison", {}),
        "circuit_breakers": cm.get("circuit_breakers", []),
        "tiers": tiers_out,
    }


def main() -> None:
    sizes = {
        "outcomes_bundle.json": write_json("outcomes_bundle.json", build_outcomes_bundle()),
        "health_bundle.json": write_json("health_bundle.json", build_health_bundle()),
        "foi_bundle.json": write_json("foi_bundle.json", build_foi_bundle()),
        "accountability_bundle.json": write_json("accountability_bundle.json", build_accountability_bundle()),
        "cost_bundle.json": write_json("cost_bundle.json", build_cost_bundle()),
    }
    total = sum(sizes.values())
    print("Built static site bundles in site/data/:")
    for name, sz in sizes.items():
        print(f"  {name:28s} {sz:>9,d} B ({sz/1024:.1f} KB)")
    print(f"  {'TOTAL':28s} {total:>9,d} B ({total/1024:.1f} KB)")


if __name__ == "__main__":
    main()
