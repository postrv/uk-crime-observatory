#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory (v0.3.0) — Causal & Validation Figures (300 DPI)
======================================================================================
Generates two publication-grade 300-DPI four-panel figures directly from verified
v0.3.0 JSON outputs:
  1. figures/fig7_synthetic_control_interventions.png
       A. Convex-Hull SCM + In-Space Placebo Band: Wethersfield Airfield (Braintree)
       B. Convex-Hull SCM (Two-Phase Opening & Closure): Bibby Stockholm (Dorset)
       C. Callaway & Sant'Anna (2021) Staggered Event Study (INT-COHORT-LARGE-SITES)
       D. 18.25-Year Home Office Knife Crime (2008-2026) w/ COVID, NDQIS & Ban ITS
  2. figures/fig8_validation_and_investigative_value.png
       A. Real-Data Null Calibration Audit (Exchangeable Null vs Real Urban Police.uk)
       B. Whole-Series Injection Recall & AUPRC vs Busy-Location & Random Baselines
       C. Vickers-Elkin Operational Decision-Curve Net Benefit (per 100 Analyst-Hours)
       D. Analyst Minutes per Corroborated Series & Series-Size Dose-Response
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
CAUSAL_JSON = BASE_DIR / "results" / "causal_intervention_results.json"
VAL_JSON = BASE_DIR / "results" / "retrospective_validation_results.json"
FIG_DIR = BASE_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

PAL = {
    "ink": "#141D26",
    "muted": "#4B5563",
    "grid": "#E5E7EB",
    "bg": "#FFFFFF",
    "panel_bg": "#FAFBFD",
    "navy": "#1E3A5F",
    "teal": "#0F766E",
    "crimson": "#C0392B",
    "amber": "#D97706",
    "steel": "#64748B",
    "purple": "#7C3AED",
    "blue": "#2563EB",
}


def setup_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.2,
        "axes.titlesize": 11.2,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.2,
        "axes.labelcolor": PAL["ink"],
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "xtick.color": PAL["muted"],
        "ytick.color": PAL["muted"],
        "xtick.labelsize": 8.2,
        "ytick.labelsize": 8.2,
        "text.color": PAL["ink"],
        "figure.facecolor": PAL["bg"],
        "axes.facecolor": PAL["panel_bg"],
        "savefig.facecolor": PAL["bg"],
        "savefig.dpi": 300,
    })


