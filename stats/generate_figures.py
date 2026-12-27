#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory — Publication-Grade 300-DPI Figure Generator
================================================================================
Generates 4 publication-grade 300-DPI figures directly from verified outputs:
  1. figures/fig1_national_outcomes_funnel.png
       4-panel Hierarchical Shrinkage Funnel Plots (Home Burglary, Unconnected
       Buildings, Shoplifting, Theft from the Person) across 42 clean forces.
  2. figures/fig2_case_mix_and_persistence.png
       Left: Case-Mix Reversal Slopegraph (raw vs same-mix burglary rates).
       Right: 2-Year Persistence & Worst-Case Pending-Bounds Forest Plot.
  3. figures/fig3_shoplifting_and_theft_attrition.png
       Left: 42-Force Shoplifting Charge Rate vs No-Suspect Rate scatter.
       Right: Theft from the Person & Personal Robbery charge-rate distributions
       with London concentration & phone-theft measurement-gap annotation.
  4. figures/fig4_police_uk_data_quality_matrix.png
       Live Force x Month Police.uk Street Crime completeness & missing-upload
       diagnostic matrix (from data/police_uk_health.json) + Stop & Search gaps
       + Home Office QA flags + June 2019 Court-Outcomes Blackout banner.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_JSON = BASE_DIR / "results" / "national_observatory_results.json"
POLICE_HEALTH_JSON = BASE_DIR / "data" / "police_uk_health.json"
FIG_DIR = BASE_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# Editorial British Civic-Tech Palette (colorblind-safe, crisp print contrast)
PAL = {
    "ink": "#141D26",
    "muted": "#52606D",
    "grid": "#E4E7EB",
    "bg": "#FFFFFF",
    "panel_bg": "#FAFBFD",
    "crimson": "#C0392B",
    "crimson_light": "#F5B7B1",
    "amber": "#D97706",
    "amber_light": "#FDE68A",
    "teal": "#0F766E",
    "teal_light": "#99F6E4",
    "navy": "#1E3A5F",
    "steel": "#475569",
    "slate": "#94A3B8",
    "mint": "#D1FAE5",
    "mint_border": "#10B981",
    "blue_caveat": "#3B82F6",
}


def setup_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.5,
        "axes.labelcolor": PAL["ink"],
        "axes.edgecolor": "#CBD2D9",
        "axes.linewidth": 0.8,
        "xtick.color": PAL["muted"],
        "ytick.color": PAL["muted"],
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "text.color": PAL["ink"],
        "figure.facecolor": PAL["bg"],
        "axes.facecolor": PAL["panel_bg"],
        "savefig.facecolor": PAL["bg"],
        "savefig.dpi": 300,
    })


def short_name(force: str) -> str:
    repl = {
        "Metropolitan Police": "Met Police",
        "London, City of": "City of London",
        "Devon and Cornwall": "Devon & Cornwall",
        "Avon and Somerset": "Avon & Somerset",
        "Greater Manchester": "GMP",
        "Northamptonshire": "Northants",
        "Nottinghamshire": "Notts",
        "Bedfordshire": "Beds",
        "Hertfordshire": "Herts",
        "Cambridgeshire": "Cambs",
        "Gloucestershire": "Glos",
        "Leicestershire": "Leics",
        "Staffordshire": "Staffs",
        "Warwickshire": "Warks",
        "West Yorkshire": "W. Yorks",
        "South Yorkshire": "S. Yorks",
        "North Yorkshire": "N. Yorks",
        "West Midlands": "W. Mids",
        "Thames Valley": "Thames Valley",
        "Dyfed-Powys": "Dyfed-Powys",
        "Lincolnshire": "Lincs",
    }
    return repl.get(force, force)


