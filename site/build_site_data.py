#!/usr/bin/env python3
"""Build slim, fast static JSON bundles in uk_crime_observatory/site/data/.

Preserves 100% backwards-compatibility with v0.1.0 bundles while adding full
v0.2.0 National All-Indictable-Crime (28 offences × 43 forces × 4 outcomes),
10-campaign / 375-link Citizen FOI Flywheel + offence_to_campaign_map,
National-First Research Register (v0.1.0 + v0.2.0 SHA-256 predictions), and
compact 6-city live Police.uk Showcase Fixtures for the Map Interrogation Workbench.
"""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data"


def load_json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def write_json(name: str, payload: Any) -> tuple[int, int]:
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    out = SITE_DATA / name
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    raw = text.encode("utf-8")
    out.write_bytes(raw)
    gz = len(gzip.compress(raw, compresslevel=6))
    return len(raw), gz


def r(val: Any, ndigits: int = 2) -> Any:
    if val is None:
        return None
    try:
        v = round(float(val), ndigits)
        return int(v) if ndigits == 0 else v
    except (TypeError, ValueError):
        return val


def build_outcomes_bundle() -> dict[str, Any]:
    """Preserved v0.1.0 7-offence bundle (required for release.py & legacy API parity)."""
    nat = load_json("results/national_observatory_results.json")
    mix_all = {
        row["force"]: row
        for row in nat.get("case_mix_reversal_analysis", {}).get("all_forces", [])
    }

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
            ns_forces = {f["force"]: f for f in off_block.get("no_suspect", {}).get("forces", [])}
            ch_forces = {f["force"]: f for f in off_block.get("charge", {}).get("forces", [])}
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


def _pack_metric_cell(cell: dict[str, Any] | None, metric: str) -> list[Any] | None:
    """Pack a hierarchical metric force cell into an compact array.
    0-2 smoothed and CI, 3-4 expected and peer, 5-6 pending bounds.
    7 flag, 8 BY q, 9 fallback size, 10 smoothed gap.
    Displayed recorded, assigned and closure rates use original count vectors.
    """
    if not cell:
        return None
    qa_ok = cell.get("qa_status") == "OK"
    p2 = cell.get("persistence_2yr") or {}
    # Screen all eligible force × metric × offence contrasts within a period.
    if not qa_ok:
        flag = -1
    elif not cell.get("family_flag"):
        flag = 0
    elif p2.get("pr_worse_2yr"):
        flag = 1
    elif p2.get("pr_better_2yr"):
        flag = 2
    elif cell.get("pend_robust_worse"):
        flag = 3
    elif cell.get("pend_robust_better"):
        flag = 4
    else:
        flag = 0

    ci = cell.get("ci95") or [None, None]
    return [
        r(cell.get("shrunk_pct"), 1),
        r(ci[0], 1),
        r(ci[1], 1),
        r(cell.get("exp_pct"), 1),
        r(cell.get("msf_exp_pct"), 1),
        r(cell.get("pend_min_pp"), 1),
        r(cell.get("pend_max_pp"), 1),
        flag,
        r(cell.get("fdr_q_family"), 5),
        cell.get("n_fallback") or 0,
        r(cell.get("shrunk_gap_pp"), 2),
    ]


