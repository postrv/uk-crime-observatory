#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory (v0.9.0)
Harm-Weighted Clearance & Whole-System Justice Bottleneck Econometric Engine
============================================================================

Deterministic (seed=20261227), primary-source-reconciled statistical engine
combining:
  1. 129 active-code ONS Crime Severity Score (CSS) Harm-Weighted Clearance vs.
     Unweighted Volume Clearance across all 43 England & Wales territorial
     forces (YE June 2026) with Delta-Method + Bootstrap 95% CIs, Kish
     effective sample sizes, Empirical Bayes logit-normal shrinkage, pending
     sensitivity bounds, downstream CPS / HMCTS LCJB / POCA ARIS joins, and an
     audited 0-100 Force Data Transparency & Integrity Score.
  2. Multi-quarter aligned national whole-system panel (2016-Q1..2026-Q3) with
     strictly separated statistical units (NEVER cross-dividing offences,
     defendants, cases, stocks, or non-additive POCA stages).
  3. Five formal neutral econometric bottleneck tests with Newey-West HAC SEs
     (maxlags=4), seasonal quarterly dummies, COVID-19 period controls
     (2020-Q2..2021-Q2), Chow structural-break tests, and 3-window multiverse
     sensitivity (full / pre-COVID / post-COVID).
  4. 46 pre-assembled Force 360° Accountability Dossiers (43 E&W territorial
     forces + btp, scotland, northern-ireland) for /v1/dossier & /dossier/.

Outputs:
  - results/force_harm_scorecards.csv        (43 territorial E&W forces)
  - results/justice_system_timeseries.csv    (43 quarters: 2016-Q1..2026-Q3)
  - results/justice_pipeline_results.json    (complete API & UI payload)
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

SEED = 20261227
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_JUSTICE = BASE_DIR / "data" / "justice"
DATA_OUTCOMES = BASE_DIR / "data" / "all_crime_outcomes"
DATA_HIST = BASE_DIR / "data" / "historical"
SITE_DATA = BASE_DIR / "site" / "data"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

UNIT_SEPARATION_CHARTER = (
    "STRICT UNIT-SEPARATION CHARTER: Police-recorded offences (Home Office / ONS CSS), "
    "CPS suspect pre-charge decisions & defendant prosecutions (CPS MI), Crown Court "
    "cases & completed defendants (MoJ CCSQ), point-in-time prison stock (HMPPS/OMSQ), "
    "completed immigration returns (Home Office), and sequential POCA stages (assets "
    "denied/frozen vs orders imposed vs cash collected) measure DIFFERENT statistical "
    "units, timeframes, and denominators. Never divide court convictions by police-recorded "
    "offences, never divide annual FNO returns by prison stock, and never add POCA freezes "
    "to POCA cash collected."
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_float(val: Any, digits: int = 4) -> float | None:
    if val is None:
        return None
    try:
        x = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x):
        return None
    return round(x, digits)


def clean_pval(val: Any) -> float | None:
    """Keep 6dp normally, and 3 significant digits for ultra-small p-values so p > 0 never rounds to 0.0."""
    if val is None:
        return None
    x = float(val)
    if not math.isfinite(x):
        return None
    if x == 0.0:
        return 0.0
    if abs(x) < 1e-4:
        return float(f"{x:.3e}")
    return round(x, 6)


