#!/usr/bin/env python3
"""Pooled area-level associations between accommodation and recorded crime.

Implements data/accommodation/PROTOCOL.md. Output holds pooled estimates only.

  python -m stats.accommodation          # write site/data/accommodation.json
  python -m stats.accommodation --check  # recompute and compare
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data/accommodation"
CRIME = ROOT / "data/historical/csp_quarterly_2015_2026.csv"
OUT = ROOT / "site/data/accommodation.json"

THEFT = ["All burglary", "Vehicle offences", "Theft from the person", "Bicycle theft", "Shoplifting",
         "All other theft offences"]
OUTCOMES = {
    "all": ("All recorded crime", ["All recorded crime (excl. fraud)"]),
    "violence": ("Violence against the person", ["Violence against the person"]),
    "theft": ("Theft offences", THEFT),
    "shoplifting": ("Shoplifting", ["Shoplifting"]),
    "public_order": ("Public order", ["Public order offences"]),
    "damage": ("Criminal damage and arson", ["Criminal damage and arson"]),
}
EXPOSURES = {"hotel": "Hotel accommodation", "dispersal": "Dispersal accommodation"}
KINDS = ["hotel", "dispersal", "other"]
MAX_UNASSIGNED = 0.10
COVARIATES = ["log_density", "unemployed_pct", "students_pct"]


def quarters(first, last):
    return [f"{p.year}-{p.month:02d}" for p in pd.period_range(first, last, freq="M") if p.month % 3 == 0]


PANEL = quarters("2023-03", "2026-06")
ASYLUM_YEAR = quarters("2025-09", "2026-06")
HMO_YEAR = quarters("2024-06", "2025-03")


# ------------------------------------------------------------------ estimation

def demean(values, groups, weights, tol=1e-11):
    """Remove weighted group means for one or more sets of fixed effects."""
    out = np.array(values, dtype=float)
    totals = [np.bincount(g, weights) for g in groups]
    for _ in range(10000):
        before = out.copy()
        for g, total in zip(groups, totals):
            for j in range(out.shape[1]):
                out[:, j] -= (np.bincount(g, weights * out[:, j]) / total)[g]
        if len(groups) == 1 or np.max(np.abs(out - before)) < tol:
            return out
    raise RuntimeError("Fixed effects did not converge")


def codes(series):
    return pd.factorize(series)[0]


def wls(y, X, w):
    sw = np.sqrt(w)
    Xw, yw = X * sw[:, None], y * sw
    bread = np.linalg.inv(Xw.T @ Xw)
    beta = bread @ (Xw.T @ yw)
    return beta, y - X @ beta, bread


def clustered(y, X, w, cluster, effects, extra_k):
    """Fixed-effects WLS with CR1 standard errors clustered by `cluster`."""
    Z = demean(np.column_stack([y, X]), effects, w)
    yc, Xc = Z[:, 0], Z[:, 1:]
    beta, resid, bread = wls(yc, Xc, w)
    g = codes(cluster)
    scores = np.zeros((g.max() + 1, X.shape[1]))
    np.add.at(scores, g, Xc * (w * resid)[:, None])
    n, G, k = len(y), len(scores), X.shape[1] + extra_k
    cov = bread @ (scores.T @ scores) @ bread * (G / (G - 1)) * ((n - 1) / (n - k))
    return {"beta": beta, "se": np.sqrt(np.diag(cov)), "df": G - 1, "y": yc, "X": Xc, "w": w, "n": n, "areas": G}


def robust(y, X, w):
    """WLS with an intercept and HC3 standard errors."""
    X1 = np.column_stack([X, np.ones(len(y))])
    beta, resid, bread = wls(y, X1, w)
    Xw = X1 * np.sqrt(w)[:, None]
    leverage = np.einsum("ij,jk,ik->i", Xw, bread, Xw)
    scores = Xw * (np.sqrt(w) * resid / (1 - leverage))[:, None]
    cov = bread @ (scores.T @ scores) @ bread
    return {"beta": beta, "se": np.sqrt(np.diag(cov)), "df": len(y) - X1.shape[1], "y": y, "X": X1, "w": w,
            "n": len(y), "areas": len(y)}


def holm(pvalues):
    order = np.argsort(pvalues, kind="stable")
    adjusted, running = np.empty(len(pvalues)), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def pct(b):
    return round(100 * math.expm1(b), 2) + 0.0


def pval(p):
    return float(f"{p:.4g}")


def effect(fit, i):
    b, se, df = float(fit["beta"][i]), float(fit["se"][i]), fit["df"]
    half = stats.t.ppf(0.975, df) * se
    return {"estimate": pct(b), "low": pct(b - half), "high": pct(b + half),
            "p": pval(2 * stats.t.sf(abs(b / se), df)), "_b": b, "_p": float(2 * stats.t.sf(abs(b / se), df))}


def bins(fit, i, shift=(0.0, 0.0), count=10):
    """Weighted means in ten equal groups after removing the other regressors."""
    others = np.delete(np.arange(fit["X"].shape[1]), i)
    x, w = fit["X"][:, i], fit["w"]
    y = fit["y"] - fit["X"][:, others] @ fit["beta"][others]
    if others.size:
        x = x - fit["X"][:, others] @ wls(x, fit["X"][:, others], w)[0]
    x, y = x + shift[0], y + shift[1]
    groups = np.array_split(np.argsort(x, kind="stable"), count)
    return [[round(float(np.average(x[g], weights=w[g])), 3), round(float(np.average(y[g], weights=w[g])), 4)]
            for g in groups]


# ------------------------------------------------------------------------ data

def load():
    areas = pd.read_csv(INPUTS / "areas.csv").set_index("area")
    areas["log_density"] = np.log(areas["density"])
    lookup = {c: a for a, csps in areas["csps"].items() for c in csps.split("|")}
    crime = pd.read_csv(CRIME, usecols=["quarter_end", "force", "csp_harmonised", "is_unassigned_csp",
                                        "offence_category", "recorded"])
    crime = crime[crime.quarter_end >= "2023-03"]
    total = crime[crime.offence_category == OUTCOMES["all"][1][0]]
    share = (total[total.is_unassigned_csp == 1].groupby(["force", "quarter_end"]).recorded.sum()
             / total.groupby(["force", "quarter_end"]).recorded.sum()).fillna(0)
    crime = crime[crime.csp_harmonised.isin(lookup)].assign(area=lambda d: d.csp_harmonised.map(lookup))
    wide = crime.pivot_table(index=["area", "quarter_end"], columns="offence_category", values="recorded",
                             aggfunc="sum", fill_value=0)
    counts = pd.DataFrame({k: wide[cols].sum(axis=1) for k, (_, cols) in OUTCOMES.items()})
    counts.index.names = ["area", "quarter"]
    return areas, counts, share[share > MAX_UNASSIGNED]


def exposure(areas):
    raw = pd.read_csv(INPUTS / "asylum_support.csv")
    span = quarters("2022-12", raw.quarter.max())
    index = pd.MultiIndex.from_product([areas.index, span], names=["area", "quarter"])
    stock = raw.set_index(["area", "quarter"])[KINDS].reindex(index, fill_value=0).astype(float)
    rate = stock.div(areas.population.reindex(index.get_level_values(0)).to_numpy(), axis=0) * 1000
    return (rate + rate.groupby(level=0).shift(1)) / 2


def usable(frame, dropped):
    return frame[[(f, q) not in dropped.index for f, q in zip(frame.force, frame.quarter)]]


# ------------------------------------------------------------- within areas

def panel_fit(d, cols, weighted=True, area_effects=True):
    w = d.population.to_numpy(float) if weighted else np.ones(len(d))
    cell = codes(d.force + d.quarter)
    effects = [codes(d.area), cell] if area_effects else [cell]
    return clustered(d.y.to_numpy(), d[cols].to_numpy(), w, d.area, effects, cell.max())


def leave_out(d, fit, k):
    results = np.array([fit(d[d.force != f])["beta"][:k] for f in sorted(d.force.unique())])
    return [(results[:, i].min(), results[:, i].max()) for i in range(k)]


def same_sign(b, *others):
    return all(np.sign(o) == np.sign(b) for o in others)


def within(areas, counts, dropped, x):
    leads = x.groupby(level=0).shift(-4)[["hotel", "dispersal"]].add_prefix("lead_")
    change = x.groupby(level=0).diff(4).add_prefix("d_")
    base = counts.join(x).join(leads).join(change).reset_index().merge(areas[["force", "population"]], on="area")
    base = usable(base[base.quarter.isin(PANEL)], dropped)
    base = base[base.groupby("area").quarter.transform("size") >= 8]
    rows, scale = [], None
    for key in OUTCOMES:
        stats_ = base.groupby("area")[key].agg(["mean", "min"])
        d = base[base.area.isin(stats_[(stats_["mean"] >= 20) & (stats_["min"] > 0)].index)].copy()
        d["y"] = np.log(d[key])
        fit = panel_fit(d, KINDS)
        equal = panel_fit(d, KINDS, weighted=False)
        ahead = d.dropna(subset=["lead_hotel"])
        lead = panel_fit(ahead, KINDS + ["lead_hotel", "lead_dispersal"])
        lagged = np.log(counts[key].where(counts[key] > 0)).groupby(level=0).shift(4).rename("before")
        diff = d.join(lagged, on=["area", "quarter"]).dropna(subset=["before", "d_hotel"])
        earlier = dict(zip(PANEL, quarters("2022-03", "2025-06")))
        diff = diff[[(f, earlier[q]) not in dropped.index for f, q in zip(diff.force, diff.quarter)]].copy()
        diff["y"] = diff.y - diff.before
        annual = panel_fit(diff, ["d_" + k for k in KINDS], area_effects=False)
        spread = leave_out(d, lambda s: panel_fit(s, KINDS), 2)
        if key == "all":
            scale = {k: round(float(np.sqrt(np.average(fit["X"][:, i] ** 2, weights=fit["w"]))), 2)
                     for i, k in enumerate(EXPOSURES)}
            scale["forces"] = int(d.force.nunique())
        for i, k in enumerate(EXPOSURES):
            rows.append({"exposure": k, "outcome": key, **effect(fit, i), "areas": fit["areas"], "observations": fit["n"],
                         "checks": {"lead": effect(lead, 3 + i), "equal_weights": effect(equal, i),
                                    "annual_change": effect(annual, i),
                                    "leave_one_force_out": {"low": pct(spread[i][0]), "high": pct(spread[i][1]),
                                                            "_range": spread[i]}},
                         "bins": bins(fit, i)})
    for row, adjusted in zip(rows, holm([r["_p"] for r in rows])):
        c = row["checks"]
        consistent = c["lead"]["_p"] >= 0.05 and same_sign(
            row["_b"], c["equal_weights"]["_b"], c["annual_change"]["_b"], *c["leave_one_force_out"]["_range"])
        row["p_holm"] = pval(adjusted)
        row["reading"] = "none" if adjusted >= 0.05 else "consistent" if consistent else "fragile"
    return rows, scale


# ------------------------------------------------------------ between areas

def year_frame(areas, counts, dropped, span):
    year = counts[counts.index.get_level_values(1).isin(span)].reset_index().merge(areas[["force"]], on="area")
    year = usable(year, dropped)
    year = year[year.groupby("area").quarter.transform("size") == 4]
    return areas.join(year.groupby("area")[list(OUTCOMES)].sum(), how="inner")


def cross_fit(d, cols, adjusted=True, weighted=True):
    X = d[cols].to_numpy(float)
    if adjusted:
        regions = pd.get_dummies(d.region, drop_first=True).to_numpy(float)
        X = np.column_stack([X, d[COVARIATES].to_numpy(float), regions])
    w = d.population.to_numpy(float) if weighted else np.ones(len(d))
    return robust(d.y.to_numpy(), X, w)


def cross_bins(fit, i):
    """Centre partial residuals on the sample means so axes keep their units."""
    mx = float(np.average(fit["X"][:, i], weights=fit["w"]))
    my = float(np.average(fit["y"], weights=fit["w"]))
    return bins(fit, i, shift=(mx, my - float(fit["beta"][i]) * mx))


def sample(frame, key):
    d = frame[frame[key] >= 80].copy()
    d["y"] = np.log(d[key] / d.population * 1000)
    return d


def between_asylum(areas, counts, dropped, x):
    mean = x[x.index.get_level_values(1).isin(ASYLUM_YEAR)].groupby(level=0).mean()
    frame = year_frame(areas, counts, dropped, ASYLUM_YEAR).join(mean)
    cols = list(EXPOSURES)
    rows = []
    for key in OUTCOMES:
        d = sample(frame, key)
        raw, adj = cross_fit(d, cols, adjusted=False), cross_fit(d, cols)
        for i, k in enumerate(cols):
            rows.append({"exposure": k, "outcome": key, "areas": len(d), "unadjusted": effect(raw, i),
                         "adjusted": effect(adj, i), "bins_unadjusted": cross_bins(raw, i),
                         "bins_adjusted": cross_bins(adj, i)})
    return rows


def between_hmo(areas, counts, dropped):
    hmo = pd.read_csv(INPUTS / "hmo.csv").set_index("area")
    frame = year_frame(areas, counts, dropped, HMO_YEAR).join(hmo, how="inner")
    # log2 so that one unit is a doubling.
    frame["hmo"] = np.log2(frame.estimated / frame.population * 1000)
    frame["licensed_hmo"] = np.log2(frame.licensed.where(frame.licensed > 0) / frame.population * 1000)
    rows = []
    for key in OUTCOMES:
        d = sample(frame.dropna(subset=["hmo"]), key)
        raw, adj = cross_fit(d, ["hmo"], adjusted=False), cross_fit(d, ["hmo"])
        alt = d.dropna(subset=["licensed_hmo"])
        spread = leave_out(d, lambda s: cross_fit(s, ["hmo"]), 1)[0]
        rows.append({"exposure": "hmo", "outcome": key, "areas": len(d), "unadjusted": effect(raw, 0),
                     "adjusted": effect(adj, 0),
                     "checks": {"equal_weights": effect(cross_fit(d, ["hmo"], weighted=False), 0),
                                "licensed": {**effect(cross_fit(alt, ["licensed_hmo"]), 0), "areas": len(alt)},
                                "leave_one_force_out": {"low": pct(spread[0]), "high": pct(spread[1]), "_range": spread}},
                     "bins_unadjusted": cross_bins(raw, 0), "bins_adjusted": cross_bins(adj, 0)})
    for row, adjusted in zip(rows, holm([r["adjusted"]["_p"] for r in rows])):
        c = row["checks"]
        consistent = same_sign(row["adjusted"]["_b"], c["equal_weights"]["_b"], c["licensed"]["_b"],
                               *c["leave_one_force_out"]["_range"])
        row["p_holm"] = pval(adjusted)
        row["reading"] = "none" if adjusted >= 0.05 else "consistent" if consistent else "fragile"
    return rows


# ------------------------------------------------------------------ context

def context():
    totals = pd.read_csv(INPUTS / "asylum_totals.csv")
    uk = totals[totals.place == "United Kingdom"]
    latest = uk.quarter.max()
    regions = totals[(totals.quarter == latest) & ~totals.place.isin(["United Kingdom", "Not allocated"])]
    hmo = pd.read_csv(INPUTS / "hmo_totals.csv")
    england = hmo[hmo.place == "England"]
    pop = regions.set_index("place").population
    return {
        "asylum_trend": [[r.quarter, int(r.hotel), int(r.dispersal), int(r.other)] for r in uk.itertuples()],
        "asylum_regions": {"quarter": latest, "rows": [
            {"place": r.place, "hotel": int(r.hotel), "dispersal": int(r.dispersal), "other": int(r.other),
             "per_1000": round((r.hotel + r.dispersal + r.other) / r.population * 1000, 2)} for r in regions.itertuples()]},
        "hmo_trend": [[r.year, int(r.estimated), int(r.licensed)] for r in england.itertuples()],
        "hmo_regions": {"year": england.year.max(), "rows": [
            {"place": r.place, "estimated": int(r.estimated), "licensed": int(r.licensed),
             "per_1000": round(r.estimated / pop[r.place] * 1000, 1)}
            for r in hmo[(hmo.year == england.year.max()) & (hmo.place != "England")].itertuples()]},
    }


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items() if not k.startswith("_")}
    if isinstance(o, list):
        return [clean(v) for v in o]
    return o


def build():
    manifest = json.loads((INPUTS / "sources.json").read_text())
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest(CRIME) == manifest["crime"]["sha256"], "Crime panel changed"
    for name, meta in manifest["extracts"].items():
        assert digest(INPUTS / name) == meta["sha256"], f"{name} changed"
    areas, counts, dropped = load()
    x = exposure(areas)
    rows, scale = within(areas, counts, dropped, x)
    excluded = {}
    for (force, q), _ in dropped.items():
        excluded.setdefault(force, []).append(q)
    return clean({
        "schema": "accommodation-1",
        "built": "2027-01-02",
        "protocol_sha256": digest(INPUTS / "PROTOCOL.md"),
        "licence": manifest["licence"],
        "sources": [{"title": s["title"], "url": s["page"], "published": s.get("published"), "sha256": s["sha256"]}
                    for s in manifest["sources"].values()],
        "outcomes": {k: v[0] for k, v in OUTCOMES.items()},
        "exposures": {**EXPOSURES, "hmo": "Houses in multiple occupation"},
        "coverage": {"areas": len(areas), "forces": scale.pop("forces"), "first_quarter": PANEL[0],
                     "last_quarter": PANEL[-1], "typical_change": scale,
                     "dropped": [{"force": f, "quarters": len(q), "first": q[0], "last": q[-1]}
                                 for f, q in sorted(excluded.items())]},
        "within": rows,
        "between": between_asylum(areas, counts, dropped, x),
        "hmo": between_hmo(areas, counts, dropped),
        "hmo_median_per_1000": round(float((pd.read_csv(INPUTS / "hmo.csv").set_index("area").estimated
                                            / areas.population * 1000).median()), 1),
        "context": context(),
    })


def compare(a, b, path=""):
    """Exact for labels and counts, tolerant of last-digit rounding elsewhere."""
    if isinstance(a, dict):
        assert a.keys() == b.keys(), path
        for k in a:
            compare(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        assert len(a) == len(b), path
        for i, (u, v) in enumerate(zip(a, b)):
            compare(u, v, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert math.isclose(a, b, rel_tol=2e-3, abs_tol=0.011), f"{path}: {a} != {b}"
    else:
        assert a == b, f"{path}: {a!r} != {b!r}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = build()
    if args.check:
        compare(json.loads(OUT.read_text(encoding="utf-8")), result)
        print("Reproduced the accommodation study.")
    else:
        OUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
                       encoding="utf-8")
        print(f"Wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