def make_fig1_funnel(results: dict[str, Any]) -> Path:
    """4-Panel Hierarchical Shrinkage Funnel Plots (YE June 2026, Outcome 18)."""
    jun = results["periods"]["June 2026"]
    panels = [
        ("Home burglary", "A. Home Burglary (n = 111,879)", (32, 86)),
        ("Burglary of an unconnected building", "B. Unconnected Residential Buildings (n = 37,868)", (58, 102)),
        ("Shoplifting", "C. Shoplifting (n = 503,528)", (22, 76)),
        ("Theft from the person", "D. Theft from the Person (n = 103,983)", (14, 99)),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(15.5, 11.2))
    fig.subplots_adjust(left=0.055, right=0.98, top=0.875, bottom=0.105, wspace=0.16, hspace=0.28)

    for ax, (off, title, ylim) in zip(axes.ravel(), panels):
        blk = jun[off]["no_suspect"]
        ch_by_f = {r["force"]: r for r in jun[off]["charge"]["forces"] if r["qa_status"] == "OK"}
        fs = [r for r in blk["forces"] if r["qa_status"] == "OK"]
        summ = blk["national_42_summary"]
        hyp = blk["hierarchical_model"]

        p_pool = summ["pooled_rate_pct"] / 100.0
        tau_od = hyp["tau_spiegelhalter_winsorized"]
        ns_arr = np.array([r["recorded"] for r in fs], dtype=float)
        n_min, n_max = max(8.0, ns_arr.min() * 0.72), ns_arr.max() * 1.45
        n_grid = np.geomspace(n_min, n_max, 240)

        # Funnel contours around pooled baseline
        se_bin = np.sqrt(p_pool * (1.0 - p_pool) / n_grid)
        se_od = np.sqrt(p_pool * (1.0 - p_pool) / n_grid + (tau_od * p_pool * (1.0 - p_pool)) ** 2)

        ax.axhline(100 * p_pool, color=PAL["navy"], lw=1.35, ls="-", zorder=2, alpha=0.85)
        ax.fill_between(
            n_grid,
            np.clip(100 * (p_pool - 1.96 * se_od), 0, 100),
            np.clip(100 * (p_pool + 1.96 * se_od), 0, 100),
            color="#CBD5E1", alpha=0.28, zorder=1,
        )
        ax.plot(n_grid, np.clip(100 * (p_pool + 1.96 * se_od), 0, 100), color=PAL["steel"], lw=1.0, ls="--", alpha=0.85, zorder=2)
        ax.plot(n_grid, np.clip(100 * (p_pool - 1.96 * se_od), 0, 100), color=PAL["steel"], lw=1.0, ls="--", alpha=0.85, zorder=2)
        ax.plot(n_grid, np.clip(100 * (p_pool + 3.09 * se_od), 0, 100), color=PAL["crimson"], lw=0.85, ls=":", alpha=0.75, zorder=2)
        ax.plot(n_grid, np.clip(100 * (p_pool - 3.09 * se_od), 0, 100), color=PAL["teal"], lw=0.85, ls=":", alpha=0.75, zorder=2)
        ax.plot(n_grid, np.clip(100 * (p_pool + 1.96 * se_bin), 0, 100), color="#94A3B8", lw=0.7, ls="-.", alpha=0.65, zorder=2)
        ax.plot(n_grid, np.clip(100 * (p_pool - 1.96 * se_bin), 0, 100), color="#94A3B8", lw=0.7, ls="-.", alpha=0.65, zorder=2)

        # Classify & plot each force (shrunken rate filled circle; hollow gray circle + arrow for noticeable shrinkage)
        for r in fs:
            n_f = r["recorded"]
            raw_y = r["raw_rate_pct"]
            sh_y = r["shrunken_mean_pct"]
            p2 = r["persistence_2yr"]
            ch_r = ch_by_f[r["force"]]

            if p2.get("pending_robust_worse_both_years", False) and n_f >= 150:
                col, sz, mk, zo = PAL["crimson"], 64, "o", 6
            elif r["pending_robust_worse"] and r["shrunken_gap_pp"] >= 3.0 and n_f >= 150:
                col, sz, mk, zo = PAL["amber"], 52, "s", 5
            elif (
                (ch_r["persistence_2yr"].get("pending_robust_better_both_years", False) and ch_r["shrunken_gap_pp"] >= 5.0)
                or (p2.get("pending_robust_better_both_years", False) and r["shrunken_gap_pp"] <= -10.0 and r["pending_pct"] < 15.0)
                or (off == "Home burglary" and r["force"] in ("Cheshire", "Norfolk", "Cumbria"))
                or (off == "Burglary of an unconnected building" and r["force"] in ("Greater Manchester", "Norfolk", "Cumbria"))
                or (off == "Theft from the person" and r["force"] in ("Dyfed-Powys", "West Mercia", "Norfolk"))
            ):
                col, sz, mk, zo = PAL["teal"], 56, "D", 5
            elif r["force"] == "Avon and Somerset" and off == "Shoplifting":
                col, sz, mk, zo = "#7C3AED", 66, "^", 6
            else:
                col, sz, mk, zo = "#64748B", 28, "o", 3

            # Draw shrinkage arrow whenever |raw - shrunken| >= 1.5pp
            if abs(raw_y - sh_y) >= 1.5:
                ax.scatter([n_f], [raw_y], s=26, facecolors="none", edgecolors=col, lw=1.0, alpha=0.75, zorder=4)
                ax.annotate(
                    "", xy=(n_f, sh_y), xytext=(n_f, raw_y),
                    arrowprops=dict(arrowstyle="->", color=col, lw=0.95, alpha=0.75, shrinkA=3, shrinkB=4),
                    zorder=4,
                )

            ax.scatter([n_f], [sh_y], s=sz, color=col, edgecolors="white", lw=0.75, marker=mk, zorder=zo)

        # Carefully curated non-overlapping annotations per panel
        ann_specs: dict[str, list[tuple[str, tuple[float, float], str, str]]] = {
            "Home burglary": [
                ("Metropolitan Police", (-12, 12), "right", "Met Police\n76.8% (+10.8pp, 2yr PR)"),
                ("West Yorkshire", (-10, -14), "right", "W. Yorks 75.1%"),
                ("London, City of", (10, -14), "left", "City of London (n=28)\nraw 75.0% → shrunk 68.6%"),
                ("Dorset", (-10, -16), "right", "Dorset 62.5%"),
                ("Cumbria", (10, -2), "left", "Cumbria 38.2% (17.5% pend)"),
                ("Norfolk", (10, -8), "left", "Norfolk 48.5% (9.0% chg)"),
                ("Cheshire", (8, -14), "left", "Cheshire 57.5% (12.8% chg #1)"),
            ],
            "Burglary of an unconnected building": [
                ("London, City of", (10, -16), "left", "City of London (n=11)\nraw 100% → shrunk 87.3%"),
                ("Northamptonshire", (-12, 14), "right", "Northants 92.6%\n(+2.0pp pend floor)"),
                ("Dorset", (12, 18), "left", "Dorset 92.3%\n(+1.7pp pend floor)"),
                ("Sussex", (14, -3), "left", "Sussex 91.2% (2yr PR)"),
                ("Greater Manchester", (10, -14), "left", "GMP 71.6%\n(14.5% chg, 6× nat'l!)"),
                ("Norfolk", (10, -10), "left", "Norfolk 67.5%"),
                ("Cumbria", (10, -12), "left", "Cumbria 63.6%\n(15.7% pend)"),
            ],
            "Shoplifting": [
                ("Metropolitan Police", (-12, -4), "right", "Met Police 69.0%\n(+21.5pp, z=+2.99, q=0.029)"),
                ("Hertfordshire", (10, 8), "left", "Herts 64.5% (2yr PR)"),
                ("Bedfordshire", (-8, 10), "right", "Beds 62.1% (2yr PR)"),
                ("Sussex", (10, 2), "left", "Sussex 60.6% (2yr PR)"),
                ("Avon and Somerset", (10, -8), "left", "Avon & Somerset 28.8%\n(CAUTION: 37.2% pending!)"),
                ("Norfolk", (-8, -12), "right", "Norfolk 28.3% (34.8% chg)"),
                ("Cheshire", (-8, -10), "right", "Cheshire 39.4%\n(36.7% chg #1)"),
            ],
            "Theft from the person": [
                ("London, City of", (10, 2), "left", "City of London 93.2%"),
                ("Metropolitan Police", (-12, -16), "right", "Met Police 89.6%\n(72.7% of nat'l vol; 0.68% chg)"),
                ("Greater Manchester", (-10, 9), "right", "GMP 85.8%"),
                ("Sussex", (-10, 8), "right", "Sussex 82.7%"),
                ("Dorset", (12, -16), "left", "Dorset 66.9% (4/281 chg)"),
                ("Dyfed-Powys", (10, 6), "left", "Dyfed-Powys (n=99)\nraw 20.2% → shrunk 27.6%"),
                ("West Mercia", (10, -10), "left", "W. Mercia 44.0%"),
            ],
        }
        fs_map = {r["force"]: r for r in fs}
        for fname, (dx, dy), ha, label in ann_specs[off]:
            r = fs_map[fname]
            ax.annotate(
                label,
                xy=(r["recorded"], r["shrunken_mean_pct"]),
                xytext=(dx, dy),
                textcoords="offset points",
                fontsize=7.6,
                fontweight="bold" if fname in ("Metropolitan Police", "Dorset", "Northamptonshire", "Avon and Somerset", "Greater Manchester") else "normal",
                color=PAL["ink"],
                ha=ha,
                va="center",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.80),
                arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.6, alpha=0.75),
                zorder=8,
            )

        ax.set_xscale("log")
        ax.set_xlim(n_min, n_max)
        ax.set_ylim(*ylim)
        ax.set_title(title, pad=8, loc="left", color=PAL["ink"])
        ax.set_xlabel("Recorded Offences in Cohort (YE June 2026, log scale)")
        ax.set_ylabel("Outcome 18: No Suspect Identified (%)")
        ax.grid(True, which="major", color=PAL["grid"], lw=0.6, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        # Compact stats badge in bottom-right or top-left
        badge_y = 0.05 if off != "Shoplifting" else 0.94
        badge_va = "bottom" if off != "Shoplifting" else "top"
        ax.text(
            0.985, badge_y,
            f"Pooled: {100*p_pool:.1f}%  |  Hier τ = {hyp['tau_post_mean']:.2f}  |  Spiegelhalter τ_OD = {tau_od:.2f}",
            transform=ax.transAxes, ha="right", va=badge_va, fontsize=7.6,
            color=PAL["navy"],
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#CBD5E1", lw=0.7, alpha=0.92),
            zorder=9,
        )

    # Shared Legend
    legend_handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PAL["crimson"], markersize=8, label="2-Year Pending-Robust Outlier (worse both YE25 & YE26)"),
        Line2D([0], [0], marker="s", color="w", markerfacecolor=PAL["amber"], markersize=7.5, label="YE26 & Mar26 Pending-Robust Excess (≥+3pp)"),
        Line2D([0], [0], marker="D", color="w", markerfacecolor=PAL["teal"], markersize=7.5, label="Positive Deviant (high charge or persistent low no-suspect)"),
        Line2D([0], [0], marker="^", color="w", markerfacecolor="#7C3AED", markersize=8, label="Pending-Backlog Distortion Warning (Avon & Somerset 37.2%)"),
        Line2D([0], [0], marker="o", color=PAL["steel"], markerfacecolor="none", markersize=6, lw=0.9, label="Hollow → Filled Arrow: Hierarchical Shrinkage (raw → posterior mean)"),
        Line2D([0], [0], color=PAL["steel"], lw=1.1, ls="--", label="Spiegelhalter Overdispersed 95% Funnel (dotted = 99.8%; dash-dot = Binomial 95%)"),
    ]
    fig.legend(
        handles=legend_handles, loc="lower center", ncol=3, frameon=True,
        facecolor="white", edgecolor="#CBD5E1", fontsize=8.3, bbox_to_anchor=(0.51, 0.018),
    )
    fig.suptitle(
        "Where Britain's Crimes Go Unsolved: Hierarchical Shrinkage Funnel Plots Across 42 Territorial Forces",
        fontsize=14.5, fontweight="bold", x=0.055, ha="left", y=0.962, color=PAL["ink"],
    )
    fig.text(
        0.055, 0.916,
        "Home Office Police Recorded Crime & Outcomes (YE June 2026, released 22 Oct 2026) · Logit-Normal AGHQ Posterior Means vs. Recorded Volume\n"
        "Humberside excluded from hierarchical pooling due to negative source pending cells in code 28K across all 5 quarters (retained in tables with QA flag).",
        fontsize=8.8, color=PAL["muted"], ha="left",
    )

    out_path = FIG_DIR / "fig1_national_outcomes_funnel.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def make_fig2_case_mix_and_persistence(results: dict[str, Any]) -> Path:
    """Left: Case-Mix Reversal Slopegraph; Right: 2-Yr Persistence & Pending-Bounds Forest Plot."""
    cm = results["case_mix_reversal_analysis"]
    all_cm = cm["all_forces"]
    pooled = cm["pooled_no_suspect_pct"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16.8, 8.8), gridspec_kw={"width_ratios": [1.0, 1.18]})
    fig.subplots_adjust(left=0.055, right=0.98, top=0.84, bottom=0.11, wspace=0.58)

    # --- LEFT PANEL: CASE-MIX REVERSAL SLOPEGRAPH ---
    ax1.axhline(pooled, color=PAL["navy"], lw=1.4, ls="--", zorder=2, alpha=0.85)
    ax1.text(0.42, pooled + 4.9, f"Pooled Benchmark: {pooled:.2f}%", ha="center", va="bottom",
             fontsize=8.0, fontweight="bold", color=PAL["navy"],
             bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#CBD5E1", lw=0.6, alpha=0.92),
             zorder=7)
    ax1.annotate("", xy=(0.42, pooled + 0.1), xytext=(0.42, pooled + 4.7),
                 arrowprops=dict(arrowstyle="->", color=PAL["navy"], lw=0.85, alpha=0.7), zorder=6)

    highlight_forces = {"Wiltshire", "Suffolk", "Dorset", "Essex", "London, City of", "Hampshire", "North Yorkshire", "Metropolitan Police"}
    for row in all_cm:
        f = row["force"]
        if f in highlight_forces:
            continue
        ax1.plot([0, 1], [row["raw_no_suspect_pct"], row["same_mix_no_suspect_pct"]],
                 color="#CBD5E1", lw=0.95, alpha=0.75, zorder=1)
        ax1.scatter([0, 1], [row["raw_no_suspect_pct"], row["same_mix_no_suspect_pct"]],
                    s=12, color="#94A3B8", alpha=0.6, zorder=1)

    color_map = {
        "Wiltshire": PAL["crimson"],
        "Suffolk": "#D97706",
        "Dorset": "#0F766E",
        "Essex": "#2563EB",
        "London, City of": "#7C3AED",
        "Hampshire": "#64748B",
        "North Yorkshire": "#64748B",
        "Metropolitan Police": PAL["navy"],
    }
    # Controlled non-overlapping label y-positions on left & right
    left_label_y = {
        "Metropolitan Police": 78.6,
        "Wiltshire": 76.2,
        "Dorset": 74.3,
        "Suffolk": 72.8,
        "Essex": 70.6,
        "Hampshire": 68.5,
        "North Yorkshire": 63.3,
        "London, City of": 52.7,
    }
    right_label_y = {
        "Metropolitan Police": 78.2,
        "London, City of": 75.4,
        "Essex": 73.5,
        "Dorset": 71.4,
        "Wiltshire": 69.8,
        "Suffolk": 68.2,
        "Hampshire": 65.8,
        "North Yorkshire": 60.6,
    }

    for row in all_cm:
        f = row["force"]
        if f not in highlight_forces:
            continue
        col = color_map[f]
        is_flip = row["sign_flip"] or f == "London, City of"
        lw = 2.5 if is_flip else 1.4
        zo = 6 if is_flip else 4
        y0, y1 = row["raw_no_suspect_pct"], row["same_mix_no_suspect_pct"]
        ax1.plot([0, 1], [y0, y1], color=col, lw=lw, zorder=zo)
        ax1.scatter([0, 1], [y0, y1], s=42 if is_flip else 24, color=col, edgecolors="white", lw=0.8, zorder=zo + 1)

        tag = " [FLIP]" if row["sign_flip"] else ""
        ax1.annotate(
            f"{short_name(f)} {y0:.1f}%",
            xy=(0, y0), xytext=(-0.05, left_label_y[f]),
            ha="right", va="center", fontsize=7.9, fontweight="bold" if is_flip else "normal",
            color=col, arrowprops=dict(arrowstyle="-", color=col, lw=0.6, alpha=0.65),
        )
        ax1.annotate(
            f"{y1:.1f}% ({row['mix_shift_pp']:+.1f}pp){tag}",
            xy=(1, y1), xytext=(1.05, right_label_y[f]),
            ha="left", va="center", fontsize=7.9, fontweight="bold" if is_flip else "normal",
            color=col,
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.92),
            arrowprops=dict(arrowstyle="-", color=col, lw=0.6, alpha=0.65),
            zorder=8,
        )

    ax1.set_xlim(-0.46, 1.56)
    ax1.set_ylim(49.5, 81.5)
    ax1.set_xticks([0, 1])
    ax1.set_xticklabels(["Raw Burglary\nNo-Suspect Rate (%)", "Same-Mix Standardised\nNo-Suspect Rate (%)"], fontsize=9.2, fontweight="bold")
    ax1.set_ylabel("Outcome 18: No Suspect Identified (%)")
    ax1.set_title("A. Direct Case-Mix Standardisation Reverses Headlines\n(4 Forces Flip Sign Across Pooled 71.9% Line)", loc="left", pad=10)
    ax1.grid(axis="y", color=PAL["grid"], lw=0.6)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.text(
        0.02, 0.03,
        f"Shared weights (n = {cm['total_current_code_burglaries']:,}):\n"
        f"Home {cm['national_weights_pct']['home']:.1f}% · Outbuilding {cm['national_weights_pct']['unconnected']:.1f}% · Business {cm['national_weights_pct']['business_community']:.1f}%",
        transform=ax1.transAxes, fontsize=7.6, color=PAL["muted"],
        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#CBD5E1", lw=0.7),
    )

    # --- RIGHT PANEL: 2-YEAR PERSISTENCE & PENDING-BOUNDS FOREST PLOT ---
    # Show top persistent burglary anomalies (2-yr pending-robust worse across Home, Unconnected, Business)
    # PLUS top 3 genuine 2-yr burglary positive deviants for balanced comparison!
    jun = results["periods"]["June 2026"]
    forest_items: list[dict[str, Any]] = []
    targets_bad = [
        ("Metropolitan Police", "Home burglary", "no_suspect", "Met Police · Home Burglary"),
        ("Suffolk", "Business and community burglary", "no_suspect", "Suffolk · Business Burglary"),
        ("Northamptonshire", "Burglary of an unconnected building", "no_suspect", "Northants · Unconnected Bldg"),
        ("Dorset", "Burglary of an unconnected building", "no_suspect", "Dorset · Unconnected Bldg"),
        ("Sussex", "Burglary of an unconnected building", "no_suspect", "Sussex · Unconnected Bldg"),
        ("Wiltshire", "Burglary of an unconnected building", "no_suspect", "Wiltshire · Unconnected Bldg"),
        ("Nottinghamshire", "Burglary of an unconnected building", "no_suspect", "Notts · Unconnected Bldg"),
        ("Northamptonshire", "Business and community burglary", "no_suspect", "Northants · Business Burglary"),
    ]
    targets_good = [
        ("Cheshire", "Home burglary", "no_suspect", "Cheshire · Home Burglary [Pos. Dev.]"),
        ("Norfolk", "Home burglary", "no_suspect", "Norfolk · Home Burglary [Pos. Dev.]"),
        ("Greater Manchester", "Burglary of an unconnected building", "no_suspect", "GMP · Unconnected Bldg [14.5% chg]"),
        ("London, City of", "Business and community burglary", "no_suspect", "City of London · Business [25.5% chg]"),
    ]

    for f, off, met, lbl in targets_bad + targets_good:
        rec = next(r for r in jun[off][met]["forces"] if r["force"] == f)
        p2 = rec["persistence_2yr"]
        forest_items.append({
            "label": lbl,
            "is_bad": (f, off, met, lbl) in targets_bad,
            "n26": rec["recorded"],
            "g25": p2["ye_2025_gap_pp"],
            "lo25": p2["ye_2025_pending_min_gap_pp"],
            "hi25": p2["ye_2025_pending_max_gap_pp"],
            "g26": rec["raw_gap_pp"],
            "lo26": rec["pending_min_gap_pp"],
            "hi26": rec["pending_max_gap_pp"],
            "pr2": p2["pending_robust_worse_both_years"] or p2["pending_robust_better_both_years"],
        })

    n_items = len(forest_items)
    y_pos = np.arange(n_items)[::-1]
    ax2.axvline(0.0, color=PAL["ink"], lw=1.25, ls="-", zorder=2)
    ax2.axvspan(0, 26, color="#FEF2F2", alpha=0.45, zorder=0)
    ax2.axvspan(-32, 0, color="#F0FDFA", alpha=0.45, zorder=0)
    # Divider between worst outliers and positive deviants
    sep_y = n_items - len(targets_bad) - 0.5
    ax2.axhline(sep_y, color="#CBD5E1", lw=1.0, ls="--", zorder=1)

    for idx, item in enumerate(forest_items):
        y = y_pos[idx]
        col26 = PAL["crimson"] if item["is_bad"] else PAL["teal"]
        col25 = "#F59E0B" if item["is_bad"] else "#60A5FA"

        # YE 2025 bar + diamond (slightly above)
        ax2.plot([item["lo25"], item["hi25"]], [y + 0.17, y + 0.17], color=col25, lw=2.0, alpha=0.85, zorder=3)
        ax2.scatter([item["g25"]], [y + 0.17], s=38, color=col25, marker="D", edgecolors="white", lw=0.6, zorder=4)

        # YE 2026 bar + circle (slightly below)
        ax2.plot([item["lo26"], item["hi26"]], [y - 0.17, y - 0.17], color=col26, lw=2.8, alpha=0.95, zorder=4)
        ax2.plot([item["lo26"], item["lo26"]], [y - 0.27, y - 0.07], color=col26, lw=1.5, zorder=4)
        ax2.plot([item["hi26"], item["hi26"]], [y - 0.27, y - 0.07], color=col26, lw=1.5, zorder=4)
        ax2.scatter([item["g26"]], [y - 0.17], s=52, color=col26, marker="o", edgecolors="white", lw=0.7, zorder=5)

        # Compact right/left text annotation showing exact YE26 min or max bound
        if item["is_bad"]:
            txt = f"YE26: {item['g26']:+.1f}pp [min {item['lo26']:+.1f}]"
            ax2.text(item["hi26"] + 0.55, y - 0.15, txt, va="center", ha="left", fontsize=7.5,
                     color=PAL["crimson"], fontweight="bold" if item["lo26"] >= 1.5 else "normal")
        else:
            txt = f"YE26: {item['g26']:+.1f}pp [max {item['hi26']:+.1f}]"
            ax2.text(item["hi26"] + 0.55, y - 0.15, txt, va="center", ha="left", fontsize=7.5,
                     color=PAL["teal"], fontweight="bold")

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([f"{it['label']}  (n={it['n26']:,})" for it in forest_items], fontsize=8.2)
    ax2.set_xlim(-31.0, 32.5)
    ax2.set_xlabel("Outcome 18 Gap vs. 41-Force Exact Case-Mix Expected Rate (percentage points)")
    ax2.set_title("B. 2-Year Persistence & Worst-Case Pending Bounds\n(Disjoint YE June 2025 vs. YE June 2026 Cohorts)", loc="left", pad=10)
    ax2.grid(axis="x", color=PAL["grid"], lw=0.6)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    ax2.text(31.8, n_items - 0.15, "WORSE (Higher No-Suspect) →", ha="right", va="top", fontsize=7.8, fontweight="bold", color=PAL["crimson"])
    ax2.text(-30.2, n_items - 0.15, "← BETTER (Lower No-Suspect)", ha="left", va="top", fontsize=7.8, fontweight="bold", color=PAL["teal"])

    leg2 = [
        Line2D([0], [0], color=PAL["crimson"], lw=2.6, marker="o", markersize=6.5, label="YE June 2026 Gap & Worst-Case Pending Bounds (Worse)"),
        Line2D([0], [0], color="#F59E0B", lw=2.0, marker="D", markersize=5.5, label="YE June 2025 Gap & Pending Bounds (Disjoint Prior Year)"),
        Line2D([0], [0], color=PAL["teal"], lw=2.6, marker="o", markersize=6.5, label="YE June 2026 Positive Deviant (Lower No-Suspect, Pending-Robust)"),
        Line2D([0], [0], color="#60A5FA", lw=2.0, marker="D", markersize=5.5, label="YE June 2025 Positive Deviant (Disjoint Prior Year)"),
    ]
    fig.legend(handles=leg2, loc="lower center", ncol=2, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.3, bbox_to_anchor=(0.51, 0.012))

    fig.suptitle(
        "Forensic Standardisation & Persistence: Separating Case-Mix Artifacts from Robust 2-Year Anomalies",
        fontsize=14.2, fontweight="bold", x=0.06, ha="left", y=0.955,
    )
    fig.text(
        0.06, 0.912,
        "Left: Direct standardisation flips 4 forces (Wiltshire, Suffolk, Dorset, Essex) across the 71.9% pooled line. "
        "Right: Exact code×quarter indirect gaps survive extreme pending reallocation across two disjoint years.",
        fontsize=9.1, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig2_case_mix_and_persistence.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def make_fig3_shoplifting_and_theft(results: dict[str, Any]) -> Path:
    """Left: 42-Force Shoplifting Charge vs No-Suspect; Right: Theft from Person & Robbery Collapse."""
    jun = results["periods"]["June 2026"]
    shop_ch = {r["force"]: r for r in jun["Shoplifting"]["charge"]["forces"] if r["qa_status"] == "OK"}
    shop_ns = {r["force"]: r for r in jun["Shoplifting"]["no_suspect"]["forces"] if r["qa_status"] == "OK"}
    tft_ch = [r for r in jun["Theft from the person"]["charge"]["forces"] if r["qa_status"] == "OK"]
    rob_ch = [r for r in jun["Robbery of personal property"]["charge"]["forces"] if r["qa_status"] == "OK"]

    fig = plt.figure(figsize=(16.0, 8.6))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.35, 1.0], height_ratios=[1.0, 1.0],
                          left=0.055, right=0.975, top=0.84, bottom=0.105, wspace=0.22, hspace=0.34)
    ax_s = fig.add_subplot(gs[:, 0])
    ax_t = fig.add_subplot(gs[0, 1])
    ax_r = fig.add_subplot(gs[1, 1])

    # --- LEFT PANEL: SHOPLIFTING CHARGE VS NO-SUSPECT SCATTER ---
    ch_vals = np.array([shop_ch[f]["raw_rate_pct"] for f in shop_ch])
    ns_vals = np.array([shop_ns[f]["raw_rate_pct"] for f in shop_ch])
    med_ch, med_ns = float(np.median(ch_vals)), float(np.median(ns_vals))
    iqr_ch = np.percentile(ch_vals, [25, 75])
    iqr_ns = np.percentile(ns_vals, [25, 75])

    ax_s.axvspan(iqr_ns[0], iqr_ns[1], color="#E2E8F0", alpha=0.35, zorder=0)
    ax_s.axhspan(iqr_ch[0], iqr_ch[1], color="#E2E8F0", alpha=0.35, zorder=0)
    ax_s.axvline(med_ns, color=PAL["steel"], lw=1.0, ls="--", alpha=0.75, zorder=1)
    ax_s.axhline(med_ch, color=PAL["steel"], lw=1.0, ls="--", alpha=0.75, zorder=1)

    # Diagonal constraint boundary: charge + no_suspect <= 100%
    xs = np.linspace(22, 74, 100)
    ax_s.plot(xs, 100 - xs, color="#94A3B8", lw=0.85, ls=":", alpha=0.7, zorder=1)
    ax_s.text(67.2, 33.4, "Charge + No-Suspect = 100%\n(below = Pending + Other)", fontsize=7.3, color=PAL["muted"], ha="center", rotation=-38)

    for f, rc in shop_ch.items():
        rn = shop_ns[f]
        n = rc["recorded"]
        sz = 38 + 260 * math.sqrt(n / 93195.0)
        if f == "Avon and Somerset":
            col, mk, zo = "#7C3AED", "^", 6
        elif rn["persistence_2yr"].get("pending_robust_worse_both_years", False):
            col, mk, zo = PAL["crimson"], "o", 6
        elif rc["persistence_2yr"].get("pending_robust_better_both_years", False) and rc["raw_rate_pct"] >= 33.5:
            col, mk, zo = PAL["teal"], "D", 6
        else:
            col, mk, zo = "#64748B", "o", 3
        ax_s.scatter([rn["raw_rate_pct"]], [rc["raw_rate_pct"]], s=sz, color=col, alpha=0.88, edgecolors="white", lw=0.9, marker=mk, zorder=zo)

    shop_anns = [
        ("Metropolitan Police", (-12, 16), "right", "Met Police (n=93,195)\n11.0% chg · 69.0% no-susp\n(MSF gap: −15.8pp chg)"),
        ("Bedfordshire", (-10, -14), "right", "Bedfordshire\n16.2% chg · 62.1%"),
        ("Hertfordshire", (-10, 12), "right", "Herts 19.7% chg"),
        ("Sussex", (-12, -10), "right", "Sussex 20.1% chg"),
        ("Avon and Somerset", (12, -8), "left", "Avon & Somerset (n=18,377)\n37.2% PENDING BACKLOG!\n(raw 28.8% no-susp illusory)"),
        ("Cheshire", (-10, 12), "right", "Cheshire #1\n36.7% chg (2.1% pend)"),
        ("Cambridgeshire", (12, 6), "left", "Cambridgeshire #2\n36.4% chg (0.9% pend)"),
        ("Durham", (10, -10), "left", "Durham 35.0% chg"),
        ("Norfolk", (6, 18), "left", "Norfolk 34.8% chg\n(28.3% no-susp, 1.7% pend)"),
        ("West Mercia", (10, -14), "left", "W. Mercia 33.8% chg"),
        ("Dorset", (10, -10), "left", "Dorset 29.9% chg"),
    ]
    for fname, (dx, dy), ha, lbl in shop_anns:
        rc, rn = shop_ch[fname], shop_ns[fname]
        ax_s.annotate(
            lbl, xy=(rn["raw_rate_pct"], rc["raw_rate_pct"]), xytext=(dx, dy),
            textcoords="offset points", ha=ha, va="center", fontsize=7.6,
            fontweight="bold" if fname in ("Metropolitan Police", "Avon and Somerset", "Cheshire", "Cambridgeshire", "Norfolk") else "normal",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.82),
            arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.65),
            zorder=8,
        )

    ax_s.set_xlim(23.5, 74.5)
    ax_s.set_ylim(7.5, 40.5)
    ax_s.set_xlabel("Outcome 18: No Suspect Identified (%)  [Median = 49.4%, IQR = 41.6–52.3%]")
    ax_s.set_ylabel("Outcome 1: Charge or Summons (%)  [Median = 27.4%, IQR = 23.5–30.9%]")
    ax_s.set_title("A. Shoplifting Across 42 Forces (n = 503,528; 3.4× Charge-Rate Spread)\nBubble Area ∝ Recorded Volume · Shaded Bands = Force IQR", loc="left", pad=10)
    ax_s.grid(True, color=PAL["grid"], lw=0.6)
    ax_s.spines["top"].set_visible(False)
    ax_s.spines["right"].set_visible(False)
    ax_s.text(
        0.02, 0.025,
        "DARK-FIGURE CAVEAT: Police-recorded shoplifting excludes unreported retail losses.\n"
        "High charge rates can coexist with selective reporting of CCTV/detained incidents.",
        transform=ax_s.transAxes, fontsize=7.5, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.3", fc="#FFFBEB", ec=PAL["amber"], lw=0.8),
    )

    # --- RIGHT TOP: THEFT FROM THE PERSON CHARGE COLLAPSE ---
    tft_sorted = sorted(tft_ch, key=lambda x: x["raw_rate_pct"])
    tft_rates = np.array([r["raw_rate_pct"] for r in tft_sorted])
    rng_j = np.random.default_rng(42)
    y_jit = rng_j.uniform(-0.24, 0.24, size=len(tft_rates))
    ax_t.boxplot(tft_rates, vert=False, positions=[0], widths=0.52, patch_artist=True,
                 boxprops=dict(facecolor="#E2E8F0", edgecolor=PAL["navy"], lw=1.0),
                 medianprops=dict(color=PAL["navy"], lw=1.8),
                 whiskerprops=dict(color=PAL["steel"]), capprops=dict(color=PAL["steel"]),
                 showfliers=False, zorder=1)
    for r, yj in zip(tft_sorted, y_jit):
        f = r["force"]
        sz = 26 + 220 * math.sqrt(r["recorded"] / 75626.0)
        col = PAL["crimson"] if f in ("Metropolitan Police", "London, City of") else (
            PAL["teal"] if f in ("Staffordshire", "Cheshire", "Leicestershire") else (
                PAL["amber"] if f == "Dorset" else "#64748B"
            )
        )
        ax_t.scatter([r["raw_rate_pct"]], [yj], s=sz, color=col, alpha=0.88, edgecolors="white", lw=0.7, zorder=4)

    pooled_tft = jun["Theft from the person"]["charge"]["national_42_summary"]["pooled_rate_pct"]
    ax_t.axvline(pooled_tft, color=PAL["crimson"], lw=1.4, ls="--", zorder=3)
    ax_t.text(pooled_tft + 0.12, 0.44, f"Pooled E&W: {pooled_tft:.2f}%\n(72.7% of vol in Met!)", fontsize=7.9, fontweight="bold", color=PAL["crimson"], va="top")

    # Annotations for Theft from Person
    tft_map = {r["force"]: (r["raw_rate_pct"], yj, r["recorded"], r["observed"]) for r, yj in zip(tft_sorted, y_jit)}
    for fname, (dx, dy), ha, lbl in [
        ("Metropolitan Police", (8, -42), "left", "Met Police: 0.68%\n(514 / 75,626)"),
        ("Dorset", (14, 30), "left", "Dorset: 1.42% (4/281)"),
        ("Cheshire", (6, -34), "center", "Cheshire: 3.56%"),
        ("Staffordshire", (-8, 22), "right", "Staffs #1: 7.81%\n(20/256; n small)"),
    ]:
        xv, yv, _, _ = tft_map[fname]
        ax_t.annotate(lbl, xy=(xv, yv), xytext=(dx, dy), textcoords="offset points",
                      ha=ha, va="center", fontsize=7.6,
                      fontweight="bold" if fname == "Metropolitan Police" else "normal",
                      bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85),
                      arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.65), zorder=7)

    ax_t.set_xlim(0.0, 8.6)
    ax_t.set_ylim(-0.62, 0.56)
    ax_t.set_yticks([])
    ax_t.set_xlabel("Outcome 1: Charge or Summons Rate (%)")
    ax_t.set_title("B. Theft from the Person (Code 39, n = 103,983)\nPooled Charge Collapse to 0.93% (Force Median = 1.54%)", loc="left", pad=8)
    ax_t.grid(axis="x", color=PAL["grid"], lw=0.6)
    ax_t.spines["top"].set_visible(False)
    ax_t.spines["right"].set_visible(False)
    ax_t.spines["left"].set_visible(False)
    ax_t.text(
        0.985, 0.05,
        "PHONE-THEFT GAP: Code 39 mixes phones, wallets & bags\nand omits robbery/burglary phones — NOT a phone-theft rate.",
        transform=ax_t.transAxes, ha="right", va="bottom", fontsize=7.2, color=PAL["ink"],
        bbox=dict(boxstyle="round,pad=0.26", fc="#EFF6FF", ec="#3B82F6", lw=0.8),
    )

    # --- RIGHT BOTTOM: ROBBERY OF PERSONAL PROPERTY ---
    rob_sorted = sorted(rob_ch, key=lambda x: x["raw_rate_pct"])
    rob_rates = np.array([r["raw_rate_pct"] for r in rob_sorted])
    y_jit2 = rng_j.uniform(-0.24, 0.24, size=len(rob_rates))
    ax_r.boxplot(rob_rates, vert=False, positions=[0], widths=0.52, patch_artist=True,
                 boxprops=dict(facecolor="#E2E8F0", edgecolor=PAL["navy"], lw=1.0),
                 medianprops=dict(color=PAL["navy"], lw=1.8),
                 whiskerprops=dict(color=PAL["steel"]), capprops=dict(color=PAL["steel"]),
                 showfliers=False, zorder=1)
    for r, yj in zip(rob_sorted, y_jit2):
        f = r["force"]
        sz = 26 + 220 * math.sqrt(r["recorded"] / 23098.0)
        col = PAL["crimson"] if f in ("Metropolitan Police", "Surrey", "Hertfordshire") else (
            PAL["teal"] if f in ("Cumbria", "South Wales", "Dyfed-Powys", "North Yorkshire") else "#64748B"
        )
        ax_r.scatter([r["raw_rate_pct"]], [yj], s=sz, color=col, alpha=0.88, edgecolors="white", lw=0.7, zorder=4)

    pooled_rob = jun["Robbery of personal property"]["charge"]["national_42_summary"]["pooled_rate_pct"]
    ax_r.axvline(pooled_rob, color=PAL["crimson"], lw=1.4, ls="--", zorder=3)
    ax_r.text(pooled_rob + 0.25, 0.44, f"Pooled E&W: {pooled_rob:.2f}% (Met = 41.9% of vol)", fontsize=7.8, fontweight="bold", color=PAL["crimson"], va="top")

    rob_map = {r["force"]: (r["raw_rate_pct"], yj, r["recorded"]) for r, yj in zip(rob_sorted, y_jit2)}
    for fname, (dx, dy), ha, lbl in [
        ("Metropolitan Police", (-6, -42), "left", "Met Police: 4.31%\n(996 / 23,098)"),
        ("West Midlands", (10, 36), "left", "W. Mids: 6.71%"),
        ("South Wales", (-14, 24), "right", "South Wales: 16.29%\n(n=442)"),
        ("Cumbria", (-14, -28), "right", "Cumbria: 17.54%\n(n=114, 16.7% pend)"),
    ]:
        xv, yv, _ = rob_map[fname]
        ax_r.annotate(lbl, xy=(xv, yv), xytext=(dx, dy), textcoords="offset points",
                      ha=ha, va="center", fontsize=7.6,
                      fontweight="bold" if fname in ("Metropolitan Police", "South Wales") else "normal",
                      bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85),
                      arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.65), zorder=7)

    ax_r.set_xlim(0.5, 19.2)
    ax_r.set_ylim(-0.62, 0.56)
    ax_r.set_yticks([])
    ax_r.set_xlabel("Outcome 1: Charge or Summons Rate (%)  [11.6% Pooled Pending]")
    ax_r.set_title("C. Robbery of Personal Property (Code 34B, n = 55,139)\nPooled Charge Rate = 6.05% (Force Median = 7.57%)", loc="left", pad=8)
    ax_r.grid(axis="x", color=PAL["grid"], lw=0.6)
    ax_r.spines["top"].set_visible(False)
    ax_r.spines["right"].set_visible(False)
    ax_r.spines["left"].set_visible(False)

    leg3 = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PAL["crimson"], markersize=8, label="2-Yr Pending-Robust Worse / London Volume Driver"),
        Line2D([0], [0], marker="D", color="w", markerfacecolor=PAL["teal"], markersize=7.5, label="Positive-Deviant High-Charge Leader"),
        Line2D([0], [0], marker="^", color="w", markerfacecolor="#7C3AED", markersize=8, label="Avon & Somerset (37.2% Pending Warning)"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#64748B", markersize=7, label="Other Territorial Forces (42-Force Clean Panel)"),
    ]
    fig.legend(handles=leg3, loc="lower center", ncol=4, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.1, bbox_to_anchor=(0.51, 0.015))
    fig.suptitle(
        "Shoplifting Dispersion & Personal-Theft Charge Collapse Across England and Wales",
        fontsize=14.4, fontweight="bold", x=0.055, ha="left", y=0.955,
    )
    fig.text(
        0.055, 0.912,
        "Home Office Police Recorded Crime & Outcomes (YE June 2026, 42 clean territorial forces; Humberside excluded on QA). "
        "Recorded cohort denominator throughout; inspect pending shares before ranking.",
        fontsize=9.1, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig3_shoplifting_and_theft_attrition.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def make_fig4_police_uk_matrix() -> Path:
    """Live Force x Month Police.uk Data Completeness & Home Office QA Diagnostic Matrix."""
    health = json.loads(POLICE_HEALTH_JSON.read_text(encoding="utf-8"))
    months: list[str] = health["metadata"]["window_months"]
    forces_raw: list[dict[str, Any]] = health["forces"]
    ho_flags = {f["force"].lower(): f for f in health["home_office_companion_qa_flags"]}

    # Encode cell state:
    # 0 = available (clean), 1 = available w/ official caveat, 2 = backfilled late, 3 = still missing / blackout
    status_codes = {"available": 0, "available_with_caveat": 1, "backfilled_late": 2, "still_missing": 3}

    def sort_key(f: dict[str, Any]) -> tuple[int, int, int, int, str]:
        has_caveat = 1 if f["known_issues"] else 0
        ss_miss = f["stop_and_search_missing_count"] if f["stop_and_search_applicable"] else 0
        return (
            -f["street_crime_still_missing_count"],
            -f["street_crime_backfilled_late_count"],
            -has_caveat,
            -ss_miss,
            f["name"],
        )

    forces_sorted = sorted(forces_raw, key=sort_key)
    n_f, n_m = len(forces_sorted), len(months)
    mat = np.zeros((n_f, n_m), dtype=int)

    for i, f in enumerate(forces_sorted):
        for j, m in enumerate(months):
            st = f["months"][m]["street_crime"]
            if st in ("missing", "still_missing"):
                mat[i, j] = 3
            elif st == "backfilled_late":
                mat[i, j] = 2
            elif st == "available_with_caveat":
                mat[i, j] = 1
            else:
                mat[i, j] = 0

    # Monthly counts across 45 providers
    monthly_miss = [int(np.sum(mat[:, j] == 3)) for j in range(n_m)]
    monthly_late = [int(np.sum(mat[:, j] == 2)) for j in range(n_m)]

    fig = plt.figure(figsize=(16.8, 14.2))
    gs = fig.add_gridspec(
        2, 2, height_ratios=[0.14, 1.0], width_ratios=[1.0, 0.36],
        left=0.165, right=0.985, top=0.865, bottom=0.105, wspace=0.025, hspace=0.06,
    )
    ax_top = fig.add_subplot(gs[0, 0])
    ax_hm = fig.add_subplot(gs[1, 0])
    ax_side = fig.add_subplot(gs[1, 1])
    ax_corner = fig.add_subplot(gs[0, 1])
    ax_corner.axis("off")

    # Top stacked bar: monthly initial-gap provider counts
    x_m = np.arange(n_m)
    ax_top.bar(x_m, monthly_miss, color=PAL["crimson"], width=0.72, label="Still missing")
    ax_top.bar(x_m, monthly_late, bottom=monthly_miss, color=PAL["amber"], width=0.72, label="Backfilled late")
    for j in range(n_m):
        tot = monthly_miss[j] + monthly_late[j]
        if tot > 0:
            ax_top.text(j, tot + 0.25, str(tot), ha="center", va="bottom", fontsize=7.2, color=PAL["ink"], fontweight="bold")
    ax_top.set_xlim(-0.5, n_m - 0.5)
    ax_top.set_ylim(0, max(monthly_miss[j] + monthly_late[j] for j in range(n_m)) + 2.2)
    ax_top.set_xticks([])
    ax_top.set_ylabel("Providers\nwith Gap", fontsize=8.3)
    ax_top.set_title("Monthly Police.uk Street-Crime Publication Gaps (45 Providers: 43 E&W + PSNI + BTP)", loc="left", fontsize=10.5, pad=6)
    ax_top.grid(axis="y", color=PAL["grid"], lw=0.6)
    ax_top.spines["top"].set_visible(False)
    ax_top.spines["right"].set_visible(False)

    # Corner KPI box: Permanent Court Outcomes Blackout
    blackout = health["permanent_blackouts_and_known_issues"]["court_outcomes_blackout"]
    ax_corner.text(
        0.02, 0.50,
        f"PERMANENT BLACKOUT\nCourt Outcomes Unavailable\nSince {blackout['unavailable_since']} ({blackout['months_elapsed_to_latest_release']} months!)\n"
        f"Latest API month: {health['metadata']['latest_available_month']} ({health['metadata']['reporting_lag_days_from_month_end']}d lag)",
        ha="left", va="center", fontsize=8.0, fontweight="bold", color="#7F1D1D",
        bbox=dict(boxstyle="round,pad=0.42", fc="#FEE2E2", ec=PAL["crimson"], lw=1.2),
    )

    # Main 45 x 24 heatmap
    from matplotlib.colors import ListedColormap
    cmap = ListedColormap(["#D1FAE5", "#93C5FD", "#FBBF24", "#DC2626"])
    ax_hm.imshow(mat, aspect="auto", cmap=cmap, vmin=0, vmax=3, interpolation="nearest")

    # Crisp white cell borders
    ax_hm.set_xticks(np.arange(n_m))
    ax_hm.set_xticklabels([m[2:] for m in months], rotation=45, ha="right", fontsize=7.8)
    ax_hm.set_yticks(np.arange(n_f))

    clean_labels = []
    for f in forces_sorted:
        nm = f["name"].replace(" Constabulary", "").replace(" Police Service", "").replace(" Police", "")
        if f["id"] == "btp":
            nm = "British Transport Police *"
        elif f["id"] == "northern-ireland":
            nm = "PSNI (Northern Ireland) †"
        elif f["id"] == "greater-manchester":
            nm = "Greater Manchester (GMP)"
        elif f["id"] == "metropolitan":
            nm = "Metropolitan Police"
        elif f["id"] == "city-of-london":
            nm = "City of London"
        clean_labels.append(nm)

    ax_hm.set_yticklabels(clean_labels, fontsize=7.9)
    for idx_y, tick in enumerate(ax_hm.get_yticklabels()):
        f = forces_sorted[idx_y]
        if f["street_crime_still_missing_count"] > 0:
            tick.set_color(PAL["crimson"])
            tick.set_fontweight("bold")
        elif f["street_crime_backfilled_late_count"] > 0 or f["known_issues"]:
            tick.set_color(PAL["navy"])
            tick.set_fontweight("bold")

    ax_hm.set_xticks(np.arange(-0.5, n_m, 1), minor=True)
    ax_hm.set_yticks(np.arange(-0.5, n_f, 1), minor=True)
    ax_hm.grid(which="minor", color="white", linestyle="-", linewidth=0.9)
    ax_hm.tick_params(which="minor", bottom=False, left=False)
    ax_hm.set_xlabel("Police.uk Publication Month (YY-MM · 24-Month Live Audit Window: 2024-11 to 2026-10)")

    # Annotate delay months inside backfilled-late cells
    for i, f in enumerate(forces_sorted):
        for j, m in enumerate(months):
            if mat[i, j] == 2:
                dl = f["months"][m].get("delay_months")
                if dl is not None:
                    ax_hm.text(j, i, f"+{dl}m", ha="center", va="center", fontsize=6.4, color="#78350F", fontweight="bold")
            elif mat[i, j] == 3 and i >= 2:
                ax_hm.text(j, i, "×", ha="center", va="center", fontsize=7.5, color="white", fontweight="bold")

    # Right diagnostic strip: Stop & Search Missing Months (/24) + Home Office QA Flags
    ax_side.set_ylim(n_f - 0.5, -0.5)
    ax_side.set_xlim(0, 12.0)
    ax_side.set_yticks([])
    ax_side.set_xticks([])
    ax_side.set_facecolor("#F8FAFC")
    ax_side.spines["top"].set_visible(False)
    ax_side.spines["right"].set_visible(False)
    ax_side.spines["bottom"].set_visible(False)
    ax_side.set_title("Stop & Search Gaps & Home Office / PUK QA", loc="left", fontsize=9.0, pad=5)

    ho_tag_map = {
        "humberside": "HO QA: Neg pending (28K)",
        "avon-and-somerset": "HO: 37.2% shop pend | No lat/lon",
        "devon-and-cornwall": "PUK: Outcomes unreliable (RMS)",
        "city-of-london": "HO MSF: No peer group",
        "greater-manchester": "PUK: 24/24 TOTAL BLACKOUT",
        "btp": "PUK: 20/24 outage (non-E&W)",
        "northern-ireland": "Do not sum w/ E&W or PSNI",
    }

    for i, f in enumerate(forces_sorted):
        ss_app = f["stop_and_search_applicable"]
        ss_m = f["stop_and_search_missing_count"] if ss_app else None
        # Draw mini bar for Stop & Search missing months (scale 0..2.4)
        if ss_app and ss_m is not None and ss_m > 0:
            bar_w = 2.4 * (ss_m / 24.0)
            bar_c = PAL["crimson"] if ss_m >= 12 else (PAL["amber"] if ss_m >= 3 else "#94A3B8")
            ax_side.barh(i, bar_w, height=0.62, left=0.15, color=bar_c, alpha=0.85)
            ax_side.text(bar_w + 0.25, i, f"S&S {ss_m}/24", va="center", ha="left", fontsize=6.8, color=PAL["ink"])
        elif not ss_app:
            ax_side.text(0.20, i, "S&S n/a", va="center", ha="left", fontsize=6.7, color=PAL["muted"])
        else:
            ax_side.text(0.20, i, "S&S 0/24", va="center", ha="left", fontsize=6.7, color="#059669")

        if f["id"] in ho_tag_map:
            is_crit = f["id"] in ("humberside", "greater-manchester", "btp")
            ax_side.text(
                4.85, i, ho_tag_map[f["id"]], va="center", ha="left", fontsize=6.7,
                fontweight="bold" if is_crit else "normal",
                color=PAL["crimson"] if is_crit else PAL["navy"],
            )

    # Legend at bottom
    leg4 = [
        mpatches.Patch(facecolor="#D1FAE5", edgecolor="#059669", label="Published on time (clean)"),
        mpatches.Patch(facecolor="#93C5FD", edgecolor="#2563EB", label="Published w/ official Police.uk QA caveat (A&S geocoding, D&C RMS outcomes)"),
        mpatches.Patch(facecolor="#FBBF24", edgecolor="#B45309", label="Missing at initial publication, backfilled late (+1m to +8m delay)"),
        mpatches.Patch(facecolor="#DC2626", edgecolor="#7F1D1D", label="Still missing / chronic blackout (GMP 24/24, BTP 20/24, Cumbria 2, Notts 1, Sussex 1)"),
    ]
    fig.legend(handles=leg4, loc="lower center", ncol=2, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.3, bbox_to_anchor=(0.54, 0.008))

    s44 = health["summary"]["forces_44_scope"]
    s45 = health["summary"]["providers_45_scope"]
    fig.suptitle(
        "Missing Data ≠ Falling Crime: Live Police.uk Upload Health & Home Office QA Diagnostic Matrix",
        fontsize=14.6, fontweight="bold", x=0.03, ha="left", y=0.968,
    )
    fig.text(
        0.03, 0.916,
        f"Live audit of data.police.uk API & changelog (as of {health['metadata']['latest_available_month']}, queried 27 Dec 2026): "
        f"{s45['street_crime_total_initial_gap_provider_months']} initial Street-Crime provider-month gaps ({s45['street_crime_still_missing_provider_months']} still missing, "
        f"{s44['street_crime_backfilled_late_force_months']} backfilled late).\n"
        f"Stop & Search: {s44['stop_and_search_ew43_missing_force_months']}/{s44['stop_and_search_ew43_total_force_months']} E&W force-months missing "
        f"({s44['latest_month_stop_and_search_ew43_missing_count']}/43 missing in {health['metadata']['latest_available_month']}). "
        "*BTP non-territorial; †PSNI Northern Ireland (Police Scotland absent from Police.uk by statute).",
        fontsize=8.6, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig4_police_uk_data_quality_matrix.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def main() -> None:
    setup_style()
    results = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    p1 = make_fig1_funnel(results)
    p2 = make_fig2_case_mix_and_persistence(results)
    p3 = make_fig3_shoplifting_and_theft(results)
    p4 = make_fig4_police_uk_matrix()
    for p in (p1, p2, p3, p4):
        print(f"Generated {p} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
