#!/usr/bin/env python3
"""Render two 300-DPI national charts from the revised statistical snapshot."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import LinearSegmentedColormap
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_V2 = BASE_DIR / "results" / "all_crime_revised.json"
FIG_DIR = BASE_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

PAL = {
    "ink": "#141D26",
    "muted": "#4B5563",
    "grid": "#E5E7EB",
    "bg": "#FFFFFF",
    "panel_bg": "#FAFBFD",
    "charge": "#0F766E",       # Deep teal (formal charge/summons)
    "oocd": "#89CFCA",         # Soft emerald (out-of-court disposal)
    "o14_16": "#A44B25",       # Amber (victim does not support O14+16)
    "o15": "#F59E0B",          # Warm gold (suspect ID, evidential difficulties O15)
    "o18": "#304F78",          # Crimson (no suspect identified O18)
    "other": "#C7CDDA",        # Cool slate (other finalised outcomes)
    "pending": "#63577F",      # Charcoal slate (not yet assigned / pending O0)
}


def setup_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.2,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.5,
        "axes.labelcolor": PAL["ink"],
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "xtick.color": PAL["muted"],
        "ytick.color": PAL["ink"],
        "text.color": PAL["ink"],
        "figure.facecolor": PAL["bg"],
        "axes.facecolor": PAL["panel_bg"],
        "savefig.facecolor": PAL["bg"],
        "savefig.dpi": 300,
    })


def short_offence(oid: str, name: str) -> str:
    m = {
        "all_recorded_crime": "All recorded crime, excluding fraud",
        "indictable_serious_composite": "Selected serious offences",
        "homicide": "Homicide",
        "unlawful_driving_death_injury": "Death/Serious Injury — Driving",
        "violence_with_injury": "Violence with Injury",
        "violence_without_injury": "Violence without Injury",
        "stalking_and_harassment": "Stalking & Harassment",
        "rape": "Rape",
        "other_sexual_offences": "Other Sexual Offences",
        "robbery_personal": "Robbery (Personal Property)",
        "robbery_business": "Robbery (Business Property)",
        "home_burglary": "Home Burglary",
        "burglary_unconnected": "Burglary of unconnected buildings",
        "burglary_business": "Business and community burglary",
        "vehicle_offences": "Vehicle Offences",
        "theft_from_person": "Theft from the Person",
        "bicycle_theft": "Bicycle Theft",
        "shoplifting": "Shoplifting",
        "other_theft": "All Other Theft Offences",
        "arson": "Arson",
        "trafficking_of_drugs": "Trafficking of Drugs",
        "possession_of_drugs": "Possession of Drugs",
        "possession_of_weapons": "Possession of Weapons",
        "public_order": "Public Order Offences",
        "misc_crimes_against_society": "Misc. Crimes Against Society",
    }
    return m.get(oid, name)


def make_fig5_outcome_anatomy(data: dict[str, Any]) -> Path:
    """Outcome distributions across 28 overlapping groups."""
    anat_map = {a["offence_id"]: a for a in data["national_outcome_anatomy_ye_jun2026"]}

    # Structured ordering into 3 clear empirical attrition regimes + 5 headline composites at top
    ordered_groups: list[tuple[str | None, list[str]]] = [
        (None, ["all_recorded_crime", "indictable_serious_composite", "all_burglary", "all_robbery", "criminal_damage_and_arson"]),
        ("DEATHS, SERIOUS DRIVING OFFENCES, WEAPONS AND DRUGS", [
            "homicide",
            "unlawful_driving_death_injury",
            "possession_of_weapons",
            "possession_of_drugs",
            "trafficking_of_drugs",
            "misc_crimes_against_society",
        ]),
        ("VIOLENCE, SEXUAL OFFENCES AND PUBLIC ORDER", [
            "violence_with_injury",
            "violence_without_injury",
            "stalking_and_harassment",
            "rape",
            "other_sexual_offences",
            "public_order",
        ]),
        ("THEFT, ROBBERY, BURGLARY AND ARSON", [
            "shoplifting",
            "robbery_business",
            "robbery_personal",
            "burglary_business",
            "home_burglary",
            "arson",
            "other_theft",
            "vehicle_offences",
            "theft_from_person",
            "bicycle_theft",
            "burglary_unconnected",
        ]),
    ]

    # Build row positions with clean spacing for regime headers
    rows: list[dict[str, Any]] = []
    y_cursor = 0.0
    for header, ids in ordered_groups:
        if header is not None:
            y_cursor += 0.55
            rows.append({"kind": "header", "y": y_cursor, "text": header})
            y_cursor += 0.65
        for oid in ids:
            rows.append({"kind": "bar", "y": y_cursor, "item": anat_map[oid]})
            y_cursor += 1.0
        if header is None:
            y_cursor += 0.35

    max_y = y_cursor + 0.3

    fig, ax = plt.subplots(figsize=(16.2, 14.4))
    fig.subplots_adjust(left=0.215, right=0.779, top=0.875, bottom=0.095)

    bucket_order = [
        ("charge_pct", PAL["charge"], "Charged or summonsed (1)"),
        ("oocd_pct", PAL["oocd"], "Out-of-court disposal (2–3, 6–8)"),
        ("evidential_victim_nosupport_pct", PAL["o14_16"], "Victim does not support action (14, 16)"),
        ("evidential_suspect_id_pct", "#FBBF24", "Suspect identified, evidential difficulties (15)"),
        ("no_suspect_pct", PAL["o18"], "No suspect identified (18)"),
        ("other_outcomes_pct", PAL["other"], "Other assigned outcomes"),
        ("pending_pct", PAL["pending"], "Still awaiting outcome (0)"),
    ]

    bar_rows = [r for r in rows if r["kind"] == "bar"]
    yticks = []
    ylabels = []

    for r in rows:
        y = r["y"]
        if r["kind"] == "header":
            ax.axhline(y - 0.35, color="#CBD5E1", lw=0.9, ls="-", zorder=1)
            ax.text(
                0.0, y + 0.05, r["text"],
                ha="left", va="center", fontsize=8.4, fontweight="bold",
                color="#1E3A5F", zorder=5,
            )
            continue

        item = r["item"]
        oid = item["offence_id"]
        bp = item["buckets_pct"]
        is_comp = item["is_composite"]
        bh = 0.74 if is_comp else 0.70

        left = 0.0
        for bkey, bcol, _ in bucket_order:
            w = bp[bkey]
            ax.barh(y, w, left=left, height=bh, color=bcol, edgecolor="white", linewidth=0.55, zorder=3)
            # Clean in-bar percentage label when segment >= 6.8%
            if w >= 6.8:
                txt_col = "white" if bkey in ("charge_pct", "no_suspect_pct", "pending_pct", "evidential_victim_nosupport_pct") else PAL["ink"]
                ax.text(
                    left + w / 2.0, y, f"{w:.0f}%" if w >= 9.5 else f"{w:.1f}%",
                    ha="center", va="center", fontsize=7.2, fontweight="bold" if bkey == "charge_pct" else "normal",
                    color=txt_col, zorder=5,
                )
            left += w

        if is_comp:
            # Subtle border highlight on the two headline composites
            ax.barh(y, 100.0, left=0.0, height=bh, fill=False, edgecolor=PAL["ink"], linewidth=1.2, zorder=6)

        yticks.append(y)
        ylabels.append(short_offence(oid, item["offence"]))

        for x, v in ((112, f"{item['territorial_43_recorded']:,}"),
                     (122, f"{bp['charge_pct']:.1f}%"),
                     (132, f"{bp['pending_pct']:.1f}%")):
            ax.text(x, y, v, ha="right", va="center", fontsize=8.7,
                    fontweight="bold" if is_comp else "normal", clip_on=False)

    ax.set_yticks(yticks)
    ax.set_yticklabels(ylabels, fontsize=8.5)
    for idx_t, tick in enumerate(ax.get_yticklabels()):
        if idx_t < 5:
            tick.set_fontweight("bold")
            tick.set_color("#0F172A")

    ax.set_xlim(0, 100)
    ax.set_ylim(max_y, -0.8)
    ax.set_xlabel("Share of recorded offences (%)")
    ax.grid(axis="x", color=PAL["grid"], lw=0.6, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Header for right-hand summary column
    for x, v in ((112, "Recorded"), (122, "Charged¹"), (132, "Pending")):
        ax.text(x, -0.7, v, ha="right", va="center", fontsize=8.5,
                fontweight="bold", color="#1E3A5F", clip_on=False)

    leg_handles = [mpatches.Patch(facecolor=c, edgecolor="white", label=lbl) for _, c, lbl in bucket_order]
    fig.legend(
        handles=leg_handles, loc="lower center", ncol=4, frameon=True,
        facecolor="white", edgecolor="#CBD5E1", fontsize=9.0, bbox_to_anchor=(0.50, 0.012),
    )

    fig.suptitle(
        "Police outcomes for recorded offences in England and Wales",
        fontsize=20.0, fontweight="bold", x=0.03, ha="left", y=0.962,
    )
    fig.text(
        0.03, 0.918,
        "Year ending June 2026   /   43 territorial police forces   /   5,152,584 recorded offences excluding fraud   /   Home Office, 22 October 2026\n"
        "The first five rows overlap with groups below. Selected serious offences are a project grouping. Do not add rows together.   ¹ Includes summonses. Convictions require separate court data.",
        fontsize=10, linespacing=1.5, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig5_all_crime_outcome_anatomy.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def make_fig6_indictable_heatmap(data: dict[str, Any]) -> Path:
    """Smoothed charge-rate differences for 43 territorial forces and 13 offence groupings."""
    jun = data["periods"]["June 2026"]
    profiles = data["force_profiles"]

    cols = [
        ("indictable_serious_composite", "Selected\nserious"),
        ("violence_with_injury", "Violence\nw/ Injury"),
        ("rape", "Rape\n(34% pend)"),
        ("other_sexual_offences", "Other\nSexual"),
        ("stalking_and_harassment", "Stalking &\nHarass."),
        ("robbery_personal", "Robbery\n(Personal)"),
        ("robbery_business", "Robbery\n(Business)"),
        ("home_burglary", "Home\nBurglary"),
        ("burglary_unconnected", "Unconn.\nBurglary"),
        ("vehicle_offences", "Vehicle\nOffences"),
        ("shoplifting", "Shoplifting"),
        ("possession_of_weapons", "Weapons\nPoss."),
        ("trafficking_of_drugs", "Drug\nTrafficking"),
    ]
    n_c = len(cols)

    # Sort the 42 clean-composite forces strictly by Indictable Composite shrunken charge gap;
    # place Humberside (QA withheld on Indictable Composite & Home Burglary) in a clearly separated
    # final row so a QA-withheld force is never misread as ranked on the Indictable Composite column.
    all_forces = sorted(profiles.keys())
    clean_comp_forces = [
        f for f in all_forces
        if jun["indictable_serious_composite"]["charge"]["forces"][f]["qa_status"] == "OK"
    ]
    qa_comp_forces = [f for f in all_forces if f not in clean_comp_forces]
    clean_comp_forces.sort(
        key=lambda f: float(jun["indictable_serious_composite"]["charge"]["forces"][f]["shrunk_gap_pp"]),
        reverse=True,
    )
    forces_sorted = clean_comp_forces + qa_comp_forces
    n_f = len(forces_sorted)
    n_clean_ranked = len(clean_comp_forces)

    mat = np.full((n_f, n_c), np.nan, dtype=float)
    qa_mask = np.zeros((n_f, n_c), dtype=bool)
    pr_better = np.zeros((n_f, n_c), dtype=bool)
    pr_worse = np.zeros((n_f, n_c), dtype=bool)

    for i, f in enumerate(forces_sorted):
        for j, (oid, _) in enumerate(cols):
            r = jun[oid]["charge"]["forces"][f]
            if r["qa_status"] != "OK" or r["shrunk_gap_pp"] is None:
                qa_mask[i, j] = True
                continue
            mat[i, j] = float(r["shrunk_gap_pp"])
            p2 = r["persistence_2yr"]
            if p2.get("pr_better_2yr", False) and r["shrunk_gap_pp"] >= 2.0:
                pr_better[i, j] = True
            elif p2.get("pr_worse_2yr", False) and r["shrunk_gap_pp"] <= -2.0:
                pr_worse[i, j] = True

    fig = plt.figure(figsize=(16.6, 14.4))
    gs = fig.add_gridspec(
        1, 2, width_ratios=[1.0, 0.24],
        left=0.145, right=0.98, top=0.865, bottom=0.085, wspace=0.03,
    )
    ax = fig.add_subplot(gs[0, 0])
    ax_bar = fig.add_subplot(gs[0, 1])

    # Custom diverging colormap: Crimson (deficit) -> Clean White (0) -> Deep Teal (positive deviant)
    cmap = LinearSegmentedColormap.from_list(
        "obs_div",
        ["#8D3713", "#C06429", "#F3CFAF", "#F8FAFC", "#96D5D2", "#197977", "#13434B"],
        N=256,
    )
    cmap.set_bad(color="#E2E8F0")

    vmax = 15.0
    im = ax.imshow(np.clip(mat, -vmax, vmax), aspect="auto", cmap=cmap, vmin=-vmax, vmax=vmax, interpolation="nearest")

    # White cell borders + separator after column 0 (Indictable Composite)
    ax.set_xticks(np.arange(n_c))
    ax.set_xticklabels([lbl for _, lbl in cols], fontsize=8.0, fontweight="bold")
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(n_f))

    f_labels = []
    for i, f in enumerate(forces_sorted):
        nm = f.replace("London, City of", "City of London")
        f_labels.append(nm)
    ax.set_yticklabels(f_labels, fontsize=8.0)

    ax.set_xticks(np.arange(-0.5, n_c, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, n_f, 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=1.0)
    ax.tick_params(which="minor", bottom=False, left=False, top=False)
    ax.axvline(0.5, color=PAL["ink"], lw=1.8, zorder=5)
    if n_clean_ranked < n_f:
        ax.axhline(n_clean_ranked - 0.5, color="#1E3A5F", lw=1.6, ls="--", zorder=6)

    # Cell annotations: exact shrunk gap in pp + marker (* = 2yr PR better, ! = 2yr PR worse, QA = withheld)
    for i in range(n_f):
        for j in range(n_c):
            if qa_mask[i, j]:
                ax.text(j, i, "QA", ha="center", va="center", fontsize=7.0, fontweight="bold", color="#475569")
                continue
            v = mat[i, j]
            if abs(v) >= 2.0 or pr_better[i, j] or pr_worse[i, j]:
                mark = "•" if pr_better[i, j] or pr_worse[i, j] else ""
                txt_c = "white" if abs(v) >= 9.5 else PAL["ink"]
                ax.text(
                    j, i, f"{v:+.1f}{mark}",
                    ha="center", va="center",
                    fontsize=6.6 if len(f"{v:+.1f}{mark}") > 5 else 6.9,
                    fontweight="bold" if (pr_better[i, j] or pr_worse[i, j] or abs(v) >= 8.0) else "normal",
                    color=txt_c,
                )

    # Right sidebar: All-Crime Per-100k Population Rate (ONS mid-2025)
    ax_bar.set_ylim(n_f - 0.5, -0.5)
    rates_100k = [profiles[f]["all_recorded_crime_ye26"]["rate_per_100k"] for f in forces_sorted]
    max_r = max(r for r in rates_100k if r is not None)
    ax_bar.set_xlim(0, max_r * 1.28)
    ax_bar.set_yticks([])
    ax_bar.xaxis.tick_top()
    ax_bar.set_xlabel("Non-fraud crimes per 100k\nresidents (ONS mid-2025)", fontsize=8.0, fontweight="bold", labelpad=6)
    ax_bar.xaxis.set_label_position("top")
    ax_bar.tick_params(axis="x", labelsize=7.5)
    ax_bar.set_facecolor("#F8FAFC")
    ax_bar.spines["bottom"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.grid(axis="x", color=PAL["grid"], lw=0.6)

    for i, (f, r100) in enumerate(zip(forces_sorted, rates_100k)):
        if r100 is None:
            ax_bar.text(300, i, "Resident rate withheld", ha="left", va="center", fontsize=7.0, fontweight="bold", color="#7C3AED")
        else:
            bc = "#365675"
            ax_bar.barh(i, r100, height=0.66, color=bc, alpha=0.82, zorder=3)
            ax_bar.text(r100 + 220, i, f"{r100:,.0f}", ha="left", va="center", fontsize=6.8, color=PAL["ink"])

    # Horizontal colorbar at bottom
    cax = fig.add_axes([0.16, 0.038, 0.56, 0.017])
    cbar = fig.colorbar(im, cax=cax, orientation="horizontal", extend="both")
    cbar.set_label(
        "Smoothed difference in percentage points, colour clipped at ±15.   "
        "• Same direction under both annual pending-case extremes.   QA = comparison withheld.",
        fontsize=8.1, labelpad=4,
    )
    cbar.ax.tick_params(labelsize=8.0)

    fig.suptitle(
        "Where charge and summons rates differ from the expected rate",
        fontsize=19.0, fontweight="bold", x=0.03, ha="left", y=0.968,
    )
    fig.text(
        0.03, 0.928,
        "England and Wales   /   Year ending June 2026   /   Home Office, 22 October 2026   /   Forces ordered by the gap for a custom selection of serious offences.\n"
        "Rates account for offence code and quarter, with a wider category for unmatched codes. Labels show gaps of at least 2 points. Differences can reflect recording practice or case maturity.",
        fontsize=9.8, linespacing=1.5, color=PAL["muted"],
    )

    out_path = FIG_DIR / "fig6_national_indictable_scorecard_heatmap.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path


def main() -> None:
    setup_style()
    data = json.loads(RESULTS_V2.read_text(encoding="utf-8"))
    p5 = make_fig5_outcome_anatomy(data)
    p6 = make_fig6_indictable_heatmap(data)
    for p in (p5, p6):
        print(f"Generated {p} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