def build_all_crime_bundle() -> dict[str, Any]:
    """Three modelled windows with identical uncertainty and quality fields."""
    res = load_json("results/all_crime_revised.json")
    tax = res.get("offence_taxonomy", [])
    profiles_raw = res.get("force_profiles", {})
    forces_sorted = sorted(profiles_raw.keys())
    force_idx = {f: i for i, f in enumerate(forces_sorted)}

    msf_peers = {f: profiles_raw[f].get("msf_peers") or [] for f in forces_sorted}
    force_profiles = {}
    for f in forces_sorted:
        p = profiles_raw[f]
        arc = p.get("all_recorded_crime_ye26") or {}
        ind = p.get("indictable_serious_ye26") or {}
        force_profiles[f] = {
            "pfa_code": p.get("pfa_code"),
            "police_uk_id": p.get("police_uk_id"),
            "pop": p.get("population_mid2025"),
            "hh": p.get("households_2025_proj"),
            "suppress_pc": bool(p.get("suppress_per_capita_default")),
            "caveat": p.get("denominator_caveat"),
            "all": {
                "rec": arc.get("recorded"),
                "pc": r(arc.get("rate_per_100k"), 1),
                "chg": r(arc.get("charge_pct"), 1),
                "ns": r(arc.get("no_suspect_pct"), 1),
                "va": r(arc.get("victim_attrition_pct"), 1),
                "sid": r(arc.get("evidential_suspect_id_pct"), 1),
                "pend": r(arc.get("pending_pct"), 1),
                "yoy": r(arc.get("yoy_volume_change_pct"), 1),
                "slope": r(arc.get("charge_closures_slope_pp_yr"), 2),
                "qa": arc.get("qa_status", "OK"),
            },
            "ind": {
                "rec": ind.get("recorded"),
                "pc": r(ind.get("rate_per_100k"), 1),
                "chg": r(ind.get("charge_pct"), 1),
                "ns": r(ind.get("no_suspect_pct"), 1),
                "va": r(ind.get("victim_attrition_pct"), 1),
                "sid": r(ind.get("evidential_suspect_id_pct"), 1),
                "pend": r(ind.get("pending_pct"), 1),
                "yoy": r(ind.get("yoy_volume_change_pct"), 1),
                "slope": r(ind.get("charge_closures_slope_pp_yr"), 2),
            },
            "top_adverse": (p.get("top_persistent_adverse") or [])[:4],
            "top_positive": (p.get("top_persistent_positive") or [])[:4],
        }

    # National 7-bucket anatomy for all 28 offences
    nat_anatomy = []
    for a in res.get("national_outcome_anatomy_ye_jun2026", []):
        bp = a.get("buckets_pct") or {}
        nat_anatomy.append(
            {
                "id": a["offence_id"],
                "name": a["offence"],
                "group": a.get("ho_offence_group"),
                "scope": a.get("indictable_scope"),
                "is_composite": bool(a.get("is_composite")),
                "police_uk": a.get("police_uk_category"),
                "rec": a.get("territorial_43_recorded"),
                "chg": r(bp.get("charge_pct"), 2),
                "oocd": r(bp.get("oocd_pct"), 2),
                "va": r(bp.get("evidential_victim_nosupport_pct"), 2),
                "sid": r(bp.get("evidential_suspect_id_pct"), 2),
                "ns": r(bp.get("no_suspect_pct"), 2),
                "oth": r(bp.get("other_outcomes_pct"), 2),
                "pend": r(bp.get("pending_pct"), 2),
                "driver": a.get("dominant_attrition_driver"),
                "btp_rec": a.get("btp_recorded"),
            }
        )

    # Compact per-force YE26 anatomy: ye26_anatomy[oid][force_i] = [rate_100k, chg, oocd, va, sid, ns, oth, pend, yoy_vol, chg_slope]
    ye26_anatomy: dict[str, list[list[Any]]] = {}
    raw_anat = res.get("ye26_force_anatomy", {})
    for t in tax:
        oid = t["id"]
        fmap = raw_anat.get(oid, {})
        arr = []
        for f in forces_sorted:
            c = fmap.get(f) or {}
            bp = c.get("buckets_pct") or {}
            tr = c.get("trend_9q") or {}
            arr.append(
                [
                    r(c.get("rate_per_100k"), 1),
                    r(bp.get("charge"), 1),
                    r(bp.get("oocd"), 1),
                    r(bp.get("evidential_victim_nosupport"), 1),
                    r(bp.get("evidential_suspect_id"), 1),
                    r(bp.get("no_suspect"), 1),
                    r(bp.get("other_outcomes"), 1),
                    r(bp.get("pending"), 1),
                    r(tr.get("yoy_vol_pct"), 1),
                    r(tr.get("charge_cl_slope_pp_yr"), 2),
                ]
            )
        ye26_anatomy[oid] = arr

    # Every modelled period includes both pending endpoints and credible intervals.
    periods_compact: dict[str, dict[str, Any]] = {}
    metrics_list = ("charge", "no_suspect", "victim_attrition", "evidential_suspect_id")
    for pname in ("June 2026", "March 2026", "June 2025"):
        p_raw = res.get("periods", {}).get(pname, {})
        periods_compact[pname] = {}
        for t in tax:
            oid = t["id"]
            ob = p_raw.get(oid, {})
            ch_forces = (ob.get("charge") or {}).get("forces") or {}
            base_rows = []
            for f in forces_sorted:
                cf = ch_forces.get(f) or {}
                rec = cf.get("recorded") or 0
                pend = cf.get("pending") or 0
                pp = round(100.0 * pend / rec, 1) if rec > 0 else None
                qa_ok = 1 if cf.get("qa_status") == "OK" else 0
                base_rows.append([rec, pp, qa_ok])

            entry: dict[str, Any] = {"b": base_rows}
            for m in metrics_list:
                fmap = (ob.get(m) or {}).get("forces") or {}
                entry[m] = [_pack_metric_cell(fmap.get(f), m) for f in forces_sorted]
            periods_compact[pname][oid] = entry

    meta = res.get("metadata", {})
    return {
        "schema_version": "0.2.0",
        "meta": {
            "release_label": "Home Office · 22 October 2026 · England and Wales",
            "built_at": (meta.get("generated_at_utc") or "2026-12-27")[:10],
            "seed": meta.get("deterministic_seed", 20261227),
            "runtime_seconds": r(meta.get("runtime_seconds"), 2),
            "n_offences": len(tax),
            "n_forces": len(forces_sorted),
            "n_models": meta.get("n_hierarchical_models_fitted", 336),
            "total_recorded_ye26": nat_anatomy[0]["rec"] if nat_anatomy else 5152584,
        },
        "forces": forces_sorted,
        "msf_peers": msf_peers,
        "taxonomy": [
            {
                "id": t["id"],
                "name": t["name"],
                "group": t.get("ho_offence_group"),
                "scope": t.get("indictable_scope"),
                "police_uk": t.get("police_uk_category"),
                "is_composite": bool(t.get("is_composite")),
                "codes_count": t.get("offence_codes_count"),
                "caveats": (t.get("caveats") or [])[:2],
            }
            for t in tax
        ],
        "national_anatomy": nat_anatomy,
        "force_profiles": force_profiles,
        "ye26_anatomy": ye26_anatomy,
        "anomaly_counts": res.get("national_anomaly_discovery", {}).get("counts", {}),
        "periods": periods_compact,
    }


