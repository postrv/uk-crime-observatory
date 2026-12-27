#!/usr/bin/env python3
"""Reproducible empirical retrospective validation benchmark on real Police.uk backgrounds.

Deterministic (seed=20261227), pure Python standard library, zero network calls.
Reads real multi-force 36-month Police.uk anonymised street-level backgrounds from
data/historical/validation_street_backgrounds.json and writes
results/retrospective_validation_results.json covering:

  A. Null calibration check (unlabelled urban window flags vs
     exact exchangeable month-permuted & block-permuted null replicates).
  B. Semi-Synthetic Whole-Series Injection across held-out forces & non-overlapping
     temporal holdout blocks (sizes {4, 6, 10, 15} across 1-3 nearby snapped street points
     with simulated map-point dilution and reporting attrition).
  C. Head-to-Head Baseline Comparison (Recurrence Screen vs Simple Busy-Location Baseline
     vs Exact Hypergeometric Random Sampling) across budgets {top-1, top-3, top-5, Holm p<0.05},
     plus Vickers-Elkin Decision-Curve Net Benefit & Assumed Minutes per Simulated Recovery.
  D. Public-Domain Published Series Structural Sanity Check (connecting to the Phase 4 audit
     benchmark that only 2/19 convicted burglary series had pre-subsequent public appeals).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
import os
import random
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
_STATS_DIR = Path(__file__).resolve().parent
if str(_STATS_DIR) not in sys.path:
    sys.path.insert(0, str(_STATS_DIR))

import review_ledger as rl  # noqa: E402
import validate_partner_series as vps  # noqa: E402

DEFAULT_INPUT = ROOT / "data" / "historical" / "validation_street_backgrounds.json"
DEFAULT_OUTPUT = ROOT / "results" / "retrospective_validation_results.json"
DEFAULT_SEED = 20261227
SERIES_SIZES = (4, 6, 10, 15)
BUDGET_LABELS = ("top_1", "top_3", "top_5", "holm_p05")


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres between two WGS84 points."""
    r = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def load_street_backgrounds(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load and normalize validation_street_backgrounds.json into (force, category) panels.

    Supports both flat incident lists and packed footprint representations so the
    benchmark adapts cleanly to compact JSON layouts.
    """
    raw_bytes = path.read_bytes()
    doc = json.loads(raw_bytes.decode("utf-8"))
    meta = {
        "source_path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
        "source_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "source_bytes": len(raw_bytes),
        "schema_metadata": {k: v for k, v in doc.items() if k not in ("footprints", "panels", "areas", "records", "incidents")},
    }

    raw_areas = doc.get("footprints") or doc.get("panels") or doc.get("areas")
    if raw_areas is None and isinstance(doc.get("incidents"), list):
        raw_areas = [{"area_id": "default_area", "force_id": doc.get("force_id", "unknown"), "incidents": doc["incidents"]}]
    if not isinstance(raw_areas, list) or not raw_areas:
        raise ValueError("validation_street_backgrounds.json must contain a non-empty list of footprints/panels.")

    # Normalize into one panel per (area_id, force_id, category)
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}

    top_months = doc.get("window_months") if isinstance(doc.get("window_months"), list) else []

    for idx, area in enumerate(raw_areas):
        area_id = str(area.get("id") or area.get("area_id") or area.get("footprint_id") or area.get("panel_id") or f"area_{idx+1}")
        force_id = str(area.get("force_id") or area.get("force") or area.get("police_uk_id") or area_id).lower().replace(" ", "_")
        area_label = str(area.get("label") or area.get("name") or area.get("area_label") or area_id)
        area_months = area.get("months") if isinstance(area.get("months"), list) else top_months
        default_cat = area.get("category")
        streets_dict = area.get("streets") if isinstance(area.get("streets"), dict) else {}

        # Handle compact list-of-lists [month, category, street_id] or dict-of-fields records
        incidents_raw: list[dict[str, Any]] = []
        if isinstance(area.get("incidents"), list):
            for r_i, item in enumerate(area["incidents"]):
                if isinstance(item, dict):
                    incidents_raw.append(item)
                elif isinstance(item, list) and len(item) >= 3:
                    st_id = item[2]
                    st_meta = streets_dict.get(str(st_id), {}) if streets_dict else {}
                    incidents_raw.append(
                        {
                            "incident_id": f"{area_id}_{r_i}",
                            "month": item[0],
                            "category": item[1],
                            "site_id": st_id,
                            "lat": st_meta.get("lat") if isinstance(st_meta, dict) else None,
                            "lng": st_meta.get("lng") if isinstance(st_meta, dict) else None,
                        }
                    )
        elif isinstance(area.get("records"), list):
            incidents_raw = area["records"]
        elif isinstance(area.get("rows"), list):
            m_list = area.get("months") or []
            c_list = area.get("categories") or ([default_cat] if default_cat else [])
            s_list = area.get("streets") or area.get("sites") or []
            for r_i, row in enumerate(area["rows"]):
                if isinstance(row, dict):
                    incidents_raw.append(row)
                elif isinstance(row, list):
                    # Support [month_idx, cat_idx, street_idx] or [month_idx, street_idx, count] or [month, cat, street_id, lat, lng]
                    if len(row) == 5 and isinstance(row[0], str):
                        incidents_raw.append(
                            {
                                "incident_id": f"{area_id}_{r_i}",
                                "month": row[0],
                                "category": row[1],
                                "site_id": row[2],
                                "lat": row[3],
                                "lng": row[4],
                            }
                        )
                    elif len(row) >= 3 and isinstance(row[0], int) and m_list:
                        m_str = m_list[row[0]]
                        if c_list and len(row) == 3 and not s_list:
                            # [month_idx, cat_idx, street_id]
                            incidents_raw.append({"incident_id": f"{area_id}_{r_i}", "month": m_str, "category": c_list[row[1]], "site_id": row[2]})
                        elif s_list and len(row) >= 3:
                            cat_str = c_list[row[1]] if (len(row) >= 3 and c_list and len(c_list) > 1 and isinstance(row[1], int) and row[1] < len(c_list)) else (default_cat or c_list[0])
                            st_idx = row[2] if len(c_list) > 1 else row[1]
                            st_info = s_list[st_idx]
                            if isinstance(st_info, dict):
                                st_id, lat, lng = st_info.get("street_id", st_info.get("id", st_idx + 1)), st_info.get("lat"), st_info.get("lng")
                            elif isinstance(st_info, list):
                                st_id = st_info[0]
                                lat = st_info[1] if len(st_info) > 1 else None
                                lng = st_info[2] if len(st_info) > 2 else None
                            else:
                                st_id, lat, lng = st_info, None, None
                            cnt = row[3] if len(row) >= 4 and len(c_list) > 1 else (row[2] if len(c_list) == 1 else 1)
                            for c_k in range(int(cnt)):
                                incidents_raw.append(
                                    {
                                        "incident_id": f"{area_id}_{r_i}_{c_k}",
                                        "month": m_str,
                                        "category": cat_str,
                                        "site_id": st_id,
                                        "lat": lat,
                                        "lng": lng,
                                    }
                                )
        elif isinstance(area.get("counts"), list):
            # Compact aggregated counts: [{month, category, street_id, lat, lng, count}]
            for r_i, item in enumerate(area["counts"]):
                cnt = int(item.get("count", 1))
                for c_k in range(cnt):
                    incidents_raw.append(
                        {
                            "incident_id": f"{area_id}_{r_i}_{c_k}",
                            "month": item["month"],
                            "category": item.get("category", default_cat),
                            "site_id": item.get("street_id", item.get("site_id")),
                            "lat": item.get("lat"),
                            "lng": item.get("lng"),
                        }
                    )

        for r_i, inc in enumerate(incidents_raw):
            m = inc.get("month")
            cat = inc.get("category") or default_cat
            site = inc.get("site_id")
            if site is None:
                site = inc.get("street_id")
            if site is None and isinstance(inc.get("location"), dict):
                site = (inc["location"].get("street") or {}).get("id")
            if not m or not cat or site is None:
                continue
            lat = inc.get("lat")
            lng = inc.get("lng")
            cnt = int(inc.get("count", 1))
            key = (area_id, force_id, str(cat))
            if key not in grouped:
                grouped[key] = {
                    "panel_id": f"{force_id}__{area_id}__{cat}",
                    "area_id": area_id,
                    "area_label": area_label,
                    "force_id": force_id,
                    "category": str(cat),
                    "declared_months": list(area_months) if isinstance(area_months, list) else [],
                    "incidents": [],
                    "street_coords": {},
                }
            panel = grouped[key]
            if lat is not None and lng is not None and site not in panel["street_coords"]:
                panel["street_coords"][site] = (float(lat), float(lng))
            for c_k in range(cnt):
                iid = str(inc.get("incident_id") or inc.get("id") or f"{area_id}_{cat}_{r_i}_{c_k}")
                if cnt > 1:
                    iid = f"{iid}_{c_k}"
                panel["incidents"].append(
                    {
                        "incident_id": iid,
                        "site_id": site,
                        "month": str(m),
                        "category": str(cat),
                        "series_id": "",
                        "confirmation_status": "unresolved",
                        "force_id": force_id,
                    }
                )

    panels: list[dict[str, Any]] = []
    for key in sorted(grouped.keys()):
        p = grouped[key]
        obs_months = {r["month"] for r in p["incidents"]}
        all_months = sorted(set(p["declared_months"]) | obs_months)
        p["months"] = all_months
        del p["declared_months"]
        panels.append(p)

    return panels, meta


def _partition_months(months: list[str], window_size: int) -> list[list[str]]:
    """Non-overlapping contiguous month blocks of exact length window_size."""
    blocks = []
    for start in range(0, len(months) - window_size + 1, window_size):
        blocks.append(months[start : start + window_size])
    return blocks


def _permute_months_exchangeable(
    incidents: list[dict[str, Any]], rng: random.Random
) -> list[dict[str, Any]]:
    """Permute month labels across incidents preserving exact site and month margins."""
    months = [inc["month"] for inc in incidents]
    rng.shuffle(months)
    return [{**inc, "month": m} for inc, m in zip(incidents, months)]


def _permute_months_block(
    incidents: list[dict[str, Any]], months_list: list[str], rng: random.Random, block_len: int = 2
) -> list[dict[str, Any]]:
    """Block-permuted null: permute 2-month blocks across sites independently to test short autocorrelation."""
    m_to_idx = {m: i for i, m in enumerate(months_list)}
    n_m = len(months_list)
    blocks = [list(range(i, min(n_m, i + block_len))) for i in range(0, n_m, block_len)]
    by_site: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for inc in incidents:
        by_site[inc["site_id"]].append(inc)
    out: list[dict[str, Any]] = []
    for site_key in sorted(by_site.keys(), key=str):
        perm_blocks = list(blocks)
        rng.shuffle(perm_blocks)
        flat_map: dict[int, int] = {}
        new_order = [mi for blk in perm_blocks for mi in blk]
        for old_i, new_i in enumerate(new_order):
            flat_map[old_i] = new_i
        for inc in by_site[site_key]:
            old_i = m_to_idx[inc["month"]]
            out.append({**inc, "month": months_list[flat_map[old_i]]})
    return out


def _derive_seed(base_seed: int, label: str) -> int:
    digest = hashlib.sha256(f"{base_seed}|{label}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _null_block_worker(task: tuple[Any, ...]) -> dict[str, Any]:
    panel_id, force_id, area_label, category, win_len, blk, w_inc, draws, null_replicates, task_seed = task
    rng = random.Random(task_seed)
    res = vps.recurrence_screen(w_inc, blk, draws=draws)
    if not res["ok"]:
        return {
            "panel_id": panel_id,
            "force_id": force_id,
            "area_label": area_label,
            "category": category,
            "win_len": win_len,
            "ok": False,
        }

    same_f = bool(res["tests"][0]["flagged"])
    adj_f = bool(res["tests"][1]["flagged"])
    any_f = same_f or adj_f
    exch_tested = exch_flagged = 0
    for _ in range(null_replicates):
        perm_inc = _permute_months_exchangeable(w_inc, rng)
        n_res = vps.recurrence_screen(perm_inc, blk, draws=draws)
        if n_res["ok"]:
            exch_tested += 1
            if n_res["tests"][0]["flagged"] or n_res["tests"][1]["flagged"]:
                exch_flagged += 1

    block_tested = block_flagged = 0
    for _ in range(max(2, null_replicates // 2)):
        b_inc = _permute_months_block(w_inc, blk, rng, block_len=2)
        b_res = vps.recurrence_screen(b_inc, blk, draws=draws)
        if b_res["ok"]:
            block_tested += 1
            if b_res["tests"][0]["flagged"] or b_res["tests"][1]["flagged"]:
                block_flagged += 1

    return {
        "panel_id": panel_id,
        "force_id": force_id,
        "area_label": area_label,
        "category": category,
        "win_len": win_len,
        "ok": True,
        "same_flagged": same_f,
        "adj_flagged": adj_f,
        "any_flagged": any_f,
        "has_public_window": bool(res["windows"]),
        "same_ratio": res["tests"][0]["ratio"],
        "exch_tested": exch_tested,
        "exch_flagged": exch_flagged,
        "block_tested": block_tested,
        "block_flagged": block_flagged,
    }


def _injection_trial_worker(task: tuple[Any, ...]) -> dict[str, Any] | None:
    (
        panel_stub,
        base_inc,
        blk,
        sz,
        cfg_name,
        n_sites,
        span_m,
        rep_rate,
        sid,
        draws,
        task_seed,
    ) = task
    rng = random.Random(task_seed)
    inj_inc, inj_meta = _inject_whole_series(
        base_inc,
        blk,
        panel_stub,
        nominal_size=sz,
        series_id=sid,
        n_sites=n_sites,
        span_months=span_m,
        reporting_rate=rep_rate,
        rng=rng,
    )
    ev = _evaluate_single_trial_budgets(inj_inc, blk, sid, draws=draws)
    if ev is None:
        return None
    ev["force_id"] = panel_stub["force_id"]
    ev["panel_id"] = panel_stub["panel_id"]
    ev["category"] = panel_stub["category"]
    ev["temporal_block"] = f"{blk[0]}..{blk[-1]}"
    ev["nominal_size"] = sz
    ev["observed_size"] = inj_meta["observed_size"]
    ev["scenario"] = cfg_name
    return ev


def run_null_calibration_audit(
    panels: list[dict[str, Any]],
    *,
    draws: int = 999,
    null_replicates: int = 5,
    seed: int = DEFAULT_SEED,
    workers: int = 1,
) -> dict[str, Any]:
    """Section A: Measure empirical Type I error on real un-injected windows vs permuted nulls."""
    tasks: list[tuple[Any, ...]] = []
    for win_len in (6, 12):
        for panel in panels:
            blocks = _partition_months(panel["months"], win_len)
            inc_by_m: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for inc in panel["incidents"]:
                inc_by_m[inc["month"]].append(inc)
            for b_idx, blk in enumerate(blocks):
                w_inc = [inc for m in blk for inc in inc_by_m[m]]
                t_seed = _derive_seed(seed, f"null|{win_len}|{panel['panel_id']}|{b_idx}")
                tasks.append(
                    (
                        panel["panel_id"],
                        panel["force_id"],
                        panel["area_label"],
                        panel["category"],
                        win_len,
                        blk,
                        w_inc,
                        draws,
                        null_replicates,
                        t_seed,
                    )
                )

    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            raw_outputs = list(ex.map(_null_block_worker, tasks))
    else:
        raw_outputs = [_null_block_worker(t) for t in tasks]

    window_results: dict[str, Any] = {}
    for win_len in (6, 12):
        w_outs = [o for o in raw_outputs if o["win_len"] == win_len]
        real_tested = real_flagged_any = real_flagged_same = real_flagged_adj = real_public_win_flagged = 0
        real_same_ratios: list[float] = []
        exch_tested = exch_flagged_any = block_tested = block_flagged_any = 0
        by_panel_acc: dict[str, dict[str, Any]] = {}
        for p in panels:
            by_panel_acc[p["panel_id"]] = {
                "panel_id": p["panel_id"],
                "force_id": p["force_id"],
                "area_label": p["area_label"],
                "category": p["category"],
                "windows_tested": 0,
                "real_uninjected_flagged": 0,
                "ratios": [],
            }

        for o in w_outs:
            if not o["ok"]:
                continue
            real_tested += 1
            acc = by_panel_acc[o["panel_id"]]
            acc["windows_tested"] += 1
            if o["same_flagged"]:
                real_flagged_same += 1
            if o["adj_flagged"]:
                real_flagged_adj += 1
            if o["any_flagged"]:
                real_flagged_any += 1
                acc["real_uninjected_flagged"] += 1
                if o["has_public_window"]:
                    real_public_win_flagged += 1
            if o["same_ratio"] is not None:
                real_same_ratios.append(o["same_ratio"])
                acc["ratios"].append(o["same_ratio"])
            exch_tested += o["exch_tested"]
            exch_flagged_any += o["exch_flagged"]
            block_tested += o["block_tested"]
            block_flagged_any += o["block_flagged"]

        per_panel_summary = []
        for p in panels:
            acc = by_panel_acc[p["panel_id"]]
            wt = acc["windows_tested"]
            per_panel_summary.append(
                {
                    "panel_id": acc["panel_id"],
                    "force_id": acc["force_id"],
                    "area_label": acc["area_label"],
                    "category": acc["category"],
                    "windows_tested": wt,
                    "real_uninjected_flagged": acc["real_uninjected_flagged"],
                    "real_uninjected_rate": (acc["real_uninjected_flagged"] / wt) if wt > 0 else None,
                    "mean_same_month_ratio": (sum(acc["ratios"]) / len(acc["ratios"])) if acc["ratios"] else None,
                }
            )

        real_wilson = rl.wilson_interval(real_flagged_any, real_tested)
        exch_wilson = rl.wilson_interval(exch_flagged_any, exch_tested)
        block_wilson = rl.wilson_interval(block_flagged_any, block_tested)
        real_rate = real_wilson["rate"]
        inflation_vs_nominal = (real_rate / 0.05) if real_rate is not None else None

        window_results[f"{win_len}m"] = {
            "window_months": win_len,
            "nominal_alpha": 0.05,
            "real_uninjected": {
                "windows_tested": real_tested,
                "flagged_any_holm": real_flagged_any,
                "flagged_same": real_flagged_same,
                "flagged_adjacent": real_flagged_adj,
                "flagged_with_public_display_window": real_public_win_flagged,
                "positive_rate": real_rate,
                "wilson_95ci": [real_wilson["low"], real_wilson["high"]],
                "inflation_factor_vs_0_05": inflation_vs_nominal,
                "mean_same_month_ratio": (sum(real_same_ratios) / len(real_same_ratios)) if real_same_ratios else None,
            },
            "exchangeable_month_null": {
                "replicates_tested": exch_tested,
                "flagged_any_holm": exch_flagged_any,
                "empirical_type1_error": exch_wilson["rate"],
                "wilson_95ci": [exch_wilson["low"], exch_wilson["high"]],
                "well_calibrated_le_0_075": bool(exch_wilson["rate"] is not None and exch_wilson["rate"] <= 0.075),
            },
            "block_permuted_null_2m": {
                "replicates_tested": block_tested,
                "flagged_any_holm": block_flagged_any,
                "empirical_positive_rate": block_wilson["rate"],
                "wilson_95ci": [block_wilson["low"], block_wilson["high"]],
            },
            "by_panel": per_panel_summary,
        }

    return {
        "description": "Compare observed flag rates in unlabelled urban windows with shuffled months and two-month blocks. Holm adjustment covers the two timing tests in each window.",
        "interpretation": "Exchangeable simulations provide a calibration check only. Observed flags can reflect reporting batches, repeat victims, changes in activity or genuine series. Unlabelled windows do not establish a false-positive rate.",
        "horizons": window_results,
    }


def _select_nearby_snapped_sites(
    panel: dict[str, Any],
    block_incidents: list[dict[str, Any]],
    n_sites: int,
    rng: random.Random,
) -> list[Any]:
    """Choose an anchor from the lowest 85% by volume, then neighbours of any volume."""
    site_counts: dict[Any, int] = defaultdict(int)
    for inc in block_incidents:
        site_counts[inc["site_id"]] += 1
    all_sites = sorted(site_counts.keys(), key=lambda s: (site_counts[s], str(s)))
    if not all_sites:
        return []
    # Pick anchor from non-top-15% volume streets (typical residential/local series target)
    cutoff = max(1, int(len(all_sites) * 0.85))
    eligible_anchors = all_sites[:cutoff]
    anchor = rng.choice(eligible_anchors)
    if n_sites <= 1 or len(all_sites) == 1:
        return [anchor]

    coords = panel.get("street_coords", {})
    if anchor in coords:
        a_lat, a_lng = coords[anchor]
        dists = []
        for s in all_sites:
            if s == anchor or s not in coords:
                continue
            d = haversine_m(a_lat, a_lng, coords[s][0], coords[s][1])
            dists.append((d, str(s), s))
        dists.sort()
        # Prefer snapped street points within 450m corridor; fallback to closest available
        near = [s for d, _, s in dists if d <= 450.0][: n_sites - 1]
        if len(near) < n_sites - 1:
            near = [s for _, _, s in dists[: n_sites - 1]]
        return [anchor] + near

    # Fallback when coordinates unavailable: choose distinct nearby index sites
    others = [s for s in eligible_anchors if s != anchor]
    k = min(n_sites - 1, len(others))
    return [anchor] + (rng.sample(others, k) if k > 0 else [])


def _inject_whole_series(
    block_incidents: list[dict[str, Any]],
    block_months: list[str],
    panel: dict[str, Any],
    *,
    nominal_size: int,
    series_id: str,
    n_sites: int,
    span_months: int,
    reporting_rate: float,
    rng: random.Random,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Inject one intact linked series across 1-3 nearby real snapped street points and 1-3 consecutive months."""
    target_sites = _select_nearby_snapped_sites(panel, block_incidents, n_sites, rng)
    # Apply realistic reporting/snapping survival (ensure at least 2 observed incidents so a linked pair exists)
    if reporting_rate >= 1.0:
        obs_size = nominal_size
    else:
        obs_size = sum(1 for _ in range(nominal_size) if rng.random() < reporting_rate)
        obs_size = max(2, obs_size)

    span = min(span_months, len(block_months))
    start_idx = rng.randrange(0, len(block_months) - span + 1)
    active_months = block_months[start_idx : start_idx + span]

    # Concentrate weight slightly on anchor street (reflecting Police.uk nearest-point snapping)
    if len(target_sites) == 1:
        site_weights = [1.0]
    elif len(target_sites) == 2:
        site_weights = [0.65, 0.35]
    else:
        site_weights = [0.55, 0.28, 0.17][: len(target_sites)]

    injected_rows: list[dict[str, Any]] = []
    for i in range(obs_size):
        # Cumulative weight draw
        u = rng.random() * sum(site_weights)
        acc = 0.0
        chosen_site = target_sites[0]
        for st, wt in zip(target_sites, site_weights):
            acc += wt
            if u <= acc:
                chosen_site = st
                break
        chosen_month = rng.choice(active_months)
        injected_rows.append(
            {
                "incident_id": f"INJ-{series_id}-{i+1:02d}",
                "site_id": chosen_site,
                "month": chosen_month,
                "category": panel["category"],
                "series_id": series_id,
                "confirmation_status": "confirmed",
                "force_id": panel["force_id"],
            }
        )

    meta = {
        "series_id": series_id,
        "nominal_size": nominal_size,
        "observed_size": obs_size,
        "n_target_sites": len(target_sites),
        "span_months": span,
        "active_months": active_months,
    }
    return list(block_incidents) + injected_rows, meta


def _evaluate_single_trial_budgets(
    incidents: list[dict[str, Any]],
    block_months: list[str],
    series_id: str,
    *,
    draws: int = 999,
    min_series_incidents: int = 2,
) -> dict[str, Any] | None:
    """Run exact recurrence_screen + Busy-Location + Exact Hypergeometric Random on one held-out trial."""
    scr = vps.recurrence_screen(incidents, block_months, draws=draws)
    if not scr["ok"] or not scr["site_windows"]:
        return None

    same_flagged = bool(scr["tests"][0]["flagged"])
    adj_flagged = bool(scr["tests"][1]["flagged"])
    any_holm_flagged = same_flagged or adj_flagged

    # Map incidents by (site_id, month) and by month
    inc_by_sm: dict[tuple[Any, str], int] = defaultdict(int)
    inc_by_m: dict[str, int] = defaultdict(int)
    for inc in incidents:
        if inc["series_id"] == series_id:
            inc_by_sm[(inc["site_id"], inc["month"])] += 1
            inc_by_m[inc["month"]] += 1

    # Check whether Astra's public display window (sites >= 3) captured the series
    public_display_recovered = False
    for pw in scr["windows"]:
        hit_cnt = inc_by_m[pw["from"]] if pw["from"] == pw["to"] else (inc_by_m[pw["from"]] + inc_by_m[pw["to"]])
        if hit_cnt >= min_series_incidents:
            public_display_recovered = True
            break

    # Build site-window candidate pool (exact offline triage unit)
    candidates: list[dict[str, Any]] = []
    for sw in scr["site_windows"]:
        if sw["from"] == sw["to"]:
            s_hits = inc_by_sm[(sw["site_id"], sw["from"])]
            t_flag = same_flagged
        else:
            s_hits = inc_by_sm[(sw["site_id"], sw["from"])] + inc_by_sm[(sw["site_id"], sw["to"])]
            t_flag = adj_flagged
        is_pos = 1 if s_hits >= min_series_incidents else 0
        candidates.append(
            {
                "key": f"{sw['site_id']}|{sw['from']}|{sw['to']}",
                "recurrence_score": sw["excess"],
                "pairs": sw["pairs"],
                "screen_flagged": bool(t_flag and sw["excess"] > 1e-8 and sw["pairs"] > 0),
                "busy_primary": sw["site_total_reports"],
                "busy_secondary": sw["window_reports"],
                "is_pos": is_pos,
            }
        )

    n_cand = len(candidates)
    n_pos_win = sum(c["is_pos"] for c in candidates)
    if n_pos_win == 0:
        # Series was too diluted across sites/months to put >=2 reports in any single site-window!
        # Still record honestly as a structural miss (0 recoverable site-windows due to snap-point dilution).
        pass

    rec_ranked = sorted(
        candidates,
        key=lambda c: (1 if c["screen_flagged"] else 0, c["recurrence_score"], c["pairs"], c["key"]),
        reverse=True,
    )
    busy_ranked = sorted(
        candidates,
        key=lambda c: (c["busy_primary"], c["busy_secondary"], c["key"]),
        reverse=True,
    )

    # Legacy auprc keys store a fractional-tie proxy. See docs/RETROSPECTIVE_VALIDATION.md.
    rec_auprc = vps.compute_auprc([float(c["recurrence_score"]) for c in rec_ranked], [c["is_pos"] for c in rec_ranked])
    busy_auprc = vps.compute_auprc([float(c["busy_primary"]) for c in busy_ranked], [c["is_pos"] for c in busy_ranked])
    rand_auprc = n_pos_win / n_cand

    holm_flagged_list = [c for c in rec_ranked if c["screen_flagged"]]
    # Cap Holm-flagged review queue to top-5 positive-excess site windows per flagged period
    # (matching Astra's max-5 display budget in site/recurrence.js!) so Holm budget stays operationally realistic.
    holm_selected = holm_flagged_list[:5]

    budget_specs = {
        "top_1": (rec_ranked[:1], busy_ranked[:1], 1),
        "top_3": (rec_ranked[:3], busy_ranked[:3], 3),
        "top_5": (rec_ranked[:5], busy_ranked[:5], 5),
        "holm_p05": (holm_selected, busy_ranked[: len(holm_selected)], len(holm_selected)),
    }

    per_budget: dict[str, Any] = {}
    for bname, (r_sel, b_sel, k_val) in budget_specs.items():
        r_tp = sum(c["is_pos"] for c in r_sel)
        r_fp = len(r_sel) - r_tp
        r_hit_series = 1 if r_tp > 0 else 0

        b_tp = sum(c["is_pos"] for c in b_sel)
        b_fp = len(b_sel) - b_tp
        b_hit_series = 1 if b_tp > 0 else 0

        # Exact hypergeometric probability of hitting >=1 positive window in K random draws
        if k_val == 0 or n_pos_win == 0:
            rand_hit_prob = 0.0
            rand_exp_tp = 0.0
        elif n_cand - n_pos_win < k_val:
            rand_hit_prob = 1.0
            rand_exp_tp = k_val * (n_pos_win / n_cand)
        else:
            rand_hit_prob = 1.0 - (math.comb(n_cand - n_pos_win, k_val) / math.comb(n_cand, k_val))
            rand_exp_tp = k_val * (n_pos_win / n_cand)

        per_budget[bname] = {
            "k": k_val,
            "rec_hit_series": r_hit_series,
            "rec_tp_windows": r_tp,
            "rec_fp_windows": r_fp,
            "busy_hit_series": b_hit_series,
            "busy_tp_windows": b_tp,
            "busy_fp_windows": b_fp,
            "rand_hit_prob": rand_hit_prob,
            "rand_exp_tp_windows": rand_exp_tp,
        }

    return {
        "total_candidates": n_cand,
        "positive_windows": n_pos_win,
        "series_recoverable_in_site_window": n_pos_win > 0,
        "holm_any_flagged": any_holm_flagged,
        "holm_same_flagged": same_flagged,
        "holm_adj_flagged": adj_flagged,
        "public_display_recovered": public_display_recovered,
        "rec_auprc": rec_auprc,
        "busy_auprc": busy_auprc,
        "rand_auprc": rand_auprc,
        "budgets": per_budget,
    }


def _aggregate_trials(
    trials: list[dict[str, Any]], minutes_per_window: float = 45.0
) -> dict[str, Any]:
    """Aggregate metrics, lifts, analyst minutes and decision-curve net benefit across trials."""
    n_trials = len(trials)
    if n_trials == 0:
        return {"n_trials": 0}

    total_windows_all = sum(t["total_candidates"] for t in trials)
    total_pos_windows_all = sum(t["positive_windows"] for t in trials)
    recoverable_count = sum(1 for t in trials if t["series_recoverable_in_site_window"])
    holm_flagged_trials = sum(1 for t in trials if t["holm_any_flagged"])
    pub_disp_hits = sum(1 for t in trials if t["public_display_recovered"])

    rec_auprcs = [t["rec_auprc"] for t in trials if t["rec_auprc"] is not None]
    busy_auprcs = [t["busy_auprc"] for t in trials if t["busy_auprc"] is not None]
    rand_auprcs = [t["rand_auprc"] for t in trials if t["positive_windows"] > 0]

    mean_rec_auprc = (sum(rec_auprcs) / len(rec_auprcs)) if rec_auprcs else None
    mean_busy_auprc = (sum(busy_auprcs) / len(busy_auprcs)) if busy_auprcs else None
    mean_rand_auprc = (sum(rand_auprcs) / len(rand_auprcs)) if rand_auprcs else None

    def safe_ratio(a: float | None, b: float | None) -> float | None:
        return (a / b) if (a is not None and b is not None and b > 0) else None

    budgets_out: dict[str, Any] = {}
    for bname in BUDGET_LABELS:
        k_tot = sum(t["budgets"][bname]["k"] for t in trials)
        r_hits = sum(t["budgets"][bname]["rec_hit_series"] for t in trials)
        r_tp = sum(t["budgets"][bname]["rec_tp_windows"] for t in trials)
        r_fp = sum(t["budgets"][bname]["rec_fp_windows"] for t in trials)

        b_hits = sum(t["budgets"][bname]["busy_hit_series"] for t in trials)
        b_tp = sum(t["budgets"][bname]["busy_tp_windows"] for t in trials)
        b_fp = sum(t["budgets"][bname]["busy_fp_windows"] for t in trials)

        rnd_hits = sum(t["budgets"][bname]["rand_hit_prob"] for t in trials)
        rnd_tp = sum(t["budgets"][bname]["rand_exp_tp_windows"] for t in trials)

        r_recall = r_hits / n_trials
        b_recall = b_hits / n_trials
        rnd_recall = rnd_hits / n_trials

        r_prec = (r_tp / k_tot) if k_tot > 0 else None
        b_prec = (b_tp / k_tot) if k_tot > 0 else None
        rnd_prec = (rnd_tp / k_tot) if k_tot > 0 else None

        tot_mins = k_tot * minutes_per_window
        r_mins_series = (tot_mins / r_hits) if r_hits > 0 else None
        b_mins_series = (tot_mins / b_hits) if b_hits > 0 else None
        rnd_mins_series = (tot_mins / rnd_hits) if rnd_hits > 0 else None

        # Vickers-Elkin Decision-Curve Net Benefit across all candidate windows in the benchmark
        dca = rl.decision_curve(
            total_windows=float(total_windows_all),
            strategies=[
                {"id": "recurrence_screen", "label": "Recurrence Screen", "tp": float(r_tp), "fp": float(r_fp), "unresolved": 0.0},
                {"id": "busy_baseline", "label": "Busy-Location Baseline", "tp": float(b_tp), "fp": float(b_fp), "unresolved": 0.0},
            ],
            minutes_per_window=minutes_per_window,
            prevalence=total_pos_windows_all / total_windows_all,
        )

        # Breakeven frontier at operating threshold p_t = 0.20
        neg_all = total_windows_all - total_pos_windows_all
        breakeven = None
        if total_pos_windows_all > 0 and neg_all > 0:
            breakeven = rl.breakeven_false_lead_tolerance(
                sensitivity=r_tp / total_pos_windows_all,
                fpr=r_fp / neg_all,
                threshold=0.20,
                minutes_per_window=minutes_per_window,
            )

        budgets_out[bname] = {
            "total_windows_reviewed": k_tot,
            "mean_windows_reviewed_per_trial": k_tot / n_trials,
            "recurrence_screen": {
                "confirmed_series_recovered": r_hits,
                "missed_series": n_trials - r_hits,
                "series_recall": r_recall,
                "corroborated_windows": r_tp,
                "false_leads": r_fp,
                "precision": r_prec,
                "false_lead_rate": (1.0 - r_prec) if r_prec is not None else None,
                "minutes_per_corroborated_series": r_mins_series,
                "minutes_per_corroborated_window": (tot_mins / r_tp) if r_tp > 0 else None,
            },
            "busy_location_baseline": {
                "confirmed_series_recovered": b_hits,
                "missed_series": n_trials - b_hits,
                "series_recall": b_recall,
                "corroborated_windows": b_tp,
                "false_leads": b_fp,
                "precision": b_prec,
                "false_lead_rate": (1.0 - b_prec) if b_prec is not None else None,
                "minutes_per_corroborated_series": b_mins_series,
                "minutes_per_corroborated_window": (tot_mins / b_tp) if b_tp > 0 else None,
            },
            "random_baseline": {
                "expected_confirmed_series_recovered": rnd_hits,
                "expected_missed_series": n_trials - rnd_hits,
                "expected_series_recall": rnd_recall,
                "expected_corroborated_windows": rnd_tp,
                "expected_precision": rnd_prec,
                "expected_minutes_per_corroborated_series": rnd_mins_series,
            },
            "lifts": {
                "recall_lift_vs_busy": safe_ratio(r_recall, b_recall),
                "precision_lift_vs_busy": safe_ratio(r_prec, b_prec),
                "recall_lift_vs_random": safe_ratio(r_recall, rnd_recall),
                "precision_lift_vs_random": safe_ratio(r_prec, rnd_prec),
            },
            "decision_curve_summary": {
                "windows_per_100h": dca["windowsPer100Hours"],
                "cohort_window_prevalence": total_pos_windows_all / total_windows_all,
                "thresholds": dca["thresholds"],
                "recurrence_nb_per_100h": dca["curves"]["recurrence_screen"]["netBenefitPer100h"],
                "busy_nb_per_100h": dca["curves"]["busy_baseline"]["netBenefitPer100h"],
                "review_all_nb_per_100h": dca["curves"]["review_all"]["netBenefitPer100h"],
                "review_none_nb_per_100h": dca["curves"]["review_none"]["netBenefitPer100h"],
                "strategy_summary": dca["summary"],
            },
            "breakeven_p20": {
                "has_discriminative_skill": breakeven["hasDiscriminativeSkill"],
                "likelihood_ratio_pos": breakeven["likelihoodRatioPos"],
                "min_base_rate_beats_none": breakeven["minBaseRateBeatsNone"],
                "max_base_rate_beats_all": breakeven["maxBaseRateBeatsAll"],
                "operating_base_rate_band": breakeven["operatingBaseRateBand"],
            }
            if breakeven
            else None,
        }

    return {
        "n_trials": n_trials,
        "total_candidate_windows": total_windows_all,
        "positive_candidate_windows": total_pos_windows_all,
        "series_recoverable_in_site_window": recoverable_count,
        "unrecoverable_due_to_snap_dilution": n_trials - recoverable_count,
        "holm_global_flag_rate": holm_flagged_trials / n_trials,
        "public_display_min3sites_recovery_rate": pub_disp_hits / n_trials,
        "mean_auprc": {
            "recurrence_screen": mean_rec_auprc,
            "busy_location_baseline": mean_busy_auprc,
            "random_baseline": mean_rand_auprc,
            "lift_vs_busy": safe_ratio(mean_rec_auprc, mean_busy_auprc),
            "lift_vs_random": safe_ratio(mean_rec_auprc, mean_rand_auprc),
        },
        "budgets": budgets_out,
    }


def run_injection_benchmark(
    panels: list[dict[str, Any]],
    *,
    draws: int = 999,
    minutes_per_window: float = 45.0,
    seed: int = DEFAULT_SEED,
    workers: int = 1,
) -> dict[str, Any]:
    """Sections B & C: Whole-series injection across held-out forces & temporal blocks."""
    tasks: list[tuple[Any, ...]] = []

    # Use non-overlapping 12-month temporal holdout blocks across every force-category panel
    for panel in panels:
        blocks = _partition_months(panel["months"], 12)
        if not blocks:
            blocks = [panel["months"]]
        inc_by_m: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for inc in panel["incidents"]:
            inc_by_m[inc["month"]].append(inc)
        panel_stub = {
            "panel_id": panel["panel_id"],
            "force_id": panel["force_id"],
            "category": panel["category"],
            "street_coords": panel["street_coords"],
        }

        for b_idx, blk in enumerate(blocks):
            base_inc = [inc for m in blk for inc in inc_by_m[m]]
            if len(base_inc) < 20:
                continue

            for sz in SERIES_SIZES:
                configs = [
                    ("compact_1site_100pct", 1, 1 if sz <= 6 else 2, 1.00),
                    ("diluted_2to3sites_80pct", 2 if sz <= 6 else 3, 2 if sz <= 6 else 3, 0.80),
                ]
                for cfg_name, n_sites, span_m, rep_rate in configs:
                    sid = f"S-{panel['force_id'][:4]}-{panel['category'][:4]}-B{b_idx+1}-N{sz}-{cfg_name[:3]}"
                    t_seed = _derive_seed(seed, f"inj|{panel['panel_id']}|{b_idx}|{sz}|{cfg_name}")
                    tasks.append(
                        (
                            panel_stub,
                            base_inc,
                            blk,
                            sz,
                            cfg_name,
                            n_sites,
                            span_m,
                            rep_rate,
                            sid,
                            draws,
                            t_seed,
                        )
                    )

    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            raw_trials = list(ex.map(_injection_trial_worker, tasks))
    else:
        raw_trials = [_injection_trial_worker(t) for t in tasks]

    all_trials: list[dict[str, Any]] = []
    by_size: dict[str, list[dict[str, Any]]] = {str(s): [] for s in SERIES_SIZES}
    by_force: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_spread: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in raw_trials:
        if ev is None:
            continue
        all_trials.append(ev)
        by_size[str(ev["nominal_size"])].append(ev)
        by_force[ev["force_id"]].append(ev)
        by_spread[ev["scenario"]].append(ev)

    return {
        "design": {
            "seed": seed,
            "permutations": draws,
            "minutes_per_window": minutes_per_window,
            "series_sizes": list(SERIES_SIZES),
            "scenarios": {
                "compact_1site_100pct": "One published point, one or two consecutive months, full simulated reporting.",
                "diluted_2to3sites_80pct": "Two or three points, preferring neighbours within 450 m and falling back to nearest available. Two or three months, 80% simulated reporting with a minimum of two observed reports.",
            },
            "whole_series_holdout_guarantee": "Each synthetic series lies in one force and 12-month block. Eight scenarios reuse each background. Initial anchors exclude the busiest 15% of points by background count, which can favour recurrence over the busy baseline.",
            "n_forces": len(by_force),
            "forces": sorted(by_force.keys()),
            "n_panels": len(panels),
            "total_trials": len(all_trials),
        },
        "overall": _aggregate_trials(all_trials, minutes_per_window=minutes_per_window),
        "by_scenario": {
            k: _aggregate_trials(v, minutes_per_window=minutes_per_window)
            for k, v in sorted(by_spread.items())
        },
        "by_series_size": {
            sz: _aggregate_trials(by_size[sz], minutes_per_window=minutes_per_window)
            for sz in [str(s) for s in SERIES_SIZES]
        },
        "by_force": {
            f: _aggregate_trials(v, minutes_per_window=minutes_per_window)
            for f, v in sorted(by_force.items())
        },
    }


def build_public_series_structural_check() -> dict[str, Any]:
    """Section D: Documented public-domain series benchmark and explicit structural limits."""
    return {
        "title": "Public-Domain Published Series Structural Benchmark & Police.uk Coarsening Limits",
        "parent_phase4_benchmark": {
            "finding": "In the parent Phase 4 retrospective audit of convicted residential burglary series, only 2 of 19 convicted series (10.5%) had a public police appeal issued prior to subsequent offences; 17 of 19 (89.5%) produced no pre-subsequent public appeal signal.",
            "convicted_series_audited": 19,
            "pre_subsequent_public_appeals": 2,
            "pre_subsequent_appeal_rate": round(2 / 19, 4),
            "operational_implication": (
                "Public appeals and court reports overwhelmingly appear post-arrest or post-conviction. "
                "Real-time or retrospective operational series linkage cannot rely on open press feeds "
                "or coarse Police.uk coordinates alone; authoritative validation requires police-held "
                "MO, exact timestamp, property and forensic fields inside an offline authorised environment."
            ),
        },
        "information_loss_matrix": [
            {
                "dimension": "Temporal resolution",
                "police_held_rms": "Exact occurrence window (date, start/end hour, weekday/weekend)",
                "public_police_uk": "Calendar month only (YYYY-MM)",
                "impact_on_recurrence_screen": "Destroys overnight spree sequencing and exact inter-event gaps; forces reliance on same-month and adjacent-month pair excess.",
            },
            {
                "dimension": "Spatial resolution",
                "police_held_rms": "Exact premise/UPRN coordinates and building type",
                "public_police_uk": "Snapped anonymous street-level map points",
                "impact_on_recurrence_screen": "Splits nearby targets across 2-3 snapped anchors (diluting pair counts quadratically) while pooling unrelated addresses at busy hubs onto one anchor.",
            },
            {
                "dimension": "Modus operandi & property",
                "police_held_rms": "Entry point, lock/window damage, items stolen, vehicle/CCTV/forensics",
                "public_police_uk": "14 broad offence categories only",
                "impact_on_recurrence_screen": "Cannot distinguish a serial offender from unrelated opportunistic offences; motivates offline feature review (stats/review_features.py).",
            },
            {
                "dimension": "Repeat victimisation vs serial offender",
                "police_held_rms": "Distinct victim/premise records and investigation case links",
                "public_police_uk": "Indistinguishable co-occurring rows at one snapped point",
                "impact_on_recurrence_screen": "A repeat victim or commercial retail store batch report generates the exact same same-month pair excess as a linked series.",
            },
            {
                "dimension": "Upload & recording integrity",
                "police_held_rms": "Direct RMS audit logs and force recording timestamps",
                "public_police_uk": "Monthly force uploads with known gaps (e.g. GMP blackout, BTP gaps) and occasional bulk batches",
                "impact_on_recurrence_screen": "Bulk recording batches inflate un-injected real-world positive rates above nominal 5%, directly quantified in Section A.",
            },
        ],
        "what_public_data_can_do": [
            "Compare simulated null calibration and observed flag rates on unlabelled city-centre reports.",
            "Compare rankings within the chosen injection scenarios. Legacy auprc fields use a fractional-tie proxy, with prevalence as the random reference.",
            "Provide offline tools for validation against independent labels in approved police environments.",
        ],
        "what_public_data_cannot_do": [
            "Establish operational case linkage between individual public Police.uk street reports.",
            "Estimate an individual offender's responsibility, custody impact or demographic risk.",
            "Replace retrospective validation against independently corroborated police-held linked series.",
        ],
    }


def run_benchmark(
    input_path: Path,
    *,
    draws: int = 999,
    null_replicates: int = 5,
    minutes_per_window: float = 45.0,
    seed: int = DEFAULT_SEED,
    workers: int = 1,
) -> dict[str, Any]:
    """Execute full deterministic Sections A-D validation benchmark."""
    panels, source_meta = load_street_backgrounds(input_path)
    section_a = run_null_calibration_audit(
        panels, draws=draws, null_replicates=null_replicates, seed=seed, workers=workers
    )
    section_b_c = run_injection_benchmark(
        panels, draws=draws, minutes_per_window=minutes_per_window, seed=seed, workers=workers
    )
    section_d = build_public_series_structural_check()

    return {
        "schema_version": "1.0.0",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": seed,
        "permutations": draws,
        "minutes_per_window": minutes_per_window,
        "source": source_meta,
        "panels_summary": [
            {
                "panel_id": p["panel_id"],
                "force_id": p["force_id"],
                "area_label": p["area_label"],
                "category": p["category"],
                "n_months": len(p["months"]),
                "month_range": [p["months"][0], p["months"][-1]] if p["months"] else [],
                "n_incidents": len(p["incidents"]),
                "n_distinct_sites": len({r["site_id"] for r in p["incidents"]}),
            }
            for p in panels
        ],
        "section_a_null_calibration": section_a,
        "section_bc_injection_and_baselines": section_b_c,
        "section_d_public_series_structural_check": section_d,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to validation_street_backgrounds.json")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output path for retrospective_validation_results.json")
    parser.add_argument("--draws", type=int, default=999, help="Permutation draws B (default: 999 matching site/recurrence.js)")
    parser.add_argument("--null-replicates", type=int, default=5, help="Exchangeable null replicates per window (default: 5)")
    parser.add_argument("--minutes-per-window", type=float, default=45.0, help="Analyst minutes per review window (default: 45)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Deterministic RNG seed (default: 20261227)")
    parser.add_argument(
        "--workers",
        type=int,
        default=min(8, os.cpu_count() or 1),
        help="Worker processes for deterministic parallel execution (default: min(8, cpu_count))",
    )
    args = parser.parse_args(argv)

    result = run_benchmark(
        args.input,
        draws=args.draws,
        null_replicates=args.null_replicates,
        minutes_per_window=args.minutes_per_window,
        seed=args.seed,
        workers=max(1, args.workers),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    a6 = result["section_a_null_calibration"]["horizons"]["6m"]
    a12 = result["section_a_null_calibration"]["horizons"]["12m"]
    ov = result["section_bc_injection_and_baselines"]["overall"]
    b5 = ov["budgets"]["top_5"]
    print(
        f"Wrote {args.output} ({len(result['panels_summary'])} panels, "
        f"{result['section_bc_injection_and_baselines']['design']['total_trials']} injection trials)."
    )
    print(
        f"Null calibration 6m: real_uninjected={a6['real_uninjected']['flagged_any_holm']}/{a6['real_uninjected']['windows_tested']} "
        f"({100*(a6['real_uninjected']['positive_rate'] or 0):.1f}%) vs exchangeable_null="
        f"{a6['exchangeable_month_null']['flagged_any_holm']}/{a6['exchangeable_month_null']['replicates_tested']} "
        f"({100*(a6['exchangeable_month_null']['empirical_type1_error'] or 0):.1f}%)"
    )
    print(
        f"Null calibration 12m: real_uninjected={a12['real_uninjected']['flagged_any_holm']}/{a12['real_uninjected']['windows_tested']} "
        f"({100*(a12['real_uninjected']['positive_rate'] or 0):.1f}%) vs exchangeable_null="
        f"{a12['exchangeable_month_null']['flagged_any_holm']}/{a12['exchangeable_month_null']['replicates_tested']} "
        f"({100*(a12['exchangeable_month_null']['empirical_type1_error'] or 0):.1f}%)"
    )
    print(
        f"Overall top-5 recall: Recurrence={100*b5['recurrence_screen']['series_recall']:.1f}% "
        f"vs Busy={100*b5['busy_location_baseline']['series_recall']:.1f}% "
        f"vs Random={100*b5['random_baseline']['expected_series_recall']:.1f}% | "
        f"AUPRC: Recurrence={ov['mean_auprc']['recurrence_screen']:.3f} vs Busy={ov['mean_auprc']['busy_location_baseline']:.3f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
