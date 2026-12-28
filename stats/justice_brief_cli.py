#!/usr/bin/env python3
"""Offline Force 360-degree Accountability Brief & Justice Bottlenecks CLI (v0.9.0).

Pure Python standard library only. Zero network calls. Reads bundled aggregate static
JSON bundles (site/data/dossiers_bundle.json, site/data/justice_bundle.json,
site/data/uk_town_centroids.json) directly from the repository or an extracted
Observatory Offline Police Analyst Kit.

Strictly preserves unit boundaries between Police-recorded offences, CPS prosecutions,
HMCTS Crown Court cases, HMPPS prison stocks, Home Office FNO returns, and sequential
non-additive POCA asset-recovery stages. Zero personal data.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = ROOT / "site" / "data"
KM_PER_MILE = 1.609344

COARSE_CORRIDOR_CAVEAT = (
    "Coarse published town centroids (~1 km 2dp precision) reflect general settlements only. "
    "The directory is incomplete. Shared schematic road labels cannot establish an incident location, a route "
    "or a common offender."
)


def _norm_key(text: str) -> str:
    cleaned = text.strip().lower().replace("\u2019", "'").replace("\u2018", "'")
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    return cleaned


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Required offline bundle not found: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_force_slug(query: str, dossiers_bundle: dict[str, Any]) -> str:
    """Resolve slug, official force name, or common alias to canonical dossier slug."""
    if not query or not query.strip() or len(query) > 80:
        raise ValueError("Provide a valid force slug or official force name (e.g. dorset, metropolitan, scotland).")
    dossiers = dossiers_bundle.get("dossiers", {})
    directory = dossiers_bundle.get("directory", [])
    q_norm = _norm_key(query)
    if q_norm in dossiers:
        return q_norm

    aliases = {
        "met": "metropolitan",
        "metropolitan-police": "metropolitan",
        "the-met": "metropolitan",
        "gmp": "greater-manchester",
        "city": "city-of-london",
        "london-city-of": "city-of-london",
        "city-of-london-police": "city-of-london",
        "police-scotland": "scotland",
        "psni": "northern-ireland",
        "police-service-of-northern-ireland": "northern-ireland",
        "british-transport-police": "btp",
    }
    if q_norm in aliases and aliases[q_norm] in dossiers:
        return aliases[q_norm]

    for row in directory:
        slug = row.get("slug", "")
        fname = _norm_key(str(row.get("force_name", "")))
        wdtk = _norm_key(str(row.get("wdtk_slug", "")))
        if q_norm in (slug, fname, wdtk):
            return slug

    # Prefix match if unambiguous
    matches = [
        row["slug"]
        for row in directory
        if row["slug"].startswith(q_norm) or _norm_key(str(row.get("force_name", ""))).startswith(q_norm)
    ]
    if len(matches) == 1:
        return matches[0]
    raise ValueError("Requested police force was not found in the 46-force register. Run --list to view valid slugs.")


def summarize_force_corridors(slug: str, centroids_doc: dict[str, Any]) -> dict[str, Any]:
    """Compute coarse town network and shared arterial UK road corridors for a police force."""
    towns_map = centroids_doc.get("towns", {})
    force_towns: list[dict[str, Any]] = []
    for t in towns_map.values():
        force = _norm_key(str(t.get("force", "")))
        mapped = {"police-scotland": "scotland", "police-service-of-northern-ireland": "northern-ireland",
                  "metropolitan-police": "metropolitan"}.get(force, force)
        if not t.get("proxy") and mapped == slug:
            force_towns.append(t)
    force_towns.sort(key=lambda x: str(x.get("name", "")))

    corridor_counts: Counter[str] = Counter()
    for t in force_towns:
        for code in t.get("corridors", []):
            corridor_counts[str(code)] += 1

    max_km = 0.0
    farthest_pair: list[str] | None = None
    for i in range(len(force_towns)):
        for j in range(i + 1, len(force_towns)):
            d = _haversine_km(
                float(force_towns[i]["lat"]),
                float(force_towns[i]["lng"]),
                float(force_towns[j]["lat"]),
                float(force_towns[j]["lng"]),
            )
            if d > max_km:
                max_km = d
                farthest_pair = [str(force_towns[i]["name"]), str(force_towns[j]["name"])]

    return {
        "force_slug": slug,
        "coarse_towns_count": len(force_towns),
        "sample_towns": [str(t["name"]) for t in force_towns[:12]],
        "bounding_diameter_km": round(max_km, 2) if len(force_towns) >= 2 else None,
        "bounding_diameter_miles": round(max_km / KM_PER_MILE, 2) if len(force_towns) >= 2 else None,
        "farthest_town_pair": farthest_pair,
        "arterial_corridors": [
            {"code": code, "towns_count": cnt}
            for code, cnt in corridor_counts.most_common(10)
        ],
        "precision": centroids_doc.get("precision", "2dp (~1 km coarse settlement centroid)"),
        "caveat": COARSE_CORRIDOR_CAVEAT,
    }


def _fmt_num(val: Any, digits: int = 2) -> str:
    if val is None or (isinstance(val, float) and not math.isfinite(val)):
        return "n/a"
    return f"{float(val):,.{digits}f}"


def _fmt_int(val: Any) -> str:
    if val is None:
        return "n/a"
    return f"{int(round(float(val))):,}"


def _fmt_pct(val: Any, digits: int = 2) -> str:
    if val is None or (isinstance(val, float) and not math.isfinite(val)):
        return "n/a"
    return f"{float(val):.{digits}f}%"


def render_force_list(dossiers_bundle: dict[str, Any]) -> str:
    directory = dossiers_bundle.get("directory", [])
    lines = [
        "# UK Crime & Justice Open Observatory — 46-Force Directory (v0.9.0)",
        "",
        f"> {dossiers_bundle.get('unit_separation_charter', '')}",
        "",
        "| Slug | Force | Jurisdiction | Data Grade | Vol Charge % | ONS Harm Charge % | ONS CSS FY24–25 | Quadrant |",
        "| --- | --- | --- | :---: | ---: | ---: | ---: | --- |",
    ]
    for d in directory:
        grade = (
            f"{d['transparency_grade']} ({d['transparency_score']:.1f})"
            if d.get("transparency_grade") and d.get("transparency_score") is not None
            else "Separate"
        )
        lines.append(
            f"| `{d['slug']}` | {d['force_name']} | {d['jurisdiction']} | {grade} | "
            f"{_fmt_pct(d.get('volume_charge_pct'), 2)} | {_fmt_pct(d.get('harm_weighted_charge_pct'), 2)} | "
            f"{_fmt_num(d.get('css_fy2024_25'), 2)} | {d.get('quadrant') or 'Separate system'} |"
        )
    lines.append("")
    lines.append(f"Total forces in register: **{len(directory)}** (43 E&W territorial + BTP + Police Scotland + PSNI).")
    return "\n".join(lines)


def render_force_brief(
    dossier: dict[str, Any],
    corridor_summary: dict[str, Any] | None = None,
) -> str:
    po = dossier.get("police_outcomes_ye_jun2026") or {}
    css = dossier.get("ons_crime_severity")
    cps = dossier.get("cps_prosecution")
    cc = dossier.get("crown_court_2026q3")
    poca = dossier.get("poca_aris_fy2025_26")
    tr = dossier.get("transparency")
    caveats = dossier.get("caveats") or []
    rec_foi = dossier.get("recommended_foi_campaigns") or []

    lines = [
        f"# Force 360° Accountability Brief: {dossier['force_name']} (`{dossier['slug']}`)",
        "",
        f"> {dossier.get('unit_boundary_warning', '')}",
        "",
        "## Executive Profile",
        f"- **Jurisdiction:** {dossier.get('jurisdiction')} | **ONS Code:** `{dossier.get('pfa_code') or 'n/a'}` | **WDTK Slug:** `{dossier.get('wdtk_slug') or 'n/a'}`",
        f"- **Mid-2025 Resident Population:** {_fmt_int(dossier.get('population_mid2025'))}"
        + (" *(per-resident rates suppressed)*" if dossier.get("suppress_per_capita_default") else ""),
    ]
    if tr:
        sc = tr.get("sub_components") or {}
        lines.append(
            f"- **Data Transparency & Integrity:** **Grade {tr.get('grade')} ({_fmt_num(tr.get('score_0_100'), 1)}/100)** "
            f"[Street 9yr: {_fmt_num(sc.get('street_9yr_30'), 1)}/30, Stop & Search 24m: {_fmt_num(sc.get('stop_search_24m_20'), 1)}/20, "
            f"HO QA: {_fmt_num(sc.get('ho_outcomes_qa_20'), 1)}/20, CSP Assignment: {_fmt_num(sc.get('csp_assignment_20'), 1)}/20, "
            f"Appeals Route: {_fmt_num(sc.get('appeal_discoverability_10'), 1)}/10]"
        )

    lines.extend(
        [
            "",
            "## Stage 1 — Police-Recorded Crime & ONS Harm-Weighted Outcomes",
            f"- **Statistical unit:** {po.get('unit') or 'Police-recorded offences'}",
            f"- **Recorded offences (YE Jun 2026):** {_fmt_int(po.get('recorded'))} (QA: `{po.get('qa_status', 'n/a')}`)",
            f"- **Volume Charge % vs ONS Harm-Weighted Charge %:** {_fmt_pct(po.get('volume_charge_pct'))} vs **{_fmt_pct(po.get('harm_weighted_charge_pct'))}** "
            f"(Vol − Harm gap: `{_fmt_num(po.get('volume_minus_harm_gap_pp'), 2)} pp`; EB Harm Charge: {_fmt_pct(po.get('eb_harm_weighted_charge_pct'))})",
            f"- **Harm-Weighted Attrition:** Victim Non-Support (`O14/16`) = **{_fmt_pct(po.get('harm_weighted_victim_attrition_pct'))}**, "
            f"No Suspect (`O18`) = **{_fmt_pct(po.get('harm_weighted_no_suspect_pct'))}**",
        ]
    )
    if css:
        lines.append(
            f"- **ONS Crime Severity Score (FY 2024–25):** **{_fmt_num(css.get('css_fy2024_25'), 2)}** "
            f"(National rank #{_fmt_int(css.get('css_national_rank'))}/43; 5-yr change: {_fmt_num(css.get('css_5yr_change_pct'), 1)}%)"
        )

    lines.extend(["", "## Stage 2 — Downstream Justice Pipeline (Strictly Unit-Separated)"])
    if cps:
        lines.append(
            f"- **CPS Prosecution (`{cps.get('cps_area')}` · {cps.get('unit')}):** "
            f"Referrals = {_fmt_int(cps.get('referrals'))}, Charging Rate = **{_fmt_pct(cps.get('charge_rate_pct'), 1)}**, "
            f"Conviction Rate = **{_fmt_pct(cps.get('conviction_rate_pct'), 1)}**, "
            f"Avg Days Referral→Charge = {_fmt_num(cps.get('avg_days_referral_to_charge'), 1)} d, "
            f"Area Live Crown Caseload = {_fmt_int(cps.get('area_live_crown_caseload'))}"
        )
    else:
        lines.append("- **CPS Prosecution:** Not applicable (separate devolved/specialist prosecution system).")

    if cc:
        lines.append(
            f"- **HMCTS Crown Court 2026-Q3 (`{cc.get('lcjb_area')}` · {cc.get('unit')}):** "
            f"Open Backlog = **{_fmt_int(cc.get('open_cases'))}** ({_fmt_num(cc.get('open_cases_per_100k'), 1)} per 100k), "
            f"Quarterly Receipts = {_fmt_int(cc.get('receipts'))}, Disposals = {_fmt_int(cc.get('disposals'))}"
        )
    else:
        lines.append("- **HMCTS Crown Court:** Not applicable (separate jurisdiction or non-territorial force).")

    if poca:
        lines.append(
            f"- **POCA Asset Recovery Incentivisation Scheme FY25–26 ({poca.get('unit')}):** "
            f"**£{_fmt_num(poca.get('aris_gbp_m'), 2)}m** (£{_fmt_int(poca.get('aris_gbp_per_100k'))} per 100k)"
        )
    else:
        lines.append("- **POCA ARIS:** Not reported in England & Wales territorial PFA ARIS series.")

    if caveats:
        lines.extend(["", "## Statutory & Data-Quality Caveats"])
        for c in caveats:
            lines.append(f"- {c}")

    if corridor_summary is not None:
        corr_str = ", ".join(
            f"`{c['code']}` ({c['towns_count']} towns)"
            for c in corridor_summary["arterial_corridors"]
        ) or "none tagged"
        lines.extend(
            [
                "",
                "## Coarse Town Network & Arterial UK Road Corridors",
                f"- **Published coarse 2dp towns mapped to `{dossier['slug']}`:** {corridor_summary['coarse_towns_count']} "
                f"(sample: {', '.join(corridor_summary['sample_towns']) or 'none'})",
                (f"- **Approximate town span:** {corridor_summary['bounding_diameter_km']:.1f} km "
                 f"between {corridor_summary['farthest_town_pair'][0]} and {corridor_summary['farthest_town_pair'][1]}"
                 if corridor_summary["farthest_town_pair"] else "- Fewer than two mapped towns. No span available."),
                f"- **Primary arterial corridors:** {corr_str}",
                f"- *Caveat:* {corridor_summary['caveat']}",
            ]
        )

    lines.extend(
        [
            "",
            "## Recommended Citizen FOI Campaigns",
            f"- {', '.join(f'`{cid}`' for cid in rec_foi) if rec_foi else 'None assigned'}",
        ]
    )
    return "\n".join(lines)


def render_bottlenecks(justice_bundle: dict[str, Any]) -> str:
    meta = justice_bundle.get("metadata") or {}
    econ = justice_bundle.get("bottleneck_econometrics") or {}
    proto = econ.get("econometric_protocol") or {}
    bench = (justice_bundle.get("harm_vs_volume") or {}).get("national_ew_benchmark_clean42") or {}

    lines = [
        "# Whole-System Justice Bottleneck Econometrics (v0.9.0)",
        "",
        f"> {meta.get('unit_separation_charter', '')}",
        "",
        "## Econometric Protocol",
        f"- **Covariance estimator:** {proto.get('covariance_estimator', 'Newey-West HAC (maxlags=4)')}",
        f"- **Seasonal & COVID controls:** {proto.get('seasonal_controls', 'Quarterly dummies')} | {proto.get('covid_control_window', '2020-Q2..2021-Q2')}",
        f"- **Clean-42 E&W Harm vs Volume benchmark:** Volume Charge **{_fmt_pct(bench.get('volume_charge_pct'))}** vs ONS Harm-Weighted Charge **{_fmt_pct(bench.get('harm_weighted_charge_pct'))}** "
        f"(+{_fmt_num(bench.get('volume_minus_harm_gap_pp'), 2)} pp difference, weighted O14/16 victim attrition **{_fmt_pct(bench.get('harm_weighted_victim_attrition_pct'))}**).",
        "",
        "## Five exploratory analyses (`TEST-01..TEST-05`)",
        "| Test ID | Focus | Verdict | Headline Empirical Finding |",
        "| --- | --- | :---: | --- |",
    ]
    test_keys = [
        "test_1_prison_remand_and_backlog",
        "test_2_crown_court_backlog_and_timeliness",
        "test_3_cross_force_variance_decomposition",
        "test_4_poca_economic_crime_funnel",
        "test_5_fno_returns_structural_audit",
    ]
    for tk in test_keys:
        t = econ.get(tk) or {}
        lines.append(
            f"| `{t.get('test_id', tk)}` | {t.get('title', tk)} | **{t.get('verdict', 'n/a')}** | {t.get('headline_finding', '')} |"
        )
    return "\n".join(lines)


def build_payload(
    *,
    data_dir: Path,
    list_forces: bool,
    force_query: str | None,
    include_corridors: bool,
    show_bottlenecks: bool,
) -> tuple[dict[str, Any], str]:
    dossiers_bundle = _load_json(data_dir / "dossiers_bundle.json")
    justice_bundle = _load_json(data_dir / "justice_bundle.json")

    if list_forces:
        payload = {
            "mode": "list",
            "observatory_version": dossiers_bundle.get("observatory_version"),
            "unit_separation_charter": dossiers_bundle.get("unit_separation_charter"),
            "count": dossiers_bundle.get("count"),
            "forces": dossiers_bundle.get("directory", []),
        }
        return payload, render_force_list(dossiers_bundle)

    if show_bottlenecks and not force_query:
        econ = justice_bundle.get("bottleneck_econometrics", {})
        payload = {
            "mode": "bottlenecks",
            "observatory_version": justice_bundle.get("observatory_version"),
            "unit_separation_charter": (justice_bundle.get("metadata") or {}).get("unit_separation_charter"),
            "national_ew_benchmark_clean42": (justice_bundle.get("harm_vs_volume") or {}).get("national_ew_benchmark_clean42"),
            "econometric_protocol": econ.get("econometric_protocol"),
            "tests": {
                k: econ[k]
                for k in (
                    "test_1_prison_remand_and_backlog",
                    "test_2_crown_court_backlog_and_timeliness",
                    "test_3_cross_force_variance_decomposition",
                    "test_4_poca_economic_crime_funnel",
                    "test_5_fno_returns_structural_audit",
                )
                if k in econ
            },
        }
        return payload, render_bottlenecks(justice_bundle)

    if force_query:
        slug = resolve_force_slug(force_query, dossiers_bundle)
        dossier = dossiers_bundle["dossiers"][slug]
        corr_summary = None
        if include_corridors:
            centroids = _load_json(data_dir / "uk_town_centroids.json")
            corr_summary = summarize_force_corridors(slug, centroids)
        payload = {
            "mode": "force_brief",
            "observatory_version": dossiers_bundle.get("observatory_version"),
            "slug": slug,
            "dossier": dossier,
            "corridors": corr_summary,
        }
        md = render_force_brief(dossier, corridor_summary=corr_summary)
        if show_bottlenecks:
            payload["bottlenecks"] = justice_bundle.get("bottleneck_econometrics")
            md = md + "\n\n---\n\n" + render_bottlenecks(justice_bundle)
        return payload, md

    raise ValueError("Specify one of --list, --force <slug_or_name>, or --bottlenecks.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--list", action="store_true", help="List all 46 UK police forces with Grade, Vol/Harm Charge % & ONS CSS")
    parser.add_argument("--force", type=str, default=None, help="Render Force 360-degree Accountability Brief for a force slug or name (e.g. dorset, metropolitan, scotland)")
    parser.add_argument("--corridors", action="store_true", help="Include coarse 2dp UK town span & arterial UK road corridors (use with --force)")
    parser.add_argument("--bottlenecks", action="store_true", help="Render the five exploratory justice analyses (TEST-01..TEST-05)")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="Directory containing dossiers_bundle.json, justice_bundle.json & uk_town_centroids.json")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    args = parser.parse_args(argv)

    try:
        payload, markdown = build_payload(
            data_dir=args.data_dir,
            list_forces=args.list,
            force_query=args.force,
            include_corridors=args.corridors,
            show_bottlenecks=args.bottlenecks,
        )
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"Could not read offline Observatory JSON bundle: {exc}")
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