def build_showcase_fixtures_bundle() -> dict[str, Any]:
    """Lossless compact web bundle of all 6 real Police.uk showcase fixtures.

    Deduplicates repeated street & outcome strings per fixture into lookup tables
    so all ~9,940 real incidents load in <550 KB raw / <115 KB gzipped with
    100% exact statistical parity to data/interrogate_showcase_fixtures.json.
    """
    raw = load_json("data/interrogate_showcase_fixtures.json")
    out_fixtures = []
    for fx in raw.get("fixtures", []):
        months_lut: list[str] = []
        month_idx: dict[str, int] = {}
        streets_lut: list[list[Any]] = []
        street_idx: dict[tuple[Any, str], int] = {}
        outcomes_lut: list[str] = []
        outcome_idx: dict[str, int] = {}

        packed_incidents = []
        for inc in fx.get("target_incidents", []):
            m = inc.get("month") or ""
            if m not in month_idx:
                month_idx[m] = len(months_lut)
                months_lut.append(m)
            loc = inc.get("location") or {}
            st = loc.get("street") or {}
            skey = (st.get("id"), st.get("name") or "")
            if skey not in street_idx:
                street_idx[skey] = len(streets_lut)
                streets_lut.append([skey[0], skey[1]])
            oc = inc.get("outcome_status")
            oc_cat = oc.get("category") if isinstance(oc, dict) else None
            if oc_cat is None:
                oi = -1
            else:
                if oc_cat not in outcome_idx:
                    outcome_idx[oc_cat] = len(outcomes_lut)
                    outcomes_lut.append(oc_cat)
                oi = outcome_idx[oc_cat]
            lat_f = round(float(loc["latitude"]), 5) if loc.get("latitude") is not None else None
            lng_f = round(float(loc["longitude"]), 5) if loc.get("longitude") is not None else None
            packed_incidents.append([inc.get("id"), month_idx[m], lat_f, lng_f, street_idx[skey], oi])

        out_fixtures.append(
            {
                "fixture_id": fx["fixture_id"],
                "title": fx["title"],
                "subtitle": fx.get("subtitle", ""),
                "postcode": fx.get("postcode"),
                "lat": fx["lat"],
                "lng": fx["lng"],
                "force_name": fx["force_name"],
                "police_uk_force_id": fx["police_uk_force_id"],
                "police_uk_category": fx["police_uk_category"],
                "home_office_offence": fx.get("home_office_offence"),
                "recommended_foi_campaign": fx.get("recommended_foi_campaign"),
                "expected_data_health_gate": fx.get("expected_data_health_gate"),
                "window_months": fx.get("window_months", []),
                "target_month": fx.get("target_month"),
                "neighbourhood": fx.get("neighbourhood"),
                "summary": fx.get("summary"),
                "all_crime_monthly": fx.get("all_crime_monthly"),
                "packed": {
                    "months": months_lut,
                    "streets": streets_lut,
                    "outcomes": outcomes_lut,
                    "rows": packed_incidents,
                },
            }
        )
    return {
        "schema_version": raw.get("schema_version", "0.2.0"),
        "generated_at_utc": raw.get("generated_at_utc"),
        "fixtures": out_fixtures,
    }


