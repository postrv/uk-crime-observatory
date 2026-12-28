#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory (v0.9.0) — Justice Pipeline Figures (300 DPI)
=================================================================================
Generates two publication-grade 300-DPI figures directly from verified v0.9.0
results and primary data/justice/ files:
  1. figures/fig9_harm_vs_volume_clearance.png
       Left:  43-Force Volume Charge % vs. ONS Harm-Weighted Charge % quadrant
              scatter (median crosshairs, parity diagonal, CSS bubble size)
       Right: Top & Bottom Volume-minus-Harm Divergence Gaps (pp) with 95% CIs
  2. figures/fig10_whole_system_justice_bottlenecks.png
       A. Crown Court Open Backlog (2016–2026 -> 83,055) & Median Timeliness (377 d)
       B. Prison Remand Surge (+64%) & 2025–2026 Weekly Estate Headroom (96.7%)
       C. POCA 2002 6-Year Sequential Pipeline (Non-Additive Stages + Bank AFO Surge)
       D. FNO Quarterly Returns (2010–2026, 67q) + Missing Statutory Denominator Box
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
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_JSON = BASE_DIR / "results" / "justice_pipeline_results.json"
TS_CSV = BASE_DIR / "results" / "justice_system_timeseries.csv"
HMP_CSV = BASE_DIR / "data" / "justice" / "hmpps_prison_capacity.csv"
FNO_CSV = BASE_DIR / "data" / "justice" / "fno_returns_quarterly.csv"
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
    "emerald": "#059669",
}


def setup_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.2,
        "axes.titlesize": 11.0,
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


