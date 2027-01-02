#!/usr/bin/env python3
"""Figures 11 and 12 from the pooled accommodation study."""
from __future__ import annotations

import json
import textwrap
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, GRID = "#141D26", "#4B5563", "#E5E7EB"
NAVY, TEAL, GREY, AMBER = "#1E3A5F", "#0F766E", "#94A3B8", "#B7791F"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9.5, "axes.titlesize": 11.5, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.titlepad": 12, "axes.edgecolor": "#CBD5E1", "axes.spines.top": False,
    "axes.spines.right": False, "xtick.color": MUTED, "ytick.color": INK, "text.color": INK,
    "axes.labelcolor": MUTED, "axes.facecolor": "#FAFBFD", "savefig.dpi": 300, "legend.frameon": False,
})
LIMIT = ("Area totals do not show who offended or who was harmed, and an association does not establish cause. "
         "This study is for informing policy and shows no individual area or premises.")


def signed(v):
    r = int(abs(v) * 10 + 0.5 + 1e-9) / 10
    return ("−" if v < 0 else "+") + f"{r:.1f}%"


def frame(title, subtitle, note):
    fig = plt.figure(figsize=(15, 9.4))
    fig.text(0.04, 0.955, title, fontsize=18, weight="bold", va="top")
    fig.text(0.04, 0.905, subtitle, fontsize=11, color=MUTED, va="top")
    fig.text(0.04, 0.022, "\n".join(textwrap.wrap(LIMIT + " " + note, 190)), fontsize=8.3, color=MUTED, va="bottom")
    return fig


def forest(ax, labels, series, xlabel, offsets):
    """series: list of (name, colour, marker, [effect, ...])."""
    y = np.arange(len(labels))[::-1]
    ax.axvline(0, color=INK, lw=1)
    for (name, colour, marker, rows), off in zip(series, offsets):
        for yi, r in zip(y + off, rows):
            ax.plot([r["low"], r["high"]], [yi, yi], color=colour, lw=2, solid_capstyle="round")
            ax.plot(r["estimate"], yi, marker, color=colour, ms=7, mec="white", mew=0.8)
    ax.set_yticks(y, labels)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.6, len(labels) - 0.4)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    ax.set_xlabel(xlabel)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, steps=[1, 2, 5, 10]))
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%".replace("-", "−") if v else "0")
    if len(series) > 1:
        ax.legend(handles=[Line2D([], [], color=c, marker=m, lw=2, label=n) for n, c, m, _ in series],
                  loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(series), fontsize=9, borderaxespad=0.2)
        ax.set_title(ax.get_title(loc="left"), loc="left", pad=30)


def save(fig, name):
    path = ROOT / "figures" / name
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    print(path.relative_to(ROOT))


def fig11(r):
    keys = list(r["outcomes"])
    labels = [r["outcomes"][k] for k in keys]
    pick = lambda fam, e: [next(x for x in r[fam] if x["exposure"] == e and x["outcome"] == k) for k in keys]
    clear = sum(x["reading"] != "none" for x in r["within"])
    head = ("Changes in asylum accommodation show no clear link with recorded crime" if not clear
            else f"{clear} of 12 comparisons show an association between asylum accommodation and recorded crime")
    fig = frame(head, f"{r['within'][0]['areas']} local areas in England and Wales, January 2023 to June 2026. "
                "Estimates with 95% intervals for one more accommodated person per 1,000 residents.",
                "Sources: Home Office Asy_D11 (26 Nov 2026) and police recorded crime (22 Oct 2026); ONS population "
                "estimates and Census 2021. Contains public sector information licensed under the Open Government Licence v3.0.")
    gs = fig.add_gridspec(2, 2, left=0.16, right=0.97, top=0.80, bottom=0.13, hspace=0.55, wspace=0.12,
                          height_ratios=[1.25, 1])
    a, b = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
    a.set_title("A. Changes within the same area (main test)")
    forest(a, labels, [("Hotel", NAVY, "o", pick("within", "hotel")),
                       ("Dispersal", TEAL, "s", pick("within", "dispersal"))],
           "Difference in recorded offences. No result is clear after allowing for 12 tests"
           if not clear else "Difference in recorded offences", [0.16, -0.16])
    b.set_title("B. Differences between areas, dispersal accommodation")
    rows = pick("between", "dispersal")
    forest(b, [""] * len(keys), [("Unadjusted", GREY, "o", [x["unadjusted"] for x in rows]),
                                 ("Adjusted for density, unemployment, students, region", TEAL, "s",
                                  [x["adjusted"] for x in rows])],
           "Difference in recorded offences per resident, July 2025 to June 2026", [0.16, -0.16])

    c, d = fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[1, 1])
    trend = r["context"]["asylum_trend"]
    when = [datetime.strptime(t[0], "%Y-%m") for t in trend]
    for i, (name, colour) in enumerate([("Hotel", NAVY), ("Dispersal", TEAL), ("Other", AMBER)], 1):
        v = [t[i] for t in trend]
        c.plot(when, v, color=colour, lw=2.2)
        c.annotate(f"{name} {v[-1]:,}", (when[-1], v[-1]), xytext=(6, 6 if i == 1 else -6 if i == 3 else 0),
                   textcoords="offset points", va="center", color=colour, weight="bold", fontsize=9)
    c.set_title("C. People in asylum accommodation, UK")
    c.set_ylim(0, 80000)
    c.set_xlim(when[0], datetime(2027, 12, 1))
    c.xaxis.set_major_locator(mdates.YearLocator())
    c.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    c.set_xticks([datetime(y, 1, 1) for y in range(2023, 2027)])
    c.yaxis.set_major_formatter(lambda v, _: f"{v / 1000:.0f}k")
    c.grid(axis="y", color=GRID)

    row = pick("within", "hotel")[0]
    pts = np.array(row["bins"])
    d.axhline(0, color=INK, lw=1)
    slope = np.log1p(row["estimate"] / 100)
    xs = np.array([pts[0, 0], pts[-1, 0]])
    d.plot(xs, 100 * np.expm1(slope * xs), color=NAVY, lw=1.5, ls="--")
    d.scatter(pts[:, 0], 100 * np.expm1(pts[:, 1]), color=NAVY, s=42, zorder=3)
    d.set_ylim(-3, 3)
    d.set_title("D. Hotel accommodation and all recorded crime, same area")
    d.set_xlabel("People in hotels per 1,000 residents, relative to the area's own average")
    d.set_ylabel("Recorded offences (%)")
    d.grid(color=GRID)
    d.text(0.02, 0.06, "Each point averages a tenth of all area-quarters", transform=d.transAxes, color=MUTED, fontsize=8.5)
    save(fig, "fig11_asylum_accommodation_and_crime.png")