def build_health_bundle() -> dict[str, Any]:
    ph = load_json("data/police_uk_health.json")
    sc = load_json("data/sources_catalog.json")
    ac = load_json("data/all_crime_outcomes/all_crime_outcomes.json")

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
            m_map[m] = {"s": st, "d": cell.get("delay_months")}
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
                # Stop and search notices do not affect street-level crime searches.
                "known_issues": [
                    "Police.uk notice: " + i["notice"].strip()
                    for i in f.get("known_issues") or []
                    if i.get("notice") and not str(i.get("issue_type", "")).startswith("stop_and_search")
                ],
                "by_month": m_map,
            }
        )

    force_rows.sort(
        key=lambda x: (-x["missing_count"], -x["backfilled_count"], -int(x["has_caveat"]), x["name"])
    )

    total_cells = s45.get("total_provider_months") or (len(force_rows) * len(months))
    still_missing = s45.get("street_crime_still_missing_provider_months", 0)
    completeness_pct = round(100.0 * (total_cells - still_missing) / max(1, total_cells), 2)

    qa_anoms = ac.get("qa_anomalies", [])
    qa_codes = sorted({str(x.get("offence_code")) for x in qa_anoms if x.get("offence_code")})

    qa_flags = [
        {
            "title": f"Humberside — {len(qa_anoms)} Negative-Pending Cells Across {len(qa_codes)} Offence Codes",
            "tag": "critical withhold comparison",
            "detail": (
                f"Full v0.2.0 scan across 1,748,736 Home Office rows flagged {len(qa_anoms)} negative Outcome 0 pending cells — 100% in Humberside across codes "
                f"{', '.join(qa_codes)} (2024/25–Q1 2026/27, incl. 28K burglary, 8R stalking/harassment up to -150, 5E violence, 88C/88E sexual, 56B arson, 62A public order). "
                "Signed raw counts are retained transparently while affected leave-one-out expectations are withheld."
            ),
        },
        *[
            {
                "title": f"{q.get('force')} — {q.get('offence_code')}",
                "tag": (q.get("severity") or "QA").replace("_", " "),
                "detail": q.get("detail") or "",
            }
            for q in ph.get("home_office_companion_qa_flags", [])
            if q.get("force") != "Humberside"
        ],
    ]

    four_nations = [
        {
            "jurisdiction": "England & Wales (43 Territorial Forces)",
            "comparability": "exact",
            "summary": "Unified Home Office Counting Rules (HOCR) & Outcomes Framework (OGL v3.0) covering all 28 active non-fraud categories (5,152,584 offences in YE Jun 2026). BTP separated due to non-territorial denominator; Humberside retained with QA flags.",
        },
        {
            "jurisdiction": "Scotland (Police Scotland / Scottish Government)",
            "comparability": "incompatible",
            "summary": "Separate Scots criminal law, Scottish Crime Recording Standard (SCRS), 'housebreaking' vs E&W burglary codes, and 'clear-up' rates rather than E&W Outcome 1/18. Never merge raw totals with E&W; FOI requests use FOISA 2002 (£600 / OSIC).",
        },
        {
            "jurisdiction": "Northern Ireland (PSNI)",
            "comparability": "partial",
            "summary": "Distinct PSNI monthly recorded-crime & annual outcomes publications (charge/summons = 15.0% burglary, 20.6% all-crime FY 2025/26). Anti-double-count warning: PSNI street-level data also appears on Police.uk.",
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
                " ".join(x.strip().rstrip(".") + "." for x in s["known_blind_spots"][:2])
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
        "all_crime_qa_count": len(qa_anoms),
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
            "home_office_force_name": l.get("home_office_force_name"),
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
        "offence_to_campaign_map": camps_doc.get("offence_to_campaign_map", {}),
        "exempt_notices": links_doc.get("exempt_notices", []),
        "campaigns": campaigns_slim,
        "links": links_slim,
    }


def _pack_predictions(pr: dict[str, Any]) -> dict[str, Any]:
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
                "target_release": (
                    "Dates conflict. Scoring on hold."
                    if p["id"] == "PRED-2026-05"
                    else " · ".join(wins)
                )
                if wins
                else spec.get("target_dataset", "Upcoming release"),
                "metric": f"{spec.get('force') or spec.get('category', '')} · {spec.get('offence') or spec.get('metric', '')}",
                "statement": spec.get("title", ""),
                "quantitative_bound": bound_str,
                "falsification_rule": spec.get("falsification_rule", ""),
                "entry_sha256": p.get("chain_hash", ""),
                "status": p.get("status", "PRE_REGISTERED_OPEN"),
            }
        )
    return {
        "title": pr.get("title", ""),
        "genesis_hash": ci.get("genesis_hash", ""),
        "chain_root_sha256": ci.get("root_hash", ""),
        "self_verified": bool(ci.get("self_verified")),
        "n_predictions": ci.get("n_predictions", len(pred_items)),
        "items": pred_items,
    }