def make_fig9_harm_vs_volume(res: dict[str, Any]) -> Path:
    """2-panel Harm-Weighted vs Volume Clearance quadrant & divergence gap plate."""
    hv = res["harm_vs_volume"]
    sc = hv["force_scorecards"]
    ew = hv["national_ew_benchmark_clean42"]
    corr = hv["correlation_volume_vs_harm_clean42"]

    fig = plt.figure(figsize=(16.6, 9.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.48, 1.0], left=0.055, right=0.98, top=0.845, bottom=0.105, wspace=0.22)
    ax = fig.add_subplot(gs[0, 0])
    ax_bar = fig.add_subplot(gs[0, 1])

    med_v = ew["median_volume_charge_pct"]
    med_h = ew["median_harm_weighted_charge_pct"]

    # Quadrant colour map
    q_colors = {
        "High-Volume / High-Harm": PAL["teal"],
        "High-Volume / Low-Harm": PAL["amber"],
        "Low-Volume / High-Harm": PAL["blue"],
        "Low-Volume / Low-Harm": PAL["crimson"],
    }

    # Subtle shaded quadrants
    ax.axvspan(med_v, 15.6, ymin=(med_h - 3.6) / (12.6 - 3.6), ymax=1.0, color="#ECFDF5", alpha=0.42, zorder=0)
    ax.axvspan(4.6, med_v, ymin=0.0, ymax=(med_h - 3.6) / (12.6 - 3.6), color="#FEF2F2", alpha=0.38, zorder=0)

    # Parity diagonal y = x
    diag_x = np.linspace(4.6, 12.4, 100)
    ax.plot(diag_x, diag_x, color=PAL["steel"], lw=1.2, ls=":", zorder=2)
    ax.text(5.45, 5.72, "Parity (Harm = Vol)", rotation=36, fontsize=7.5, color=PAL["steel"], ha="left", va="bottom", style="italic")

    # Median crosshairs
    ax.axvline(med_v, color=PAL["navy"], lw=1.1, ls="--", alpha=0.65, zorder=2)
    ax.axhline(med_h, color=PAL["navy"], lw=1.1, ls="--", alpha=0.65, zorder=2)
    ax.text(med_v + 0.08, 3.75, f"Clean-42 Median Vol\n{med_v:.2f}%", fontsize=7.4, color=PAL["navy"], va="bottom", ha="left")
    ax.text(15.45, med_h + 0.08, f"Clean-42 Median Harm: {med_h:.2f}%", fontsize=7.4, color=PAL["navy"], va="bottom", ha="right")

    # Plot forces
    for r in sc:
        vx = r["volume_charge_pct"]
        hy = r["harm_weighted_charge_pct"]
        css = r["css_fy2024_25"]
        col = q_colors.get(r["quadrant"], PAL["steel"])
        if not r["is_qa_clean"]:
            # Humberside QA-flagged triangle
            ax.scatter([vx], [hy], s=140, marker="^", facecolor="#E2E8F0", edgecolor=PAL["ink"], linewidth=1.3, zorder=5)
        elif css is None:
            # City of London suppressed CSS diamond
            ax.scatter([vx], [hy], s=135, marker="D", facecolor=col, edgecolor=PAL["ink"], linewidth=1.2, alpha=0.92, zorder=5)
        else:
            sz = 38.0 + (css - 8.5) * 15.5
            ax.scatter([vx], [hy], s=max(45.0, sz), marker="o", facecolor=col, edgecolor="white", linewidth=0.9, alpha=0.86, zorder=4)

    # Curated non-overlapping labels with hand-tuned offsets (dx, dy in data coords)
    label_specs = {
        "Merseyside": (-0.30, 0.44, "right"),
        "Cheshire": (-0.25, 0.42, "right"),
        "South Wales": (0.35, 0.36, "left"),
        "London, City of": (0.38, -0.34, "left"),
        "Lancashire": (-0.52, 0.42, "right"),
        "Humberside": (0.38, 0.32, "left"),
        "Cleveland": (0.42, 0.24, "left"),
        "West Midlands": (-0.55, 0.25, "right"),
        "Norfolk": (0.42, -0.18, "left"),
        "Northamptonshire": (0.42, -0.35, "left"),
        "North Wales": (0.42, -0.16, "left"),
        "Lincolnshire": (0.42, -0.34, "left"),
        "West Mercia": (0.45, -0.15, "left"),
        "Bedfordshire": (-0.42, 0.44, "right"),
        "Metropolitan Police": (-0.45, -0.35, "right"),
        "Gwent": (-0.42, 0.56, "right"),
        "Wiltshire": (0.45, -0.28, "left"),
        "Devon and Cornwall": (-0.20, -0.48, "center"),
        "Gloucestershire": (0.35, -0.20, "left"),
    }
    by_name = {r["force"]: r for r in sc}
    for fname, (dx, dy, ha) in label_specs.items():
        if fname not in by_name:
            continue
        r = by_name[fname]
        vx, hy = r["volume_charge_pct"], r["harm_weighted_charge_pct"]
        disp = "City of London*" if fname == "London, City of" else ("Humberside [QA]" if fname == "Humberside" else ("Met Police" if fname == "Metropolitan Police" else ("Devon & Cornwall" if fname == "Devon and Cornwall" else fname)))
        ax.annotate(
            disp,
            xy=(vx, hy),
            xytext=(vx + dx, hy + dy),
            ha=ha,
            va="center",
            fontsize=7.6,
            fontweight="bold" if fname in ("Merseyside", "Cheshire", "Metropolitan Police", "Northamptonshire", "Lincolnshire", "Gloucestershire", "Gwent") else "normal",
            color=PAL["ink"],
            arrowprops=dict(arrowstyle="-", color="#94A3B8", lw=0.7, shrinkA=1, shrinkB=4),
            zorder=6,
        )

    # Quadrant corner badges
    ax.text(15.42, 12.28, "HIGH-VOL / HIGH-HARM (n=19)", ha="right", va="top", fontsize=7.4, fontweight="bold", color=PAL["teal"])
    ax.text(4.78, 12.28, "LOW-VOL / HIGH-HARM (n=2)\nBedfordshire · S. Yorkshire", ha="left", va="top", fontsize=7.2, fontweight="bold", color=PAL["blue"])
    ax.text(15.42, 3.78, "HIGH-VOL / LOW-HARM (n=2)\nLincolnshire · West Mercia", ha="right", va="bottom", fontsize=7.2, fontweight="bold", color="#B45309")
    ax.text(4.78, 3.78, "LOW-VOL / LOW-HARM (n=19)", ha="left", va="bottom", fontsize=7.4, fontweight="bold", color=PAL["crimson"])

    # Summary stats box in upper left (clear open space above 5-8% x-range)
    ax.text(
        0.02, 0.87,
        f"Clean-42 E&W Benchmark (YE Jun 2026):\n"
        f"• Charge by volume {ew['volume_charge_pct']:.2f}% · weighted {ew['harm_weighted_charge_pct']:.2f}%\n"
        f"• Weighted O14/16 {ew['harm_weighted_victim_attrition_pct']:.1f}% · O18 {ew['harm_weighted_no_suspect_pct']:.1f}%\n"
        f"• Pearson r = {corr['pearson_r']:.3f} · Spearman ρ = {corr['spearman_rho']:.3f}\n"
        f"• Size shows FY24/25 CSS (*suppressed, △ QA flag)",
        transform=ax.transAxes,
        fontsize=7.3,
        va="top",
        ha="left",
        color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.34", fc="white", ec="#CBD5E1", lw=0.85, alpha=0.95),
        zorder=7,
    )

    ax.set_xlim(4.6, 15.6)
    ax.set_ylim(3.6, 12.55)
    ax.set_xlabel("Unweighted Headline Volume Charge / Summons Rate (%) — All 129 Active Non-Fraud Codes")
    ax.set_ylabel("ONS Crime Severity Harm-Weighted Charge Rate (%) — 100.0% Code Coverage")
    ax.set_title("A. Charge rates by count and severity weight (43 E&W Forces)", loc="left", pad=9)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # --- RIGHT PANEL: DIVERGING BAR CHART OF VOLUME MINUS HARM GAPS ---
    clean_sc = [r for r in sc if r["is_qa_clean"]]
    sorted_gap = sorted(clean_sc, key=lambda x: x["volume_minus_harm_gap_pp"], reverse=True)
    # Top 10 largest positive overstatements + Bottom 6 lowest/negative gaps (with clean gap row at y=6)
    picked = sorted_gap[:10] + sorted_gap[-6:]
    picked = list(reversed(picked))  # Bottom 6 at y=0..5, empty strip at y=6, Top 10 at y=7..16

    y_pos = np.array([0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16], dtype=float)
    gaps = np.array([r["volume_minus_harm_gap_pp"] for r in picked], dtype=float)
    lo_err = np.array([max(0.0, r["volume_minus_harm_gap_pp"] - r["gap_ci95_lo"]) for r in picked], dtype=float)
    hi_err = np.array([max(0.0, r["gap_ci95_hi"] - r["volume_minus_harm_gap_pp"]) for r in picked], dtype=float)
    bar_cols = [PAL["crimson"] if g > 2.0 else (PAL["amber"] if g > 0 else PAL["teal"]) for g in gaps]

    ax_bar.axvline(0.0, color=PAL["ink"], lw=1.1, zorder=2)
    ax_bar.axvline(ew["volume_minus_harm_gap_pp"], color=PAL["navy"], lw=1.1, ls="--", alpha=0.7, zorder=2)
    ax_bar.barh(
        y_pos, gaps, height=0.66, color=bar_cols, alpha=0.88,
        xerr=np.vstack([lo_err, hi_err]),
        error_kw=dict(ecolor=PAL["ink"], elinewidth=0.9, capsize=2.5),
        zorder=3,
    )
    # Dedicated breathing strip at y=6 between Bottom-6 and Top-10
    ax_bar.axhline(6.0, color="#94A3B8", lw=0.9, ls=":")
    ax_bar.text(4.88, 6.16, "▲ Top 10: Volume Exceeds Weighted Rate", ha="right", va="bottom", fontsize=7.2, color=PAL["crimson"], fontweight="bold")
    ax_bar.text(4.88, 5.84, "▼ Bottom 6: Smallest Volume − Harm Gaps", ha="right", va="top", fontsize=7.2, color=PAL["teal"], fontweight="bold")

    for i, r in enumerate(picked):
        g = r["volume_minus_harm_gap_pp"]
        if g >= 0:
            x_txt = r["gap_ci95_hi"] + 0.09
            ha = "left"
        else:
            x_txt = r["gap_ci95_lo"] - 0.09
            ha = "right"
        ax_bar.text(x_txt, y_pos[i], f"{g:+.2f} pp", va="center", ha=ha, fontsize=7.5, fontweight="bold", color=PAL["ink"])

    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(
        ["Met Police" if r["force"] == "Metropolitan Police" else r["force"] for r in picked],
        fontsize=8.1,
    )
    ax_bar.set_xlim(-2.05, 5.05)
    ax_bar.set_ylim(-0.7, 16.8)
    ax_bar.set_xlabel("Volume − Harm Charge Gap (percentage points, w/ Bootstrap 95% CI)")
    ax_bar.set_title("B. Largest Volume-to-Harm Divergence Gaps\n(+pp: Volume Exceeds Harm · −pp: Harm Exceeds Volume)", loc="left", pad=9)
    ax_bar.grid(axis="x", color=PAL["grid"], lw=0.6)
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.text(
        ew["volume_minus_harm_gap_pp"] + 0.07, 0.35,
        f"E&W\n+{ew['volume_minus_harm_gap_pp']:.2f} pp",
        fontsize=7.2, color=PAL["navy"], va="bottom", ha="left", fontweight="bold",
    )

    fig.suptitle(
        "Police charges and summonses by offence count and severity weight across England and Wales, year ending June 2026",
        fontsize=14.2, fontweight="bold", x=0.055, ha="left", y=0.955,
    )
    fig.text(
        0.055, 0.902,
        "ONS severity weights cover all 129 active codes and 5,152,584 recorded non-fraud offences. The benchmark excludes Humberside and covers 5,058,256 offences.\n"
        "Lincolnshire and West Mercia sit above the median by volume and below it after weighting. The reverse holds for Bedfordshire and South Yorkshire.",
        fontsize=8.6, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig9_harm_vs_volume_clearance.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def make_fig10_bottlenecks(res: dict[str, Any]) -> Path:
    """4-panel institutional whole-system justice bottleneck plate."""
    ts = pd.read_csv(TS_CSV)
    hmp = pd.read_csv(HMP_CSV)
    fno_df = pd.read_csv(FNO_CSV)
    econ = res["bottleneck_econometrics"]

    fig, axes = plt.subplots(2, 2, figsize=(16.6, 11.4))
    fig.subplots_adjust(left=0.06, right=0.945, top=0.865, bottom=0.075, wspace=0.23, hspace=0.34)

    # =====================================================================
    # PANEL A: CROWN COURT OPEN BACKLOG & MEDIAN OFFENCE-TO-COMPLETION
    # =====================================================================
    ax = axes[0, 0]
    t2 = econ["test_2_crown_court_backlog_and_timeliness"]
    pers = ts["period"].tolist()
    x = np.arange(len(pers))
    open_k = ts["moj_cc_open_cases"].to_numpy(dtype=float) / 1000.0
    med_d = ts["moj_cc_median_days_offence_to_completion"].to_numpy(dtype=float)

    c0 = pers.index("2020-Q2")
    c1 = pers.index("2021-Q2")
    ax.axvspan(c0, c1, color="#E2E8F0", alpha=0.55, zorder=0)
    ax.text((c0 + c1) / 2, 92.5, "COVID", ha="center", va="top", fontsize=7.2, fontweight="bold", color=PAL["muted"])

    l1, = ax.plot(x, open_k, color=PAL["navy"], lw=2.4, zorder=4, label="Open Crown Court Backlog (thousands, left)")
    ax.fill_between(x, 30.0, open_k, color="#DBEAFE", alpha=0.35, zorder=1)
    ax.scatter([pers.index("2019-Q4"), len(pers) - 1], [open_k[pers.index("2019-Q4")], open_k[-1]], color=PAL["navy"], s=34, zorder=5)
    ax.annotate("38.4k\n(2019-Q4)", xy=(pers.index("2019-Q4"), open_k[pers.index("2019-Q4")]), xytext=(pers.index("2019-Q4") - 5.2, 46.5),
                fontsize=7.4, fontweight="bold", color=PAL["navy"], arrowprops=dict(arrowstyle="->", color=PAL["navy"], lw=0.8))
    ax.annotate("83.1k\n(2026-Q3)", xy=(len(pers) - 1, open_k[-1]), xytext=(len(pers) - 8.5, 86.0),
                fontsize=7.7, fontweight="bold", color=PAL["navy"], arrowprops=dict(arrowstyle="->", color=PAL["navy"], lw=0.8))

    ax2 = ax.twinx()
    l2, = ax2.plot(x, med_d, color=PAL["crimson"], lw=2.0, ls="--", zorder=4, label="Median Offence-to-Completion (days, right)")
    ax2.scatter([len(pers) - 1], [med_d[-1]], color=PAL["crimson"], s=30, zorder=5)
    ax2.annotate("377 d", xy=(len(pers) - 1, med_d[-1]), xytext=(len(pers) - 4.2, 342.0),
                 fontsize=7.6, fontweight="bold", color=PAL["crimson"], arrowprops=dict(arrowstyle="->", color=PAL["crimson"], lw=0.8))

    xt = [i for i, p in enumerate(pers) if p.endswith("-Q1") and int(p[:4]) % 2 == 0]
    ax.set_xticks(xt)
    ax.set_xticklabels([pers[i][:4] for i in xt], fontsize=8.0)
    ax.set_ylim(30.0, 96.0)
    ax2.set_ylim(180.0, 425.0)
    ax.set_ylabel("Open Crown Court Cases (Thousands)", color=PAL["navy"])
    ax2.set_ylabel("Median Offence-to-Completion (Days)", color=PAL["crimson"])
    ax2.tick_params(axis="y", colors=PAL["crimson"])
    ax2.spines["top"].set_visible(False)
    ax.spines["top"].set_visible(False)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.set_title("A. Crown Court Open Backlog & Median Timeliness (2016–2026)\nBacklog +116.5% Since 2019-Q4 · Effective Trials 44.7% in 2026-Q3", loc="left", pad=8)

    ax.legend(handles=[l1, l2], loc="upper left", fontsize=7.3, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.98, 0.04,
        "2026-Q3 Backlog Concentration (83,055 cases):\n"
        "• Violence (29.6%) + Sexual (20.5%; Rape 9.5%) = 50.1%\n"
        "• Net flow shift +1,644/q (Holm p = 0.080)",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=7.2, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.26", fc="white", ec="#CBD5E1", lw=0.8, alpha=0.95),
    )

    # =====================================================================
    # PANEL B: PRISON REMAND SURGE & 2025-2026 WEEKLY ESTATE HEADROOM
    # =====================================================================
    ax = axes[0, 1]
    t1 = econ["test_1_prison_remand_and_backlog"]
    omsq = hmp[hmp["series_granularity"] == "monthly_omsq_custody_split"].sort_values("snapshot_date").copy()
    wk = hmp[hmp["series_granularity"] == "weekly_hmpps_estate"].sort_values("snapshot_date").copy()
    omsq["yr_dec"] = pd.to_datetime(omsq["snapshot_date"]).dt.year + (pd.to_datetime(omsq["snapshot_date"]).dt.dayofyear - 1) / 365.25
    wk["yr_dec"] = pd.to_datetime(wk["snapshot_date"]).dt.year + (pd.to_datetime(wk["snapshot_date"]).dt.dayofyear - 1) / 365.25

    ax.axvspan(2020.25, 2021.50, color="#E2E8F0", alpha=0.55, zorder=0)
    l_tot, = ax.plot(omsq["yr_dec"], omsq["total_population"] / 1000.0, color=PAL["navy"], lw=2.0, label="Total Prison Population (OMSQ, left)")
    l_cap, = ax.plot(wk["yr_dec"], wk["usable_operational_capacity"] / 1000.0, color=PAL["crimson"], lw=2.0, ls="--", label="HMPPS Usable Capacity (2025–26 weekly, left)")
    ax.fill_between(wk["yr_dec"], wk["total_population"] / 1000.0, wk["usable_operational_capacity"] / 1000.0, color="#FECACA", alpha=0.65, zorder=2, label="Remaining Usable Headroom (2,926 places)")

    ax2b = ax.twinx()
    l_rem, = ax2b.plot(omsq["yr_dec"], omsq["remand_population"] / 1000.0, color=PAL["teal"], lw=2.3, label="Remand Population (thousands, right)")
    ax2b.scatter([omsq.iloc[-1]["yr_dec"]], [omsq.iloc[-1]["remand_population"] / 1000.0], color=PAL["teal"], s=32, zorder=5)
    ax2b.annotate("Remand: 15.9k\n(18.1% share)", xy=(omsq.iloc[-1]["yr_dec"], omsq.iloc[-1]["remand_population"] / 1000.0),
                  xytext=(2024.8, 10.8), ha="center", fontsize=7.4, fontweight="bold", color=PAL["teal"],
                  arrowprops=dict(arrowstyle="->", color=PAL["teal"], lw=0.9))
    ax.annotate("96.7% full\n(86.2k / 89.1k)", xy=(wk.iloc[-1]["yr_dec"], wk.iloc[-1]["usable_operational_capacity"] / 1000.0),
                xytext=(2023.4, 94.8), ha="center", va="top", fontsize=7.4, fontweight="bold", color=PAL["crimson"],
                arrowprops=dict(arrowstyle="->", color=PAL["crimson"], lw=0.9))

    ax.set_xlim(2015.4, 2027.15)
    ax.set_ylim(72.0, 97.5)
    ax2b.set_ylim(6.0, 22.0)
    ax.set_ylabel("Total Custody Stock & Capacity (Thousands)", color=PAL["navy"])
    ax2b.set_ylabel("Remand Stock (Thousands)", color=PAL["teal"])
    ax2b.tick_params(axis="y", colors=PAL["teal"])
    ax.spines["top"].set_visible(False)
    ax2b.spines["top"].set_visible(False)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.set_title("B. Prison Remand Surge (+64%) & 2025–26 Weekly Headroom\nQuarterly changes · β = +2.06 cases per remand prisoner (Holm p = 0.035)", loc="left", pad=8)

    ax.legend(handles=[l_tot, l_cap, l_rem], loc="upper left", fontsize=7.1, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.02, 0.04,
        f"Change in open cases vs remand · full +2.06 · pre +4.42 · post +1.20\n"
        f"93 of 103 weekly snapshots · Dec 2026 headroom = {t1['weekly_hmpps_estate_2025_2026']['latest_headroom_places']:,} places ({t1['weekly_hmpps_estate_2025_2026']['latest_occupancy_pct']:.2f}%)",
        transform=ax.transAxes, fontsize=7.1, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.26", fc="white", ec="#CBD5E1", lw=0.8, alpha=0.94),
    )

    # =====================================================================
    # PANEL C: POCA 2002 6-YEAR SEQUENTIAL PIPELINE (STRICTLY NON-ADDITIVE)
    # =====================================================================
    ax = axes[1, 0]
    t4 = econ["test_4_poca_economic_crime_funnel"]
    p6 = t4["six_year_pipeline"]
    fys = [r["financial_year"] for r in p6]
    xp = np.arange(len(fys))
    w = 0.20

    denied = np.array([r["assets_denied_frozen_gbp_m"] for r in p6], dtype=float)
    imposed = np.array([r["confiscation_orders_imposed_gbp_m"] for r in p6], dtype=float)
    cash_tot = np.array([r["cash_recovered_nominal_gbp_m"] for r in p6], dtype=float)
    bank_afo = np.array([r["bank_afo_receipts_gbp_m"] for r in p6], dtype=float)
    vcomp = np.array([r["victim_compensation_paid_gbp_m"] for r in p6], dtype=float)

    ax.bar(xp - 1.5 * w, denied, width=w, color="#94A3B8", label="Stage 1: Assets Denied / Frozen (Restraint + Seizures)", zorder=3)
    ax.bar(xp - 0.5 * w, imposed, width=w, color=PAL["amber"], alpha=0.88, label="Stage 2: Confiscation Orders Imposed", zorder=3)
    ax.bar(xp + 0.5 * w, cash_tot - bank_afo, width=w, color=PAL["navy"], label="Stage 3: Cash Collected (Confiscation + Other Forfeiture/Civil)", zorder=3)
    ax.bar(xp + 0.5 * w, bank_afo, bottom=cash_tot - bank_afo, width=w, color=PAL["teal"], label="  └─ of which: Bank Account Forfeiture Orders (AFOs)", zorder=3)
    ax.bar(xp + 1.5 * w, vcomp, width=w, color=PAL["crimson"], label="Stage 4: Victim Compensation Paid", zorder=3)

    # Annotate FY25-26 key bar heights cleanly without collisions
    ax.text(xp[-1] - 1.5 * w, denied[-1] + 32, f"£{denied[-1]:,.0f}m", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=PAL["muted"])
    ax.annotate(f"£{imposed[-1]:.0f}m", xy=(xp[-1] - 0.5 * w, imposed[-1]), xytext=(xp[-1] - 0.55 * w, imposed[-1] + 220),
                ha="center", va="bottom", fontsize=6.9, fontweight="bold", color="#B45309",
                arrowprops=dict(arrowstyle="-", color="#B45309", lw=0.7))
    ax.text(xp[-1] + 0.58 * w, cash_tot[-1] + 32, f"£{cash_tot[-1]:.0f}m", ha="center", va="bottom", fontsize=6.9, fontweight="bold", color=PAL["navy"])
    ax.text(xp[-1] + 1.60 * w, vcomp[-1] + 32, f"£{vcomp[-1]:.0f}m", ha="center", va="bottom", fontsize=6.9, fontweight="bold", color=PAL["crimson"])
    # Peak FY21-22 frozen bar note
    ax.text(xp[1] - 1.5 * w, denied[1] + 32, f"£{denied[1]:,.0f}m", ha="center", va="bottom", fontsize=7.0, color=PAL["muted"])

    ax.set_xticks(xp)
    ax.set_xticklabels(fys, fontsize=8.2)
    ax.set_ylim(0, 2460)
    ax.set_xlabel("Financial Year (Home Office Asset Recovery Statistics, E&W + NI)")
    ax.set_ylabel("Nominal Value (£ Millions — Separate Non-Additive Stages)")
    ax.set_title("C. POCA 2002 6-Year Economic Crime Funnel (FY 2020-21 to 2025-26)\nBank AFOs 29.1% of cash · Receipts can relate to earlier orders", loc="left", pad=8)
    ax.grid(axis="y", color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper right", fontsize=6.9, frameon=True, facecolor="white", edgecolor="#CBD5E1")
    ax.text(
        0.985, 0.695,
        "NON-ADDITIVE PIPELINE WARNING:\n"
        "Never sum Frozen (£1,053m) + Cash (£345m).\n"
        "FY25-26 Victim Comp = £26.1m (7.6% of cash).",
        transform=ax.transAxes, ha="right", va="top", fontsize=7.1, fontweight="bold", color="#92400E",
        bbox=dict(boxstyle="round,pad=0.25", fc="#FFFBEB", ec=PAL["amber"], lw=0.85),
    )

    # =====================================================================
    # PANEL D: FNO QUARTERLY RETURNS (67 QUARTERS) + MISSING DENOMINATOR
    # =====================================================================
    ax = axes[1, 1]
    t5 = econ["test_5_fno_returns_structural_audit"]
    fqa = fno_df[fno_df["table_section"] == "quarterly_aggregate"].sort_values("period").copy()
    fpers = fqa["period"].tolist()
    xf = np.arange(len(fpers))
    fvals = fqa["fno_returns_count"].to_numpy(dtype=float)

    i_2020 = fpers.index("2020-Q1")
    i_2023 = fpers.index("2023-Q1")
    ax.axvspan(i_2020, i_2023 - 0.5, color="#FEE2E2", alpha=0.45, zorder=0)
    ax.axvspan(i_2023 - 0.5, len(fpers) - 1, color="#ECFDF5", alpha=0.45, zorder=0)

    # Era horizontal mean reference lines
    m_pre = t5["era_summary"]["pre_2020_mean_per_q"]
    m_tr = t5["era_summary"]["trough_2020_2022_mean_per_q"]
    m_rec = t5["era_summary"]["recovery_2023_2026_mean_per_q"]
    ax.hlines(m_pre, 0, i_2020 - 1, color=PAL["steel"], lw=1.4, ls="--", zorder=2)
    ax.hlines(m_tr, i_2020, i_2023 - 1, color=PAL["crimson"], lw=1.4, ls="--", zorder=2)
    ax.hlines(m_rec, i_2023, len(fpers) - 1, color=PAL["teal"], lw=1.4, ls="--", zorder=2)

    ax.plot(xf, fvals, color=PAL["navy"], lw=2.0, marker="o", markersize=2.6, zorder=4, label="Quarterly Aggregate FNO Returns (UK-wide)")
    ax.text(14, 1855, f"Pre-2020 mean: {m_pre:,.0f}/q", ha="center", va="bottom", fontsize=7.4, fontweight="bold", color=PAL["steel"])
    ax.text((i_2020 + i_2023) / 2, 1520, f"2020–22 trough\n{m_tr:,.0f}/q (−645/q)", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=PAL["crimson"])
    ax.text((i_2023 + len(fpers) - 1) / 2, 2170, "2023–26 recovery\n+41.1/q (p<0.001)\nYE Sep 26: 5,995", ha="center", va="top", fontsize=7.2, fontweight="bold", color=PAL["teal"])

    xtf = [i for i, p in enumerate(fpers) if p.endswith("-Q1") and int(p[:4]) % 2 == 0]
    ax.set_xticks(xtf)
    ax.set_xticklabels([fpers[i][:4] for i in xtf], fontsize=8.0)
    ax.set_ylim(180, 2240)
    ax.set_xlabel("Quarter (Home Office Ret_D03 Official Series, 2010-Q1..2026-Q3 · 67 Quarters)")
    ax.set_ylabel("Completed FNO Returns per Quarter (Events)")
    ax.set_title("D. Foreign National Offender (FNO) Returns — 67-Quarter Audit\n5,995 returns in the year to September 2026 · Eligibility denominator unavailable", loc="left", pad=8)
    ax.grid(True, color=PAL["grid"], lw=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.text(
        0.015, 0.035,
        "MISSING STATUTORY DENOMINATOR (FOI CAMP-05):\n"
        "• No open eligible FNO cohort denominator or enforced/ERS\n"
        "  split published (flow/prison-stock division is invalid).\n"
        "• Ret_02d (YE Jun 2026, n=5,962): Drugs 38.3% · Theft 13.2%\n"
        "  Violence 11.2% · Sexual/Rape 12.1%",
        transform=ax.transAxes, fontsize=6.9, color=PAL["ink"], va="bottom", ha="left",
        bbox=dict(boxstyle="round,pad=0.26", fc="#FEF2F2", ec=PAL["crimson"], lw=0.85, alpha=0.96),
    )

    fig.suptitle(
        "Whole-System Justice Bottlenecks: Crown Court Backlog, Prison Capacity, POCA Recovery & FNO Returns",
        fontsize=14.2, fontweight="bold", x=0.06, ha="left", y=0.966,
    )
    fig.text(
        0.06, 0.914,
        "Data from MoJ CCSQ and OMSQ Q3 2026, HMPPS December 2026, Home Office POCA FY25–26 and Immigration Returns Q3 2026. OGL v3.0.\n"
        "Quarterly models include seasonal indicators and Newey–West errors with four lags. The Holm adjustment covers seven comparisons. Associations alone cannot show cause and effect.",
        fontsize=8.6, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig10_whole_system_justice_bottlenecks.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def main() -> None:
    setup_style()
    res = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    p9 = make_fig9_harm_vs_volume(res)
    p10 = make_fig10_bottlenecks(res)
    print(f"Generated {p9} ({p9.stat().st_size / 1024:.1f} KB)")
    print(f"Generated {p10} ({p10.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