def fig12(r):
    labels = [r["outcomes"][x["outcome"]] for x in r["hmo"]]
    fig = frame("Shared housing and recorded crime across English local areas",
                f"{r['hmo'][0]['areas']} local areas, April 2024 to March 2025. Difference in recorded offences per resident "
                "where there are twice as many houses in multiple occupation (HMOs) per resident.",
                "HMO counts are council estimates and many are rounded. Comparisons between areas cannot rule out other "
                "differences, such as private renting, turnover of residents or busy town centres. Sources: MHCLG Local "
                "Authority Housing Statistics 2024-25; Home Office; ONS. Open Government Licence v3.0.")
    gs = fig.add_gridspec(2, 2, left=0.16, right=0.97, top=0.80, bottom=0.13, hspace=0.5, wspace=0.42,
                          width_ratios=[1.5, 1])
    a = fig.add_subplot(gs[:, 0])
    a.set_title("A. Before and after adjustment")
    forest(a, labels, [("Unadjusted", GREY, "o", [x["unadjusted"] for x in r["hmo"]]),
                       ("Adjusted for density, unemployment, students, region", NAVY, "s",
                        [x["adjusted"] for x in r["hmo"]])],
           "Difference in recorded offences per resident (95% interval)", [0.15, -0.15])
    for yi, x in zip(np.arange(len(labels))[::-1], r["hmo"]):
        a.annotate(signed(x["adjusted"]["estimate"]), (x["adjusted"]["high"], yi - 0.15), xytext=(6, 0),
                   textcoords="offset points", va="center", color=NAVY, fontsize=9, weight="bold")

    b = fig.add_subplot(gs[0, 1])
    regions = sorted(r["context"]["hmo_regions"]["rows"], key=lambda x: x["per_1000"])
    b.barh([x["place"].replace(" and The ", " & ") for x in regions], [x["per_1000"] for x in regions], color=TEAL)
    for i, x in enumerate(regions):
        b.text(x["per_1000"] + 0.2, i, f"{x['per_1000']:.1f}", va="center", fontsize=8.5)
    b.set_xlim(0, max(x["per_1000"] for x in regions) * 1.15)
    b.set_title("B. Estimated HMOs per 1,000 residents")
    b.tick_params(axis="y", length=0)

    c = fig.add_subplot(gs[1, 1])
    trend = r["context"]["hmo_trend"]
    years = [int(t[0][:4]) + 1 for t in trend]
    c.plot(years, [t[1] for t in trend], color=NAVY, lw=2.2, marker="o", ms=4, label="Estimated HMOs")
    c.plot(years, [t[2] for t in trend], color=AMBER, lw=2.2, marker="o", ms=4, label="With a mandatory licence")
    c.set_ylim(0, 700000)
    c.yaxis.set_major_formatter(lambda v, _: f"{v / 1000:.0f}k")
    c.set_xticks(years[::3])
    c.grid(axis="y", color=GRID)
    c.legend(loc="upper left", ncol=2, fontsize=8.5)
    c.set_title("C. England, at 31 March each year")
    c.set_xlabel("Mandatory licensing widened in October 2018")
    save(fig, "fig12_shared_housing_and_crime.png")


if __name__ == "__main__":
    result = json.loads((ROOT / "site/data/accommodation.json").read_text(encoding="utf-8"))
    fig11(result)
    fig12(result)