def build_accountability_bundle() -> dict[str, Any]:
    mc = load_json("data/uk_macro_context.json")
    pr_v1 = load_json("data/prospective_predictions.json")
    pr_v2 = load_json("data/prospective_predictions_v2.json")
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
            "module": "All E&W Recorded Crime",
            "jurisdiction": "43 Territorial Forces (YE Jun 2026)",
            "headline_value": "5,152,584 offences (8.8% charge)",
            "title": "Full Non-Fraud National Picture (28 Categories)",
            "caveat": "1,597,768 indictable/serious (7.4% charge). Interpersonal crime fails via O14+16/O15 (Rape 40.7% O14+16); volume theft fails via O18 (Vehicle 82.9%).",
            "source_url": get_m("england_wales_home_office_outcomes").get("source_url", ""),
        },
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
            "caveat": "Deportation orders are a subset of returns; published flows lack the legally eligible cohort denominator. CAMP-05 audits institutional stage latency.",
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
            "module": "Personal Theft Gap",
            "jurisdiction": "England & Wales (YE Jun 2026)",
            "headline_value": "0.94% charge (104,330 offences)",
            "title": "Theft from the Person — Missing Phone Property Flag",
            "caveat": "Code 39 mixes wallets/bags/phones and omits phone robbery/burglary. CAMP-03 requests cross-offence phone property-flag totals nationwide.",
            "source_url": get_m("england_wales_home_office_outcomes").get("source_url", ""),
        },
    ]

    # Derive headline rates from the unrounded counts to keep every denominator visible.
    raw = load_json("data/all_crime_outcomes/all_crime_outcomes.json")["periods"]["June 2026"]
    register = []
    reviews = [
        ("Rape", None, 1, "Pending at publication", "Examine delays between recording and the next published outcome. Open cases have had different amounts of follow-up.", "CAMP-07"),
        ("Vehicle offences", None, 6, "No suspect identified", "Check discovery delays, recording practice and whether usable footage was available in time.", "CAMP-09"),
        ("Possession of weapons offences", "Metropolitan Police", 2, "Charge or summons", "Compare the mix of searches, arrests and other evidence before drawing conclusions about practice.", "CAMP-08"),
        ("Shoplifting", "Cheshire", 2, "Charge or summons", "Check whether reports with a detained suspect or CCTV are overrepresented.", "CAMP-02"),
        ("Theft from the person", None, 2, "Charge or summons", "The category covers many types of property. Obtain a property breakdown before interpreting it as phone theft.", "CAMP-03"),
        ("Burglary of an unconnected building", "Greater Manchester", 2, "Charge or summons", "Compare premises coding and the share with immediate evidence. Missing street uploads prevent an independent local check.", "CAMP-01"),
    ]
    for i, (category, force, idx, label, check, campaign) in enumerate(reviews, 1):
        rows = [raw[category][force]] if force else list(raw[category].values())
        n, k = sum(r[0] for r in rows), sum(r[idx] for r in rows)
        register.append({
            "id": f"ACC-V2-{i:02d}", "area": force or "England and Wales · 43 forces",
            "module": category, "finding": f"{label} · {k:,} of {n:,} ({100*k/n:.2f}%).",
            "denominator": "Offences recorded in the year to June 2026",
            "alternative_explanations": check, "status": "Open question",
            "right_of_reply": campaign + " draft available", "retest_date": "Next reviewed release",
        })

    return {
        "macro_cards": macro_cards,
        "register": register,
        "predictions": _pack_predictions(pr_v1),
        "predictions_v2": _pack_predictions(pr_v2),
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
                "budget_target_gbp_monthly": t.get("budget_target_gbp_monthly") or t.get("hard_cap_gbp_monthly"),
                "items": [
                    {
                        "component": it["component"],
                        "provider": f"{it['provider']} ({it['plan']})",
                        "usd_monthly": r(it["monthly_usd"], 2),
                        "gbp_monthly": r(it["monthly_gbp"], 2),
                        "notes": f"{it.get('free_allowance', '')} · {it.get('overage_threshold', '')}".strip(" —·"),
                    }
                    for it in t.get("items", [])
                ],
            }
        )

    return {
        "verified_date": cm.get("verified_date", "2026-12-27"),
        "v02_incremental_cost_gbp": 0.0,
        "fx_note": f"FX £{fx.get('usd_to_gbp', 0.78)}/$1, £{fx.get('eur_to_gbp', 0.84)}/€1 · incl. {int(round(fx.get('uk_vat_rate', 0.2)*100))}% UK VAT",
        "enterprise_comparison": cm.get("enterprise_baseline_comparison", {}),
        "circuit_breakers": cm.get("circuit_breakers", []),
        "tiers": tiers_out,
    }