def make_fig7_causal(causal: dict[str, Any]) -> Path:
    """4-panel causal evidence plate: 2 SCMs + Callaway-Sant'Anna + 18-yr Knife ITS."""
    fig, axes = plt.subplots(2, 2, figsize=(16.2, 11.4))
    fig.subplots_adjust(left=0.06, right=0.98, top=0.862, bottom=0.085, wspace=0.17, hspace=0.33)

    # --- PANEL A: WETHERSFIELD (BRAINTREE) CONVEX-HULL SCM ---
    ax = axes[0, 0]
    weth = causal["local_site_synthetic_controls"]["INT-2023-WETHERSFIELD"]["police_uk_monthly"]["all-crime"]
    weth_csp = causal["local_site_synthetic_controls"]["INT-2023-WETHERSFIELD"]["home_office_csp_quarterly"]["All recorded crime (excl. fraud)"]
    ms = weth["periods"]
    x = np.arange(len(ms))
    tr = np.array(weth["series"]["treated"], dtype=float)
    sy = np.array(weth["series"]["synthetic"], dtype=float)
    fan = weth["in_space_placebo"]["fan_envelope"]
    p05 = sy + np.array([v if v is not None else np.nan for v in fan["p05"]], dtype=float)
    p95 = sy + np.array([v if v is not None else np.nan for v in fan["p95"]], dtype=float)
    ev_i = ms.index("2023-07")

    # Shade COVID lockdown window
    c0, c1 = ms.index("2020-03"), ms.index("2021-05")
    ax.axvspan(c0, c1, color="#E2E8F0", alpha=0.45, zorder=0)
    ax.text((c0 + c1) / 2, np.nanmin(p05) + 0.5, "COVID", ha="center", va="bottom", fontsize=7.2, color=PAL["muted"])

    ax.fill_between(x, p05, p95, color="#99F6E4", alpha=0.38, zorder=1, label="5th–95th In-Space Placebo Band")
    ax.plot(x, sy, color=PAL["teal"], lw=1.9, ls="--", zorder=3, label="Convex-Hull Synthetic Control")
    ax.plot(x, tr, color=PAL["navy"], lw=2.1, zorder=4, label="Observed Treated District")
    ax.axvline(ev_i, color=PAL["crimson"], lw=1.5, ls=":", zorder=5)
    ax.text(ev_i + 0.8, np.nanmax(p95) * 0.99, "First Arrival\n2023-07", ha="left", va="top", fontsize=7.6, fontweight="bold", color=PAL["crimson"])

    tick_idx = [i for i, m in enumerate(ms) if m.endswith("-01") or m == ms[-1]]
    ax.set_xticks(tick_idx)
    ax.set_xticklabels([ms[i][:4] if ms[i].endswith("-01") else ms[i] for i in tick_idx], fontsize=8.0)
    ax.set_ylabel("Recorded Crimes per Day (excl. ASB)")
    ax.set_title("A. Wethersfield Airfield (Braintree) — Convex-Hull SCM\n9-Yr Police.uk Monthly Series (7 Contiguous Neighbours Excluded)", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.text(
        0.02, 0.04,
        f"Monthly SCM: {weth['average_post_pct_change']:+.1f}% (placebo p = {weth['in_space_placebo']['p_value_rmspe_ratio']:.3f}, RMSPE ratio {weth['rmspe_ratio']:.2f})\n"
        f"11.25-Yr CSP Quarterly: {weth_csp['average_post_pct_change']:+.1f}% (p = {weth_csp['in_space_placebo']['p_value_rmspe_ratio']:.3f}) · Inconclusive",
        transform=ax.transAxes, fontsize=7.6, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#CBD5E1", lw=0.8, alpha=0.94),
    )

    # --- PANEL B: BIBBY STOCKHOLM (DORSET) TWO-PHASE OPENING & CLOSURE SCM ---
    ax = axes[0, 1]
    bib_cl = causal["local_site_synthetic_controls"]["INT-2023-BIBBY-STOCKHOLM"]["post_closure_phase"]["all-crime"]
    bib_op = causal["local_site_synthetic_controls"]["INT-2023-BIBBY-STOCKHOLM"]["police_uk_monthly"]["all-crime"]
    ms_b = bib_cl["periods"]
    xb = np.arange(len(ms_b))
    tr_b = np.array(bib_cl["series"]["treated"], dtype=float)
    sy_b = np.array(bib_cl["series"]["synthetic"], dtype=float)
    fan_b = bib_cl["in_space_placebo"]["fan_envelope"]
    p05_b = sy_b + np.array([v if v is not None else np.nan for v in fan_b["p05"]], dtype=float)
    p95_b = sy_b + np.array([v if v is not None else np.nan for v in fan_b["p95"]], dtype=float)
    op_i = ms_b.index("2023-10")
    cl_i = ms_b.index("2024-12")

    ax.axvspan(op_i, cl_i, color="#FEF3C7", alpha=0.55, zorder=0)
    ax.axvspan(cl_i, len(ms_b) - 1, color="#DBEAFE", alpha=0.45, zorder=0)
    ax.fill_between(xb, p05_b, p95_b, color="#99F6E4", alpha=0.35, zorder=1)
    ax.plot(xb, sy_b, color=PAL["teal"], lw=1.9, ls="--", zorder=3)
    ax.plot(xb, tr_b, color=PAL["navy"], lw=2.1, zorder=4)
    ax.axvline(op_i, color=PAL["amber"], lw=1.5, ls=":", zorder=5)
    ax.axvline(cl_i, color=PAL["blue"], lw=1.5, ls=":", zorder=5)

    ymax_b = float(np.nanmax(p95_b))
    ax.text((op_i + cl_i) / 2, ymax_b * 1.01, "Active\n2023-10..24-11", ha="center", va="top", fontsize=7.3, fontweight="bold", color="#92400E")
    ax.text((cl_i + len(ms_b) - 1) / 2, ymax_b * 1.01, "Post-Closure\n2024-12+", ha="center", va="top", fontsize=7.3, fontweight="bold", color="#1D4ED8")

    tick_b = [i for i, m in enumerate(ms_b) if m.endswith("-01") or m == ms_b[-1]]
    ax.set_xticks(tick_b)
    ax.set_xticklabels([ms_b[i][:4] if ms_b[i].endswith("-01") else ms_b[i] for i in tick_b], fontsize=8.0)
    ax.set_ylim(bottom=float(np.nanmin(p05_b)) * 0.90, top=ymax_b * 1.08)
    ax.set_ylabel("Recorded Crimes per Day (excl. ASB)")
    ax.set_title("B. Bibby Stockholm Barge (Dorset) — Two-Phase SCM\nOpening (2023-10) & Closure (2024-12) Reversibility Test", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.text(
        0.02, 0.04,
        f"Active Phase: {bib_op['average_post_pct_change']:+.1f}% (p = {bib_op['in_space_placebo']['p_value_rmspe_ratio']:.3f}; LODO sign flip)\n"
        f"Post-Closure: {bib_cl['average_post_pct_change']:+.1f}% (effect p = {bib_cl['in_space_placebo']['p_value_two_sided_effect']:.3f}) · Inconclusive",
        transform=ax.transAxes, fontsize=7.6, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#CBD5E1", lw=0.8, alpha=0.94),
    )

    # --- PANEL C: CALLAWAY & SANT'ANNA STAGGERED EVENT STUDY ---
    ax = axes[1, 0]
    cs_all = causal["staggered_cohort_event_study"]["police_uk_monthly_log100"]["all-crime"]
    cs_po = causal["staggered_cohort_event_study"]["police_uk_monthly_log100"]["public-order"]
    dyn = cs_all["dynamic"]
    es = np.array([d["event_time"] for d in dyn], dtype=float)
    atts = np.array([d["att"] for d in dyn], dtype=float)
    pw_lo = np.array([d["ci95"][0] for d in dyn], dtype=float)
    pw_hi = np.array([d["ci95"][1] for d in dyn], dtype=float)
    un_lo = np.array([d["uniform_ci95"][0] for d in dyn], dtype=float)
    un_hi = np.array([d["uniform_ci95"][1] for d in dyn], dtype=float)

    ax.axhline(0.0, color=PAL["ink"], lw=1.1, ls="-", zorder=2)
    ax.axvline(-0.5, color=PAL["crimson"], lw=1.3, ls=":", zorder=2)
    ax.fill_between(es, un_lo, un_hi, color="#CBD5E1", alpha=0.45, zorder=1, label="Approximate simultaneous band (model-based)")
    ax.vlines(es, pw_lo, pw_hi, color=PAL["navy"], lw=1.8, alpha=0.85, zorder=3, label="Pointwise 95% CI")
    ax.plot(es, atts, color=PAL["navy"], lw=1.5, marker="o", markersize=4.8, markerfacecolor="white", markeredgewidth=1.4, zorder=4, label="Dynamic ATT θ(e) — All Crime")
    ax.scatter([-1], [0], s=58, color=PAL["crimson"], zorder=5)

    # Overlay Public Order dynamic ATT subtly as teal dotted markers for contrast
    es_po = np.array([d["event_time"] for d in cs_po["dynamic"]], dtype=float)
    att_po = np.array([d["att"] for d in cs_po["dynamic"]], dtype=float)
    ax.plot(es_po, att_po, color=PAL["teal"], lw=1.2, ls="--", marker="D", markersize=3.4, alpha=0.85, zorder=4, label="Dynamic ATT θ(e) — Public Order")

    ax.set_xlim(-12.6, 12.6)
    ax.set_xticks(range(-12, 13, 3))
    ax.set_xlabel("Event Time e (Months Relative to Site First Arrival; e = −1 Reference)")
    ax.set_ylabel("Relative change (100 × log daily rate)")
    ax.set_title("C. Staggered 3-Site Cohort Event Study (Callaway–Sant'Anna 2021)\n2020 & 2023 Openings vs Never-Treated Donors (16 Neighbours Excluded)", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper right", fontsize=7.4, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.02, 0.04,
        f"Pre-trend joint sup-t p = {cs_all['pretrend']['joint_p_value']:.3f} (exploratory) · All-Crime Post ATT = {cs_all['overall_post']['att']:+.2f} (RI p = {cs_all['overall_post']['p_value_ri']:.3f})\n"
        f"Public Order Post ATT = {cs_po['overall_post']['att']:+.2f} (RI p = {cs_po['overall_post']['p_value_ri']:.3f}) · Inconclusive",
        transform=ax.transAxes, fontsize=7.6, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#CBD5E1", lw=0.8, alpha=0.94),
    )

    # --- PANEL D: 18.25-YEAR HOME OFFICE KNIFE CRIME SERIES + NDQIS + ZOMBIE BAN ITS ---
    ax = axes[1, 1]
    kn73 = causal["national_interrupted_time_series"]["INT-2024-ZOMBIE-KNIFE"]["knife_18yr_73q"]["All selected knife or sharp instrument offences (73q)"]
    kn_mod = causal["national_interrupted_time_series"]["modern_era_2019_2026_sensitivity"]["INT-2024-ZOMBIE-KNIFE"]["All selected knife or sharp instrument offences"]
    qs73 = kn73["series"]["periods"]
    x73 = np.arange(len(qs73))
    obs73 = np.array(kn73["series"]["observed"], dtype=float) / 1000.0  # thousands

    # Post-2019 modern-era counterfactual overlay
    q19_start = qs73.index("2019-06")
    x19 = np.arange(q19_start, len(qs73))
    cf19 = np.array(kn_mod["series"]["counterfactual"], dtype=float) / 1000.0
    ev_k = qs73.index("2024-12")
    cov_k0, cov_k1 = qs73.index("2020-06"), qs73.index("2021-06")

    ax.axvspan(cov_k0, cov_k1, color="#E2E8F0", alpha=0.55, zorder=0)
    ax.axvline(q19_start, color=PAL["purple"], lw=1.4, ls="--", zorder=2)
    ax.axvline(ev_k, color=PAL["crimson"], lw=1.6, ls=":", zorder=3)

    ax.plot(x73[:q19_start], obs73[:q19_start], color=PAL["steel"], lw=1.6, zorder=3, label="Pre-NDQIS Revised Series (2008–2019)")
    ax.plot(x19, obs73[q19_start:], color=PAL["navy"], lw=2.2, zorder=4, label="NDQIS Era Observed (2019–2026)")
    ax.plot(x19[ev_k - q19_start :], cf19[ev_k - q19_start :], color=PAL["teal"], lw=2.0, ls="--", zorder=5, label="Modern-Era Seasonal Counterfactual")

    ax.text(q19_start - 0.8, 16.2, "Apr 2019 NDQIS\nMethodology Break", ha="right", va="top", fontsize=7.5, fontweight="bold", color=PAL["purple"])
    ax.text((cov_k0 + cov_k1) / 2, 7.2, "COVID", ha="center", va="bottom", fontsize=7.2, color=PAL["muted"])
    ax.text(ev_k - 0.8, 16.2, "Zombie Knife Ban\n& SDS40 (2024-09)", ha="right", va="top", fontsize=7.5, fontweight="bold", color=PAL["crimson"])

    xt_k = [i for i, q in enumerate(qs73) if q.endswith("-06") and int(q[:4]) % 2 == 0]
    ax.set_xticks(xt_k)
    ax.set_xticklabels([qs73[i][:4] for i in xt_k], fontsize=8.0)
    ax.set_ylim(5.6, 16.8)
    ax.set_xlabel("Quarter Ending (Home Office 73-Quarter Official Knife Series, 2008-06..2026-06)")
    ax.set_ylabel("Quarterly Knife / Sharp-Instrument Offences (Thousands)")
    ax.set_title("D. 18.25-Year Home Office Knife Crime — NDQIS & Ban ITS\nSeparating 2014–19 Compliance Ramp from Post-2024 Policy Signal", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", fontsize=7.4, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.015, 0.03,
        f"Modern-Era ITS (2019–26): {kn_mod['level_shift_pct']:+.1f}% (HAC p = {kn_mod['level_p_value_hac']:.3f}; DiD vs Bike {kn_mod['did_vs_negative_control']['did_level_shift_pct']:+.1f}%, p = {kn_mod['did_vs_negative_control']['did_p_value']:.3f})\n"
        f"Modern fit flags an earlier placebo shift (p = {kn_mod['pre_placebo_p_value']:.3f}) · Inconclusive",
        transform=ax.transAxes, fontsize=7.4, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.26", fc="white", ec="#CBD5E1", lw=0.8, alpha=0.94),
    )

    # Shared top legend for Panels A & B
    leg_top = [
        Line2D([0], [0], color=PAL["navy"], lw=2.1, label="Observed Treated Series"),
        Line2D([0], [0], color=PAL["teal"], lw=1.9, ls="--", label="Convex-Hull Synthetic Control / Counterfactual"),
        mpatches.Patch(facecolor="#99F6E4", alpha=0.45, edgecolor=PAL["teal"], label="5th–95th In-Space Placebo Fan (Abadie 5× pre-RMSPE filter)"),
        mpatches.Patch(facecolor="#E2E8F0", alpha=0.6, edgecolor="#94A3B8", label="COVID-19 Lockdown Control Window (2020–2021)"),
    ]
    fig.legend(handles=leg_top, loc="lower center", ncol=4, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.0, bbox_to_anchor=(0.51, 0.012))

    fig.suptitle(
        "Quasi-Experimental Policy & Site Evaluations: Convex-Hull Synthetic Controls, Staggered DiD & Knife Crime Trends",
        fontsize=14.0, fontweight="bold", x=0.06, ha="left", y=0.968,
    )
    fig.text(
        0.06, 0.916,
        "District and national comparisons using Home Office and Police.uk data. Model-based bands are exploratory. Only three sites contribute to the cohort.\n"
        "None of the opening analyses passed both placebo and control checks. Area-level changes cannot establish the involvement of residents.",
        fontsize=8.7, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig7_synthetic_control_interventions.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def make_fig8_validation(val: dict[str, Any]) -> Path:
    """4-panel retrospective validation & operational investigative-value plate."""
    fig, axes = plt.subplots(2, 2, figsize=(16.0, 11.3))
    fig.subplots_adjust(left=0.06, right=0.975, top=0.862, bottom=0.085, wspace=0.19, hspace=0.34)

    # --- PANEL A: NULL CALIBRATION AUDIT ---
    ax = axes[0, 0]
    h6 = val["section_a_null_calibration"]["horizons"]["6m"]
    h12 = val["section_a_null_calibration"]["horizons"]["12m"]

    groups = ["Exchangeable\nMonth-Label Null\n(Math Calibration)", "Real Un-Injected\nPolice.uk Windows\n(Urban Background)", "2-Month Block-\nPermuted Null\n(Within-Mo Preserved)"]
    r6 = [100 * h6["exchangeable_month_null"]["empirical_type1_error"], 100 * h6["real_uninjected"]["positive_rate"], 100 * h6["block_permuted_null_2m"]["empirical_positive_rate"]]
    r12 = [100 * h12["exchangeable_month_null"]["empirical_type1_error"], 100 * h12["real_uninjected"]["positive_rate"], 100 * h12["block_permuted_null_2m"]["empirical_positive_rate"]]
    ci6 = [h6["exchangeable_month_null"]["wilson_95ci"], h6["real_uninjected"]["wilson_95ci"], h6["block_permuted_null_2m"]["wilson_95ci"]]
    ci12 = [h12["exchangeable_month_null"]["wilson_95ci"], h12["real_uninjected"]["wilson_95ci"], h12["block_permuted_null_2m"]["wilson_95ci"]]

    xg = np.arange(len(groups))
    w = 0.34
    err6 = np.array([[r6[i] - 100 * ci6[i][0], 100 * ci6[i][1] - r6[i]] for i in range(3)]).T
    err12 = np.array([[r12[i] - 100 * ci12[i][0], 100 * ci12[i][1] - r12[i]] for i in range(3)]).T

    b1 = ax.bar(xg - w / 2, r6, width=w, color=PAL["teal"], alpha=0.88, yerr=np.maximum(err6, 0), capsize=4, error_kw=dict(lw=1.1, color=PAL["ink"]), label="6-Month Windows (n=48 real / 240 null)", zorder=3)
    b2 = ax.bar(xg + w / 2, r12, width=w, color=PAL["crimson"], alpha=0.85, yerr=np.maximum(err12, 0), capsize=4, error_kw=dict(lw=1.1, color=PAL["ink"]), label="12-Month Windows (n=24 real / 120 null)", zorder=3)
    ax.axhline(5.0, color=PAL["navy"], lw=1.4, ls="--", zorder=4)
    ax.text(2.48, 7.0, "Nominal α = 5.0%", ha="right", va="bottom", fontsize=7.8, fontweight="bold", color=PAL["navy"])

    for bars, vals, cis in [(b1, r6, ci6), (b2, r12, ci12)]:
        for bar, v, ci in zip(bars, vals, cis):
            if v < 50:
                y_txt = 100.0 * ci[1] + 2.4
                ax.text(bar.get_x() + bar.get_width() / 2, y_txt, f"{v:.1f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=PAL["ink"], zorder=5)
            else:
                ax.text(bar.get_x() + bar.get_width() / 2, 60.0, f"{v:.1f}%", ha="center", va="center", fontsize=8.3, fontweight="bold", color="white", zorder=5)

    ax.set_xticks(xg)
    ax.set_xticklabels(groups, fontsize=8.3)
    ax.set_ylim(0, 114)
    ax.set_ylabel("Windows Flagged at Holm α = 0.05 (%)")
    ax.set_title("A. Null Calibration Audit on 37,311 Real Police.uk Events\nFlags in 43 of 48 urban six-month windows and all 24 twelve-month windows", loc="left", pad=8)
    ax.grid(axis="y", color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", fontsize=7.6, frameon=True, facecolor="white", edgecolor="#CBD5E1")

    # --- PANEL B: WHOLE-SERIES INJECTION RECALL & AUPRC VS BASELINES ---
    ax = axes[0, 1]
    ov = val["section_bc_injection_and_baselines"]["overall"]
    buds = ["top_1", "top_3", "top_5"]
    b_labels = ["Top-1 Window\n(1 / trial)", "Top-3 Windows\n(3 / trial)", "Top-5 Windows\n(5 / trial)", "Mean AP proxy\n(×100 scale)"]

    rec_vals = [100 * ov["budgets"][b]["recurrence_screen"]["series_recall"] for b in buds] + [100 * ov["mean_auprc"]["recurrence_screen"]]
    busy_vals = [100 * ov["budgets"][b]["busy_location_baseline"]["series_recall"] for b in buds] + [100 * ov["mean_auprc"]["busy_location_baseline"]]
    rand_vals = [100 * ov["budgets"][b]["random_baseline"]["expected_series_recall"] for b in buds] + [100 * ov["mean_auprc"]["random_baseline"]]
    lifts = [ov["budgets"][b]["lifts"]["recall_lift_vs_busy"] for b in buds] + [ov["mean_auprc"]["lift_vs_busy"]]

    xb = np.arange(4)
    wb = 0.25
    ax.bar(xb - wb, rec_vals, width=wb, color=PAL["teal"], label="Recurrence ranking", zorder=3)
    ax.bar(xb, busy_vals, width=wb, color=PAL["amber"], label="Simple Busy-Location Baseline", zorder=3)
    ax.bar(xb + wb, rand_vals, width=wb, color="#94A3B8", label="Workload-Matched Random Sampling", zorder=3)

    for i in range(4):
        ax.text(xb[i] - wb, rec_vals[i] + 1.0, f"{rec_vals[i]:.1f}%", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=PAL["teal"])
        ax.text(xb[i], busy_vals[i] + 1.0, f"{busy_vals[i]:.1f}%", ha="center", va="bottom", fontsize=7.4, color="#92400E")
        ax.text(xb[i] - wb / 2, rec_vals[i] + 4.3, f"{lifts[i]:.1f}× Busy", ha="center", va="bottom", fontsize=7.3, fontweight="bold", color=PAL["navy"],
                bbox=dict(boxstyle="round,pad=0.14", fc="#EFF6FF", ec="#93C5FD", lw=0.6))

    ax.axvline(2.5, color="#CBD5E1", lw=1.2, ls="--")
    ax.set_xticks(xb)
    ax.set_xticklabels(b_labels, fontsize=8.3)
    ax.set_ylim(0, 61.0)
    ax.set_ylabel("Simulated series recall (%)  /  AP proxy × 100")
    ax.set_title("B. Recovery of simulated series and average precision proxy\nFour cities, three distinct 12-month blocks, 192 injection trials", loc="left", pad=8)
    ax.grid(axis="y", color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper right", fontsize=7.5, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.015, 0.965,
        "Top five by simulation design\n"
        "• Compact 1-site (100%): 54.2%  |  2–3 streets (80%): 18.8% (6.0× Busy)\n"
        "• Force: Northumbria 75% · W.Mids 40% · Avon 31% · High-Vol Leeds 0%",
        transform=ax.transAxes, fontsize=7.1, color=PAL["ink"], va="top",
        bbox=dict(boxstyle="round,pad=0.26", fc="white", ec="#CBD5E1", lw=0.7, alpha=0.95),
    )

    # --- PANEL C: VICKERS-ELKIN OPERATIONAL DECISION-CURVE NET BENEFIT ---
    ax = axes[1, 0]
    dc1 = ov["budgets"]["top_1"]["decision_curve_summary"]
    dc3 = ov["budgets"]["top_3"]["decision_curve_summary"]
    dc5 = ov["budgets"]["top_5"]["decision_curve_summary"]
    pts = np.array(dc1["thresholds"], dtype=float)
    mask = pts <= 0.30
    pt_m = pts[mask]

    ax.axhline(0.0, color=PAL["ink"], lw=1.2, ls="-", zorder=2, label="Review None (Net Benefit = 0)")
    ax.plot(pt_m, np.array(dc3["recurrence_nb_per_100h"])[mask], color=PAL["teal"], lw=2.3, marker="o", markersize=3.8, label="Recurrence Screen — Top-3 (positive $p_t \\leq 0.14$)", zorder=5)
    ax.plot(pt_m, np.array(dc1["recurrence_nb_per_100h"])[mask], color=PAL["blue"], lw=1.9, ls="--", marker="s", markersize=3.4, label="Recurrence Screen — Top-1 (positive $p_t \\leq 0.16$)", zorder=4)
    ax.plot(pt_m, np.array(dc5["recurrence_nb_per_100h"])[mask], color=PAL["purple"], lw=1.6, ls="-.", label="Recurrence Screen — Top-5 (positive $p_t \\leq 0.10$)", zorder=4)
    ax.plot(pt_m, np.array(dc3["busy_nb_per_100h"])[mask], color=PAL["crimson"], lw=2.0, ls=":", marker="^", markersize=3.8, label="Busy-Location Baseline — Top-3 (negative for $p_t \\geq 0.08$)", zorder=4)

    ax.fill_between(pt_m, 0, np.maximum(0, np.array(dc3["recurrence_nb_per_100h"])[mask]), color="#99F6E4", alpha=0.25, zorder=1)
    ax.axvline(0.10, color=PAL["steel"], lw=1.0, ls="--", alpha=0.7)
    ax.text(0.104, 0.025, "$p_t = 0.10$\n(9:1 false-lead tolerance)", fontsize=7.5, color=PAL["navy"], ha="left", va="top")

    ax.set_xlim(0.015, 0.305)
    ax.set_ylim(-0.045, 0.032)
    ax.set_xlabel("Operational Threshold Probability $p_t$  (False-Lead Harm / Corroboration Value)")
    ax.set_ylabel("Modelled net positive windows per 100 cohort hours")
    ax.set_title("C. Decision curves for simulated review\nThe balance depends on the threshold and review budget", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower left", fontsize=7.4, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.985, 0.96,
        "Review all at $p_t$ = 0.10\n−14.37 per 100 hours (off scale)",
        transform=ax.transAxes, ha="right", va="top", fontsize=7.4, fontweight="bold", color=PAL["crimson"],
        bbox=dict(boxstyle="round,pad=0.24", fc="#FEF2F2", ec=PAL["crimson"], lw=0.7),
    )

    # --- PANEL D: ANALYST MINUTES PER CORROBORATED SERIES & SIZE DOSE-RESPONSE ---
    ax = axes[1, 1]
    sizes = ["4", "6", "10", "15"]
    by_sz = val["section_bc_injection_and_baselines"]["by_series_size"]
    sz_rec5 = [100 * by_sz[s]["budgets"]["top_5"]["recurrence_screen"]["series_recall"] for s in sizes]
    sz_bus5 = [100 * by_sz[s]["budgets"]["top_5"]["busy_location_baseline"]["series_recall"] for s in sizes]
    sz_min1_rec = [by_sz[s]["budgets"]["top_1"]["recurrence_screen"]["minutes_per_corroborated_series"] for s in sizes]

    xs = np.arange(len(sizes))
    ax.plot(xs, sz_rec5, color=PAL["teal"], lw=2.5, marker="o", markersize=7.5, label="Recurrence Screen Top-5 Recall (%)", zorder=5)
    ax.plot(xs, sz_bus5, color=PAL["amber"], lw=2.0, ls="--", marker="s", markersize=6.5, label="Busy-Location Baseline Top-5 Recall (%)", zorder=4)
    for i in range(len(sizes)):
        ax.text(xs[i], sz_rec5[i] + 2.4, f"{sz_rec5[i]:.1f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=PAL["teal"])
        ax.text(xs[i], sz_bus5[i] + 2.2, f"{sz_bus5[i]:.1f}%", ha="center", va="bottom", fontsize=7.6, color="#92400E")

    ax.set_xticks(xs)
    ax.set_xticklabels([f"{s} Incidents" for s in sizes], fontsize=8.6)
    ax.set_ylim(-4, 78)
    ax.set_xlabel("Injected Linked Series Size (Whole Series Kept Together in Holdout)")
    ax.set_ylabel("Top-5 Simulated Series Recall (%)")
    ax.set_title("D. Simulated recovery by series size\nTime estimates assume 45 minutes per review", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", fontsize=7.6, frameon=True, facecolor="white", edgecolor="#CBD5E1")

    # Crisp inset summary table of analyst minutes per corroborated series (45 min/window)
    m_rec1 = ov["budgets"]["top_1"]["recurrence_screen"]["minutes_per_corroborated_series"]
    m_bus1 = ov["budgets"]["top_1"]["busy_location_baseline"]["minutes_per_corroborated_series"]
    m_rec3 = ov["budgets"]["top_3"]["recurrence_screen"]["minutes_per_corroborated_series"]
    m_bus3 = ov["budgets"]["top_3"]["busy_location_baseline"]["minutes_per_corroborated_series"]
    m_rnd1 = ov["budgets"]["top_1"]["random_baseline"]["expected_minutes_per_corroborated_series"]
    ax.text(
        0.985, 0.965,
        "Assumed minutes per simulated series found\n"
        f"• Top-1:  Recurrence {m_rec1:.0f}m  vs  Busy {m_bus1:.0f}m  (−47%)\n"
        f"• Top-3:  Recurrence {m_rec3:.0f}m  vs  Busy {m_bus3:.0f}m  (−67%)\n"
        f"• Random (Top-1): {m_rnd1:,.0f}m (181 hrs)\n"
        "• Actual time savings unknown",
        transform=ax.transAxes, ha="right", va="top", fontsize=7.2, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.28", fc="#F8FAFC", ec="#94A3B8", lw=0.85, alpha=0.96),
    )

    fig.suptitle(
        "Simulated case review using four cities’ Police.uk reports",
        fontsize=14.2, fontweight="bold", x=0.06, ha="left", y=0.968,
    )
    fig.text(
        0.06, 0.916,
        "Deterministic benchmark (seed = 20261227, B = 999 permutations, 37,311 real Police.uk events across 4 force areas × 36 months, 192 whole-series trials).\n"
        "The busiest 15% of points were excluded as anchors, which can favour recurrence. Flag rates in unlabelled records cannot measure false positives.",
        fontsize=8.7, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig8_validation_and_investigative_value.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def main() -> None:
    setup_style()
    causal = json.loads(CAUSAL_JSON.read_text(encoding="utf-8"))
    val = json.loads(VAL_JSON.read_text(encoding="utf-8"))
    p7 = make_fig7_causal(causal)
    p8 = make_fig8_validation(val)
    for p in (p7, p8):
        print(f"Generated {p} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