def sanitize_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_json(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if not math.isfinite(v) else v
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    return obj


# ---------------------------------------------------------------------------
# Econometric primitives: OLS + Newey-West HAC (Bartlett) + Chow break test
# ---------------------------------------------------------------------------

def ols_newey_west(
    y: np.ndarray,
    X: np.ndarray,
    col_names: list[str],
    maxlags: int = 4,
    time_index: np.ndarray | None = None,
) -> dict[str, Any]:
    """Ordinary least squares with Bartlett-kernel Newey-West HAC SEs."""
    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    mask = np.isfinite(y) & np.all(np.isfinite(X), axis=1)
    clock = np.arange(len(y)) if time_index is None else np.asarray(time_index)
    if clock.shape != y.shape or not np.all(np.diff(clock) > 0) or not np.all(clock == np.floor(clock)):
        raise ValueError("Expected strictly increasing integer time periods")
    clock = clock[mask]
    y = y[mask]
    X = X[mask]
    n, k = X.shape
    if n <= k + 1:
        return {
            "n_obs": int(n),
            "k_params": int(k),
            "insufficient_obs": True,
            "coefficients": {},
        }

    # Drop any collinear zero-variance non-intercept columns safely
    keep_idx = [0]
    for j in range(1, k):
        if np.std(X[:, j]) > 1e-12:
            keep_idx.append(j)
    X_use = X[:, keep_idx]
    names_use = [col_names[j] for j in keep_idx]
    k_use = X_use.shape[1]

    # Solve via SVD least squares for numerical stability
    beta, _, rank, _ = np.linalg.lstsq(X_use, y, rcond=None)
    if rank < k_use:
        raise ValueError("Cannot estimate separate coefficients for collinear regressors")
    resid = y - X_use @ beta
    df = max(n - k_use, 1)
    tss = float(np.sum((y - np.mean(y)) ** 2))
    rss = float(np.sum(resid ** 2))
    r2 = 1.0 - rss / tss if tss > 0 else 0.0
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / df if n > k_use else r2

    # Newey-West meat S = Gamma_0 + sum_{l=1}^L w_l (Gamma_l + Gamma_l')
    Xu = X_use * resid[:, None]
    L = min(maxlags, max(0, n - k_use - 1))
    S = Xu.T @ Xu
    for lag in range(1, L + 1):
        w = 1.0 - lag / (L + 1.0)
        # Missing periods have zero score contribution. A two-week gap
        # must never count as two observations spaced one week apart.
        _, left, right = np.intersect1d(clock + lag, clock, assume_unique=True, return_indices=True)
        G_l = Xu[right].T @ Xu[left]
        S = S + w * (G_l + G_l.T)

    # Small-sample DOF correction n / (n - k) matching statsmodels use_t=True
    XtX_inv = np.linalg.pinv(X_use.T @ X_use)
    cov_nw = (n / df) * (XtX_inv @ S @ XtX_inv)
    se = np.sqrt(np.maximum(np.diag(cov_nw), 1e-18))
    t_stats = beta / se
    p_vals = 2.0 * stats.t.sf(np.abs(t_stats), df=df)
    t_crit = float(stats.t.ppf(0.975, df=df))

    coefs: dict[str, dict[str, Any]] = {}
    for idx, nm in enumerate(names_use):
        coefs[nm] = {
            "coef": clean_float(beta[idx], 6),
            "hac_se": clean_float(se[idx], 6),
            "t_stat": clean_float(t_stats[idx], 4),
            "p_value": clean_pval(p_vals[idx]),
            "ci95_lo": clean_float(beta[idx] - t_crit * se[idx], 6),
            "ci95_hi": clean_float(beta[idx] + t_crit * se[idx], 6),
        }

    return {
        "n_obs": int(n),
        "k_params": int(k_use),
        "df_resid": int(df),
        "hac_maxlags": int(L),
        "r_squared": clean_float(r2, 4),
        "adj_r_squared": clean_float(adj_r2, 4),
        "rss": clean_float(rss, 4),
        "insufficient_obs": False,
        "coefficients": coefs,
    }


def chow_structural_break_test(
    y1: np.ndarray,
    X1: np.ndarray,
    y2: np.ndarray,
    X2: np.ndarray,
) -> dict[str, Any]:
    """Classical Chow F-test comparing pooled regression vs two sub-regimes."""
    m1 = np.isfinite(y1) & np.all(np.isfinite(X1), axis=1)
    m2 = np.isfinite(y2) & np.all(np.isfinite(X2), axis=1)
    y1, X1 = y1[m1], X1[m1]
    y2, X2 = y2[m2], X2[m2]
    n1, k = X1.shape
    n2 = X2.shape[0]
    if n1 <= k + 1 or n2 <= k + 1:
        return {"f_stat": None, "p_value": None, "df1": k, "df2": None, "n1": int(n1), "n2": int(n2)}
    yp = np.concatenate([y1, y2])
    Xp = np.vstack([X1, X2])

    def _rss(yy: np.ndarray, XX: np.ndarray) -> float:
        b, _, _, _ = np.linalg.lstsq(XX, yy, rcond=None)
        return float(np.sum((yy - XX @ b) ** 2))

    rss_p = _rss(yp, Xp)
    rss_1 = _rss(y1, X1)
    rss_2 = _rss(y2, X2)
    rss_u = rss_1 + rss_2
    df1 = k
    df2 = n1 + n2 - 2 * k
    if rss_u <= 1e-18 or df2 <= 0:
        return {"f_stat": None, "p_value": None, "df1": df1, "df2": df2, "n1": int(n1), "n2": int(n2)}
    f_stat = max(0.0, ((rss_p - rss_u) / df1) / (rss_u / df2))
    p_val = float(stats.f.sf(f_stat, df1, df2))
    return {
        "f_stat": clean_float(f_stat, 4),
        "p_value": clean_pval(p_val),
        "df1": int(df1),
        "df2": int(df2),
        "n1": int(n1),
        "n2": int(n2),
        "break_detected_p05": bool(p_val < 0.05),
    }


def paule_mandel_eb_logit(
    theta_hat: np.ndarray,
    var_hat: np.ndarray,
    fit_mask: np.ndarray,
) -> dict[str, Any]:
    """
    Empirical Bayes Normal-Normal shrinkage on logit rates across eligible forces
    using Paule-Mandel iterative estimation of between-force variance tau^2.
    """
    th = theta_hat[fit_mask]
    v = var_hat[fit_mask]
    k = len(th)

    # Paule-Mandel solve for tau^2 where sum w_i (th_i - mu)^2 = k - 1
    def _q_stat(tau2: float) -> tuple[float, float]:
        w = 1.0 / (v + tau2)
        mu = float(np.sum(w * th) / np.sum(w))
        q = float(np.sum(w * (th - mu) ** 2))
        return q, mu

    q0, mu0 = _q_stat(0.0)
    if q0 <= k - 1:
        tau2 = 0.0
        mu = mu0
    else:
        lo, hi = 0.0, max(float(np.var(th)) * 10.0, 1.0)
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            qm, _ = _q_stat(mid)
            if qm > k - 1:
                lo = mid
            else:
                hi = mid
        tau2 = 0.5 * (lo + hi)
        _, mu = _q_stat(tau2)

    # Posterior for every force j (including any excluded QA force evaluated against clean prior)
    B = tau2 / (tau2 + var_hat) if tau2 > 0 else np.zeros_like(var_hat)
    post_mean = B * theta_hat + (1.0 - B) * mu
    post_var = B * var_hat
    post_se = np.sqrt(np.maximum(post_var, 1e-12))

    # Between-force ICC on logit scale: tau^2 / (tau^2 + median(var_hat))
    med_v = float(np.median(v))
    icc = float(tau2 / (tau2 + med_v)) if (tau2 + med_v) > 0 else 0.0

    return {
        "prior_mu_logit": clean_float(mu, 6),
        "prior_mu_pct": clean_float(100.0 / (1.0 + math.exp(-mu)), 4),
        "prior_tau_logit": clean_float(math.sqrt(tau2), 6),
        "prior_tau2_logit": clean_float(tau2, 6),
        "cochran_q": clean_float(q0, 4),
        "between_force_icc": clean_float(icc, 4),
        "shrinkage_weight": B,
        "post_mean_logit": post_mean,
        "post_se_logit": post_se,
    }


# ---------------------------------------------------------------------------
# ONS CSS exact offence-code weight resolver
# ---------------------------------------------------------------------------

def build_css_weight_resolver(weights_csv: Path) -> tuple[dict[str, float], dict[str, Any]]:
    """
    Build unambiguous exact-code ONS CSS weight lookups from
    data/justice/ons_css_weights.csv (police_recorded_crime table only).
    """
    wdf = pd.read_csv(weights_csv)
    prc = wdf[wdf["weight_table"] == "police_recorded_crime"].copy()

    exact_map: dict[str, list[float]] = {}

    for _, r in prc.iterrows():
        raw = str(r["offence_code"]).strip().upper()
        w = float(r["css_weight"])
        exact_map.setdefault(raw, []).append(w)

    # Many descriptions share one offence code. Never average conflicting
    # weights or let the number of descriptions influence the answer.
    exact_clean = {k: vs[0] for k, vs in exact_map.items() if len(set(vs)) == 1}
    if len(exact_clean) != len(exact_map):
        raise ValueError("Conflicting CSS weights for a single offence code")
    meta = {
        "weights_csv_rows_prc": int(len(prc)),
        "unique_exact_codes": int(len(exact_clean)),
        "min_weight": clean_float(float(prc["css_weight"].min()), 4),
        "max_weight": clean_float(float(prc["css_weight"].max()), 4),
        "homicide_weight": clean_float(exact_clean.get("1, 4.1/2/10"), 4),
    }
    return exact_clean, meta


def resolve_code_weight(code: str, exact_map: dict[str, float]) -> tuple[float | None, str]:
    cu = str(code).strip().upper()
    if cu in exact_map:
        return exact_map[cu], "exact"
    # Explicit crosswalk for the only active non-identical label.
    # Reject partial token matches when an unfamiliar code is introduced.
    if cu == "1/4.1/4.10/4.2" and "1, 4.1/2/10" in exact_map:
        return exact_map["1, 4.1/2/10"], "homicide_crosswalk"
    return None, "unmatched"


# ---------------------------------------------------------------------------
# Part 1: 43-Force Harm-Weighted Clearance + Downstream Joins + Transparency
# ---------------------------------------------------------------------------

def build_force_harm_scorecards(
    rng: np.random.Generator,
    exact_w: dict[str, float],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """
    Compute 129 active-code ONS CSS harm-weighted clearance vs volume clearance
    for all 43 E&W territorial forces (+ BTP), joined with ONS CSS, CPS, HMCTS
    LCJB Crown Court backlog, POCA ARIS, and audited 0-100 Transparency Score.
    """
    code_idx = json.loads((SITE_DATA / "code_index.json").read_text())
    pidx_jun26 = code_idx["periods"].index("June 2026")
    pidx_jun25 = code_idx["periods"].index("June 2025")
    ci_forces: list[str] = code_idx["forces"]
    ew43 = [f for f in ci_forces if f != "British Transport Police"]
    assert len(ew43) == 43, f"Expected 43 territorial E&W forces, got {len(ew43)}"

    # Load QA flags from all_crime_outcomes.csv (YE June 2026, all_recorded_crime)
    aco = pd.read_csv(DATA_OUTCOMES / "all_crime_outcomes.csv")
    aco_j26 = aco[(aco["year_ending"] == "June 2026") & (aco["offence_id"] == "all_recorded_crime")]
    qa_by_force = dict(zip(aco_j26["force"], aco_j26["qa"]))
    # Also check whether any force has ANY negative-pending QA across any group in June 2026
    aco_any_neg = set(
        aco[(aco["year_ending"] == "June 2026") & (aco["qa"].str.contains("Negative", na=False))]["force"].unique()
    )

    # Resolve weights for all active codes
    code_weights: list[tuple[int, str, str, str, float, str]] = []
    tot_rec_ew = 0
    matched_rec_ew = 0
    unmatched_active: list[str] = []
    for idx_c, cobj in enumerate(code_idx["codes"]):
        tots = cobj.get("totals")
        if not tots or tots[pidx_jun26] is None:
            continue
        rec_tot = int(tots[pidx_jun26][0])
        if rec_tot <= 0:
            continue
        tot_rec_ew += rec_tot
        w, mode = resolve_code_weight(cobj["code"], exact_w)
        if w is None:
            unmatched_active.append(cobj["code"])
        else:
            matched_rec_ew += rec_tot
            code_weights.append((idx_c, cobj["code"], cobj["title"], cobj["group"], w, mode))

    if unmatched_active:
        raise ValueError(f"Unmatched active codes: {unmatched_active}")
    code_coverage_pct = 100.0 * matched_rec_ew / tot_rec_ew

    # Load ancillary tables
    forces_dir = json.loads((SITE_DATA / "forces_directory.json").read_text())
    fdir_by_name = {f["force_name"]: f for f in forces_dir["forces"]}

    ons_css = pd.read_csv(DATA_JUSTICE / "ons_css_pfa.csv")
    css_tot = ons_css[ons_css["offence_group"] == "Total recorded crime"].copy()
    ew_css_2425 = float(
        css_tot[(css_tot["geography_type"] == "national") & (css_tot["financial_year"] == "2024-25")]["css_score"].iloc[0]
    )
    ew_css_1920 = float(
        css_tot[(css_tot["geography_type"] == "national") & (css_tot["financial_year"] == "2019-20")]["css_score"].iloc[0]
    )
    css_pfa_2425 = css_tot[(css_tot["geography_type"] == "pfa") & (css_tot["financial_year"] == "2024-25")].set_index("force")
    css_pfa_1920 = css_tot[(css_tot["geography_type"] == "pfa") & (css_tot["financial_year"] == "2019-20")].set_index("force")

    # Compute exact national CSS rank among non-null PFAs (1 = highest severity)
    valid_css_2425 = css_pfa_2425["css_score"].dropna().sort_values(ascending=False)
    css_rank_map = {fname: int(rank_i + 1) for rank_i, fname in enumerate(valid_css_2425.index)}

    # CPS tables
    pfa_cps_map = json.loads((DATA_JUSTICE / "pfa_to_cps_area_map.json").read_text())["pfa_to_cps_area"]
    cps_pfa = pd.read_csv(DATA_JUSTICE / "cps_pfa_latest.csv").set_index("force")
    cps_area = pd.read_csv(DATA_JUSTICE / "cps_area_quarterly.csv")
    cps_area_latest = cps_area[cps_area["metric_window"] == "rolling_4q (Q2 25-26 to Q1 26-27)"].set_index("cps_area")
    cps_nat_q1 = cps_area[(cps_area["metric_window"] == "single_quarter_national") & (cps_area["cps_quarter"] == "2026/27-Q1")].iloc[0]
    cps_nat_victim_att_pct = float(cps_nat_q1["victim_attrition_pct"])

    # HMCTS LCJB Court Areas (2026-Q3)
    mca = pd.read_csv(DATA_JUSTICE / "moj_court_areas.csv")
    mca_q3_lcjb = mca[(mca["period"] == "2026-Q3") & (mca["breakdown_type"] == "lcjb_area")].set_index("lcjb_area")
    mca_q3_reg = mca[(mca["period"] == "2026-Q3") & (mca["breakdown_type"] == "hmcts_region")].set_index("region")
    london_open = int(mca_q3_reg.loc["London", "open_cases"])
    london_rec = int(mca_q3_reg.loc["London", "receipts"])
    london_disp = int(mca_q3_reg.loc["London", "disposals"])

    # POCA ARIS FY 2025-26
    poca = pd.read_csv(DATA_JUSTICE / "poca_asset_recovery.csv")
    poca_aris_25 = poca[
        (poca["record_type"] == "aris_agency")
        & (poca["financial_year"] == "2025-26")
        & (poca["sector"] == "Local Police")
    ].set_index("agency")

    # Transparency components:
    # (1) Police.uk 9-yr street completeness (108 months)
    puk_cov = json.loads((DATA_HIST / "police_uk_monthly_coverage_2017_2026.json").read_text())["forces"]
    # (2) Police.uk 24-mo Stop & Search completeness
    puk_health_raw = json.loads((BASE_DIR / "data" / "police_uk_health.json").read_text())["forces"]
    puk_health = {x["id"]: x for x in puk_health_raw}
    # (3) CSP FY25/26 unassigned share
    csp_df = pd.read_csv(DATA_HIST / "csp_quarterly_2015_2026.csv")
    csp25 = csp_df[csp_df["financial_year"] == "2025/26"]
    csp_tot = csp25.groupby("force")["recorded"].sum()
    csp_una = csp25[csp25["is_unassigned_csp"] == 1].groupby("force")["recorded"].sum()
    csp_unassigned_pct = ((csp_una / csp_tot) * 100.0).fillna(0.0).to_dict()
    # (4) Public appeal feed discoverability (appeal-sources.json + discovery8.json)
    appeal_src = {x["slug"]: x for x in json.loads((SITE_DATA / "appeal-sources.json").read_text())["forces"]}
    disc8 = {x["slug"]: x for x in json.loads((SITE_DATA / "discovery8.json").read_text())["forces"]}

    def compute_force_harm_metrics(force_idx: int, period_idx: int, n_boot: int = 2000) -> dict[str, Any]:
        """Exact code-stratified harm-weighted & volume outcomes with Delta + Bootstrap CIs."""
        n_arr = []
        w_arr = []
        chg_arr = []
        ns_arr = []
        va_arr = []
        pend_arr = []
        neg_pend_codes = 0
        raw_recorded_total = 0

        for idx_c, code_str, _, _, w, _ in code_weights:
            row = code_idx["codes"][idx_c]["rows"][period_idx][force_idx]
            if row is None:
                continue
            # fields: ['recorded', 'pending', 'charge', 'oocd', 'o14', 'o15', 'o16', 'no_suspect', 'other']
            rec, pend, chg, _, o14, _, o16, ns, _ = row
            raw_recorded_total += int(rec)
            if pend < 0 or rec <= 0:
                if pend < 0:
                    neg_pend_codes += 1
                continue
            n_arr.append(float(rec))
            w_arr.append(float(w))
            chg_arr.append(float(max(0, min(chg, rec))))
            ns_arr.append(float(max(0, min(ns, rec))))
            va_arr.append(float(max(0, min(o14 + o16, rec))))
            pend_arr.append(float(max(0, min(pend, rec))))

        n_v = np.array(n_arr, dtype=float)
        w_v = np.array(w_arr, dtype=float)
        c_v = np.array(chg_arr, dtype=float)
        ns_v = np.array(ns_arr, dtype=float)
        va_v = np.array(va_arr, dtype=float)
        p_v = np.array(pend_arr, dtype=float)

        N = float(np.sum(n_v))
        W = float(np.sum(w_v * n_v))
        if N <= 0 or W <= 0:
            return {"recorded": 0, "valid": False}

        vol_chg = 100.0 * float(np.sum(c_v)) / N
        vol_ns = 100.0 * float(np.sum(ns_v)) / N
        vol_va = 100.0 * float(np.sum(va_v)) / N
        vol_pend = 100.0 * float(np.sum(p_v)) / N

        harm_chg = 100.0 * float(np.sum(w_v * c_v)) / W
        harm_ns = 100.0 * float(np.sum(w_v * ns_v)) / W
        harm_va = 100.0 * float(np.sum(w_v * va_v)) / W
        harm_pend = 100.0 * float(np.sum(w_v * p_v)) / W
        gap_pp = vol_chg - harm_chg

        # Pending extreme sensitivity bounds on harm-weighted charge rate
        harm_chg_pend_lo = harm_chg
        harm_chg_pend_hi = 100.0 * float(np.sum(w_v * np.minimum(n_v, c_v + p_v))) / W

        # Kish effective sample size for harm-weighted estimator
        n_eff = (W ** 2) / float(np.sum((w_v ** 2) * n_v))

        # Exact stratified binomial delta-method variance (with Jeffreys 0.5 floor for 0/n cells)
        p_hat_c = (c_v + 0.5) / (n_v + 1.0)
        v_c = n_v * p_hat_c * (1.0 - p_hat_c)
        var_harm_chg = (100.0 / W) ** 2 * float(np.sum((w_v ** 2) * v_c))
        var_vol_chg = (100.0 / N) ** 2 * float(np.sum(v_c))
        cov_vol_harm = (100.0 / N) * (100.0 / W) * float(np.sum(w_v * v_c))
        var_gap = max(var_vol_chg + var_harm_chg - 2.0 * cov_vol_harm, 1e-12)

        se_harm_chg = math.sqrt(max(var_harm_chg, 1e-12))
        se_vol_chg = math.sqrt(max(var_vol_chg, 1e-12))
        se_gap = math.sqrt(var_gap)

        # Stratified binomial bootstrap (B=2000) to cross-check delta-method CIs
        p_obs_c = np.clip(c_v / n_v, 0.0, 1.0)
        sim_c = rng.binomial(n_v.astype(np.int64), p_obs_c, size=(n_boot, len(n_v)))
        sim_vol = 100.0 * np.sum(sim_c, axis=1) / N
        sim_harm = 100.0 * (sim_c @ w_v) / W
        sim_gap = sim_vol - sim_harm

        # Logit-scale sampling variance for EB shrinkage
        p_prop = np.clip(harm_chg / 100.0, 1e-4, 1.0 - 1e-4)
        logit_val = math.log(p_prop / (1.0 - p_prop))
        logit_var = (var_harm_chg / 10000.0) / ((p_prop * (1.0 - p_prop)) ** 2)

        return {
            "valid": True,
            "recorded_raw": int(raw_recorded_total),
            "recorded_modelled": int(round(N)),
            "neg_pending_codes_excluded": int(neg_pend_codes),
            "total_harm_weight": clean_float(W, 2),
            "mean_severity_per_offence": clean_float(W / N, 4),
            "kish_n_eff": clean_float(n_eff, 1),
            "volume_charge_pct": clean_float(vol_chg, 4),
            "volume_charge_se": clean_float(se_vol_chg, 4),
            "volume_no_suspect_pct": clean_float(vol_ns, 4),
            "volume_victim_attrition_pct": clean_float(vol_va, 4),
            "volume_pending_pct": clean_float(vol_pend, 4),
            "harm_weighted_charge_pct": clean_float(harm_chg, 4),
            "harm_charge_se_delta": clean_float(se_harm_chg, 4),
            "harm_charge_ci95_lo_delta": clean_float(max(0.0, harm_chg - 1.959964 * se_harm_chg), 4),
            "harm_charge_ci95_hi_delta": clean_float(min(100.0, harm_chg + 1.959964 * se_harm_chg), 4),
            "harm_charge_ci95_lo_boot": clean_float(float(np.percentile(sim_harm, 2.5)), 4),
            "harm_charge_ci95_hi_boot": clean_float(float(np.percentile(sim_harm, 97.5)), 4),
            "harm_charge_pending_lo": clean_float(harm_chg_pend_lo, 4),
            "harm_charge_pending_hi": clean_float(harm_chg_pend_hi, 4),
            "harm_weighted_no_suspect_pct": clean_float(harm_ns, 4),
            "harm_weighted_victim_attrition_pct": clean_float(harm_va, 4),
            "harm_weighted_pending_pct": clean_float(harm_pend, 4),
            "volume_minus_harm_gap_pp": clean_float(gap_pp, 4),
            "gap_se_delta": clean_float(se_gap, 4),
            "gap_ci95_lo_boot": clean_float(float(np.percentile(sim_gap, 2.5)), 4),
            "gap_ci95_hi_boot": clean_float(float(np.percentile(sim_gap, 97.5)), 4),
            "_logit_val": logit_val,
            "_logit_var": logit_var,
            "_W": W,
            "_N": N,
            "_c_sum": float(np.sum(c_v)),
            "_wc_sum": float(np.sum(w_v * c_v)),
            "_ns_sum": float(np.sum(ns_v)),
            "_wns_sum": float(np.sum(w_v * ns_v)),
            "_va_sum": float(np.sum(va_v)),
            "_wva_sum": float(np.sum(w_v * va_v)),
        }

    # Compute per-force metrics for all 43 E&W territorial forces (plus BTP separately)
    raw_rows: list[dict[str, Any]] = []
    for fname in ew43:
        fidx = ci_forces.index(fname)
        hm26 = compute_force_harm_metrics(fidx, pidx_jun26, n_boot=2000)
        hm25 = compute_force_harm_metrics(fidx, pidx_jun25, n_boot=500)
        fmeta = fdir_by_name[fname]
        slug = fmeta["police_uk_id"]
        pop = fmeta["population_mid2025"]
        suppress_pc = bool(fmeta["suppress_per_capita_default"])
        qa_flag = qa_by_force.get(fname, "OK")
        has_negative_source = ("Negative" in str(qa_flag)) or (fname in aco_any_neg) or (hm26["neg_pending_codes_excluded"] > 0)
        is_qa_clean = not has_negative_source
        qa_status_clean = "Negative source cells, comparison withheld" if has_negative_source else "OK"

        # ONS CSS official values
        css24 = clean_float(css_pfa_2425.loc[fname, "css_score"], 4) if fname in css_pfa_2425.index else None
        css19 = clean_float(css_pfa_1920.loc[fname, "css_score"], 4) if fname in css_pfa_1920.index else None
        css_5yr_chg = clean_float(100.0 * (css24 - css19) / css19, 3) if (css24 is not None and css19 is not None and css19 > 0) else None
        css_caveat = None
        if fname in css_pfa_2425.index:
            cv = css_pfa_2425.loc[fname, "caveat_flag"]
            if pd.notna(cv) and str(cv).strip():
                css_caveat = str(cv).strip()

        # CPS joins
        cps_map_entry = pfa_cps_map[fname]
        cps_area_label = cps_map_entry["cps_area"]
        cps_areas_list = cps_map_entry["cps_areas"]
        cps_row = cps_pfa.loc[fname]
        cps_live_cc = int(sum(int(cps_area_latest.loc[a, "live_crown_court_caseload"]) for a in cps_areas_list if a in cps_area_latest.index))

        # HMCTS LCJB join (strictly honest mapping for London 5-LCJB & South Wales cluster)
        if fname == "Metropolitan Police":
            lcjb_name = "London (5 pooled LCJBs)"
            lcjb_type = "pooled_london_5_lcjbs"
            lcjb_open, lcjb_rec, lcjb_disp = london_open, london_rec, london_disp
            # Population denominator = Met + City of London combined for London HMCTS region
            col_pop = fdir_by_name["London, City of"]["population_mid2025"] or 0
            lcjb_per_100k = clean_float(100000.0 * london_open / (pop + col_pop), 2)
        elif fname == "London, City of":
            lcjb_name = "Central London LCJB (shared w/ Met)"
            lcjb_type = "shared_central_london_suppressed_rate"
            lcjb_open = int(mca_q3_lcjb.loc["Central London LCJB", "open_cases"])
            lcjb_rec = int(mca_q3_lcjb.loc["Central London LCJB", "receipts"])
            lcjb_disp = int(mca_q3_lcjb.loc["Central London LCJB", "disposals"])
            lcjb_per_100k = None  # Non-resident denominator + shared court area
        elif fname in ("Dyfed-Powys", "Gwent"):
            lcjb_name = "South Wales LCJB (pooled Wales Crown cluster)"
            lcjb_type = "pooled_south_wales_crown_cluster"
            lcjb_open = int(mca_q3_lcjb.loc["South Wales LCJB", "open_cases"])
            lcjb_rec = int(mca_q3_lcjb.loc["South Wales LCJB", "receipts"])
            lcjb_disp = int(mca_q3_lcjb.loc["South Wales LCJB", "disposals"])
            lcjb_per_100k = None  # Shared cluster across South Wales, Gwent, Dyfed-Powys
        elif fname == "South Wales":
            lcjb_name = "South Wales LCJB (pooled w/ Gwent & Dyfed-Powys)"
            lcjb_type = "pooled_south_wales_crown_cluster"
            lcjb_open = int(mca_q3_lcjb.loc["South Wales LCJB", "open_cases"])
            lcjb_rec = int(mca_q3_lcjb.loc["South Wales LCJB", "receipts"])
            lcjb_disp = int(mca_q3_lcjb.loc["South Wales LCJB", "disposals"])
            # Pooled 3-force South Wales Crown cluster denominator
            sw_pop = sum(fdir_by_name[x]["population_mid2025"] for x in ("South Wales", "Gwent", "Dyfed-Powys"))
            lcjb_per_100k = clean_float(100000.0 * lcjb_open / sw_pop, 2)
        else:
            lcjb_key = "Hampshire and Isle of Wight LCJB" if fname == "Hampshire" else f"{fname} LCJB"
            lcjb_name = lcjb_key
            lcjb_type = "exact_1_to_1"
            lcjb_open = int(mca_q3_lcjb.loc[lcjb_key, "open_cases"])
            lcjb_rec = int(mca_q3_lcjb.loc[lcjb_key, "receipts"])
            lcjb_disp = int(mca_q3_lcjb.loc[lcjb_key, "disposals"])
            lcjb_per_100k = clean_float(100000.0 * lcjb_open / pop, 2) if (pop and not suppress_pc) else None

        # POCA ARIS FY 2025-26
        aris_gbp_m = clean_float(float(poca_aris_25.loc[fname, "value_gbp_millions"]), 4)
        aris_per_100k = clean_float((aris_gbp_m * 1e6) / (pop / 100000.0), 2) if (aris_gbp_m is not None and pop and not suppress_pc) else None

        # Audited Data Transparency & Integrity Score (0-100, 5 explicit sub-components)
        # 1) Police.uk 9-yr street completeness (30 pts)
        puk_present_108 = int(puk_cov[slug]["present_months_count"]) if slug in puk_cov else 0
        sub_street = round(30.0 * (puk_present_108 / 108.0), 2)
        # 2) Police.uk 24-mo Stop & Search completeness (20 pts)
        ph = puk_health.get(slug, {})
        ss_avail = int(ph.get("stop_and_search_available_count", 0))
        sub_ss = round(20.0 * (ss_avail / 24.0), 2)
        # 3) Home Office Outcomes QA integrity (20 pts)
        sub_qa = 20.0 if is_qa_clean else 0.0
        # 4) Home Office CSP geographic assignment completeness FY25/26 (20 pts)
        unassigned_sh = float(csp_unassigned_pct[fname])
        sub_csp = 20.0 if unassigned_sh <= 1.0 else round(20.0 * max(0.0, 1.0 - (unassigned_sh - 1.0) / 14.0), 2)
        # 5) Public Appeal feed discoverability (10 pts)
        as_entry = appeal_src.get(slug, {})
        d8_entry = disc8.get(slug, {})
        obs_http = as_entry.get("observed_http")
        adapter = as_entry.get("adapter")
        d8_route = d8_entry.get("route")
        if as_entry.get("enabled") and adapter in ("rss", "atom"):
            sub_appeal = 10.0
            appeal_tier = "active_syndicated_feed"
        elif obs_http == 200 and adapter in ("rss", "atom", "html", "archive"):
            sub_appeal = 10.0
            appeal_tier = "open_http200_feed_or_html"
        elif d8_route in ("observed", "existing"):
            sub_appeal = 6.0
            appeal_tier = "community_alert_observed_main_botblocked"
        elif as_entry.get("listing") or d8_route in ("documented", "shared", "manual", "general"):
            sub_appeal = 3.0
            appeal_tier = "manual_portal_only"
        else:
            sub_appeal = 0.0
            appeal_tier = "none_found"

        trans_score = round(sub_street + sub_ss + sub_qa + sub_csp + sub_appeal, 2)
        if trans_score >= 90.0:
            trans_grade = "A"
        elif trans_score >= 80.0:
            trans_grade = "B"
        elif trans_score >= 70.0:
            trans_grade = "C"
        elif trans_score >= 60.0:
            trans_grade = "D"
        else:
            trans_grade = "F"

        raw_rows.append({
            "slug": slug,
            "force": fname,
            "pfa_code": fmeta["pfa_code"],
            "wdtk_slug": fmeta["wdtk_slug"],
            "population_mid2025": pop,
            "suppress_per_capita_default": suppress_pc,
            "qa_status": qa_status_clean,
            "is_qa_clean": is_qa_clean,
            "neg_pending_codes_excluded": hm26["neg_pending_codes_excluded"],
            "recorded_ye_jun2026": hm26["recorded_raw"],
            "recorded_modelled": hm26["recorded_modelled"],
            "mean_severity_per_offence": hm26["mean_severity_per_offence"],
            "kish_n_eff": hm26["kish_n_eff"],
            "css_fy2024_25": css24,
            "css_fy2019_20": css19,
            "css_5yr_change_pct": css_5yr_chg,
            "css_national_rank": css_rank_map.get(fname),
            "css_caveat_flag": css_caveat,
            "volume_charge_pct": hm26["volume_charge_pct"],
            "volume_charge_se": hm26["volume_charge_se"],
            "volume_no_suspect_pct": hm26["volume_no_suspect_pct"],
            "volume_victim_attrition_pct": hm26["volume_victim_attrition_pct"],
            "volume_pending_pct": hm26["volume_pending_pct"],
            "harm_weighted_charge_pct": hm26["harm_weighted_charge_pct"],
            "harm_weighted_charge_pct_ye_jun2025": hm25["harm_weighted_charge_pct"],
            "harm_charge_yoy_pp": clean_float(hm26["harm_weighted_charge_pct"] - hm25["harm_weighted_charge_pct"], 4)
                if is_qa_clean and not hm25["neg_pending_codes_excluded"] else None,
            "harm_charge_se_delta": hm26["harm_charge_se_delta"],
            "harm_charge_ci95_lo": hm26["harm_charge_ci95_lo_boot"],
            "harm_charge_ci95_hi": hm26["harm_charge_ci95_hi_boot"],
            "harm_charge_ci95_lo_delta": hm26["harm_charge_ci95_lo_delta"],
            "harm_charge_ci95_hi_delta": hm26["harm_charge_ci95_hi_delta"],
            "harm_charge_pending_lo": hm26["harm_charge_pending_lo"],
            "harm_charge_pending_hi": hm26["harm_charge_pending_hi"],
            "harm_weighted_no_suspect_pct": hm26["harm_weighted_no_suspect_pct"],
            "harm_weighted_victim_attrition_pct": hm26["harm_weighted_victim_attrition_pct"],
            "harm_weighted_pending_pct": hm26["harm_weighted_pending_pct"],
            "volume_minus_harm_gap_pp": hm26["volume_minus_harm_gap_pp"],
            "gap_ci95_lo": hm26["gap_ci95_lo_boot"],
            "gap_ci95_hi": hm26["gap_ci95_hi_boot"],
            "cps_area": cps_area_label,
            "cps_pfa_referrals": int(cps_row["referrals"]),
            "cps_pfa_legal_decisions": int(cps_row["legal_decisions"]),
            "cps_pfa_charged": int(cps_row["charged"]),
            "cps_pfa_total_prosecutions": int(cps_row["total_prosecutions"]),
            "cps_pfa_convictions": int(cps_row["convictions"]),
            "cps_pfa_charge_rate_pct": clean_float(cps_row["charge_rate_pct"], 2),
            "cps_pfa_conviction_rate_pct": clean_float(cps_row["conviction_rate_pct"], 2),
            "cps_pfa_non_conviction_pct": clean_float(cps_row["non_conviction_rate_pct"], 2),
            "cps_pfa_avg_days_ref_to_charge": clean_float(cps_row["avg_days_referral_to_charge"], 1),
            "cps_pfa_avg_days_charge_to_final": clean_float(cps_row["avg_days_charge_to_finalisation"], 1),
            "cps_area_live_crown_caseload": cps_live_cc,
            "cps_national_victim_attrition_pct": clean_float(cps_nat_victim_att_pct, 2),
            "lcjb_area": lcjb_name,
            "lcjb_mapping_type": lcjb_type,
            "lcjb_open_cases_2026q3": lcjb_open,
            "lcjb_receipts_2026q3": lcjb_rec,
            "lcjb_disposals_2026q3": lcjb_disp,
            "lcjb_open_cases_per_100k": lcjb_per_100k,
            "poca_aris_fy2025_26_gbp_m": aris_gbp_m,
            "poca_aris_gbp_per_100k": aris_per_100k,
            "transparency_score": trans_score,
            "transparency_grade": trans_grade,
            "trans_sub_street_9yr_30": sub_street,
            "trans_sub_stop_search_20": sub_ss,
            "trans_sub_ho_qa_20": sub_qa,
            "trans_sub_csp_assigned_20": sub_csp,
            "trans_sub_appeal_feed_10": sub_appeal,
            "police_uk_present_months_108": puk_present_108,
            "stop_search_present_months_24": ss_avail,
            "csp_unassigned_fy2526_pct": clean_float(unassigned_sh, 2),
            "appeal_discoverability_tier": appeal_tier,
            "_hm": hm26,
        })

    # Empirical Bayes logit-normal shrinkage on Harm-Weighted Charge % (fit on 42 QA-clean forces)
    th_arr = np.array([r["_hm"]["_logit_val"] for r in raw_rows], dtype=float)
    v_arr = np.array([r["_hm"]["_logit_var"] for r in raw_rows], dtype=float)
    clean_mask = np.array([r["is_qa_clean"] for r in raw_rows], dtype=bool)
    eb = paule_mandel_eb_logit(th_arr, v_arr, clean_mask)

    # Clean 42-force national benchmarks & medians for quadrants
    clean_rows = [r for r in raw_rows if r["is_qa_clean"]]
    med_vol = float(np.median([r["volume_charge_pct"] for r in clean_rows]))
    med_harm = float(np.median([r["harm_weighted_charge_pct"] for r in clean_rows]))
    ew_clean_N = sum(r["_hm"]["_N"] for r in clean_rows)
    ew_clean_W = sum(r["_hm"]["_W"] for r in clean_rows)
    ew_vol_chg = 100.0 * sum(r["_hm"]["_c_sum"] for r in clean_rows) / ew_clean_N
    ew_harm_chg = 100.0 * sum(r["_hm"]["_wc_sum"] for r in clean_rows) / ew_clean_W
    ew_vol_ns = 100.0 * sum(r["_hm"]["_ns_sum"] for r in clean_rows) / ew_clean_N
    ew_harm_ns = 100.0 * sum(r["_hm"]["_wns_sum"] for r in clean_rows) / ew_clean_W
    ew_vol_va = 100.0 * sum(r["_hm"]["_va_sum"] for r in clean_rows) / ew_clean_N
    ew_harm_va = 100.0 * sum(r["_hm"]["_wva_sum"] for r in clean_rows) / ew_clean_W

    # Attach EB estimates & quadrant classification
    quad_counts = {
        "High-Volume / High-Harm": 0,
        "High-Volume / Low-Harm": 0,
        "Low-Volume / High-Harm": 0,
        "Low-Volume / Low-Harm": 0,
    }
    for i, r in enumerate(raw_rows):
        pm = float(eb["post_mean_logit"][i])
        ps = float(eb["post_se_logit"][i])
        eb_pct = 100.0 / (1.0 + math.exp(-pm))
        eb_lo = 100.0 / (1.0 + math.exp(-(pm - 1.959964 * ps)))
        eb_hi = 100.0 / (1.0 + math.exp(-(pm + 1.959964 * ps)))
        r["eb_harm_weighted_charge_pct"] = clean_float(eb_pct, 4)
        r["eb_harm_charge_ci95_lo"] = clean_float(eb_lo, 4)
        r["eb_harm_charge_ci95_hi"] = clean_float(eb_hi, 4)
        r["eb_shrinkage_weight"] = clean_float(float(eb["shrinkage_weight"][i]), 4)

        hi_v = r["volume_charge_pct"] >= med_vol
        hi_h = r["harm_weighted_charge_pct"] >= med_harm
        qlabel = f"{'High' if hi_v else 'Low'}-Volume / {'High' if hi_h else 'Low'}-Harm"
        r["quadrant"] = qlabel if r["is_qa_clean"] else "QA flagged — comparison withheld"
        if r["is_qa_clean"]:
            quad_counts[qlabel] += 1
        del r["_hm"]

    # Correlations (clean 42 forces)
    v_vec = np.array([r["volume_charge_pct"] for r in clean_rows])
    h_vec = np.array([r["harm_weighted_charge_pct"] for r in clean_rows])
    pear_r, pear_p = stats.pearsonr(v_vec, h_vec)
    spear_r, spear_p = stats.spearmanr(v_vec, h_vec)

    # Also compute BTP harm-weighted metrics separately for its dossier
    btp_idx = ci_forces.index("British Transport Police")
    btp_hm = compute_force_harm_metrics(btp_idx, pidx_jun26, n_boot=1000)

    # Summary rankings (clean 42 forces)
    by_harm_desc = sorted(clean_rows, key=lambda x: x["harm_weighted_charge_pct"], reverse=True)
    by_gap_desc = sorted(clean_rows, key=lambda x: x["volume_minus_harm_gap_pp"], reverse=True)
    by_trans_asc = sorted(raw_rows, key=lambda x: (x["transparency_score"], x["force"]))

    harm_summary = {
        "period": "Year ending June 2026 (with June 2025 YoY comparator)",
        "ons_css_reference_fy": "2024-25 (Year ending March 2025)",
        "active_offence_codes_matched": len(code_weights),
        "weight_match_modes": {mode: sum(c[-1] == mode for c in code_weights)
                              for mode in sorted({c[-1] for c in code_weights})},
        "interval_scope": "Conditional binomial simulations with fixed counts by code. Recording errors, clustering, pending decisions and weight uncertainty are outside these intervals.",
        "total_recorded_offences_ew43": int(tot_rec_ew),
        "code_weight_coverage_pct": clean_float(code_coverage_pct, 4),
        "qa_clean_forces_count": len(clean_rows),
        "qa_flagged_forces": [r["force"] for r in raw_rows if not r["is_qa_clean"]],
        "national_ew_benchmark_clean42": {
            "recorded_modelled": int(ew_clean_N),
            "volume_charge_pct": clean_float(ew_vol_chg, 4),
            "harm_weighted_charge_pct": clean_float(ew_harm_chg, 4),
            "volume_minus_harm_gap_pp": clean_float(ew_vol_chg - ew_harm_chg, 4),
            "volume_no_suspect_pct": clean_float(ew_vol_ns, 4),
            "harm_weighted_no_suspect_pct": clean_float(ew_harm_ns, 4),
            "volume_victim_attrition_pct": clean_float(ew_vol_va, 4),
            "harm_weighted_victim_attrition_pct": clean_float(ew_harm_va, 4),
            "median_volume_charge_pct": clean_float(med_vol, 4),
            "median_harm_weighted_charge_pct": clean_float(med_harm, 4),
            "ons_css_ew_fy2024_25": clean_float(ew_css_2425, 4),
            "ons_css_ew_fy2019_20": clean_float(ew_css_1920, 4),
            "ons_css_ew_5yr_change_pct": clean_float(100.0 * (ew_css_2425 - ew_css_1920) / ew_css_1920, 3),
        },
        "correlation_volume_vs_harm_clean42": {
            "pearson_r": clean_float(pear_r, 4),
            "pearson_p": clean_pval(pear_p),
            "spearman_rho": clean_float(spear_r, 4),
            "spearman_p": clean_pval(spear_p),
            "r_squared": clean_float(pear_r ** 2, 4),
        },
        "empirical_bayes_prior_clean42": {
            k: v for k, v in eb.items() if not isinstance(v, np.ndarray)
        },
        "quadrant_counts_clean42": quad_counts,
        "top_5_harm_clearance_clean42": [
            {
                "force": r["force"],
                "slug": r["slug"],
                "harm_weighted_charge_pct": r["harm_weighted_charge_pct"],
                "eb_harm_weighted_charge_pct": r["eb_harm_weighted_charge_pct"],
                "volume_charge_pct": r["volume_charge_pct"],
                "volume_minus_harm_gap_pp": r["volume_minus_harm_gap_pp"],
            }
            for r in by_harm_desc[:5]
        ],
        "bottom_5_harm_clearance_clean42": [
            {
                "force": r["force"],
                "slug": r["slug"],
                "harm_weighted_charge_pct": r["harm_weighted_charge_pct"],
                "eb_harm_weighted_charge_pct": r["eb_harm_weighted_charge_pct"],
                "volume_charge_pct": r["volume_charge_pct"],
                "volume_minus_harm_gap_pp": r["volume_minus_harm_gap_pp"],
            }
            for r in reversed(by_harm_desc[-5:])
        ],
        "largest_positive_volume_overstates_harm_gaps": [
            {
                "force": r["force"],
                "slug": r["slug"],
                "volume_charge_pct": r["volume_charge_pct"],
                "harm_weighted_charge_pct": r["harm_weighted_charge_pct"],
                "volume_minus_harm_gap_pp": r["volume_minus_harm_gap_pp"],
                "gap_ci95": [r["gap_ci95_lo"], r["gap_ci95_hi"]],
            }
            for r in by_gap_desc[:5]
        ],
        "largest_negative_harm_exceeds_volume_gaps": [
            {
                "force": r["force"],
                "slug": r["slug"],
                "volume_charge_pct": r["volume_charge_pct"],
                "harm_weighted_charge_pct": r["harm_weighted_charge_pct"],
                "volume_minus_harm_gap_pp": r["volume_minus_harm_gap_pp"],
                "gap_ci95": [r["gap_ci95_lo"], r["gap_ci95_hi"]],
            }
            for r in reversed(by_gap_desc[-5:])
        ],
        "transparency_summary": {
            "mean_score": clean_float(float(np.mean([r["transparency_score"] for r in raw_rows])), 2),
            "median_score": clean_float(float(np.median([r["transparency_score"] for r in raw_rows])), 2),
            "grade_distribution": {
                g: sum(1 for r in raw_rows if r["transparency_grade"] == g) for g in ["A", "B", "C", "D", "F"]
            },
            "lowest_5_transparency_forces": [
                {
                    "force": r["force"],
                    "slug": r["slug"],
                    "score": r["transparency_score"],
                    "grade": r["transparency_grade"],
                    "street_months_108": r["police_uk_present_months_108"],
                    "csp_unassigned_pct": r["csp_unassigned_fy2526_pct"],
                    "qa_status": r["qa_status"],
                }
                for r in by_trans_asc[:5]
            ],
        },
        "force_scorecards": raw_rows,
    }

    return raw_rows, harm_summary, btp_hm


# ---------------------------------------------------------------------------
# Part 2: Multi-Quarter Aligned National System Timeseries (2016-Q1..2026-Q3)
# ---------------------------------------------------------------------------

def build_justice_system_timeseries() -> pd.DataFrame:
    """
    Build strictly unit-separated 43-quarter national system panel
    (2016-Q1..2026-Q3) joining Home Office recorded crime, MoJ Crown Court
    CCSQ, MoJ OMSQ custody split, HMPPS weekly capacity, CPS live Crown
    caseload, and Home Office FNO returns.
    """
    moj = pd.read_csv(DATA_JUSTICE / "moj_crown_court_quarterly.csv").sort_values("period").copy()

    # Map YYYY-Q# -> quarter_end YYYY-MM (quarter column may be 'Q1'..'Q4' or 1..4)
    moj["quarter_num"] = moj["quarter"].astype(str).str.replace("Q", "", regex=False).astype(int)
    q_to_m = {1: "03", 2: "06", 3: "09", 4: "12"}
    moj["quarter_end_month"] = moj.apply(lambda r: f"{int(r['year'])}-{q_to_m[int(r['quarter_num'])]}", axis=1)
    moj["is_covid_period"] = moj["period"].isin({"2020-Q2", "2020-Q3", "2020-Q4", "2021-Q1", "2021-Q2"}).astype(int)

    # 1. Home Office quarterly recorded crime (E&W territorial sum from pfa_quarterly_2012_2026.csv)
    pfa_q = pd.read_csv(DATA_HIST / "pfa_quarterly_2012_2026.csv")
    # Exclude aggregate rows if present — check territorial_ew & All recorded crime (excl. fraud)
    pfa_ew = pfa_q[
        (pfa_q["territorial_scope"] == "territorial_ew")
        & (pfa_q["offence_category"] == "All recorded crime (excl. fraud)")
    ]
    if len(pfa_ew) == 0:
        # Sum across non-overlapping atomic offence categories per quarter if All recorded crime not listed
        pfa_ew = pfa_q[pfa_q["territorial_scope"] == "territorial_ew"]
    ho_by_q = pfa_ew.groupby("quarter_end")["recorded"].sum().to_dict()

    # 2. HMPPS / OMSQ prison capacity
    hmp = pd.read_csv(DATA_JUSTICE / "hmpps_prison_capacity.csv")
    omsq = hmp[hmp["series_granularity"] == "monthly_omsq_custody_split"].copy()
    omsq["ym"] = omsq["snapshot_date"].str.slice(0, 7)
    omsq_by_ym = omsq.set_index("ym")

    wk = hmp[hmp["series_granularity"] == "weekly_hmpps_estate"].copy()
    wk["dt"] = pd.to_datetime(wk["snapshot_date"])
    wk["period"] = wk["dt"].dt.year.astype(str) + "-Q" + wk["dt"].dt.quarter.astype(str)
    wk_q = wk.groupby("period").agg(
        hmpps_usable_capacity_places=("usable_operational_capacity", "mean"),
        hmpps_headroom_places=("headroom_places", "mean"),
        hmpps_min_headroom_places=("headroom_places", "min"),
        hmpps_occupancy_pct=("occupancy_pct", "mean"),
        hmpps_hdc_caseload_stock=("hdc_caseload", "mean"),
    )

    # 3. CPS live Crown Court caseload (TOTAL across E&W, 2019-Q2..2026-Q2)
    cps = pd.read_csv(DATA_JUSTICE / "cps_area_quarterly.csv")
    cps_cc = cps[(cps["cps_area"] == "TOTAL") & (cps["live_crown_court_caseload"].notna())].drop_duplicates(
        subset=["quarter_end_month"], keep="last"
    ).set_index("quarter_end_month")["live_crown_court_caseload"].to_dict()

    # 4. FNO quarterly returns (UK-wide aggregate)
    fno = pd.read_csv(DATA_JUSTICE / "fno_returns_quarterly.csv")
    fno_q = fno[fno["table_section"] == "quarterly_aggregate"].set_index("period")

    rows = []
    for _, r in moj.iterrows():
        per = r["period"]
        ym = r["quarter_end_month"]
        om = omsq_by_ym.loc[ym] if ym in omsq_by_ym.index else None
        wq = wk_q.loc[per] if per in wk_q.index else None
        fq = fno_q.loc[per] if per in fno_q.index else None

        rows.append({
            "period": per,
            "year": int(r["year"]),
            "quarter": int(r["quarter_num"]),
            "quarter_end_month": ym,
            "is_covid_period": int(r["is_covid_period"]),
            "ho_recorded_crime_ew_offences": int(ho_by_q[ym]) if ym in ho_by_q else None,
            "moj_cc_open_cases": int(r["open_cases_all"]),
            "moj_cc_receipts_cases": int(r["receipts_all"]),
            "moj_cc_disposals_cases": int(r["disposals_all"]),
            "moj_cc_net_backlog_change_cases": int(r["receipts_all"] - r["disposals_all"]),
            "moj_cc_trials_effective_pct": clean_float(r["trials_effective_pct"], 2),
            "moj_cc_trials_cracked_pct": clean_float(r["trials_cracked_pct"], 2),
            "moj_cc_trials_ineffective_pct": clean_float(r["trials_ineffective_pct"], 2),
            "moj_cc_median_days_offence_to_completion": clean_float(r["median_days_offence_to_completion"], 1),
            "moj_cc_median_days_offence_to_charge": clean_float(r["median_days_offence_to_charge"], 1),
            "moj_cc_median_days_charge_to_first_listing": clean_float(r["median_days_charge_to_first_listing"], 1),
            "moj_cc_median_days_sending_to_main": clean_float(r["median_days_sending_to_main_hearing"], 1),
            "moj_cc_median_days_main_to_completion": clean_float(r["median_days_main_hearing_to_completion"], 1),
            "moj_cc_open_median_age_days": clean_float(r["open_caseload_median_days"], 1),
            "omsq_prison_total_pop_stock": int(om["total_population"]) if om is not None else None,
            "omsq_remand_pop_stock": int(om["remand_population"]) if om is not None and pd.notna(om["remand_population"]) else None,
            "omsq_remand_share_pct": clean_float(om["remand_share_pct"], 2) if om is not None else None,
            "omsq_sentenced_pop_stock": int(om["sentenced_population"]) if om is not None and pd.notna(om["sentenced_population"]) else None,
            "hmpps_usable_capacity_places": clean_float(wq["hmpps_usable_capacity_places"], 1) if wq is not None else None,
            "hmpps_headroom_places": clean_float(wq["hmpps_headroom_places"], 1) if wq is not None else None,
            "hmpps_min_headroom_places": clean_float(wq["hmpps_min_headroom_places"], 1) if wq is not None else None,
            "hmpps_occupancy_pct": clean_float(wq["hmpps_occupancy_pct"], 2) if wq is not None else None,
            "hmpps_hdc_caseload_stock": clean_float(wq["hmpps_hdc_caseload_stock"], 1) if wq is not None else None,
            "cps_live_crown_caseload": int(cps_cc[ym]) if ym in cps_cc else None,
            "fno_returns_uk_events": int(fq["fno_returns_count"]) if fq is not None else None,
            "uk_enforced_returns_events": int(fq["uk_all_enforced_returns"]) if fq is not None and pd.notna(fq["uk_all_enforced_returns"]) else None,
            "uk_voluntary_returns_events": int(fq["uk_all_voluntary_returns"]) if fq is not None and pd.notna(fq["uk_all_voluntary_returns"]) else None,
            "uk_port_returns_events": int(fq["uk_all_port_returns"]) if fq is not None and pd.notna(fq["uk_all_port_returns"]) else None,
        })

    panel = pd.DataFrame(rows)
    panel["moj_cc_open_stock_change_cases"] = panel["moj_cc_open_cases"].diff()
    panel["moj_cc_stock_change_minus_net_flow_cases"] = (
        panel["moj_cc_open_stock_change_cases"] - panel["moj_cc_net_backlog_change_cases"]
    )
    return panel


# ---------------------------------------------------------------------------
# Part 3: Five Formal Bottleneck Econometric Tests
# ---------------------------------------------------------------------------

def run_bottleneck_econometrics(
    ts_df: pd.DataFrame,
    scorecards: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run all 5 formal whole-system econometric & structural audits."""

    # Helper to build seasonal + COVID design matrix
    def q_dummies(df_sub: pd.DataFrame) -> np.ndarray:
        q2 = (df_sub["quarter"] == 2).astype(float).to_numpy()
        q3 = (df_sub["quarter"] == 3).astype(float).to_numpy()
        q4 = (df_sub["quarter"] == 4).astype(float).to_numpy()
        return np.column_stack([q2, q3, q4])

    # =====================================================================
    # TEST 1: PRISON CAPACITY & REMAND PRESSURE vs CROWN COURT BACKLOG
    # =====================================================================
    df1 = ts_df.copy()
    df1["d_backlog"] = df1["moj_cc_open_cases"].diff()
    df1["d_remand"] = df1["omsq_remand_pop_stock"].diff()
    df1["d_remand_lag1"] = df1["d_remand"].shift(1)
    df1["d_backlog_lag1"] = df1["d_backlog"].shift(1)
    df1["d_prison_total"] = df1["omsq_prison_total_pop_stock"].diff()

    def _fit_t1_window(sub: pd.DataFrame, include_covid: bool = True) -> dict[str, Any]:
        s = sub.dropna(subset=["d_backlog", "d_remand"]).copy()
        cols = ["intercept", "d_remand"]
        X_parts = [np.ones(len(s)), s["d_remand"].to_numpy(dtype=float)]
        if include_covid and s["is_covid_period"].nunique() > 1:
            cols.append("is_covid")
            X_parts.append(s["is_covid_period"].to_numpy(dtype=float))
        qd = q_dummies(s)
        cols.extend(["q2", "q3", "q4"])
        X_parts.append(qd)
        X = np.column_stack(X_parts)
        return ols_newey_west(s["d_backlog"].to_numpy(dtype=float), X, cols, maxlags=4)

    t1_full = _fit_t1_window(df1, include_covid=True)
    t1_pre = _fit_t1_window(df1[df1["period"] <= "2020-Q1"], include_covid=False)
    t1_post = _fit_t1_window(df1[df1["period"] >= "2021-Q3"], include_covid=False)

    # Chow break test on (d_backlog ~ 1 + d_remand + Q2..Q4) pre-COVID vs post-COVID
    s_pre = df1[df1["period"] <= "2020-Q1"].dropna(subset=["d_backlog", "d_remand"])
    s_post = df1[df1["period"] >= "2021-Q3"].dropna(subset=["d_backlog", "d_remand"])
    t1_chow = chow_structural_break_test(
        s_pre["d_backlog"].to_numpy(dtype=float),
        np.column_stack([np.ones(len(s_pre)), s_pre["d_remand"].to_numpy(dtype=float), q_dummies(s_pre)]),
        s_post["d_backlog"].to_numpy(dtype=float),
        np.column_stack([np.ones(len(s_post)), s_post["d_remand"].to_numpy(dtype=float), q_dummies(s_post)]),
    )

    # Bidirectional Granger-style lead/lag test (remand_{t-1} -> backlog_t vs backlog_{t-1} -> remand_t)
    s_gr = df1.dropna(subset=["d_backlog", "d_remand", "d_backlog_lag1", "d_remand_lag1"]).copy()
    X_gr = np.column_stack([
        np.ones(len(s_gr)),
        s_gr["d_backlog_lag1"].to_numpy(dtype=float),
        s_gr["d_remand_lag1"].to_numpy(dtype=float),
        s_gr["is_covid_period"].to_numpy(dtype=float),
        q_dummies(s_gr),
    ])
    gr_cols = ["intercept", "d_backlog_lag1", "d_remand_lag1", "is_covid", "q2", "q3", "q4"]
    t1_granger_rem_to_bl = ols_newey_west(s_gr["d_backlog"].to_numpy(dtype=float), X_gr, gr_cols, maxlags=4)
    t1_granger_bl_to_rem = ols_newey_west(s_gr["d_remand"].to_numpy(dtype=float), X_gr, gr_cols, maxlags=4)

    # Weekly 2025-2026 HMPPS estate headroom audit (93 weekly snapshots)
    hmp = pd.read_csv(DATA_JUSTICE / "hmpps_prison_capacity.csv")
    wk = hmp[hmp["series_granularity"] == "weekly_hmpps_estate"].sort_values("snapshot_date").copy()
    dates = pd.to_datetime(wk["snapshot_date"])
    wk["t"] = (dates - dates.iloc[0]).dt.days / 7
    wk_trend = ols_newey_west(
        wk["headroom_places"].to_numpy(dtype=float),
        np.column_stack([np.ones(len(wk)), wk["t"].to_numpy(dtype=float)]),
        ["intercept", "weekly_slope_places"],
        maxlags=4, time_index=wk["t"].to_numpy(),
    )
    omsq = hmp[hmp["series_granularity"] == "monthly_omsq_custody_split"].sort_values("snapshot_date").copy()
    rem_2019 = float(omsq[omsq["snapshot_date"] == "2019-12-31"]["remand_population"].iloc[0])
    rem_2026 = float(omsq.iloc[-1]["remand_population"])
    rem_sh_2019 = float(omsq[omsq["snapshot_date"] == "2019-12-31"]["remand_share_pct"].iloc[0])
    rem_sh_2026 = float(omsq.iloc[-1]["remand_share_pct"])

    b_t1 = t1_full["coefficients"]["d_remand"]["coef"]
    p_t1 = t1_full["coefficients"]["d_remand"]["p_value"]

    test_1 = {
        "test_id": "TEST-01",
        "title": "Prison Remand Pressure, Usable Estate Headroom & Crown Court Backlog Co-Movement",
        "headline_finding": (
            f"Quarterly changes in Crown Court open backlog are associated with changes in prison remand population "
            f"(full-series beta = {b_t1:+.2f} open cases per +1 remand prisoner, HAC SE = "
            f"{t1_full['coefficients']['d_remand']['hac_se']:.2f}, p = {p_t1:.4f}, R² = {t1_full['r_squared']:.3f}); "
            f"remand stock rose +{100*(rem_2026-rem_2019)/rem_2019:.1f}% from {int(rem_2019):,} ({rem_sh_2019:.1f}% share, Dec 2019) "
            f"to {int(rem_2026):,} ({rem_sh_2026:.1f}% share, Sep 2026) and HMPPS estate occupancy was "
            f"{wk.iloc[-1]['occupancy_pct']:.2f}% ({int(wk.iloc[-1]['headroom_places']):,} usable places headroom on {wk.iloc[-1]['snapshot_date']})."
        ),
        "contemporaneous_first_diff_models": {
            "full_2016q2_2026q3": t1_full,
            "pre_covid_2016q2_2020q1": t1_pre,
            "post_covid_2021q3_2026q3": t1_post,
            "chow_pre_vs_post_covid": t1_chow,
        },
        "bidirectional_lag_dynamics": {
            "lagged_remand_to_backlog": t1_granger_rem_to_bl,
            "lagged_backlog_to_remand": t1_granger_bl_to_rem,
        },
        "remand_surge_summary": {
            "remand_dec2019": int(rem_2019),
            "remand_share_dec2019_pct": clean_float(rem_sh_2019, 2),
            "remand_sep2026": int(rem_2026),
            "remand_share_sep2026_pct": clean_float(rem_sh_2026, 2),
            "remand_growth_pct": clean_float(100.0 * (rem_2026 - rem_2019) / rem_2019, 2),
        },
        "weekly_hmpps_estate_2025_2026": {
            "n_weeks": int(len(wk)),
            "calendar_weeks_inclusive": int(wk["t"].iloc[-1] + 1),
            "missing_weekly_snapshots": int(wk["t"].iloc[-1] + 1 - len(wk)),
            "start_date": str(wk.iloc[0]["snapshot_date"]),
            "end_date": str(wk.iloc[-1]["snapshot_date"]),
            "latest_total_population": int(wk.iloc[-1]["total_population"]),
            "latest_usable_capacity": int(wk.iloc[-1]["usable_operational_capacity"]),
            "latest_headroom_places": int(wk.iloc[-1]["headroom_places"]),
            "latest_occupancy_pct": clean_float(wk.iloc[-1]["occupancy_pct"], 2),
            "min_headroom_places": int(wk["headroom_places"].min()),
            "min_headroom_date": str(wk.loc[wk["headroom_places"].idxmin(), "snapshot_date"]),
            "max_occupancy_pct": clean_float(wk["occupancy_pct"].max(), 2),
            "weeks_above_97pct_occupancy": int((wk["occupancy_pct"] >= 97.0).sum()),
            "latest_hdc_caseload": int(wk.iloc[-1]["hdc_caseload"]),
            "headroom_weekly_trend": wk_trend,
        },
        "symmetric_alternative_explanations": [
            "Longer waits for trial or sentence could increase the number of people held on remand.",
            "Upstream charge/severity shift: More indictable-only and either-way cases sent to Crown Court simultaneously raise both Crown Court receipts and custodial remand admissions.",
            "Policy interventions (SDS40 early-release tranches, Operation Early Dawn, HDC expansion/contraction) decouple total prison headroom from court backlog in 2024–2026.",
        ],
    }

    # =====================================================================
    # TEST 2: CROWN COURT BACKLOG ACCUMULATION, TIMELINESS & TRIAL COLLAPSE
    # =====================================================================
    df2 = ts_df.copy()
    df2["t"] = np.arange(len(df2), dtype=float)
    df2["post_2020q2"] = (df2["period"] >= "2020-Q2").astype(float)

    # Structural shift in net quarterly accumulation (receipts - disposals)
    X_net = np.column_stack([
        np.ones(len(df2)),
        df2["post_2020q2"].to_numpy(dtype=float),
        df2["is_covid_period"].to_numpy(dtype=float),
        q_dummies(df2),
    ])
    t2_net_shift = ols_newey_west(
        df2["moj_cc_net_backlog_change_cases"].to_numpy(dtype=float),
        X_net,
        ["intercept", "post_2020q2_shift", "is_covid", "q2", "q3", "q4"],
        maxlags=4,
    )
    # Structural shift in trial effectiveness %
    t2_eff_shift = ols_newey_west(
        df2["moj_cc_trials_effective_pct"].to_numpy(dtype=float),
        X_net,
        ["intercept", "post_2020q2_shift", "is_covid", "q2", "q3", "q4"],
        maxlags=4,
    )
    # Structural shift in median offence-to-completion days
    t2_time_shift = ols_newey_west(
        df2["moj_cc_median_days_offence_to_completion"].to_numpy(dtype=float),
        X_net,
        ["intercept", "post_2020q2_shift", "is_covid", "q2", "q3", "q4"],
        maxlags=4,
    )

    pre20 = df2[df2["period"] <= "2019-Q4"]
    post21 = df2[df2["period"] >= "2021-Q3"]
    latest_q = df2.iloc[-1]
    q19 = df2[df2["period"] == "2019-Q4"].iloc[0]

    # Offence-group concentration of the 83,055 backlog from moj_court_areas.csv (2026-Q3)
    mca = pd.read_csv(DATA_JUSTICE / "moj_court_areas.csv")
    mca_off = mca[(mca["period"] == "2026-Q3") & (mca["breakdown_type"] == "offence_group")].copy()
    all_off_open = int(latest_q["moj_cc_open_cases"])
    # Top-level mutually exclusive offence groups (exclude '00: All offences' and Rape sub-rows that nest inside 02: Sexual offences)
    rape_sub_labels = {"02: Sexual offences - Adult Rape", "02: Sexual offences - Child Rape"}
    mca_top_off = mca_off[(mca_off["offence_group"] != "00: All offences") & (~mca_off["offence_group"].isin(rape_sub_labels))].sort_values(
        "open_cases", ascending=False
    )
    offence_concentration = []
    for _, r in mca_top_off.iterrows():
        oc = int(r["open_cases"])
        offence_concentration.append({
            "offence_group": r["offence_group"],
            "open_cases": oc,
            "share_of_total_pct": clean_float(100.0 * oc / all_off_open, 2),
            "receipts_q3": int(r["receipts"]),
            "disposals_q3": int(r["disposals"]),
            "net_q3_change": int(r["receipts"] - r["disposals"]),
        })
    rape_sub_rows = []
    for lbl in sorted(rape_sub_labels):
        sub = mca_off[mca_off["offence_group"] == lbl]
        if len(sub):
            r = sub.iloc[0]
            rape_sub_rows.append({
                "offence_group": lbl,
                "open_cases": int(r["open_cases"]),
                "share_of_total_pct": clean_float(100.0 * int(r["open_cases"]) / all_off_open, 2),
            })

    # Chow test on open backlog linear trend pre-2020 vs post-2021
    t2_chow = chow_structural_break_test(
        pre20["moj_cc_open_cases"].to_numpy(dtype=float),
        np.column_stack([np.ones(len(pre20)), pre20["t"].to_numpy(dtype=float), q_dummies(pre20)]),
        post21["moj_cc_open_cases"].to_numpy(dtype=float),
        np.column_stack([np.ones(len(post21)), post21["t"].to_numpy(dtype=float), q_dummies(post21)]),
    )

    eff_shift = t2_eff_shift["coefficients"]["post_2020q2_shift"]["coef"]
    eff_p = t2_eff_shift["coefficients"]["post_2020q2_shift"]["p_value"]
    net_shift = t2_net_shift["coefficients"]["post_2020q2_shift"]["coef"]
    net_p = t2_net_shift["coefficients"]["post_2020q2_shift"]["p_value"]

    test_2 = {
        "test_id": "TEST-02",
        "title": "Crown Court open cases, completion times and trial effectiveness",
        "headline_finding": (
            f"Crown Court open backlog more than doubled from {int(q19['moj_cc_open_cases']):,} (2019-Q4) to "
            f"{int(latest_q['moj_cc_open_cases']):,} (2026-Q3, +{100*(latest_q['moj_cc_open_cases']-q19['moj_cc_open_cases'])/q19['moj_cc_open_cases']:.1f}%), "
            f"with an estimated shift in receipts less disposals of {net_shift:+,.0f} cases per quarter "
            f"from 2021-Q3 onwards compared with 2016-Q1 to 2020-Q1 (raw HAC p = {net_p:.4f}). "
            f"Median offence-to-completion rose from {q19['moj_cc_median_days_offence_to_completion']:.0f} to "
            f"{latest_q['moj_cc_median_days_offence_to_completion']:.0f} days (+{latest_q['moj_cc_median_days_offence_to_completion']-q19['moj_cc_median_days_offence_to_completion']:.0f} d), "
            f"and the effective trial share was {latest_q['moj_cc_trials_effective_pct']:.2f}% in 2026-Q3. "
            f"The estimated difference between periods was {eff_shift:+.2f} percentage points (raw HAC p = {eff_p:.3g})."
        ),
        "backlog_milestones": {
            "open_cases_2019_q4": int(q19["moj_cc_open_cases"]),
            "open_cases_2026_q3": int(latest_q["moj_cc_open_cases"]),
            "backlog_growth_2019q4_to_2026q3_pct": clean_float(100.0 * (latest_q["moj_cc_open_cases"] - q19["moj_cc_open_cases"]) / q19["moj_cc_open_cases"], 2),
            "pre_2020_mean_net_accumulation_per_q": clean_float(float(pre20["moj_cc_net_backlog_change_cases"].mean()), 1),
            "post_2021_mean_net_accumulation_per_q": clean_float(float(post21["moj_cc_net_backlog_change_cases"].mean()), 1),
            "latest_2026q3_receipts": int(latest_q["moj_cc_receipts_cases"]),
            "latest_2026q3_disposals": int(latest_q["moj_cc_disposals_cases"]),
            "latest_2026q3_net_change": int(latest_q["moj_cc_net_backlog_change_cases"]),
            "latest_2026q3_open_stock_change": int(latest_q["moj_cc_open_stock_change_cases"]),
            "net_flow_definition": "Receipts less disposals. Other adjustments can cause the observed change in open cases to differ.",
            "open_caseload_median_age_2019q4_days": clean_float(q19["moj_cc_open_median_age_days"], 1),
            "open_caseload_median_age_2026q3_days": clean_float(latest_q["moj_cc_open_median_age_days"], 1),
        },
        "timeliness_decomposition_days": {
            "2019_q4": {
                "offence_to_charge": clean_float(q19["moj_cc_median_days_offence_to_charge"], 1),
                "charge_to_first_listing": clean_float(q19["moj_cc_median_days_charge_to_first_listing"], 1),
                "sending_to_main_hearing": clean_float(q19["moj_cc_median_days_sending_to_main"], 1),
                "main_hearing_to_completion": clean_float(q19["moj_cc_median_days_main_to_completion"], 1),
                "offence_to_completion": clean_float(q19["moj_cc_median_days_offence_to_completion"], 1),
            },
            "2026_q3": {
                "offence_to_charge": clean_float(latest_q["moj_cc_median_days_offence_to_charge"], 1),
                "charge_to_first_listing": clean_float(latest_q["moj_cc_median_days_charge_to_first_listing"], 1),
                "sending_to_main_hearing": clean_float(latest_q["moj_cc_median_days_sending_to_main"], 1),
                "main_hearing_to_completion": clean_float(latest_q["moj_cc_median_days_main_to_completion"], 1),
                "offence_to_completion": clean_float(latest_q["moj_cc_median_days_offence_to_completion"], 1),
            },
        },
        "trial_effectiveness_summary": {
            "pre_2020_mean_effective_pct": clean_float(float(pre20["moj_cc_trials_effective_pct"].mean()), 2),
            "post_2021_mean_effective_pct": clean_float(float(post21["moj_cc_trials_effective_pct"].mean()), 2),
            "latest_2026q3_effective_pct": clean_float(latest_q["moj_cc_trials_effective_pct"], 2),
            "latest_2026q3_cracked_pct": clean_float(latest_q["moj_cc_trials_cracked_pct"], 2),
            "latest_2026q3_ineffective_pct": clean_float(latest_q["moj_cc_trials_ineffective_pct"], 2),
        },
        "econometric_models": {
            "net_accumulation_regime_shift": t2_net_shift,
            "trial_effectiveness_regime_shift": t2_eff_shift,
            "offence_to_completion_regime_shift": t2_time_shift,
            "chow_backlog_trend_pre2020_vs_post2021": t2_chow,
        },
        "offence_group_concentration_2026q3": offence_concentration,
        "rape_backlog_subtotals_2026q3": rape_sub_rows,
        "symmetric_alternative_explanations": [
            "Case complexity shift: Rising shares of multi-defendant, sexual/rape and digital-evidence trials require longer sitting days per disposal.",
            "Sitting-day & judicial/advocate capacity constraints: Fixed Crown Court sitting-day caps and criminal bar capacity limit disposals even when receipts rebound.",
            "Late guilty pleas & listing volatility: High cracked/ineffective trial rates reflect both prosecution/defence readiness gaps and witness attrition over extended waits.",
        ],
    }

    # =====================================================================
    # TEST 3: CROSS-FORCE VARIANCE DECOMPOSITION (WHERE ATTRITION VARIES MOST)
    # =====================================================================
    clean_sc = [r for r in scorecards if r["is_qa_clean"]]
    cps_area_df = pd.read_csv(DATA_JUSTICE / "cps_area_quarterly.csv")
    cps_14 = cps_area_df[
        (cps_area_df["metric_window"] == "rolling_4q (Q2 25-26 to Q1 26-27)")
        & (~cps_area_df["cps_area"].isin(["TOTAL", "Central Casework Divisions"]))
    ]

    def dispersion_block(
        label: str,
        stage: str,
        unit: str,
        values: list[float],
        n_expected_note: str,
        icc: float | None = None,
    ) -> dict[str, Any]:
        arr = np.array([v for v in values if v is not None and math.isfinite(v)], dtype=float)
        mean_v = float(np.mean(arr))
        med_v = float(np.median(arr))
        sd_v = float(np.std(arr, ddof=1))
        q25, q75 = float(np.percentile(arr, 25)), float(np.percentile(arr, 75))
        p10, p90 = float(np.percentile(arr, 10)), float(np.percentile(arr, 90))
        return {
            "metric": label,
            "pipeline_stage": stage,
            "statistical_unit": unit,
            "n_units": int(len(arr)),
            "coverage_note": n_expected_note,
            "mean": clean_float(mean_v, 3),
            "median": clean_float(med_v, 3),
            "sd": clean_float(sd_v, 3),
            "iqr": clean_float(q75 - q25, 3),
            "min": clean_float(float(np.min(arr)), 3),
            "max": clean_float(float(np.max(arr)), 3),
            "cv": clean_float(sd_v / mean_v if mean_v > 0 else None, 4),
            "p90_p10_ratio": clean_float(p90 / p10 if p10 > 0 else None, 3),
            "between_unit_icc": clean_float(icc, 4) if icc is not None else None,
        }

    # Exact binomial-overdispersion ICC for police force rates: tau^2 / (tau^2 + median(sampling_var))
    def police_rate_icc(rates_pct: list[float], denoms: list[float]) -> float:
        p = np.clip(np.array(rates_pct) / 100.0, 1e-4, 1.0 - 1e-4)
        n = np.array(denoms, dtype=float)
        th = np.log(p / (1.0 - p))
        v = 1.0 / (n * p * (1.0 - p))
        eb_res = paule_mandel_eb_logit(th, v, np.ones(len(p), dtype=bool))
        return float(eb_res["between_force_icc"])

    # Compute proxy 1:1 LCJB open backlog per 100k (38 non-suppressed 1:1 LCJBs + pooled London + pooled South Wales cluster = 40 non-overlapping court areas)
    lcjb_rates_non_overlapping = [
        r["lcjb_open_cases_per_100k"]
        for r in scorecards
        if r["lcjb_open_cases_per_100k"] is not None
        and r["lcjb_mapping_type"] in ("exact_1_to_1", "pooled_london_5_lcjbs", "pooled_south_wales_crown_cluster")
    ]

    v_blocks = [
        dispersion_block(
            "Police O1 Unweighted Volume Charge Rate (%)",
            "Police Investigation",
            "% of recorded offences (Home Office)",
            [r["volume_charge_pct"] for r in clean_sc],
            "42 QA-clean E&W territorial forces (Humberside withheld)",
            icc=police_rate_icc([r["volume_charge_pct"] for r in clean_sc], [r["recorded_modelled"] for r in clean_sc]),
        ),
        dispersion_block(
            "Police O1 ONS Harm-Weighted Charge Rate (%)",
            "Police Investigation (Harm-Weighted)",
            "% of CSS-weighted harm (Home Office × ONS CSS)",
            [r["harm_weighted_charge_pct"] for r in clean_sc],
            "42 QA-clean E&W territorial forces (Kish n_eff adjusted ICC)",
            icc=police_rate_icc([r["harm_weighted_charge_pct"] for r in clean_sc], [r["kish_n_eff"] for r in clean_sc]),
        ),
        dispersion_block(
            "Police O18 Unweighted No-Suspect Rate (%)",
            "Police Investigation",
            "% of recorded offences (Home Office)",
            [r["volume_no_suspect_pct"] for r in clean_sc],
            "42 QA-clean E&W territorial forces",
            icc=police_rate_icc([r["volume_no_suspect_pct"] for r in clean_sc], [r["recorded_modelled"] for r in clean_sc]),
        ),
        dispersion_block(
            "Police O18 Harm-Weighted No-Suspect Rate (%)",
            "Police Investigation (Harm-Weighted)",
            "% of CSS-weighted harm",
            [r["harm_weighted_no_suspect_pct"] for r in clean_sc],
            "42 QA-clean E&W territorial forces",
            icc=police_rate_icc([r["harm_weighted_no_suspect_pct"] for r in clean_sc], [r["kish_n_eff"] for r in clean_sc]),
        ),
        dispersion_block(
            "Police O14/16 Unweighted Victim Non-Support (%)",
            "Police Investigation / Victim Attrition",
            "% of recorded offences (Home Office)",
            [r["volume_victim_attrition_pct"] for r in clean_sc],
            "42 QA-clean E&W territorial forces",
            icc=police_rate_icc([r["volume_victim_attrition_pct"] for r in clean_sc], [r["recorded_modelled"] for r in clean_sc]),
        ),
        dispersion_block(
            "Police O14/16 Harm-Weighted Victim Non-Support (%)",
            "Police Investigation / Victim Attrition",
            "% of CSS-weighted harm",
            [r["harm_weighted_victim_attrition_pct"] for r in clean_sc],
            "42 QA-clean E&W territorial forces",
            icc=police_rate_icc([r["harm_weighted_victim_attrition_pct"] for r in clean_sc], [r["kish_n_eff"] for r in clean_sc]),
        ),
        dispersion_block(
            "CPS PFA Pre-Charge Decision Charge Rate (%)",
            "CPS Pre-Charge Decision",
            "% of CPS legal charging decisions (suspects)",
            [r["cps_pfa_charge_rate_pct"] for r in scorecards],
            "43 E&W territorial forces (rolling Q2 25-26..Q1 26-27)",
            icc=police_rate_icc([r["cps_pfa_charge_rate_pct"] for r in scorecards], [r["cps_pfa_legal_decisions"] for r in scorecards]),
        ),
        dispersion_block(
            "CPS Area Pre-Charge Decision Charge Rate (%)",
            "CPS Area",
            "% of CPS legal charging decisions (14 CPS Areas)",
            cps_14["charge_rate_pct"].dropna().tolist(),
            "14 territorial CPS Areas (excl. Central Casework Divisions)",
        ),
        dispersion_block(
            "CPS PFA Prosecution Conviction Rate (%)",
            "CPS Prosecution",
            "% of completed CPS prosecutions (defendants)",
            [r["cps_pfa_conviction_rate_pct"] for r in scorecards],
            "43 E&W territorial forces (rolling Q2 25-26..Q1 26-27)",
        ),
        dispersion_block(
            "HMCTS LCJB Crown Court Backlog per 100k Residents",
            "Crown Court Backlog",
            "Open Crown Court cases per 100,000 mid-2025 residents",
            lcjb_rates_non_overlapping,
            "40 proxy areas (38 single + London + South Wales cluster). Excludes 112 cases of unknown area. Court catchments can cross force boundaries.",
        ),
    ]
    v_ranked = sorted(v_blocks, key=lambda b: b["cv"] or 0.0, reverse=True)

    test_3 = {
        "test_id": "TEST-03",
        "title": "Cross-area dispersion by measure",
        "verdict": "DESCRIPTIVE",
        "headline_finding": (
            f"Relative cross-area dispersion (CV) is largest at HMCTS Crown Court Backlog per 100k "
            f"(CV = {next(b['cv'] for b in v_blocks if 'Backlog' in b['metric']):.3f}, p90/p10 = "
            f"{next(b['p90_p10_ratio'] for b in v_blocks if 'Backlog' in b['metric']):.2f}×) and Police O1 Charge Rates "
            f"(Volume CV = {v_blocks[0]['cv']:.3f}, Harm-Weighted CV = {v_blocks[1]['cv']:.3f}), and smaller at "
            f"downstream CPS Charging (CV = {next(b['cv'] for b in v_blocks if 'CPS PFA Pre-Charge' in b['metric']):.3f}) "
            f"and CPS Conviction Rates (CV = {next(b['cv'] for b in v_blocks if 'Conviction' in b['metric']):.3f}). "
            f"National CPS victim-attrition stops stood at 2.78% in 2026/27-Q1 (published nationally only, not by force)."
        ),
        "ranked_by_relative_dispersion_cv": v_ranked,
        "cps_victim_attrition_national_note": (
            "CPS publishes victim-attrition prosecution stops at national single-quarter granularity only "
            "(2.83% in 25/26-Q2, 2.64% Q3, 2.65% Q4, 2.78% in 26/27-Q1; 13,343 stops across 489,450 prosecutions = 2.73% 4-quarter rate). "
            "Force-level victim attrition is measured separately in Police Home Office outcomes O14/16."
        ),
        "symmetric_alternative_explanations": [
            "Recording & crime-mix heterogeneity: Urban/rural offence mix and police recording compliance widen police O1/O18 dispersion relative to CPS cases already screened to threshold.",
            "Court catchment vs resident population: Regional Crown Court centres (especially London) hear cross-border and specialist complex trials, inflating per-resident backlog dispersion.",
            "Screening before prosecution and higher average conviction percentages could both reduce the relative dispersion of conviction rates.",
        ],
    }

    # =====================================================================
    # TEST 4: POCA 6-YEAR ECONOMIC CRIME FUNNEL (STRICTLY NON-ADDITIVE)
    # =====================================================================
    poca = pd.read_csv(DATA_JUSTICE / "poca_asset_recovery.csv")
    pnat = poca[poca["record_type"] == "national_pipeline"].copy()
    fys = sorted(pnat["financial_year"].unique().tolist())

    def _pget(fy: str, metric: str) -> float | None:
        sub = pnat[(pnat["financial_year"] == fy) & (pnat["metric"] == metric)]
        return float(sub["value_gbp_millions"].iloc[0]) if len(sub) else None

    poca_yearly = []
    for fy in fys:
        denied = _pget(fy, "total_assets_denied_restraint_plus_seizures")
        restraint = _pget(fy, "restraint_orders_granted")
        seizures = _pget(fy, "forfeiture_seizures_and_afo_freezes_total")
        imposed = _pget(fy, "confiscation_orders_imposed")
        rec_nom = _pget(fy, "total_proceeds_recovered_nominal")
        rec_real = _pget(fy, "total_proceeds_recovered_real_2025_26_prices")
        conf_rec = _pget(fy, "confiscation_order_receipts")
        forf_rec = _pget(fy, "forfeiture_order_receipts_total")
        bank_afo = _pget(fy, "bank_afo_forfeiture_receipts")
        civil_rec = _pget(fy, "civil_recovery_order_receipts")
        vcomp = _pget(fy, "victim_compensation_paid")
        aris_tot = _pget(fy, "aris_allocations_total")
        poca_yearly.append({
            "financial_year": fy,
            "assets_denied_frozen_gbp_m": clean_float(denied, 2),
            "restraint_orders_gbp_m": clean_float(restraint, 2),
            "seizures_and_afo_freezes_gbp_m": clean_float(seizures, 2),
            "confiscation_orders_imposed_gbp_m": clean_float(imposed, 2),
            "cash_recovered_nominal_gbp_m": clean_float(rec_nom, 2),
            "cash_recovered_real_2526_gbp_m": clean_float(rec_real, 2),
            "confiscation_receipts_gbp_m": clean_float(conf_rec, 2),
            "forfeiture_receipts_gbp_m": clean_float(forf_rec, 2),
            "bank_afo_receipts_gbp_m": clean_float(bank_afo, 2),
            "civil_recovery_receipts_gbp_m": clean_float(civil_rec, 2),
            "victim_compensation_paid_gbp_m": clean_float(vcomp, 2),
            "aris_allocations_total_gbp_m": clean_float(aris_tot, 2),
            "confiscation_collection_ratio_pct": clean_float(100.0 * conf_rec / imposed, 2) if (conf_rec and imposed) else None,
            "bank_afo_share_of_forfeiture_pct": clean_float(100.0 * bank_afo / forf_rec, 2) if (bank_afo and forf_rec) else None,
            "bank_afo_share_of_total_cash_pct": clean_float(100.0 * bank_afo / rec_nom, 2) if (bank_afo and rec_nom) else None,
            "victim_comp_share_of_cash_pct": clean_float(100.0 * vcomp / rec_nom, 2) if (vcomp and rec_nom) else None,
        })

    # Log-linear trends across 6 FYs (Newey-West maxlags=2 given n=6)
    t6 = np.arange(len(poca_yearly), dtype=float)
    X6 = np.column_stack([np.ones(len(t6)), t6])
    poca_real_trend = ols_newey_west(
        np.log([r["cash_recovered_real_2526_gbp_m"] for r in poca_yearly]),
        X6,
        ["intercept", "annual_log_slope"],
        maxlags=2,
    )
    poca_afo_trend = ols_newey_west(
        np.log([r["bank_afo_receipts_gbp_m"] for r in poca_yearly]),
        X6,
        ["intercept", "annual_log_slope"],
        maxlags=2,
    )

    # Top/bottom 5 police forces by FY25-26 ARIS per 100k residents (excluding City of London from per-capita ranking)
    aris_ranked = sorted(
        [r for r in scorecards if r["poca_aris_gbp_per_100k"] is not None],
        key=lambda x: x["poca_aris_gbp_per_100k"],
        reverse=True,
    )
    fy25 = poca_yearly[-1]
    fy20 = poca_yearly[0]

    test_4 = {
        "test_id": "TEST-04",
        "title": "Six years of POCA asset recovery and account forfeiture receipts",
        "verdict": "DESCRIPTIVE",
        "non_additive_warning": (
            "NEVER add Assets Denied/Frozen (£1,053.37m in FY25-26) to Confiscation Orders Imposed (£367.29m) "
            "or Cash Recovered (£345.29m). Receipts can relate to earlier orders. The annual receipts-to-orders ratio cannot measure the proportion of this year’s orders collected."
        ),
        "headline_finding": (
            f"In FY 2025-26, £{fy25['assets_denied_frozen_gbp_m']:,.2f}m was denied/frozen and £{fy25['confiscation_orders_imposed_gbp_m']:,.2f}m "
            f"in confiscation orders imposed, while actual cash recovered totalled £{fy25['cash_recovered_nominal_gbp_m']:,.2f}m "
            f"(same-year confiscation receipts to orders ratio {fy25['confiscation_collection_ratio_pct']:.1f}% = £{fy25['confiscation_receipts_gbp_m']:.2f}m / £{fy25['confiscation_orders_imposed_gbp_m']:.2f}m). "
            f"Bank Account Forfeiture Orders (AFOs) surged from £{fy20['bank_afo_receipts_gbp_m']:.2f}m ({fy20['bank_afo_share_of_total_cash_pct']:.1f}% of cash) "
            f"to £{fy25['bank_afo_receipts_gbp_m']:.2f}m ({fy25['bank_afo_share_of_total_cash_pct']:.1f}% of all cash recovered, "
            f"{fy25['bank_afo_share_of_forfeiture_pct']:.1f}% of forfeiture). Victim compensation was £{fy25['victim_compensation_paid_gbp_m']:.2f}m "
            f"({fy25['victim_comp_share_of_cash_pct']:.2f}% of cash recovered)."
        ),
        "six_year_pipeline": poca_yearly,
        "trend_models": {
            "price_basis_caveat": "The publisher’s real-terms series labelled 2025–26 prices shows £352.22m in 2025–26, differing from £345.29m nominal. Treat this six-point series as exploratory pending clarification.",
            "real_cash_recovered_6yr_log_trend": poca_real_trend,
            "bank_afo_receipts_6yr_log_trend": poca_afo_trend,
        },
        "top_5_aris_forces_per_100k": [
            {
                "force": r["force"],
                "slug": r["slug"],
                "aris_fy2526_gbp_m": r["poca_aris_fy2025_26_gbp_m"],
                "aris_gbp_per_100k": r["poca_aris_gbp_per_100k"],
            }
            for r in aris_ranked[:5]
        ],
        "bottom_5_aris_forces_per_100k": [
            {
                "force": r["force"],
                "slug": r["slug"],
                "aris_fy2526_gbp_m": r["poca_aris_fy2025_26_gbp_m"],
                "aris_gbp_per_100k": r["poca_aris_gbp_per_100k"],
            }
            for r in reversed(aris_ranked[-5:])
        ],
        "city_of_london_aris_note": (
            f"City of London Police received £{next(r['poca_aris_fy2025_26_gbp_m'] for r in scorecards if r['force']=='London, City of'):.4f}m "
            "in FY 2025-26 ARIS allocations (national Lead Force for Fraud); excluded from per-resident rankings due to ~10k resident base."
        ),
        "symmetric_alternative_explanations": [
            "Civil/summary forfeiture speed vs criminal confiscation drag: Bank AFOs clear in Magistrates' Courts without awaiting Crown Court conviction, explaining rapid AFO share growth.",
            "Multi-year payment schedules and timing of large orders could contribute to differences between annual receipts and orders.",
            "High ARIS concentration in major urban/ROCU forces reflects specialist financial investigation units rather than higher underlying local fraud rates alone.",
        ],
    }

    # =====================================================================
    # TEST 5: FNO RETURNS 67-QUARTER STRUCTURAL AUDIT + MISSING DENOMINATOR
    # =====================================================================
    fno = pd.read_csv(DATA_JUSTICE / "fno_returns_quarterly.csv")
    fqa = fno[fno["table_section"] == "quarterly_aggregate"].sort_values("period").copy()
    fqa["quarter_num"] = fqa["quarter"].astype(str).str.replace("Q", "", regex=False).astype(int)
    fqa["t"] = np.arange(len(fqa), dtype=float)
    fqa["era_trough_2020_22"] = fqa["year"].between(2020, 2022).astype(float)
    fqa["era_recovery_2023_26"] = (fqa["year"] >= 2023).astype(float)

    q2_f = (fqa["quarter_num"] == 2).astype(float).to_numpy()
    q3_f = (fqa["quarter_num"] == 3).astype(float).to_numpy()
    q4_f = (fqa["quarter_num"] == 4).astype(float).to_numpy()
    X_fno = np.column_stack([
        np.ones(len(fqa)),
        fqa["era_trough_2020_22"].to_numpy(dtype=float),
        fqa["era_recovery_2023_26"].to_numpy(dtype=float),
        q2_f,
        q3_f,
        q4_f,
    ])
    t5_regime = ols_newey_west(
        fqa["fno_returns_count"].to_numpy(dtype=float),
        X_fno,
        ["intercept_pre2020", "trough_2020_2022_shift", "recovery_2023_2026_shift", "q2", "q3", "q4"],
        maxlags=4,
    )

    # Post-2022 linear growth trend (2023-Q1..2026-Q3, 15 quarters)
    f_rec = fqa[fqa["year"] >= 2023].copy()
    f_rec["t_rec"] = np.arange(len(f_rec), dtype=float)
    t5_rec_trend = ols_newey_west(
        f_rec["fno_returns_count"].to_numpy(dtype=float),
        np.column_stack([
            np.ones(len(f_rec)),
            f_rec["t_rec"].to_numpy(dtype=float),
            (f_rec["quarter_num"] == 2).astype(float).to_numpy(),
            (f_rec["quarter_num"] == 3).astype(float).to_numpy(),
            (f_rec["quarter_num"] == 4).astype(float).to_numpy(),
        ]),
        ["intercept", "quarterly_slope", "q2", "q3", "q4"],
        maxlags=4,
    )

    # Era means & latest YE Sep 2026 (2025-Q4..2026-Q3)
    pre_f = fqa[fqa["year"] <= 2019]
    tr_f = fqa[fqa["year"].between(2020, 2022)]
    rec_f = fqa[fqa["year"] >= 2023]
    ye_sep26 = fqa.tail(4)
    ye_fno_sum = int(ye_sep26["fno_returns_count"].sum())
    ye_enf_sum = int(ye_sep26["uk_all_enforced_returns"].sum())
    ye_vol_sum = int(ye_sep26["uk_all_voluntary_returns"].sum())
    ye_port_sum = int(ye_sep26["uk_all_port_returns"].sum())

    # Exact Ret_02d offence_group & sentence_length_band shares (YE-2026-06, n=5,962; avoid double-counting marginals!)
    fob = fno[fno["table_section"] == "offence_x_sentence_band"].copy()
    ret02d_total = int(fob[(fob["offence_group"] == "Total") & (fob["sentence_length_band"] == "Total")]["fno_returns_count"].iloc[0])
    off_breakdown = fob[(fob["sentence_length_band"] == "Total") & (fob["offence_group"] != "Total")].sort_values(
        "fno_returns_count", ascending=False
    )
    sent_breakdown = fob[(fob["offence_group"] == "Total") & (fob["sentence_length_band"] != "Total")].sort_values(
        "fno_returns_count", ascending=False
    )

    rec_slope = t5_rec_trend["coefficients"]["quarterly_slope"]["coef"]
    rec_p = t5_rec_trend["coefficients"]["quarterly_slope"]["p_value"]
    tr_shift = t5_regime["coefficients"]["trough_2020_2022_shift"]["coef"]
    tr_p = t5_regime["coefficients"]["trough_2020_2022_shift"]["p_value"]
    post_shift = t5_regime["coefficients"]["recovery_2023_2026_shift"]["coef"]
    post_p = t5_regime["coefficients"]["recovery_2023_2026_shift"]["p_value"]

    test_5 = {
        "test_id": "TEST-05",
        "title": "Quarterly FNO returns and the missing eligibility denominator",
        "headline_finding": (
            f"Across 67 quarters (2010-Q1..2026-Q3), FNO returns averaged {pre_f['fno_returns_count'].mean():,.0f}/q pre-2020, "
            f"changed by {tr_shift:,.0f}/q during 2020–2022 (HAC p = {tr_p:.3g}, mean {tr_f['fno_returns_count'].mean():,.0f}/q), "
            f"then trended upward across 2023–2026 (+{rec_slope:.1f} returns/quarter, HAC p = {rec_p:.3g}), reaching "
            f"{ye_fno_sum:,} in YE Sep 2026. The comparison of quarterly means for 2023–26 versus 2010–19 "
            f"was inconclusive ({post_shift:+.1f}/q, p = {post_p:.3f}). This test cannot establish equivalence. "
            "These tables lack an eligible cohort denominator for a removal rate."
        ),
        "era_summary": {
            "quarters_total": int(len(fqa)),
            "pre_2020_mean_per_q": clean_float(float(pre_f["fno_returns_count"].mean()), 1),
            "trough_2020_2022_mean_per_q": clean_float(float(tr_f["fno_returns_count"].mean()), 1),
            "recovery_2023_2026_mean_per_q": clean_float(float(rec_f["fno_returns_count"].mean()), 1),
            "ye_sep2026_fno_returns": ye_fno_sum,
            "ye_sep2026_uk_all_enforced_returns": ye_enf_sum,
            "ye_sep2026_uk_all_voluntary_returns": ye_vol_sum,
            "ye_sep2026_uk_all_port_returns": ye_port_sum,
            "uk_enforced_share_of_enforced_plus_voluntary_pct": clean_float(100.0 * ye_enf_sum / (ye_enf_sum + ye_vol_sum), 2),
        },
        "econometric_models": {
            "three_era_regime_model_67q": t5_regime,
            "recovery_2023_2026_linear_trend_15q": t5_rec_trend,
        },
        "ret_02d_ye_jun2026_composition": {
            "period": "YE-2026-06",
            "total_fno_returns_n": ret02d_total,
            "by_offence_group": [
                {
                    "offence_group": r["offence_group"],
                    "count": int(r["fno_returns_count"]),
                    "share_pct": clean_float(100.0 * int(r["fno_returns_count"]) / ret02d_total, 2),
                }
                for _, r in off_breakdown.iterrows()
            ],
            "by_sentence_length_band": [
                {
                    "sentence_length_band": r["sentence_length_band"],
                    "count": int(r["fno_returns_count"]),
                    "share_pct": clean_float(100.0 * int(r["fno_returns_count"]) / ret02d_total, 2),
                }
                for _, r in sent_breakdown.iterrows()
            ],
        },
        "missing_denominator_and_foi_gap": {
            "missing_denominator_note": (
                "Home Office Ret_D03 publishes completed FNO returns only (and omits an FNO-specific enforced vs voluntary/ERS split). "
                "It does NOT publish the quarterly eligible FNO cohort entering deportation consideration, active legal-barrier stocks "
                "(appeals, ECHR Art. 3/8 claims, statelessness/documentation refusals), or median post-barrier removal latency. "
                "Dividing annual FNO returns by point-in-time prison stock is mathematically invalid (flow/stock mismatch)."
            ),
            "linked_foi_campaigns": [
                {
                    "campaign_id": "CAMP-05",
                    "title": "FNO Deportation Administrative Funnel & Post-Barrier Latency",
                    "gap_addressed": "Requests aggregate quarterly counts of FNOs eligible for deportation, active barrier categories, and post-barrier removal latency.",
                },
                {
                    "campaign_id": "CAMP-06",
                    "title": "High-Street Cash-Business Enforcement Yield & POCA Cash Recovery",
                    "gap_addressed": "Requests aggregate enforcement yield and POCA cash-recovery reconciliation across cash-intensive premises operations.",
                },
            ],
        },
        "symmetric_alternative_explanations": [
            "Changes to travel and court processing may have affected counts during 2020–2022.",
            "Changes to casework capacity or returns agreements may have affected the 2023–2026 trend.",
            "Without the eligible cohort denominator, rising return counts cannot distinguish faster processing of a fixed backlog from a larger inflow of custodial sentences.",
        ],
    }

    # A post-hoc sensitivity check across the main quarterly contrasts.
    # Holm controls familywise error under arbitrary dependence when the
    # individual p-values are valid. Other model diagnostics are exploratory.
    contrasts = {
        "remand_backlog": t1_full["coefficients"]["d_remand"],
        "court_net_flow": t2_net_shift["coefficients"]["post_2020q2_shift"],
        "court_effective_trials": t2_eff_shift["coefficients"]["post_2020q2_shift"],
        "court_completion": t2_time_shift["coefficients"]["post_2020q2_shift"],
        "returns_2020_22": t5_regime["coefficients"]["trough_2020_2022_shift"],
        "returns_2023_26": t5_regime["coefficients"]["recovery_2023_2026_shift"],
        "returns_trend": t5_rec_trend["coefficients"]["quarterly_slope"],
    }
    running = 0.0
    for i, term in enumerate(sorted(contrasts.values(), key=lambda t: t["p_value"])):
        running = max(running, (len(contrasts) - i) * term["p_value"])
        term["holm_p_value"] = clean_pval(min(1.0, running))
    test_1["verdict"] = "ASSOCIATION" if contrasts["remand_backlog"]["holm_p_value"] < 0.05 else "INCONCLUSIVE"
    court_hits = sum(contrasts[key]["holm_p_value"] < 0.05
                     for key in ("court_net_flow", "court_effective_trials", "court_completion"))
    test_2["verdict"] = ("INCONCLUSIVE", "MIXED", "MIXED", "ASSOCIATION")[court_hits]
    test_2["headline_finding"] += (
        f" Adjusting for seven comparisons gives Holm p = {contrasts['court_net_flow']['holm_p_value']:.5f} "
        "for the estimated shift in net flows."
    )
    test_5["verdict"] = "TREND" if contrasts["returns_trend"]["holm_p_value"] < 0.05 else "INCONCLUSIVE"
    return {
        "econometric_protocol": {
            "scope": "Exploratory associations. Short series, structural shifts, aggregation and changing case mix limit inference. No causal direction is established.",
            "multiple_testing": "Holm sensitivity over seven quarterly contrasts, chosen after inspection. Other p-values are unadjusted. The six annual points support description only.",
            "quarterly_contrasts": contrasts,
            "covariance_estimator": "Newey-West HAC (Bartlett kernel, maxlags=4 quarterly / 2 annual)",
            "seasonal_controls": "Quarterly seasonal indicator variables (Q2, Q3, Q4)",
            "covid_control_window": "2020-Q2 to 2021-Q2 for the full remand and court models. The returns model uses 2020–22 as a separate period.",
            "structural_break_test": "Exploratory classical Chow F-test without HAC adjustment. Pre-period ends in 2020-Q1 for remand and 2019-Q4 for court levels. Both post-periods start in 2021-Q3.",
            "multiverse_windows": ["Full series", "Pre-COVID (<=2020-Q1)", "Post-COVID (>=2021-Q3)"],
        },
        "test_1_prison_remand_and_backlog": test_1,
        "test_2_crown_court_backlog_and_timeliness": test_2,
        "test_3_cross_force_variance_decomposition": test_3,
        "test_4_poca_economic_crime_funnel": test_4,
        "test_5_fno_returns_structural_audit": test_5,
    }


# ---------------------------------------------------------------------------
# Part 4: 46 Pre-Assembled Force 360° Accountability Dossiers
# ---------------------------------------------------------------------------

def build_force_dossiers(
    scorecards: list[dict[str, Any]],
    btp_hm: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build 46 compact Force 360° Accountability Dossiers (43 E&W + btp, scotland, northern-ireland)."""
    dossiers: dict[str, dict[str, Any]] = {}

    for r in scorecards:
        caveats = []
        if not r["is_qa_clean"]:
            caveats.append(f"Home Office outcomes QA flag: {r['qa_status']} ({r['neg_pending_codes_excluded']} negative-pending code rows excluded from rate).")
        if r["suppress_per_capita_default"]:
            caveats.append("Per-resident rates suppressed: tiny resident population (~10k) vs daytime workforce distorts per-capita denominators.")
        if r["css_caveat_flag"]:
            caveats.append(f"ONS CSS caveat: {r['css_caveat_flag']}.")
        if r["csp_unassigned_fy2526_pct"] and r["csp_unassigned_fy2526_pct"] >= 5.0:
            caveats.append(f"FY25/26 Home Office CSP unassigned share is {r['csp_unassigned_fy2526_pct']:.2f}% (>=5% threshold).")
        if r["police_uk_present_months_108"] < 108:
            caveats.append(f"Police.uk 9-year street coverage: {r['police_uk_present_months_108']}/108 months present.")
        caveats.append("Court area is a geographic proxy. Cases can cross force boundaries and shared court totals must be counted only once.")
        if r["lcjb_mapping_type"] != "exact_1_to_1":
            caveats.append(f"Crown Court LCJB mapping: {r['lcjb_area']} ({r['lcjb_mapping_type']}).")

        dossiers[r["slug"]] = {
            "slug": r["slug"],
            "force_name": r["force"],
            "pfa_code": r["pfa_code"],
            "wdtk_slug": r["wdtk_slug"],
            "jurisdiction": "England & Wales",
            "territorial": True,
            "population_mid2025": r["population_mid2025"],
            "suppress_per_capita_default": r["suppress_per_capita_default"],
            "police_outcomes_ye_jun2026": {
                "unit": "Police-recorded non-fraud offences (Home Office)",
                "recorded": r["recorded_ye_jun2026"],
                "qa_status": r["qa_status"],
                "volume_charge_pct": r["volume_charge_pct"],
                "harm_weighted_charge_pct": r["harm_weighted_charge_pct"],
                "eb_harm_weighted_charge_pct": r["eb_harm_weighted_charge_pct"],
                "harm_charge_ci95": [r["harm_charge_ci95_lo"], r["harm_charge_ci95_hi"]],
                "harm_charge_pending_bounds": [r["harm_charge_pending_lo"], r["harm_charge_pending_hi"]],
                "volume_minus_harm_gap_pp": r["volume_minus_harm_gap_pp"],
                "harm_weighted_no_suspect_pct": r["harm_weighted_no_suspect_pct"],
                "harm_weighted_victim_attrition_pct": r["harm_weighted_victim_attrition_pct"],
                "mean_severity_per_offence": r["mean_severity_per_offence"],
                "quadrant": r["quadrant"],
            },
            "ons_crime_severity": {
                "unit": "ONS Crime Severity Score (sentence-weighted offences per resident)",
                "css_fy2024_25": r["css_fy2024_25"],
                "css_fy2019_20": r["css_fy2019_20"],
                "css_5yr_change_pct": r["css_5yr_change_pct"],
                "css_national_rank": r["css_national_rank"],
                "caveat_flag": r["css_caveat_flag"],
            },
            "cps_prosecution": {
                "unit": "CPS suspect pre-charge decisions & completed defendant prosecutions",
                "cps_area": r["cps_area"],
                "referrals": r["cps_pfa_referrals"],
                "legal_decisions": r["cps_pfa_legal_decisions"],
                "charged": r["cps_pfa_charged"],
                "total_prosecutions": r["cps_pfa_total_prosecutions"],
                "convictions": r["cps_pfa_convictions"],
                "charge_rate_pct": r["cps_pfa_charge_rate_pct"],
                "conviction_rate_pct": r["cps_pfa_conviction_rate_pct"],
                "non_conviction_pct": r["cps_pfa_non_conviction_pct"],
                "avg_days_referral_to_charge": r["cps_pfa_avg_days_ref_to_charge"],
                "avg_days_charge_to_finalisation": r["cps_pfa_avg_days_charge_to_final"],
                "area_live_crown_caseload": r["cps_area_live_crown_caseload"],
            },
            "crown_court_2026q3": {
                "unit": "Crown Court cases (MoJ CCSQ open stock & quarterly flows)",
                "lcjb_area": r["lcjb_area"],
                "mapping_type": r["lcjb_mapping_type"],
                "open_cases": r["lcjb_open_cases_2026q3"],
                "receipts": r["lcjb_receipts_2026q3"],
                "disposals": r["lcjb_disposals_2026q3"],
                "open_cases_per_100k": r["lcjb_open_cases_per_100k"],
            },
            "poca_aris_fy2025_26": {
                "unit": "GBP millions (ARIS statutory redistribution; non-additive with freezes)",
                "aris_gbp_m": r["poca_aris_fy2025_26_gbp_m"],
                "aris_gbp_per_100k": r["poca_aris_gbp_per_100k"],
            },
            "transparency": {
                "score_0_100": r["transparency_score"],
                "grade": r["transparency_grade"],
                "sub_components": {
                    "street_9yr_30": r["trans_sub_street_9yr_30"],
                    "stop_search_24m_20": r["trans_sub_stop_search_20"],
                    "ho_outcomes_qa_20": r["trans_sub_ho_qa_20"],
                    "csp_assignment_20": r["trans_sub_csp_assigned_20"],
                    "appeal_discoverability_10": r["trans_sub_appeal_feed_10"],
                },
                "police_uk_present_months_108": r["police_uk_present_months_108"],
                "stop_search_present_months_24": r["stop_search_present_months_24"],
                "csp_unassigned_fy2526_pct": r["csp_unassigned_fy2526_pct"],
                "appeal_discoverability_tier": r["appeal_discoverability_tier"],
            },
            "caveats": caveats,
            "unit_boundary_warning": UNIT_SEPARATION_CHARTER,
        }

    # --- Special Dossier 44: British Transport Police (btp) ---
    cps_pfa = pd.read_csv(DATA_JUSTICE / "cps_pfa_latest.csv").set_index("force")
    poca = pd.read_csv(DATA_JUSTICE / "poca_asset_recovery.csv")
    poca_aris_25 = poca[
        (poca["record_type"] == "aris_agency") & (poca["financial_year"] == "2025-26")
    ].set_index("agency")
    btp_cps = cps_pfa.loc["British Transport Police"]
    btp_aris = clean_float(float(poca_aris_25.loc["British Transport Police", "value_gbp_millions"]), 4) if "British Transport Police" in poca_aris_25.index else None

    dossiers["btp"] = {
        "slug": "btp",
        "force_name": "British Transport Police",
        "pfa_code": None,
        "wdtk_slug": "btp",
        "jurisdiction": "Great Britain (Rail Network)",
        "territorial": False,
        "population_mid2025": None,
        "suppress_per_capita_default": True,
        "police_outcomes_ye_jun2026": {
            "unit": "Police-recorded non-fraud rail offences (Home Office btp_outcomes.csv)",
            "recorded": btp_hm["recorded_raw"],
            "qa_status": "OK",
            "volume_charge_pct": btp_hm["volume_charge_pct"],
            "harm_weighted_charge_pct": btp_hm["harm_weighted_charge_pct"],
            "harm_charge_ci95": [btp_hm["harm_charge_ci95_lo_boot"], btp_hm["harm_charge_ci95_hi_boot"]],
            "volume_minus_harm_gap_pp": btp_hm["volume_minus_harm_gap_pp"],
            "harm_weighted_no_suspect_pct": btp_hm["harm_weighted_no_suspect_pct"],
            "harm_weighted_victim_attrition_pct": btp_hm["harm_weighted_victim_attrition_pct"],
            "mean_severity_per_offence": btp_hm["mean_severity_per_offence"],
            "quadrant": "Non-Territorial (Not Pooled in 42-Force E&W Quadrant)",
        },
        "ons_crime_severity": None,
        "cps_prosecution": {
            "unit": "CPS suspect pre-charge decisions & completed defendant prosecutions (National / Cross-Area)",
            "cps_area": str(btp_cps["cps_area"]),
            "referrals": int(btp_cps["referrals"]),
            "legal_decisions": int(btp_cps["legal_decisions"]),
            "charged": int(btp_cps["charged"]),
            "total_prosecutions": int(btp_cps["total_prosecutions"]),
            "convictions": int(btp_cps["convictions"]),
            "charge_rate_pct": clean_float(btp_cps["charge_rate_pct"], 2),
            "conviction_rate_pct": clean_float(btp_cps["conviction_rate_pct"], 2),
            "non_conviction_pct": clean_float(btp_cps["non_conviction_rate_pct"], 2),
            "avg_days_referral_to_charge": clean_float(btp_cps["avg_days_referral_to_charge"], 1),
            "avg_days_charge_to_finalisation": clean_float(btp_cps["avg_days_charge_to_finalisation"], 1),
            "area_live_crown_caseload": None,
        },
        "crown_court_2026q3": None,
        "poca_aris_fy2025_26": {
            "unit": "GBP millions (ARIS statutory redistribution)",
            "aris_gbp_m": btp_aris,
            "aris_gbp_per_100k": None,
        },
        "transparency": None,
        "caveats": [
            "Non-territorial rail policing force across England, Wales & Scotland with no resident population denominator.",
            "Not pooled into E&W territorial per-capita or LCJB Crown Court rankings.",
        ],
        "unit_boundary_warning": UNIT_SEPARATION_CHARTER,
    }

    # --- Special Dossier 45: Police Scotland (scotland) ---
    na = json.loads((SITE_DATA / "nations-annual.json").read_text())
    scot_latest_yr = na["dates"][-1]
    scot_all_crimes = na["values"]["Scotland"]["0.0"][-1] if "0.0" in na["values"]["Scotland"] else None
    dossiers["scotland"] = {
        "slug": "scotland",
        "force_name": "Police Scotland",
        "pfa_code": "S92000003",
        "wdtk_slug": "police_scotland",
        "jurisdiction": "Scotland (Separate Legal & Statistical System)",
        "territorial": True,
        "population_mid2025": None,
        "suppress_per_capita_default": True,
        "police_outcomes_ye_jun2026": {
            "unit": "Scottish Government Recorded Crime (All Crimes, separate counting rules)",
            "period": scot_latest_yr,
            "recorded": int(scot_all_crimes) if scot_all_crimes is not None else None,
            "qa_status": "Separate Scottish Jurisdiction — Do Not Pool with E&W",
            "volume_charge_pct": None,
            "harm_weighted_charge_pct": None,
        },
        "ons_crime_severity": None,
        "cps_prosecution": None,
        "crown_court_2026q3": None,
        "poca_aris_fy2025_26": None,
        "transparency": None,
        "caveats": [
            "Separate Scottish criminal law, Scottish Crime Recording Standard, COPFS prosecution service, and Scottish Courts & Tribunals Service.",
            "Police.uk does not publish Scottish street-crime feeds; ONS CSS, MoJ CCSQ, CPS MI, and Home Office POCA ARIS cover England & Wales (plus NI for POCA) only.",
        ],
        "unit_boundary_warning": UNIT_SEPARATION_CHARTER,
    }

    # --- Special Dossier 46: Police Service of Northern Ireland (northern-ireland) ---
    psni = json.loads((SITE_DATA / "nations-psni.json").read_text())
    psni_dates = psni.get("dates", [])
    psni_vals = psni.get("values", {}).get("Northern Ireland", {})
    # Sum last 12 months of Total police recorded crime ("0.0" or "0") if available
    psni_12m_rec = None
    for key_try in ("0.0", "0"):
        if key_try in psni_vals and isinstance(psni_vals[key_try], list):
            tail12 = [v for v in psni_vals[key_try][-12:] if isinstance(v, (int, float))]
            if len(tail12) == 12:
                psni_12m_rec = int(sum(tail12))
                break
    psni_aris = clean_float(float(poca_aris_25.loc["Police Service of Northern Ireland", "value_gbp_millions"]), 4) if "Police Service of Northern Ireland" in poca_aris_25.index else None

    dossiers["northern-ireland"] = {
        "slug": "northern-ireland",
        "force_name": "Police Service of Northern Ireland",
        "pfa_code": "N92000002",
        "wdtk_slug": "psni",
        "jurisdiction": "Northern Ireland (Separate Legal & Statistical System)",
        "territorial": True,
        "population_mid2025": None,
        "suppress_per_capita_default": True,
        "police_outcomes_ye_jun2026": {
            "unit": "PSNI Police Recorded Crime (12-month sum, separate NI outcome framework)",
            "period": f"{psni_dates[-12]}..{psni_dates[-1]}" if len(psni_dates) >= 12 else None,
            "recorded": psni_12m_rec,
            "qa_status": "Separate Northern Ireland Jurisdiction — Do Not Pool with E&W",
            "volume_charge_pct": None,
            "harm_weighted_charge_pct": None,
        },
        "ons_crime_severity": None,
        "cps_prosecution": None,
        "crown_court_2026q3": None,
        "poca_aris_fy2025_26": {
            "unit": "GBP millions (Home Office POCA ARIS covers England, Wales & Northern Ireland)",
            "aris_gbp_m": psni_aris,
            "aris_gbp_per_100k": None,
        },
        "transparency": None,
        "caveats": [
            "Separate Northern Ireland Public Prosecution Service (PPSNI), NI Courts & Tribunals Service, and NI Prison Service.",
            "Included in Home Office POCA Asset Recovery Statistics (E&W + NI) and Police.uk street archive, but NOT pooled into E&W ONS CSS, CPS, or MoJ CCSQ series.",
        ],
        "unit_boundary_warning": UNIT_SEPARATION_CHARTER,
    }

    assert len(dossiers) == 46, f"Expected 46 dossiers, got {len(dossiers)}"
    return dossiers


# ---------------------------------------------------------------------------
# Main execution
# ---------------------------------------------------------------------------

def main() -> None:
    rng = np.random.default_rng(SEED)

    manifest = json.loads((DATA_JUSTICE / "justice_manifest.json").read_text())
    exact_w, weight_meta = build_css_weight_resolver(DATA_JUSTICE / "ons_css_weights.csv")

    scorecards, harm_vs_volume, btp_hm = build_force_harm_scorecards(rng, exact_w)
    ts_df = build_justice_system_timeseries()
    econ = run_bottleneck_econometrics(ts_df, scorecards)
    dossiers = build_force_dossiers(scorecards, btp_hm)

    # 1. Write results/force_harm_scorecards.csv (43 territorial E&W forces)
    sc_csv_path = RESULTS_DIR / "force_harm_scorecards.csv"
    sc_cols = list(scorecards[0].keys())
    with sc_csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=sc_cols)
        w.writeheader()
        for row in scorecards:
            w.writerow(row)

    # 2. Write results/justice_system_timeseries.csv (43 quarters: 2016-Q1..2026-Q3)
    ts_csv_path = RESULTS_DIR / "justice_system_timeseries.csv"
    ts_df.to_csv(ts_csv_path, index=False)

    # 3. Write results/justice_pipeline_results.json
    payload = sanitize_json({
        "schema_version": "1.0.0",
        "observatory_version": "v0.9.0",
        # Use the frozen release timestamp so offline replays are deterministic.
        "generated_at_utc": manifest["generated_at_utc"],
        "seed": SEED,
        "metadata": {
            "unit_separation_charter": UNIT_SEPARATION_CHARTER,
            "justice_manifest_sha256": sha256_file(DATA_JUSTICE / "justice_manifest.json"),
            "justice_manifest_generated_utc": manifest.get("generated_at_utc"),
            "code_index_sha256": sha256_file(SITE_DATA / "code_index.json"),
            "ons_css_weights_meta": weight_meta,
            "source_releases": {
                k: {
                    "release_date": v.get("release_date"),
                    "period": v.get("period"),
                    "sha256": v.get("sha256"),
                    "landing_url": v.get("landing_url"),
                }
                for k, v in manifest.get("raw_sources", {}).items()
            },
            "outputs": {
                "force_harm_scorecards_csv": {
                    "path": "results/force_harm_scorecards.csv",
                    "rows": len(scorecards),
                    "sha256": sha256_file(sc_csv_path),
                },
                "justice_system_timeseries_csv": {
                    "path": "results/justice_system_timeseries.csv",
                    "rows": int(len(ts_df)),
                    "sha256": sha256_file(ts_csv_path),
                },
            },
        },
        "harm_vs_volume": harm_vs_volume,
        "bottleneck_econometrics": econ,
        "system_timeseries_preview": {
            "periods_count": int(len(ts_df)),
            "start_period": str(ts_df.iloc[0]["period"]),
            "end_period": str(ts_df.iloc[-1]["period"]),
            "records": ts_df.replace({np.nan: None}).to_dict(orient="records"),
        },
        "force_dossiers": dossiers,
    })

    out_json_path = RESULTS_DIR / "justice_pipeline_results.json"
    out_json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # Print crisp audit summary
    ewb = harm_vs_volume["national_ew_benchmark_clean42"]
    corr = harm_vs_volume["correlation_volume_vs_harm_clean42"]
    print(f"=== UK Crime Observatory v0.9.0 — Justice Pipeline Engine Complete ===")
    print(
        f"Harm vs Volume (42 clean E&W forces, {harm_vs_volume['active_offence_codes_matched']} active codes, "
        f"{harm_vs_volume['code_weight_coverage_pct']:.3f}% offence coverage):"
    )
    print(
        f"  E&W Volume Charge = {ewb['volume_charge_pct']:.2f}% | "
        f"ONS Harm-Weighted Charge = {ewb['harm_weighted_charge_pct']:.2f}% | "
        f"Gap (Vol - Harm) = {ewb['volume_minus_harm_gap_pp']:+.2f} pp"
    )
    print(
        f"  E&W Volume No-Suspect = {ewb['volume_no_suspect_pct']:.2f}% | "
        f"Harm No-Suspect = {ewb['harm_weighted_no_suspect_pct']:.2f}% | "
        f"Harm Victim Attrition = {ewb['harm_weighted_victim_attrition_pct']:.2f}%"
    )
    print(
        f"  Volume vs Harm Correlation: Pearson r = {corr['pearson_r']:.3f} (p={corr['pearson_p']:.4g}), "
        f"Spearman rho = {corr['spearman_rho']:.3f} | Quadrants: {harm_vs_volume['quadrant_counts_clean42']}"
    )
    print("  Top 3 Harm-Weighted Charge:", [(x["force"], x["harm_weighted_charge_pct"], x["volume_charge_pct"]) for x in harm_vs_volume["top_5_harm_clearance_clean42"][:3]])
    print("  Bottom 3 Harm-Weighted Charge:", [(x["force"], x["harm_weighted_charge_pct"], x["volume_charge_pct"]) for x in harm_vs_volume["bottom_5_harm_clearance_clean42"][:3]])
    print("  Largest +Gap (Vol > Harm):", [(x["force"], x["volume_minus_harm_gap_pp"]) for x in harm_vs_volume["largest_positive_volume_overstates_harm_gaps"][:3]])
    print("  Largest -Gap (Harm > Vol):", [(x["force"], x["volume_minus_harm_gap_pp"]) for x in harm_vs_volume["largest_negative_harm_exceeds_volume_gaps"][:3]])
    print("  Transparency Grades:", harm_vs_volume["transparency_summary"]["grade_distribution"], "Lowest 3:", [(x["force"], x["score"], x["grade"]) for x in harm_vs_volume["transparency_summary"]["lowest_5_transparency_forces"][:3]])
    print("\n=== BOTTLENECK ECONOMETRIC VERDICTS ===")
    for k in [
        "test_1_prison_remand_and_backlog",
        "test_2_crown_court_backlog_and_timeliness",
        "test_3_cross_force_variance_decomposition",
        "test_4_poca_economic_crime_funnel",
        "test_5_fno_returns_structural_audit",
    ]:
        t = econ[k]
        print(f"  {t['test_id']} [{t['verdict']}]: {t['headline_finding']}")
    print(
        f"\nOutputs: {sc_csv_path.name} ({len(scorecards)} rows), "
        f"{ts_csv_path.name} ({len(ts_df)} rows), "
        f"{out_json_path.name} ({out_json_path.stat().st_size/1024:.1f} KB, 46 dossiers)"
    )


if __name__ == "__main__":
    main()