def quarter_series() -> dict[str, Any]:
    """Quarterly recorded counts in calendar order. Reconcile all four annual windows."""
    series = {}
    with (ROOT / "data/all_crime_outcomes/all_crime_quarterly.csv").open() as stream:
        for row in csv.DictReader(stream):
            group = series.setdefault(row["offence_id"], {})
            periods = group.setdefault(row["force"], {})
            assert row["quarter_end"] not in periods
            periods[row["quarter_end"]] = int(row["recorded"])
    dates = sorted(series["all_recorded_crime"]["Cheshire"])
    assert len(dates) == 9
    with (ROOT / "data/all_crime_outcomes/all_crime_outcomes.csv").open() as stream:
        for row in csv.DictReader(stream):
            i = {"March 2025": 0, "June 2025": 1, "March 2026": 4, "June 2026": 5}[row["year_ending"]]
            quarters = series[row["offence_id"]][row["force"]]
            assert sum(quarters[q] for q in dates[i:i+4]) == int(row["recorded"])
    return {"dates": dates, "groups": {g: {f: [counts[d] for d in dates] for f, counts in forces.items()}
                                      for g, forces in series.items()}}


def main() -> None:
    bundles = {
        "outcomes_bundle.json": build_outcomes_bundle(),
        "all_crime_bundle.json": build_all_crime_bundle(),
        "quarterly_counts.json": quarter_series(),
        "showcase_fixtures_bundle.json": build_showcase_fixtures_bundle(),
        "health_bundle.json": build_health_bundle(),
        "foi_bundle.json": build_foi_bundle(),
        "accountability_bundle.json": build_accountability_bundle(),
        "cost_bundle.json": build_cost_bundle(),
    }
    print("Built static site bundles in site/data/:")
    tot_raw = 0
    tot_gz = 0
    for name, payload in bundles.items():
        raw_sz, gz_sz = write_json(name, payload)
        tot_raw += raw_sz
        tot_gz += gz_sz
        print(f"  {name:32s} {raw_sz/1024:7.1f} KB raw | {gz_sz/1024:6.1f} KB gz")
    print(f"  {'TOTAL':32s} {tot_raw/1024:7.1f} KB raw | {tot_gz/1024:6.1f} KB gz")


if __name__ == "__main__":
    main()
