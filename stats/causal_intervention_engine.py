#!/usr/bin/env python3
"""
UK Crime & Justice Open Observatory (v0.3.0) — Exploratory Intervention Comparisons
===================================================================================
Implements strictly neutral, aggregate area-level quasi-experimental evaluations
across all 9 public-data-eligible verified interventions in
`data/intervention_register.json` (plus explicit GDPR Art. 10 pointer for
`INT-OFFLINE-CUSTODY`):

  1. Abadie-Diamond-Hainmueller Convex-Hull Synthetic Control (SCM):
       - Exact simplex QP matching `site/synthetic_control.js` (scale-invariant
         ridge=1e-6, w >= 0, sum(w) = 1), solved via FISTA + Pairwise Frank-Wolfe.
       - In-Space Placebo Permutation Test (Abadie 5x pre-RMSPE filter, exact
         rank/(M+1) p-value, p05/p10/p50/p90/p95 fan-chart envelopes).
       - In-Time Placebo Backdating Test (-12 months / -4 quarters).
       - Leave-One-Donor-Out (LODO) Sensitivity Envelope & sign-flip check.
       - Negative-Control Offence Check & Contiguous-Neighbour Spillover Check.
       - Applied to Wethersfield (Braintree), Bibby Stockholm (Dorset — BOTH
         opening Oct 2023 & closure Dec 2024+ phases), and Napier Barracks
         (Folkestone & Hythe — Police.uk monthly primary + pre-Kent-artifact CSP).
  2. Callaway & Sant'Anna (2021) Staggered Difference-in-Differences Event Study:
       - Applied to `INT-COHORT-LARGE-SITES` (2020-09, 2023-07, 2023-10 openings)
         excluding all 16 contiguous spillover districts; dynamic ATT(e) for
         e in [-12, +12] months & [-8, +8] quarters, pointwise & uniform sup-t
         95% bands, randomization inference p-value, and joint pre-trend check.
  3. 10-to-18 Year National Interrupted Time Series (Seasonal + COVID + NDQIS
     Newey-West HAC Regression) + Target-vs-Negative-Control DiD:
       - Applied to SDS40 (2024-09), Zombie-Style Knives Ban (2024-09 on 18.25-yr
         Home Office Knife Crime 2008-06..2026-06 + NDQIS break control), Retail
         Crime Action Plan / Pegasus (2023-10), PCSC Act 2022 (2022-06), and
         Operation Machinize (2025-03 / 2025-10 / 2026-10).
  4. Automated Cross-Language Parity Audit:
       - Executes Node against `site/synthetic_control.js` on 2 real SCM cases +
         1 real Callaway-Sant'Anna case and asserts max_abs_diff < 1e-3.

Outputs (additive v0.3.0; zero mutation of frozen v0.1.0/v0.2.0 files):
  - results/causal_intervention_results.json
  - results/intervention_scorecards.csv
"""

from __future__ import annotations

import calendar
import csv
import hashlib
import json
import math
import subprocess
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

SEED = 20261227
BASE_DIR = Path(__file__).resolve().parent.parent
HIST_DIR = BASE_DIR / "data" / "historical"
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
JS_SCM_PATH = BASE_DIR / "site" / "synthetic_control.js"

# Map Police.uk district spillover names to Home Office CSP names where HO uses legacy/grouped CSP labels
CSP_SPILLOVER_ALIASES: dict[str, list[str]] = {
    "Babergh": ["Western Suffolk", "Suffolk Coastal"],
    "West Suffolk": ["Western Suffolk"],
    "Bournemouth, Christchurch and Poole": ["Bournemouth", "Poole"],
    "East Devon": ["East and Mid Devon"],
}

# Police.uk category mapping for local site evaluations
HO_TO_PUK_CAT: dict[str, str] = {
    "All recorded crime (excl. fraud)": "all-crime",
    "Violence against the person": "violent-crime",
    "Violence with injury": "violent-crime",
    "Public order offences": "public-order",
    "Criminal damage and arson": "criminal-damage-arson",
    "Theft offences": "other-theft",
    "Shoplifting": "shoplifting",
    "Vehicle offences": "vehicle-crime",
    "Bicycle theft": "bicycle-theft",
    "All burglary": "burglary",
    "Home burglary": "burglary",
    "Burglary of an unconnected building": "burglary",
    "Business and community burglary": "burglary",
    "All robbery": "robbery",
    "Possession of weapons offences": "possession-of-weapons",
    "Trafficking of drugs": "drugs",
    "Possession of drugs": "drugs",
}

Z_95 = 1.959963984540054


def _r4(v: float | None) -> float | None:
    if v is None or (isinstance(v, (float, np.floating)) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), 4)


def _r6(v: float | None) -> float | None:
    if v is None or (isinstance(v, (float, np.floating)) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), 6)


def days_in_ym(ym: str) -> int:
    y, m = int(ym[:4]), int(ym[5:7])
    return calendar.monthrange(y, m)[1]


def days_in_quarter_end(qend: str) -> int:
    y, m = int(qend[:4]), int(qend[5:7])
    # Quarter ending in month m covers months m-2, m-1, m
    total = 0
    for off in (2, 1, 0):
        mm = m - off
        yy = y
        if mm <= 0:
            mm += 12
            yy -= 1
        total += calendar.monthrange(yy, mm)[1]
    return total


# =============================================================================
# 1. Exact Convex-Hull Synthetic Control Solver (Parity-Matched to JS)
# =============================================================================

def project_to_simplex(v: np.ndarray) -> np.ndarray:
    """Exact Euclidean projection onto {w >= 0, sum(w) = 1} (Duchi et al. 2008)."""
    n = len(v)
    if n == 0:
        return np.array([], dtype=float)
    if n == 1:
        return np.array([1.0], dtype=float)
    u = np.sort(v)[::-1]
    cssv = np.cumsum(u) - 1.0
    ind = np.arange(1, n + 1)
    cond = u - cssv / ind > 0
    rho = int(np.nonzero(cond)[0][-1])
    theta = cssv[rho] / float(rho + 1)
    w = np.maximum(v - theta, 0.0)
    s = float(np.sum(w))
    return w / s if s > 0 else np.full(n, 1.0 / n)


def solve_simplex_qp(H: np.ndarray, b: np.ndarray, max_iter: int = 2500, tol: float = 1e-10) -> tuple[np.ndarray, float, bool]:
    """
    Solve min_{w in Delta} 0.5 w^T H w - b^T w via FISTA with adaptive restart +
    Pairwise Frank-Wolfe exact line-search polishing (matches site/synthetic_control.js).
    """
    J = len(b)
    if J == 0:
        return np.array([]), 0.0, True
    if J == 1:
        return np.array([1.0]), 0.0, True

    # Power iteration for Lipschitz constant L = ||H||_2
    v = np.full(J, 1.0 / math.sqrt(J))
    L = 1.0
    for _ in range(20):
        Hv = H @ v
        nrm = float(np.linalg.norm(Hv))
        if nrm <= 1e-15:
            L = 1.0
            break
        L = nrm
        v = Hv / nrm
    step = 1.0 / max(L, 1e-12)

    # Best single-vertex initialization
    vert_obj = 0.5 * np.diag(H) - b
    w = np.zeros(J, dtype=float)
    w[int(np.argmin(vert_obj))] = 1.0
    y = w.copy()
    t = 1.0
    kkt_gap = float("inf")

    for it in range(1, max_iter + 1):
        g = H @ y - b
        w_next = project_to_simplex(y - step * g)
        if float(np.dot(y - w_next, w_next - w)) > 0.0:
            t = 1.0
            y = w_next.copy()
        else:
            t_next = 0.5 * (1.0 + math.sqrt(1.0 + 4.0 * t * t))
            y = w_next + ((t - 1.0) / t_next) * (w_next - w)
            t = t_next
        w = w_next
        if it % 25 == 0 or it == max_iter:
            gw = H @ w - b
            kkt_gap = max(0.0, float(np.dot(gw, w) - np.min(gw)))
            if kkt_gap <= tol:
                break

    if kkt_gap > tol:
        for _ in range(300):
            g = H @ w - b
            fw_idx = int(np.argmin(g))
            active = w > 1e-14
            if not np.any(active):
                break
            g_act = np.where(active, g, -np.inf)
            away_idx = int(np.argmax(g_act))
            kkt_gap = max(0.0, float(np.dot(g, w) - g[fw_idx]))
            if kkt_gap <= tol or away_idx == fw_idx:
                break
            numer = float(g[away_idx] - g[fw_idx])
            denom = float(H[fw_idx, fw_idx] + H[away_idx, away_idx] - 2.0 * H[fw_idx, away_idx])
            if numer <= 0.0 or denom <= 1e-18:
                break
            alpha = min(float(w[away_idx]), numer / denom)
            w[fw_idx] += alpha
            w[away_idx] -= alpha
            if w[away_idx] < 1e-15:
                w[away_idx] = 0.0

    w = np.where(w < 1e-12, 0.0, w)
    s = float(np.sum(w))
    if s > 0:
        w /= s
    gw = H @ w - b
    final_gap = max(0.0, float(np.dot(gw, w) - np.min(gw)))
    return w, final_gap, bool(final_gap <= max(tol * 100.0, 1e-7))


def fit_synthetic_control(
    treated: np.ndarray,
    donor_matrix: np.ndarray,
    donor_ids: list[str],
    pre_idx: np.ndarray,
    post_idx: np.ndarray,
    ridge: float = 1e-6,
    demean: bool = False,
) -> dict[str, Any]:
    """
    Exact Abadie-Diamond-Hainmueller Convex-Hull SCM matching site/synthetic_control.js.
      treated:      shape (T,)
      donor_matrix: shape (J, T)
    """
    treated = np.asarray(treated, dtype=float)
    X = np.asarray(donor_matrix, dtype=float)
    J, T = X.shape

    valid_pre = np.array(
        [t for t in pre_idx if np.isfinite(treated[t]) and np.all(np.isfinite(X[:, t]))],
        dtype=int,
    )
    valid_post = np.array(
        [t for t in post_idx if np.isfinite(treated[t]) and np.all(np.isfinite(X[:, t]))],
        dtype=int,
    )
    T0 = len(valid_pre)
    T1 = len(valid_post)
    assert T0 >= 2 and T1 >= 1, f"Insufficient valid periods: T0={T0}, T1={T1}"

    y_pre_raw = treated[valid_pre]
    X_pre_raw = X[:, valid_pre]  # (J, T0)

    treated_pre_mean = float(np.mean(y_pre_raw))
    treated_pre_sd = float(np.std(y_pre_raw, ddof=1)) if T0 > 1 else 0.0
    donor_pre_means = np.mean(X_pre_raw, axis=1)
    outside_hull = bool(
        (not demean)
        and (treated_pre_mean < float(np.min(donor_pre_means)) - 1e-9 or treated_pre_mean > float(np.max(donor_pre_means)) + 1e-9)
    )

    rms_scale = math.sqrt(float(np.mean(y_pre_raw ** 2)))
    scale = max(1e-6, treated_pre_sd if (demean and treated_pre_sd > 0) else (rms_scale if rms_scale > 0 else (treated_pre_sd or 1.0)))

    if demean:
        y_pre = (y_pre_raw - treated_pre_mean) / scale
        X_pre = (X_pre_raw - donor_pre_means[:, None]) / scale
    else:
        y_pre = y_pre_raw / scale
        X_pre = X_pre_raw / scale

    inv_T0 = 2.0 / T0
    H = inv_T0 * (X_pre @ X_pre.T) + (2.0 * ridge) * np.eye(J)
    b = inv_T0 * (X_pre @ y_pre)

    w, kkt_gap, converged = solve_simplex_qp(H, b)
    intercept = float(treated_pre_mean - np.dot(w, donor_pre_means)) if demean else 0.0

    # Synthetic trajectory across all T periods
    pos_mask = w > 0
    if np.any(pos_mask):
        X_pos = X[pos_mask]
        w_pos = w[pos_mask]
        valid_t = np.all(np.isfinite(X_pos), axis=0)
        synth = np.where(valid_t, intercept + (w_pos @ np.where(np.isfinite(X_pos), X_pos, 0.0)), np.nan)
    else:
        synth = np.full(T, np.nan)
    gaps = np.where(np.isfinite(treated) & np.isfinite(synth), treated - synth, np.nan)

    pre_rmspe = math.sqrt(float(np.mean(gaps[valid_pre] ** 2)))
    post_rmspe = math.sqrt(float(np.mean(gaps[valid_post] ** 2)))
    rmspe_ratio = post_rmspe / pre_rmspe if pre_rmspe > 1e-12 else (float("inf") if post_rmspe > 1e-12 else 1.0)

    cum_post = float(np.sum(gaps[valid_post]))
    avg_post = cum_post / T1
    post_synth_sum = float(np.sum(synth[valid_post]))
    post_treated_sum = float(np.sum(treated[valid_post]))
    avg_post_pct = (100.0 * cum_post / post_synth_sum) if abs(post_synth_sum) > 1e-12 else None

    pre_rel = pre_rmspe / abs(treated_pre_mean) if abs(treated_pre_mean) > 1e-9 else pre_rmspe
    pre_to_sd = (pre_rmspe / treated_pre_sd) if treated_pre_sd > 1e-9 else None
    poor_pre_fit = bool(
        pre_rel > 0.15
        or (pre_to_sd is not None and pre_to_sd > 0.65 and pre_rel > 0.05)
        or (outside_hull and pre_rel > 0.05)
    )

    order = np.argsort(w)[::-1]
    top_weights = [
        {"id": donor_ids[i], "weight": round(float(w[i]), 6)}
        for i in order
        if w[i] >= 0.001
    ]
    eff_n = round(1.0 / float(np.sum(w * w)), 3) if float(np.sum(w * w)) > 0 else 0.0

    return {
        "weights": w,
        "donor_ids": donor_ids,
        "top_weights": top_weights,
        "effective_donor_count": eff_n,
        "donor_count": J,
        "pre_count": T0,
        "post_count": T1,
        "synthetic": synth,
        "gaps": gaps,
        "pre_rmspe": pre_rmspe,
        "post_rmspe": post_rmspe,
        "rmspe_ratio": rmspe_ratio,
        "treated_pre_mean": treated_pre_mean,
        "pre_rmspe_rel": pre_rel,
        "pre_rmspe_to_sd": pre_to_sd,
        "cumulative_post_effect": cum_post,
        "average_post_effect": avg_post,
        "average_post_pct_change": avg_post_pct,
        "post_treated_sum": post_treated_sum,
        "post_synthetic_sum": post_synth_sum,
        "outside_convex_hull": outside_hull,
        "poor_pre_fit": poor_pre_fit,
        "kkt_gap": kkt_gap,
        "converged": converged,
    }


def project_to_simplex_rows(V: np.ndarray, forbidden_diag: bool = False) -> np.ndarray:
    """Vectorized Duchi simplex projection across rows of V (shape B x J)."""
    B, J = V.shape
    Vc = V.copy()
    if forbidden_diag:
        Vc[np.arange(B), np.arange(B)] = -1e18
    U = np.sort(Vc, axis=1)[:, ::-1]
    cssv = np.cumsum(U, axis=1) - 1.0
    ind = np.arange(1, J + 1)[None, :]
    cond = U - cssv / ind > 0
    if forbidden_diag:
        cond[:, -1] = False
    rho = np.sum(cond, axis=1) - 1
    rho = np.clip(rho, 0, J - (2 if forbidden_diag else 1))
    theta = cssv[np.arange(B), rho] / (rho + 1.0)
    W = np.maximum(Vc - theta[:, None], 0.0)
    if forbidden_diag:
        W[np.arange(B), np.arange(B)] = 0.0
    s = np.sum(W, axis=1, keepdims=True)
    return np.where(s > 0, W / np.maximum(s, 1e-18), 1.0 / max(J - (1 if forbidden_diag else 0), 1))


def solve_in_space_placebos_batch(
    X: np.ndarray,
    valid_pre: np.ndarray,
    ridge: float = 1e-6,
    max_iter: int = 800,
    tol: float = 1e-8,
) -> np.ndarray:
    """
    Solve ALL J leave-one-out in-space placebo simplex QPs simultaneously in ONE
    vectorized BLAS FISTA loop (matching fit_synthetic_control to <1e-5 in ~15ms!).
      X: shape (J, T)
    Returns W of shape (J, J) with W[j, j] == 0 and sum_i W[j, i] == 1.
    """
    J = X.shape[0]
    T0 = len(valid_pre)
    X_pre = X[:, valid_pre]  # (J, T0)
    scales = np.maximum(1e-6, np.sqrt(np.mean(X_pre ** 2, axis=1)))  # (J,)
    inv_s2 = 1.0 / (scales * scales)  # (J,)

    # Unscaled Gram matrix G0 = (2/T0) X_pre X_pre^T
    G0 = (2.0 / T0) * (X_pre @ X_pre.T)  # (J, J)
    # For placebo row j: H_j = inv_s2[j] * G0 + 2*ridge*I, b_j = inv_s2[j] * G0[j, :]
    # Row-wise Lipschitz upper bound L_j = inv_s2[j] * ||G0||_2 + 2*ridge
    v = np.full(J, 1.0 / math.sqrt(J))
    L0 = 1.0
    for _ in range(15):
        Gv = G0 @ v
        nrm = float(np.linalg.norm(Gv))
        if nrm <= 1e-15:
            break
        L0 = nrm
        v = Gv / nrm
    steps = 1.0 / np.maximum(inv_s2 * L0 + 2.0 * ridge, 1e-12)  # (J,)

    # Vertex initialization: best single other donor per row j
    diag_G0 = np.diag(G0)[None, :]
    vert_obj = inv_s2[:, None] * (0.5 * diag_G0 - G0) + ridge
    vert_obj[np.arange(J), np.arange(J)] = np.inf
    best_v = np.argmin(vert_obj, axis=1)
    W = np.zeros((J, J), dtype=float)
    W[np.arange(J), best_v] = 1.0
    Y = W.copy()
    t = np.ones(J, dtype=float)
    diag_idx = np.arange(J)

    for it in range(1, max_iter + 1):
        # Vectorized gradient for all J placebos in ONE BLAS call: G[j, :] = inv_s2[j] * (Y[j] @ G0 - G0[j]) + 2*ridge*Y[j]
        Grad = inv_s2[:, None] * (Y @ G0 - G0) + (2.0 * ridge) * Y
        W_next = project_to_simplex_rows(Y - steps[:, None] * Grad, forbidden_diag=True)

        restart = np.sum((Y - W_next) * (W_next - W), axis=1) > 0.0
        t_next = np.where(restart, 1.0, 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * t * t)))
        beta = np.where(restart, 0.0, (t - 1.0) / t_next)
        Y = np.where(restart[:, None], W_next, W_next + beta[:, None] * (W_next - W))
        W = W_next
        t = t_next

        if it % 40 == 0:
            Gw = inv_s2[:, None] * (W @ G0 - G0) + (2.0 * ridge) * W
            Gw_m = Gw.copy()
            Gw_m[diag_idx, diag_idx] = np.inf
            gaps = np.sum(Gw * W, axis=1) - np.min(Gw_m, axis=1)
            if float(np.max(gaps)) <= tol:
                break

    # Exact Pairwise Frank-Wolfe polish on any ill-conditioned rows still above tol
    # (typically 0-5 rows; guarantees exact 1e-10 KKT match to JS solveSimplexQP!)
    Gw = inv_s2[:, None] * (W @ G0 - G0) + (2.0 * ridge) * W
    Gw_m = Gw.copy()
    Gw_m[diag_idx, diag_idx] = np.inf
    rem_gaps = np.sum(Gw * W, axis=1) - np.min(Gw_m, axis=1)
    for j in np.where(rem_gaps > tol)[0]:
        keep = np.ones(J, dtype=bool)
        keep[j] = False
        Hj = inv_s2[j] * G0[np.ix_(keep, keep)] + (2.0 * ridge) * np.eye(J - 1)
        bj = inv_s2[j] * G0[j, keep]
        wj, _, _ = solve_simplex_qp(Hj, bj, max_iter=2500, tol=tol)
        W[j, :] = 0.0
        W[j, keep] = wj

    W = np.where(W < 1e-12, 0.0, W)
    W[diag_idx, diag_idx] = 0.0
    W /= np.maximum(np.sum(W, axis=1, keepdims=True), 1e-18)
    return W


def run_full_scm_suite(
    treated: np.ndarray,
    donor_matrix: np.ndarray,
    donor_ids: list[str],
    periods: list[str],
    pre_idx: np.ndarray,
    post_idx: np.ndarray,
    backdate_steps: int,
    max_placebo_multiple: float = 5.0,
    ridge: float = 1e-6,
) -> dict[str, Any]:
    """Run main SCM + Batch-Vectorized In-Space Placebo + In-Time Placebo + Leave-One-Donor-Out."""
    main = fit_synthetic_control(treated, donor_matrix, donor_ids, pre_idx, post_idx, ridge=ridge)
    J, T = donor_matrix.shape
    valid_pre = np.array([t for t in pre_idx if np.isfinite(treated[t]) and np.all(np.isfinite(donor_matrix[:, t]))], dtype=int)
    valid_post = np.array([t for t in post_idx if np.isfinite(treated[t]) and np.all(np.isfinite(donor_matrix[:, t]))], dtype=int)

    # 1. Batch-Vectorized In-Space Placebo Permutation Test (Abadie et al. 2010)
    pre_cutoff = max_placebo_multiple * main["pre_rmspe"] if main["pre_rmspe"] > 1e-9 else float("inf")
    W_pl = solve_in_space_placebos_batch(donor_matrix, valid_pre, ridge=ridge, max_iter=2500, tol=1e-10)
    X_clean = np.where(np.isfinite(donor_matrix), donor_matrix, 0.0)
    synth_pl = W_pl @ X_clean  # (J, T)
    gaps_pl = donor_matrix - synth_pl  # (J, T)

    pre_rmspes = np.sqrt(np.mean(gaps_pl[:, valid_pre] ** 2, axis=1))
    post_rmspes = np.sqrt(np.mean(gaps_pl[:, valid_post] ** 2, axis=1))
    ratios_pl = np.where(pre_rmspes > 1e-12, post_rmspes / pre_rmspes, np.where(post_rmspes > 1e-12, np.inf, 1.0))
    avg_eff_pl = np.mean(gaps_pl[:, valid_post], axis=1)

    keep_mask = np.ones(J, dtype=bool)
    if math.isfinite(pre_cutoff):
        keep_mask = pre_rmspes <= pre_cutoff
    n_excluded = int(np.sum(~keep_mask))
    retained_ratios = ratios_pl[keep_mask].tolist()
    retained_effects = avg_eff_pl[keep_mask].tolist()
    retained_gaps_mat = gaps_pl[keep_mask]  # (M, T)

    M = len(retained_ratios)
    t_ratio = main["rmspe_ratio"]
    t_eff = main["average_post_effect"]
    ge_ratio = sum(1 for r in retained_ratios if (math.isfinite(r) and math.isfinite(t_ratio) and r >= t_ratio - 1e-12) or (not math.isfinite(r) and math.isfinite(t_ratio)))
    ge_abs_eff = sum(1 for e in retained_effects if abs(e) >= abs(t_eff) - 1e-12)
    ge_pos = sum(1 for e in retained_effects if e >= t_eff - 1e-12)
    le_neg = sum(1 for e in retained_effects if e <= t_eff + 1e-12)

    rank = 1 + ge_ratio
    p_rmspe = rank / float(M + 1)
    p_two_sided = (1 + ge_abs_eff) / float(M + 1)
    p_inc = (1 + ge_pos) / float(M + 1)
    p_dec = (1 + le_neg) / float(M + 1)

    # Fan chart envelope across all T periods
    if M > 0:
        G_mat = retained_gaps_mat
        fan = {
            "p05": [_r4(float(np.nanpercentile(G_mat[:, t], 5))) if np.any(np.isfinite(G_mat[:, t])) else None for t in range(T)],
            "p10": [_r4(float(np.nanpercentile(G_mat[:, t], 10))) if np.any(np.isfinite(G_mat[:, t])) else None for t in range(T)],
            "median": [_r4(float(np.nanpercentile(G_mat[:, t], 50))) if np.any(np.isfinite(G_mat[:, t])) else None for t in range(T)],
            "p90": [_r4(float(np.nanpercentile(G_mat[:, t], 90))) if np.any(np.isfinite(G_mat[:, t])) else None for t in range(T)],
            "p95": [_r4(float(np.nanpercentile(G_mat[:, t], 95))) if np.any(np.isfinite(G_mat[:, t])) else None for t in range(T)],
        }
    else:
        fan = {"p05": [], "p10": [], "median": [], "p90": [], "p95": []}

    # 2. In-Time Placebo (backdated inside pre-period)
    in_time = None
    if len(valid_pre) >= backdate_steps + 4:
        it_pre = valid_pre[:-backdate_steps]
        it_post = valid_pre[-backdate_steps:]
        it_fit = fit_synthetic_control(treated, donor_matrix, donor_ids, it_pre, it_post, ridge=ridge)
        in_time = {
            "backdate_steps": backdate_steps,
            "placebo_start_period": periods[int(it_post[0])],
            "pre_rmspe": _r4(it_fit["pre_rmspe"]),
            "post_rmspe": _r4(it_fit["post_rmspe"]),
            "rmspe_ratio": _r4(it_fit["rmspe_ratio"]),
            "avg_post_pct_change": _r4(it_fit["average_post_pct_change"]),
            "spurious_jump_flag": bool(math.isfinite(it_fit["rmspe_ratio"]) and it_fit["rmspe_ratio"] >= 2.0),
        }

    # 3. Leave-One-Donor-Out (LODO) Sensitivity Envelope
    pos_indices = [i for i in range(J) if main["weights"][i] >= 0.005]
    if not pos_indices:
        pos_indices = list(np.argsort(main["weights"])[::-1][: min(3, J)])
    lodo_pcts = [main["average_post_pct_change"]]
    lodo_avgs = [main["average_post_effect"]]
    lodo_runs = []
    for drop_i in pos_indices:
        mask = np.ones(J, dtype=bool)
        mask[drop_i] = False
        rem_ids = [donor_ids[i] for i in range(J) if i != drop_i]
        rf = fit_synthetic_control(treated, donor_matrix[mask], rem_ids, pre_idx, post_idx, ridge=ridge)
        lodo_pcts.append(rf["average_post_pct_change"])
        lodo_avgs.append(rf["average_post_effect"])
        lodo_runs.append({
            "dropped": donor_ids[drop_i],
            "orig_weight": round(float(main["weights"][drop_i]), 4),
            "avg_post_pct_change": _r4(rf["average_post_pct_change"]),
            "rmspe_ratio": _r4(rf["rmspe_ratio"]),
        })
    lodo_valid_avgs = [v for v in lodo_avgs if v is not None and math.isfinite(v)]
    lodo_valid_pcts = [v for v in lodo_pcts if v is not None and math.isfinite(v)]
    lodo_sign_flip = bool(min(lodo_valid_avgs) < 0.0 and max(lodo_valid_avgs) > 0.0) if lodo_valid_avgs else False

    return {
        "periods": periods,
        "pre_start": periods[int(valid_pre[0])],
        "pre_end": periods[int(valid_pre[-1])],
        "post_start": periods[int(post_idx[0])],
        "post_end": periods[int(post_idx[-1])],
        "n_pre": main["pre_count"],
        "n_post": main["post_count"],
        "donor_count": J,
        "effective_donor_count": main["effective_donor_count"],
        "top_weights": main["top_weights"][:8],
        "pre_rmspe": _r4(main["pre_rmspe"]),
        "post_rmspe": _r4(main["post_rmspe"]),
        "pre_rmspe_rel_pct": _r4(100.0 * main["pre_rmspe_rel"]),
        "rmspe_ratio": _r4(main["rmspe_ratio"]),
        "treated_pre_mean": _r4(main["treated_pre_mean"]),
        "average_post_effect": _r4(main["average_post_effect"]),
        "average_post_pct_change": _r4(main["average_post_pct_change"]),
        "cumulative_post_effect": _r4(main["cumulative_post_effect"]),
        "outside_convex_hull": main["outside_convex_hull"],
        "poor_pre_fit": main["poor_pre_fit"],
        "in_space_placebo": {
            "rank": rank,
            "retained_placebos": M,
            "excluded_placebos": n_excluded,
            "p_value_rmspe_ratio": _r4(p_rmspe),
            "p_value_two_sided_effect": _r4(p_two_sided),
            "p_value_increase": _r4(p_inc),
            "p_value_decrease": _r4(p_dec),
            "min_possible_p": _r4(1.0 / (M + 1)),
            "fan_envelope": fan,
        },
        "in_time_placebo": in_time,
        "lodo": {
            "n_dropped_tested": len(lodo_runs),
            "pct_envelope": [_r4(min(lodo_valid_pcts)), _r4(max(lodo_valid_pcts))] if lodo_valid_pcts else None,
            "sign_flip": lodo_sign_flip,
            "runs": lodo_runs[:6],
        },
        "series": {
            "treated": [_r4(x) for x in treated],
            "synthetic": [_r4(x) for x in main["synthetic"]],
            "gap": [_r4(x) for x in main["gaps"]],
        },
    }


def classify_scm_verdict(
    res: dict[str, Any],
    neg_control_pct: float | None = None,
    neg_control_p: float | None = None,
    artifact_flag: bool = False,
) -> tuple[str, str]:
    """Assign strictly neutral, pre-specified verdict label & short reason."""
    if artifact_flag or res["poor_pre_fit"]:
        why = "QA/unassigned reporting artifact compromises post-period" if artifact_flag else f"Poor pre-fit (pre-RMSPE {res['pre_rmspe_rel_pct']:.1f}% of mean)"
        return "PREFIT_OR_ARTIFACT_WITHHELD", why

    p_rmspe = res["in_space_placebo"]["p_value_rmspe_ratio"]
    p_eff = res["in_space_placebo"]["p_value_two_sided_effect"]
    ratio = res["rmspe_ratio"] or 0.0
    pct = res["average_post_pct_change"] or 0.0
    lodo_flip = res["lodo"]["sign_flip"]
    it_spurious = bool(res["in_time_placebo"] and res["in_time_placebo"]["spurious_jump_flag"])

    # Check if negative control moved strongly in the exact same direction
    neg_confounded = (
        neg_control_pct is not None
        and neg_control_p is not None
        and neg_control_p <= 0.10
        and (neg_control_pct * pct > 0)
        and abs(neg_control_pct) >= 0.6 * abs(pct)
    )

    if p_rmspe <= 0.10 and p_eff <= 0.10 and ratio >= 1.5 and (not lodo_flip) and (not it_spurious) and (not neg_confounded):
        if pct > 0:
            return "INCREASE_SURVIVES_PLACEBO", f"{pct:+.1f}% (RMSPE ratio {ratio:.2f}, placebo p={p_rmspe:.3f}, LODO clean)"
        return "DECREASE_SURVIVES_PLACEBO", f"{pct:+.1f}% (RMSPE ratio {ratio:.2f}, placebo p={p_rmspe:.3f}, LODO clean)"

    reasons = []
    if p_rmspe > 0.10 or p_eff > 0.10:
        reasons.append(f"placebo p={p_rmspe:.3f} (effect p={p_eff:.3f})")
    if ratio < 1.5:
        reasons.append(f"low RMSPE ratio ({ratio:.2f})")
    if lodo_flip:
        reasons.append("LODO sign flip")
    if it_spurious:
        reasons.append("in-time placebo ratio>=2.0")
    if neg_confounded:
        reasons.append(f"negative control moved similarly ({neg_control_pct:+.1f}%, p={neg_control_p:.3f})")
    return "NULL_OR_INCONCLUSIVE", "; ".join(reasons) if reasons else "Indistinguishable from placebo distribution"


# =============================================================================
# 2. Callaway & Sant'Anna (2021) Staggered Event Study (Parity-Matched to JS)
# =============================================================================

def staggered_event_study_cs(
    unit_ids: list[str],
    times: list[str],
    values: np.ndarray,
    cohort_indices: np.ndarray,
    control_group: str = "never_treated",
    min_e: int = -12,
    max_e: int = 12,
    boot_reps: int = 399,
    ri_reps: int = 399,
    seed: int = SEED,
) -> dict[str, Any]:
    """
    Unadjusted Callaway & Sant'Anna-style cohort-time ATT(g, t) with e=-1 base,
    dynamic aggregation theta_es(e), clustered influence-function SEs (with
    small-cohort n_g=1 homoscedastic variance fallback matching synthetic_control.js),
    Rademacher wild multiplier bootstrap uniform sup-t 95% bands, RI p-value,
    and joint pre-trend check.
      values: shape (N, T)
      cohort_indices: shape (N,) float (np.inf for never-treated)
    """
    N, T = values.shape

    def _eval(g_arr: np.ndarray, compute_if: bool = True) -> dict[str, Any]:
        cohorts = sorted({int(x) for x in g_arr if math.isfinite(x)})
        by_e: dict[int, list[dict[str, Any]]] = defaultdict(list)
        gt_out: list[dict[str, Any]] = []

        for g_idx in cohorts:
            base_idx = g_idx - 1
            if base_idx < 0 or base_idx >= T:
                continue
            for t_idx in range(T):
                e = t_idx - g_idx
                if e < min_e or e > max_e:
                    continue
                if e == -1:
                    tr_ok = (g_arr == g_idx) & np.isfinite(values[:, base_idx])
                    n_g = int(np.sum(tr_ok))
                    if n_g == 0:
                        continue
                    rec = {
                        "cohort": times[g_idx], "time": times[t_idx], "eventTime": -1,
                        "att": 0.0, "se": 0.0, "nTreated": n_g, "nControl": 0,
                        "isReference": True, "psi": np.zeros(N) if compute_if else None, "extra_var": 0.0,
                    }
                    gt_out.append(rec)
                    by_e[-1].append(rec)
                    continue

                both_ok = np.isfinite(values[:, t_idx]) & np.isfinite(values[:, base_idx])
                tr_mask = (g_arr == g_idx) & both_ok
                if control_group == "never_treated":
                    ct_mask = (~np.isfinite(g_arr)) & both_ok
                else:
                    cutoff = max(t_idx, g_idx)
                    ct_mask = ((~np.isfinite(g_arr)) | (g_arr > cutoff)) & both_ok

                n_g = int(np.sum(tr_mask))
                n_c = int(np.sum(ct_mask))
                if n_g == 0 or n_c == 0:
                    continue

                dy_g = values[tr_mask, t_idx] - values[tr_mask, base_idx]
                dy_c = values[ct_mask, t_idx] - values[ct_mask, base_idx]
                mean_g = float(np.mean(dy_g))
                mean_c = float(np.mean(dy_c))
                att = mean_g - mean_c

                se = 0.0
                psi = None
                extra_var = 0.0
                if compute_if:
                    psi = np.zeros(N, dtype=float)
                    dev_g = dy_g - mean_g
                    dev_c = dy_c - mean_c
                    s2_c = float(np.sum(dev_c ** 2) / (n_c - 1)) if n_c > 1 else 0.0
                    if n_g > 1:
                        s2_g = float(np.sum(dev_g ** 2) / (n_g - 1))
                        v_est = s2_g / n_g + s2_c / n_c
                        psi[tr_mask] = (dev_g / n_g) * math.sqrt(n_g / (n_g - 1))
                        psi[ct_mask] = -(dev_c / n_c) * (math.sqrt(n_c / (n_c - 1)) if n_c > 1 else 1.0)
                    else:
                        extra_var = s2_c
                        v_est = s2_c * (1.0 + 1.0 / n_c)
                        psi[ct_mask] = -(dev_c / n_c)
                    se = math.sqrt(max(0.0, v_est))

                rec = {
                    "cohort": times[g_idx], "time": times[t_idx], "eventTime": e,
                    "att": att, "se": se, "nTreated": n_g, "nControl": n_c,
                    "isReference": False, "psi": psi, "extra_var": extra_var,
                }
                gt_out.append(rec)
                by_e[e].append(rec)

        dynamic = []
        for e in sorted(by_e.keys()):
            cells = by_e[e]
            tot_ng = sum(c["nTreated"] for c in cells)
            if tot_ng == 0:
                continue
            theta = sum((c["nTreated"] / tot_ng) * c["att"] for c in cells)
            is_ref = all(c["isReference"] for c in cells)
            psi_e = np.zeros(N) if compute_if else None
            ex_v = 0.0
            if compute_if and not is_ref:
                for c in cells:
                    w = c["nTreated"] / tot_ng
                    psi_e += w * c["psi"]
                    ex_v += (w ** 2) * c["extra_var"]
                se = math.sqrt(max(0.0, float(np.sum(psi_e ** 2)) + ex_v))
            else:
                se = 0.0
            dynamic.append({
                "eventTime": e, "att": theta, "se": se, "nCohorts": len(cells),
                "nTreatedTotal": tot_ng, "isReference": is_ref, "psi": psi_e, "extra_var": ex_v,
            })

        post_dyn = [d for d in dynamic if d["eventTime"] >= 0 and not d["isReference"]]
        overall_att = overall_se = None
        overall_psi = np.zeros(N) if compute_if else None
        overall_ex = 0.0
        if post_dyn:
            K = len(post_dyn)
            overall_att = float(np.mean([d["att"] for d in post_dyn]))
            if compute_if:
                for d in post_dyn:
                    overall_psi += d["psi"] / K
                    overall_ex += d["extra_var"] / (K * K)
                overall_se = math.sqrt(max(0.0, float(np.sum(overall_psi ** 2)) + overall_ex))
        return {
            "groupTime": gt_out, "dynamic": dynamic,
            "overall_att": overall_att, "overall_se": overall_se,
            "overall_psi": overall_psi, "overall_ex": overall_ex,
        }

    main = _eval(cohort_indices, compute_if=True)
    rng = np.random.default_rng(seed)

    # Wild Rademacher multiplier bootstrap for uniform sup-t bands
    non_ref = [d for d in main["dynamic"] if not d["isReference"] and d["se"] > 1e-12]
    sup_t_draws = np.zeros(boot_reps)
    if boot_reps > 0 and non_ref:
        psi_mat = np.vstack([d["psi"] for d in non_ref])  # (H, N)
        ex_sd = np.array([math.sqrt(d["extra_var"]) for d in non_ref])
        se_vec = np.array([d["se"] for d in non_ref])
        mult = rng.choice([-1.0, 1.0], size=(boot_reps, N))
        draws = mult @ psi_mat.T + rng.normal(0.0, 1.0, size=(boot_reps, len(non_ref))) * ex_sd[None, :]
        t_stars = np.abs(draws) / se_vec[None, :]
        sup_t_draws = np.max(t_stars, axis=1)
        uniform_crit = max(Z_95, float(np.quantile(sup_t_draws, 0.95)))
    else:
        uniform_crit = Z_95

    # Joint pre-trend sup-t test over e < -1
    pre_dyn = [d for d in main["dynamic"] if d["eventTime"] < -1 and not d["isReference"] and d["se"] > 1e-12]
    pre_joint_p = None
    pre_max_t = None
    if pre_dyn:
        pre_max_t = float(max(abs(d["att"] / d["se"]) for d in pre_dyn))
        psi_pre = np.vstack([d["psi"] for d in pre_dyn])
        ex_pre = np.array([math.sqrt(d["extra_var"]) for d in pre_dyn])
        se_pre = np.array([d["se"] for d in pre_dyn])
        mult = rng.choice([-1.0, 1.0], size=(boot_reps, N))
        draws = mult @ psi_pre.T + rng.normal(0.0, 1.0, size=(boot_reps, len(pre_dyn))) * ex_pre[None, :]
        max_pre_star = np.max(np.abs(draws) / se_pre[None, :], axis=1)
        pre_joint_p = float((1 + np.sum(max_pre_star >= pre_max_t - 1e-12)) / (boot_reps + 1))

    # Randomization inference (permuting cohort assignments across all N districts)
    ri_p = None
    if ri_reps > 0 and main["overall_att"] is not None:
        abs_obs = abs(main["overall_att"])
        ge = 0
        valid_r = 0
        for _ in range(ri_reps):
            perm = rng.permutation(cohort_indices)
            pr = _eval(perm, compute_if=False)
            if pr["overall_att"] is not None and math.isfinite(pr["overall_att"]):
                valid_r += 1
                if abs(pr["overall_att"]) >= abs_obs - 1e-12:
                    ge += 1
        if valid_r > 0:
            ri_p = float((1 + ge) / (valid_r + 1))

    overall_p = (
        float(2.0 * stats.norm.sf(abs(main["overall_att"] / main["overall_se"])))
        if (main["overall_att"] is not None and main["overall_se"] and main["overall_se"] > 1e-12)
        else None
    )

    return {
        "method": "Group-time DiD (Callaway-Sant'Anna style)",
        "control_group": control_group,
        "n_units": N,
        "inference_note": (
            "One treated district per cohort. The intervals and analytic p-values assume control-like "
            "variance and omit correlation across the treated unit’s time contrasts. Treat them as "
            "exploratory. Permutation ranks rely on exchangeability, not random assignment."
        ),
        "n_treated_units": int(np.sum(np.isfinite(cohort_indices))),
        "n_never_treated": int(np.sum(~np.isfinite(cohort_indices))),
        "cohorts": [times[int(c)] for c in sorted({int(x) for x in cohort_indices if math.isfinite(x)})],
        "uniform_crit_95": _r4(uniform_crit),
        "overall_post": {
            "att": _r4(main["overall_att"]),
            "se": _r4(main["overall_se"]),
            "ci95": [_r4(main["overall_att"] - Z_95 * main["overall_se"]), _r4(main["overall_att"] + Z_95 * main["overall_se"])]
            if (main["overall_att"] is not None and main["overall_se"] is not None) else None,
            "p_value_analytic": _r4(overall_p),
            "p_value_ri": _r4(ri_p),
            "ri_reps": ri_reps,
        },
        "pretrend": {
            "n_pre_periods": len(pre_dyn),
            "max_abs_t": _r4(pre_max_t),
            "joint_p_value": _r4(pre_joint_p),
            "pass": bool(pre_joint_p >= 0.05) if pre_joint_p is not None else None,
        },
        "dynamic": [
            {
                "event_time": d["eventTime"],
                "att": _r4(d["att"]),
                "se": _r4(d["se"]),
                "ci95": [_r4(d["att"] - Z_95 * d["se"]), _r4(d["att"] + Z_95 * d["se"])],
                "uniform_ci95": [_r4(d["att"] - uniform_crit * d["se"]), _r4(d["att"] + uniform_crit * d["se"])],
                "p_value": _r4(float(2.0 * stats.norm.sf(abs(d["att"] / d["se"])))) if (not d["isReference"] and d["se"] > 1e-12) else None,
                "n_cohorts": d["nCohorts"],
            }
            for d in main["dynamic"]
        ],
    }


# =============================================================================
# 3. Seasonal Interrupted Time Series with Newey-West HAC SEs + Neg-Control DiD
# =============================================================================

def ols_newey_west(X: np.ndarray, y: np.ndarray, max_lag: int = 4) -> dict[str, Any]:
    """OLS with Bartlett-kernel Newey-West HAC covariance matrix."""
    T, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X)
    beta = XtX_inv @ (X.T @ y)
    resid = y - X @ beta

    # Meat matrix: sum_{l=-L}^{L} w_l sum_t e_t e_{t-l} x_t x_{t-l}^T
    S = (X.T * (resid ** 2)) @ X
    for lag in range(1, min(max_lag, T - 2) + 1):
        w = 1.0 - lag / float(max_lag + 1)
        G = (X[lag:].T * (resid[lag:] * resid[:-lag])) @ X[:-lag]
        S += w * (G + G.T)

    # Small-sample degrees-of-freedom correction T / (T - k)
    cov = (T / max(T - k, 1)) * (XtX_inv @ S @ XtX_inv)
    se = np.sqrt(np.maximum(np.diag(cov), 1e-18))
    t_stat = beta / se
    p_val = 2.0 * stats.t.sf(np.abs(t_stat), df=max(T - k, 1))
    return {"beta": beta, "se": se, "t": t_stat, "p": p_val, "fitted": X @ beta, "resid": resid}


def run_seasonal_its(
    periods: list[str],
    y_target: np.ndarray,
    y_neg_control: np.ndarray | None,
    event_period: str,
    freq: str = "Q",  # "Q" (quarterly) or "M" (monthly)
    ndqis_break_period: str | None = None,
    hocr_break_period: str | None = None,
) -> dict[str, Any]:
    """
    Fit log-level seasonal ITS with COVID lockdown window (2020-03..2021-06) +
    optional NDQIS / HOCR structural break indicators + Newey-West HAC SEs,
    plus Target-vs-Negative-Control Difference-in-Differences and in-time placebo.
    """
    T = len(periods)
    t_vec = np.arange(T, dtype=float)
    # Find index of event_period (first period >= event_period)
    t0 = next(i for i, p in enumerate(periods) if p >= event_period)
    post = (t_vec >= t0).astype(float)
    post_slope = np.maximum(0.0, t_vec - t0)

    # COVID shock indicator (explicitly controlled so lockdown troughs never distort trend!)
    if freq == "Q":
        covid_lockdown = np.array([1.0 if ("2020-06" <= p <= "2021-06") else 0.0 for p in periods])
        # Quarter-of-year fixed effects (3 dummies; Q1 = 06 is reference)
        season_cols = [np.array([1.0 if p[5:7] == mm else 0.0 for p in periods]) for mm in ("09", "12", "03")]
        max_lag = 4
        backdate = 4
        per_yr = 4.0
    else:
        covid_lockdown = np.array([1.0 if ("2020-03" <= p <= "2021-05") else 0.0 for p in periods])
        # Calendar-month dummies (11 dummies)
        season_cols = [np.array([1.0 if int(p[5:7]) == m else 0.0 for p in periods]) for m in range(2, 13)]
        max_lag = 6
        backdate = 12
        per_yr = 12.0

    # Build design matrix: [1, trend, seasonal..., covid, optional_breaks..., post_level, post_slope]
    cols = [np.ones(T), t_vec / per_yr, *season_cols, covid_lockdown]
    col_names = ["intercept", "trend_yr"] + [f"s{i}" for i in range(len(season_cols))] + ["covid"]

    if ndqis_break_period is not None:
        cols.append(np.array([1.0 if p >= ndqis_break_period else 0.0 for p in periods]))
        col_names.append("ndqis_break")
    if hocr_break_period is not None and hocr_break_period > event_period:
        cols.append(np.array([1.0 if p >= hocr_break_period else 0.0 for p in periods]))
        col_names.append("hocr_break")

    idx_level = len(cols)
    cols.append(post)
    col_names.append("post_level")

    # Include post_slope only if >= 4 post periods (otherwise collinear with post_level!)
    n_post = int(np.sum(post))
    has_post_slope = n_post >= 4
    idx_slope = None
    if has_post_slope:
        idx_slope = len(cols)
        cols.append(post_slope / per_yr)
        col_names.append("post_slope_yr")

    X = np.column_stack(cols)
    log_y = np.log(np.maximum(y_target, 1.0))
    fit = ols_newey_west(X, log_y, max_lag=max_lag)

    # Counterfactual prediction setting post_level = 0 & post_slope = 0
    X_cf = X.copy()
    X_cf[:, idx_level] = 0.0
    if idx_slope is not None:
        X_cf[:, idx_slope] = 0.0
    cf_y = np.exp(X_cf @ fit["beta"])
    avg_post_pct = float(100.0 * (np.sum(y_target[t0:]) - np.sum(cf_y[t0:])) / np.sum(cf_y[t0:]))

    lvl_b, lvl_se, lvl_p = float(fit["beta"][idx_level]), float(fit["se"][idx_level]), float(fit["p"][idx_level])
    lvl_pct = 100.0 * (math.exp(lvl_b) - 1.0)
    lvl_ci = [100.0 * (math.exp(lvl_b - Z_95 * lvl_se) - 1.0), 100.0 * (math.exp(lvl_b + Z_95 * lvl_se) - 1.0)]

    slp_pct = slp_p = None
    if idx_slope is not None:
        slp_b, slp_p = float(fit["beta"][idx_slope]), float(fit["p"][idx_slope])
        slp_pct = 100.0 * (math.exp(slp_b) - 1.0)

    # In-time placebo on pre-period ONLY (backdate by 1 year)
    pre_placebo_p = pre_placebo_pct = None
    if t0 >= backdate + len(season_cols) + 4:
        Xp = X[:t0, :idx_level].copy()
        t_pl = t0 - backdate
        p_pl = (np.arange(t0) >= t_pl).astype(float)
        Xp_full = np.column_stack([Xp, p_pl])
        f_pl = ols_newey_west(Xp_full, log_y[:t0], max_lag=max_lag)
        pre_placebo_pct = 100.0 * (math.exp(float(f_pl["beta"][-1])) - 1.0)
        pre_placebo_p = float(f_pl["p"][-1])

    # Target vs Negative-Control DiD: log(Y_target / Y_neg_control)
    did_res = None
    if y_neg_control is not None and np.all(y_neg_control > 0):
        log_ratio = np.log(np.maximum(y_target, 1.0)) - np.log(np.maximum(y_neg_control, 1.0))
        f_did = ols_newey_west(X, log_ratio, max_lag=max_lag)
        db, dse, dp = float(f_did["beta"][idx_level]), float(f_did["se"][idx_level]), float(f_did["p"][idx_level])
        did_res = {
            "did_level_shift_pct": _r4(100.0 * (math.exp(db) - 1.0)),
            "did_ci95_pct": [_r4(100.0 * (math.exp(db - Z_95 * dse) - 1.0)), _r4(100.0 * (math.exp(db + Z_95 * dse) - 1.0))],
            "did_p_value": _r4(dp),
            "did_slope_pct_yr": _r4(100.0 * (math.exp(float(f_did["beta"][idx_slope])) - 1.0)) if idx_slope is not None else None,
            "did_slope_p_value": _r4(float(f_did["p"][idx_slope])) if idx_slope is not None else None,
        }

    # Neutral verdict for ITS
    did_supports = (
        did_res is not None
        and did_res["did_p_value"] is not None
        and did_res["did_p_value"] < 0.05
        and (did_res["did_level_shift_pct"] * lvl_pct > 0)
    )
    pl_clean = pre_placebo_p is None or pre_placebo_p >= 0.05
    if lvl_p < 0.05 and did_supports and pl_clean:
        verdict = "INCREASE_SURVIVES_PLACEBO" if lvl_pct > 0 else "DECREASE_SURVIVES_PLACEBO"
        reason = f"ITS level {lvl_pct:+.1f}% (HAC p={lvl_p:.3f}) · relative to comparison {did_res['did_level_shift_pct']:+.1f}% (p={did_res['did_p_value']:.3f}) · no detected pre-placebo shift"
    else:
        verdict = "NULL_OR_INCONCLUSIVE"
        r_bits = [f"ITS level {lvl_pct:+.1f}% (p={lvl_p:.3f})"]
        if did_res is not None:
            r_bits.append(f"DiD vs neg control {did_res['did_level_shift_pct']:+.1f}% (p={did_res['did_p_value']:.3f})")
        if not pl_clean:
            r_bits.append(f"pre-period placebo break ({pre_placebo_pct:+.1f}%, p={pre_placebo_p:.3f})")
        reason = "; ".join(r_bits)

    reason = reason.replace("p=0.000", "p<0.001")
    return {
        "n_pre": int(t0),
        "n_post": n_post,
        "event_period": periods[t0],
        "level_shift_pct": _r4(lvl_pct),
        "level_ci95_pct": [_r4(lvl_ci[0]), _r4(lvl_ci[1])],
        "level_p_value_hac": _r4(lvl_p),
        "slope_change_pct_yr": _r4(slp_pct),
        "slope_p_value_hac": _r4(slp_p),
        "avg_post_vs_counterfactual_pct": _r4(avg_post_pct),
        "pre_placebo_shift_pct": _r4(pre_placebo_pct),
        "pre_placebo_p_value": _r4(pre_placebo_p),
        "did_vs_negative_control": did_res,
        "verdict": verdict,
        "verdict_reason": reason,
        "series": {
            "periods": periods,
            "observed": [_r4(x) for x in y_target],
            "counterfactual": [_r4(x) for x in cf_y],
            "fitted": [_r4(x) for x in np.exp(fit["fitted"])],
        },
    }


# =============================================================================
# 4. Cross-Language Parity Audit (Python SciPy <-> Node site/synthetic_control.js)
# =============================================================================

def run_python_js_parity_audit(
    scm_case_1: dict[str, Any],
    scm_case_2: dict[str, Any],
    cs_case: dict[str, Any],
) -> dict[str, Any]:
    """Invoke Node on site/synthetic_control.js and compare every output to Python."""
    js_script = r"""
const fs = require('fs');
const sc = require(process.argv[1]);
const inp = JSON.parse(fs.readFileSync(0, 'utf8'));

function runScm(c) {
  const fit = sc.fitSyntheticControl({
    treated: c.treated,
    donors: c.donors,
    preIndices: c.preIndices,
    postIndices: c.postIndices,
    ridge: 1e-6,
    demean: false,
  });
  const pl = sc.inSpacePlaceboTest({
    treated: c.treated,
    donors: c.donors,
    preIndices: c.preIndices,
    postIndices: c.postIndices,
    ridge: 1e-6,
    maxPreRmspeMultiple: 5,
  });
  const lodo = sc.leaveOneDonorOut({
    treated: c.treated,
    donors: c.donors,
    preIndices: c.preIndices,
    postIndices: c.postIndices,
    ridge: 1e-6,
  });
  return {
    weightsById: fit.weightsById,
    preRmspe: fit.preRmspe,
    postRmspe: fit.postRmspe,
    rmspeRatio: fit.rmspeRatio,
    averagePostPctChange: fit.averagePostPctChange,
    synthetic: fit.synthetic,
    placeboP: pl.pValue,
    retainedPlacebos: pl.retainedPlacebosCount,
    lodoSignFlip: lodo.signFlipDetected,
  };
}

const csRes = sc.staggeredEventStudy({
  panel: inp.cs.panel,
  unitKey: 'unit',
  timeKey: 'time',
  valueKey: 'value',
  cohortKey: 'cohort',
  controlGroup: 'never_treated',
  minEventTime: inp.cs.minE,
  maxEventTime: inp.cs.maxE,
  bootstrapReps: 0,
  riReps: 0,
});

console.log(JSON.stringify({
  scm1: runScm(inp.scm1),
  scm2: runScm(inp.scm2),
  cs: {
    overallPostAtt: csRes.overallPost.att,
    overallPostSe: csRes.overallPost.se,
    dynamic: csRes.dynamic.map(d => ({ eventTime: d.eventTime, att: d.att, se: d.se })),
  }
}));
"""
    payload_in = {
        "scm1": {
            "treated": [float(x) for x in scm_case_1["treated"]],
            "donors": [{"id": d, "values": [float(x) for x in row]} for d, row in zip(scm_case_1["donor_ids"], scm_case_1["donor_matrix"])],
            "preIndices": [int(i) for i in scm_case_1["pre_idx"]],
            "postIndices": [int(i) for i in scm_case_1["post_idx"]],
        },
        "scm2": {
            "treated": [float(x) for x in scm_case_2["treated"]],
            "donors": [{"id": d, "values": [float(x) for x in row]} for d, row in zip(scm_case_2["donor_ids"], scm_case_2["donor_matrix"])],
            "preIndices": [int(i) for i in scm_case_2["pre_idx"]],
            "postIndices": [int(i) for i in scm_case_2["post_idx"]],
        },
        "cs": {
            "panel": cs_case["panel_rows"],
            "minE": cs_case["min_e"],
            "maxE": cs_case["max_e"],
        },
    }

    proc = subprocess.run(
        ["node", "-e", js_script, str(JS_SCM_PATH)],
        input=json.dumps(payload_in),
        text=True,
        capture_output=True,
        check=True,
    )
    js_out = json.loads(proc.stdout)

    def _compare_scm(py_res: dict[str, Any], js_res: dict[str, Any], py_raw_fit: dict[str, Any]) -> dict[str, Any]:
        w_diffs = [abs(float(py_raw_fit["weights"][i]) - float(js_res["weightsById"][d])) for i, d in enumerate(py_raw_fit["donor_ids"])]
        s_diffs = [
            abs(float(a) - float(b))
            for a, b in zip(py_raw_fit["synthetic"], js_res["synthetic"])
            if a is not None and b is not None and math.isfinite(a) and math.isfinite(b)
        ]
        d_pre = abs(py_raw_fit["pre_rmspe"] - js_res["preRmspe"])
        d_post = abs(py_raw_fit["post_rmspe"] - js_res["postRmspe"])
        d_ratio = abs(py_raw_fit["rmspe_ratio"] - js_res["rmspeRatio"])
        d_pct = abs(py_raw_fit["average_post_pct_change"] - js_res["averagePostPctChange"])
        d_p = abs(py_res["in_space_placebo"]["p_value_rmspe_ratio"] - round(js_res["placeboP"], 4))
        mx = max([max(w_diffs), max(s_diffs), d_pre, d_post, d_ratio, d_pct, d_p])
        return {
            "max_weight_diff": _r6(max(w_diffs)),
            "max_synth_diff": _r6(max(s_diffs)),
            "rmspe_ratio_diff": _r6(d_ratio),
            "avg_post_pct_diff": _r6(d_pct),
            "placebo_p_diff": _r6(d_p),
            "lodo_sign_flip_match": bool(py_res["lodo"]["sign_flip"] == js_res["lodoSignFlip"]),
            "max_abs_diff": _r6(mx),
            "pass": bool(mx < 1e-3 and py_res["lodo"]["sign_flip"] == js_res["lodoSignFlip"]),
        }

    c1 = _compare_scm(scm_case_1["py_suite"], js_out["scm1"], scm_case_1["py_fit"])
    c2 = _compare_scm(scm_case_2["py_suite"], js_out["scm2"], scm_case_2["py_fit"])

    # Compare Callaway-Sant'Anna dynamic ATTs & SEs
    py_cs = cs_case["py_res"]
    js_dyn = {d["eventTime"]: d for d in js_out["cs"]["dynamic"]}
    cs_att_diffs = []
    cs_se_diffs = []
    for d in py_cs["dynamic"]:
        jd = js_dyn[d["event_time"]]
        cs_att_diffs.append(abs(d["att"] - round(jd["att"], 4)))
        cs_se_diffs.append(abs(d["se"] - round(jd["se"], 4)))
    ov_att_d = abs(py_cs["overall_post"]["att"] - round(js_out["cs"]["overallPostAtt"], 4))
    ov_se_d = abs(py_cs["overall_post"]["se"] - round(js_out["cs"]["overallPostSe"], 4))
    cs_max = max(max(cs_att_diffs), max(cs_se_diffs), ov_att_d, ov_se_d)
    c_cs = {
        "max_dynamic_att_diff": _r6(max(cs_att_diffs)),
        "max_dynamic_se_diff": _r6(max(cs_se_diffs)),
        "overall_att_diff": _r6(ov_att_d),
        "overall_se_diff": _r6(ov_se_d),
        "max_abs_diff": _r6(cs_max),
        "pass": bool(cs_max < 1e-3),
    }

    overall_max = max(c1["max_abs_diff"], c2["max_abs_diff"], c_cs["max_abs_diff"])
    return {
        "scm_case_1_wethersfield_monthly": c1,
        "scm_case_2_bibby_stockholm_csp": c2,
        "callaway_santanna_cohort_monthly": c_cs,
        "overall_max_abs_diff": _r6(overall_max),
        "all_pass": bool(c1["pass"] and c2["pass"] and c_cs["pass"] and overall_max < 1e-3),
    }


# =============================================================================
# 5. Main Orchestrator
# =============================================================================

def main() -> None:
    t0 = time.perf_counter()

    register = json.loads((DATA_DIR / "intervention_register.json").read_text(encoding="utf-8"))
    manifest = json.loads((HIST_DIR / "historical_manifest.json").read_text(encoding="utf-8"))
    coverage = json.loads((HIST_DIR / "police_uk_monthly_coverage_2017_2026.json").read_text(encoding="utf-8"))

    reg_by_id = {it["id"]: it for it in register["interventions"]}

    # Flagged forces in Home Office CSP table (unassigned residual >5% FY25/26)
    flagged_csp_forces = {
        w["force"] for w in manifest["home_office_panels"]["csp_quarterly_2015_2026"]["high_unassigned_csp_warnings_fy2025_26"]
    }

    # Clean Police.uk forces (108/108 complete months, territorial E&W, AND no partial-upload warnings!)
    partial_puk_forces = {w["force_id"] for w in manifest["police_uk_panels"]["partial_upload_warnings"]}
    non_ew_puk = {"btp", "northern-ireland"}
    clean_puk_forces = set()
    for fid, f_entry in coverage["forces"].items():
        if (
            fid not in non_ew_puk
            and f_entry.get("missing_months_count", 999) == 0
            and fid not in partial_puk_forces
        ):
            clean_puk_forces.add(fid)

    # Load historical datasets
    df_pfa = pd.read_csv(HIST_DIR / "pfa_quarterly_2012_2026.csv")
    df_csp = pd.read_csv(HIST_DIR / "csp_quarterly_2015_2026.csv")
    df_knife = pd.read_csv(HIST_DIR / "knife_quarterly_2009_2026.csv")
    df_puk_f = pd.read_csv(HIST_DIR / "police_uk_monthly_2017_2026.csv")
    df_puk_d = pd.read_csv(HIST_DIR / "police_uk_district_monthly_2017_2026.csv")

    all_csp_q = sorted(df_csp["quarter_end"].unique().tolist())
    all_pfa_q = sorted(df_pfa["quarter_end"].unique().tolist())
    all_puk_m = sorted(df_puk_f["month"].unique().tolist())
    puk_days = np.array([days_in_ym(m) for m in all_puk_m], dtype=float)
    csp_days = np.array([days_in_quarter_end(q) for q in all_csp_q], dtype=float)

    # Pre-aggregate Police.uk district monthly totals (all-crime = sum of non-ASB categories to align with HO PRC,
    # plus keep ASB separate; actually let's check both all-recorded-excl-ASB and individual categories!)
    df_puk_d_no_asb = df_puk_d[df_puk_d["category"] != "anti-social-behaviour"]
    puk_d_all = df_puk_d_no_asb.groupby(["district_harmonised", "primary_force_id", "month"], as_index=False)["count"].sum()
    puk_d_all["category"] = "all-crime"
    puk_d_cat = pd.concat(
        [puk_d_all[["district_harmonised", "primary_force_id", "month", "category", "count"]],
         df_puk_d[["district_harmonised", "primary_force_id", "month", "category", "count"]]],
        ignore_index=True,
    )

    # Identify clean Police.uk districts (108/108 complete months & primary_force in clean_puk_forces)
    d_force_map = puk_d_all.groupby("district_harmonised")["primary_force_id"].first().to_dict()
    d_month_counts = puk_d_all.groupby("district_harmonised")["month"].nunique().to_dict()
    clean_puk_districts = sorted([
        d for d, cnt in d_month_counts.items()
        if cnt == len(all_puk_m) and d_force_map.get(d) in clean_puk_forces
    ])

    # Identify clean CSPs (45/45 quarters, not unassigned, force not in flagged_csp_forces)
    csp_terr = df_csp[df_csp["is_unassigned_csp"] == 0]
    csp_all_rows = csp_terr[csp_terr["offence_category"] == "All recorded crime (excl. fraud)"]
    csp_force_map = csp_all_rows.groupby("csp_harmonised")["force"].first().to_dict()
    csp_q_counts = csp_all_rows.groupby("csp_harmonised")["quarter_end"].nunique().to_dict()
    clean_csps = sorted([
        c for c, cnt in csp_q_counts.items()
        if cnt == len(all_csp_q) and csp_force_map.get(c) not in flagged_csp_forces
    ])

    all_treated_local = {"Braintree", "Dorset", "Folkestone and Hythe"}

    def expand_csp_exclusions(raw_excl: list[str]) -> set[str]:
        out = set(raw_excl) | all_treated_local
        for u in raw_excl:
            for a in CSP_SPILLOVER_ALIASES.get(u, []):
                out.add(a)
        return out

    def build_puk_district_panel(category: str) -> pd.DataFrame:
        sub = puk_d_cat[puk_d_cat["category"] == category]
        piv = sub.pivot_table(index="district_harmonised", columns="month", values="count", aggfunc="sum")
        piv = piv.reindex(columns=all_puk_m)
        # Convert to per-day rate (eliminating 28/29/30/31-day calendar length distortion!)
        return piv.div(puk_days, axis=1)

    def build_csp_panel(offence: str) -> pd.DataFrame:
        sub = csp_terr[csp_terr["offence_category"] == offence]
        piv = sub.pivot_table(index="csp_harmonised", columns="quarter_end", values="recorded", aggfunc="sum")
        piv = piv.reindex(columns=all_csp_q)
        return piv.div(csp_days, axis=1)

    def select_comparable_donors(
        piv: pd.DataFrame,
        treated_name: str,
        eligible_pool: list[str],
        excluded: set[str],
        pre_idx: np.ndarray,
        post_idx: np.ndarray,
        max_donors: int = 60,
    ) -> tuple[np.ndarray, np.ndarray, list[str]]:
        tr = piv.loc[treated_name].to_numpy(dtype=float)
        valid_pre_tr = [t for t in pre_idx if np.isfinite(tr[t])]
        tr_mean = float(np.mean(tr[valid_pre_tr]))

        cands = []
        for d in eligible_pool:
            if d in excluded or d == treated_name or d not in piv.index:
                continue
            arr = piv.loc[d].to_numpy(dtype=float)
            if not (np.all(np.isfinite(arr[valid_pre_tr])) and np.all(np.isfinite(arr[post_idx]))):
                continue
            d_mean = float(np.mean(arr[valid_pre_tr]))
            if d_mean <= 0:
                continue
            cands.append((abs(math.log((d_mean + 0.1) / (tr_mean + 0.1))), d_mean, d, arr))

        # Ensure balanced convex-hull bracket above and below treated pre-mean
        below = sorted([c for c in cands if c[1] <= tr_mean], key=lambda x: x[0])[: max_donors // 2]
        above = sorted([c for c in cands if c[1] > tr_mean], key=lambda x: x[0])[: max_donors // 2]
        chosen = below + above
        if len(chosen) < max_donors:
            used = {c[2] for c in chosen}
            rem = sorted([c for c in cands if c[2] not in used], key=lambda x: x[0])[: max_donors - len(chosen)]
            chosen.extend(rem)
        chosen.sort(key=lambda x: x[2])
        d_ids = [c[2] for c in chosen]
        d_mat = np.vstack([c[3] for c in chosen])
        return tr, d_mat, d_ids

    # Cache pivoted panels
    puk_piv_cache: dict[str, pd.DataFrame] = {}
    csp_piv_cache: dict[str, pd.DataFrame] = {}

    def get_puk_piv(cat: str) -> pd.DataFrame:
        if cat not in puk_piv_cache:
            puk_piv_cache[cat] = build_puk_district_panel(cat)
        return puk_piv_cache[cat]

    def get_csp_piv(off: str) -> pd.DataFrame:
        if off not in csp_piv_cache:
            csp_piv_cache[off] = build_csp_panel(off)
        return csp_piv_cache[off]

    scorecard_rows: list[dict[str, Any]] = []
    local_scm_results: dict[str, Any] = {}
    parity_scm_1 = None
    parity_scm_2 = None

    # =========================================================================
    # A. LOCAL SITE CONVEX-HULL SYNTHETIC CONTROLS
    # =========================================================================
    local_site_specs = [
        {
            "id": "INT-2023-WETHERSFIELD",
            "treated": "Braintree",
            "puk_pre_start": "2019-07",
            "puk_event": "2023-07",
            "puk_post_end": "2026-10",
            "csp_pre_start": "2016-06",
            "csp_event": "2023-09",
            "csp_post_end": "2026-06",
            "csp_artifact": False,
            "puk_targets": ["all-crime", "violent-crime", "public-order", "criminal-damage-arson"],
            "puk_neg": "vehicle-crime",
            "csp_targets": ["All recorded crime (excl. fraud)", "Violence against the person", "Public order offences", "Criminal damage and arson"],
            "csp_neg": "Vehicle offences",
            "phase_label": "Opening (2023-07 onwards)",
        },
        {
            "id": "INT-2023-BIBBY-STOCKHOLM",
            "treated": "Dorset",
            "puk_pre_start": "2019-10",
            "puk_event": "2023-10",
            "puk_post_end": "2024-11",  # Active barge operation phase!
            "puk_closure_start": "2024-12",
            "puk_closure_end": "2026-10",
            "csp_pre_start": "2016-06",
            "csp_event": "2023-12",
            "csp_post_end": "2024-12",
            "csp_closure_start": "2025-03",
            "csp_closure_end": "2026-06",
            "csp_artifact": False,
            "puk_targets": ["all-crime", "violent-crime", "public-order", "shoplifting", "criminal-damage-arson"],
            "puk_neg": "vehicle-crime",
            "csp_targets": ["All recorded crime (excl. fraud)", "Violence against the person", "Public order offences", "Shoplifting"],
            "csp_neg": "Vehicle offences",
            "phase_label": "Active Barge Operation (2023-10..2024-11) & Post-Closure (2024-12..2026-10)",
        },
        {
            "id": "INT-2020-NAPIER-BARRACKS",
            "treated": "Folkestone and Hythe",
            "puk_pre_start": "2017-11",
            "puk_event": "2020-09",
            "puk_post_end": "2025-11",  # Active operation (Note Kent 2023-10 missing -> masked cleanly!)
            "puk_closure_start": "2025-12",
            "puk_closure_end": "2026-10",
            "csp_pre_start": "2015-06",
            "csp_event": "2020-09",
            "csp_post_end": "2023-12",  # Pre-Kent-unassigned-artifact window (2024+ Kent unassigned jumps to 44.47%!)
            "csp_artifact": True,
            "puk_targets": ["all-crime", "violent-crime", "public-order", "criminal-damage-arson"],
            "puk_neg": "vehicle-crime",
            "csp_targets": ["All recorded crime (excl. fraud)", "Violence against the person", "Public order offences"],
            "csp_neg": "Vehicle offences",
            "phase_label": "Opening (2020-09..2025-11) & Closure (2025-12..2026-10); Kent CSP artifact flagged",
        },
    ]

    for spec in local_site_specs:
        iid = spec["id"]
        reg_it = reg_by_id[iid]
        tr_name = spec["treated"]
        excl_puk = set(reg_it["excluded_spillover_units"]) | all_treated_local
        excl_csp = expand_csp_exclusions(reg_it["excluded_spillover_units"])

        site_out: dict[str, Any] = {
            "id": iid,
            "title": reg_it["title"],
            "treated_unit": tr_name,
            "effective_month": reg_it["effective_month"],
            "effective_quarter": reg_it["effective_quarter"],
            "phase_label": spec["phase_label"],
            "excluded_spillover_units": reg_it["excluded_spillover_units"],
            "kent_csp_unassigned_warning": (
                "Home Office CSP series for Kent suffers a severe 44.47% unassigned residual in FY 2025/26 "
                "(68,505/154,042 offences), artificially depressing named Kent CSPs. Police.uk monthly district "
                "series (107/108 complete months, 2023-10 honestly masked) is therefore the primary series; "
                "Home Office CSP sensitivity is truncated to pre-artifact quarters (2015-06..2023-12)."
                if spec["csp_artifact"] else None
            ),
            "police_uk_monthly": {},
            "home_office_csp_quarterly": {},
            "post_closure_phase": {},
            "spillover_contiguous_neighbours": {},
        }

        # --- 1. Police.uk 9-Year Monthly District SCM ---
        m_pre_start_i = all_puk_m.index(spec["puk_pre_start"])
        m_ev_i = all_puk_m.index(spec["puk_event"])
        m_post_end_i = all_puk_m.index(spec["puk_post_end"])
        sub_months = all_puk_m[m_pre_start_i : m_post_end_i + 1]
        pre_i = np.arange(0, m_ev_i - m_pre_start_i)
        post_i = np.arange(m_ev_i - m_pre_start_i, len(sub_months))

        # Run negative control first so target verdicts can compare against it
        piv_neg_puk = get_puk_piv(spec["puk_neg"]).iloc[:, m_pre_start_i : m_post_end_i + 1]
        tr_neg, dm_neg, dids_neg = select_comparable_donors(piv_neg_puk, tr_name, clean_puk_districts, excl_puk, pre_i, post_i)
        # Mask missing treated post months (e.g. Kent 2023-10)
        valid_post_neg = np.array([t for t in post_i if np.isfinite(tr_neg[t])], dtype=int)
        neg_puk_res = run_full_scm_suite(tr_neg, dm_neg, dids_neg, sub_months, pre_i, valid_post_neg, backdate_steps=12)
        neg_puk_pct = neg_puk_res["average_post_pct_change"]
        neg_puk_p = neg_puk_res["in_space_placebo"]["p_value_rmspe_ratio"]
        site_out["police_uk_monthly"][f"negative_control__{spec['puk_neg']}"] = neg_puk_res

        for cat in spec["puk_targets"]:
            piv = get_puk_piv(cat).iloc[:, m_pre_start_i : m_post_end_i + 1]
            tr, dm, dids = select_comparable_donors(piv, tr_name, clean_puk_districts, excl_puk, pre_i, post_i)
            valid_post = np.array([t for t in post_i if np.isfinite(tr[t])], dtype=int)
            res = run_full_scm_suite(tr, dm, dids, sub_months, pre_i, valid_post, backdate_steps=12)
            verdict, v_reason = classify_scm_verdict(res, neg_puk_pct, neg_puk_p, artifact_flag=False)
            res["verdict"] = verdict
            res["verdict_reason"] = v_reason
            res["negative_control_offence"] = spec["puk_neg"]
            res["negative_control_pct"] = neg_puk_pct
            res["negative_control_p"] = neg_puk_p
            site_out["police_uk_monthly"][cat] = res

            if iid == "INT-2023-WETHERSFIELD" and cat == "all-crime":
                parity_scm_1 = {
                    "treated": tr, "donor_matrix": dm, "donor_ids": dids,
                    "pre_idx": pre_i, "post_idx": valid_post,
                    "py_suite": res,
                    "py_fit": fit_synthetic_control(tr, dm, dids, pre_i, valid_post),
                }

            scorecard_rows.append({
                "intervention_id": iid,
                "domain": reg_it["domain"],
                "treated_unit": tr_name,
                "series": "Police.uk monthly (per-day)",
                "phase": "opening_active",
                "offence": cat,
                "method": "Convex-Hull SCM",
                "effective_period": spec["puk_event"],
                "n_pre": res["n_pre"],
                "n_post": res["n_post"],
                "pre_rmspe_rel_pct": res["pre_rmspe_rel_pct"],
                "rmspe_ratio": res["rmspe_ratio"],
                "estimate": res["average_post_pct_change"],
                "diagnostic_p": res["in_space_placebo"]["p_value_rmspe_ratio"],
                "in_time_placebo_flag": bool(res["in_time_placebo"] and res["in_time_placebo"]["spurious_jump_flag"]),
                "lodo_sign_flip": res["lodo"]["sign_flip"],
                "neg_control_offence": spec["puk_neg"],
                "comparison_estimate": neg_puk_pct,
                "spillover_pct": None,  # populated right below
                "verdict": verdict,
                "verdict_reason": v_reason,
            })

        # --- 2. Contiguous-Neighbour Spillover / Displacement Check (Police.uk all-crime) ---
        piv_all_puk = get_puk_piv("all-crime").iloc[:, m_pre_start_i : m_post_end_i + 1]
        neigh_avail = [u for u in reg_it["excluded_spillover_units"] if u in piv_all_puk.index and np.all(np.isfinite(piv_all_puk.loc[u].to_numpy(dtype=float)[pre_i]))]
        if neigh_avail:
            # Mean per-day rate across contiguous neighbours vs clean non-contiguous donors
            tr_sp = np.nanmean(np.vstack([piv_all_puk.loc[u].to_numpy(dtype=float) for u in neigh_avail]), axis=0)
            valid_pre_sp = [t for t in pre_i if np.isfinite(tr_sp[t])]
            valid_post_sp = np.array([t for t in post_i if np.isfinite(tr_sp[t])], dtype=int)
            sp_mean = float(np.mean(tr_sp[valid_pre_sp]))
            sp_cands = []
            for d in clean_puk_districts:
                if d in excl_puk or d not in piv_all_puk.index:
                    continue
                arr = piv_all_puk.loc[d].to_numpy(dtype=float)
                if np.all(np.isfinite(arr[valid_pre_sp])) and np.all(np.isfinite(arr[valid_post_sp])):
                    dm_v = float(np.mean(arr[valid_pre_sp]))
                    if dm_v > 0:
                        sp_cands.append((abs(math.log((dm_v + 0.1) / (sp_mean + 0.1))), d, arr))
            sp_cands.sort(key=lambda x: x[0])
            sp_chosen = sp_cands[:50]
            sp_res = run_full_scm_suite(
                tr_sp, np.vstack([c[2] for c in sp_chosen]), [c[1] for c in sp_chosen],
                sub_months, pre_i, valid_post_sp, backdate_steps=12,
            )
            sp_v, sp_vr = classify_scm_verdict(sp_res, neg_puk_pct, neg_puk_p, False)
            sp_res["verdict"] = sp_v
            sp_res["verdict_reason"] = sp_vr
            sp_res["neighbours_pooled"] = neigh_avail
            site_out["spillover_contiguous_neighbours"] = sp_res
            for sr in scorecard_rows:
                if sr["intervention_id"] == iid and sr["series"].startswith("Police.uk"):
                    sr["spillover_pct"] = sp_res["average_post_pct_change"]

        # --- 3. Post-Closure Phase Check (Bibby Stockholm Dec 2024+ & Napier Dec 2025+) ---
        if "puk_closure_start" in spec:
            cl_start_i = all_puk_m.index(spec["puk_closure_start"])
            cl_end_i = all_puk_m.index(spec["puk_closure_end"])
            # Evaluate post-closure months using the exact same pre-opening synthetic control weights!
            piv_full = get_puk_piv("all-crime").iloc[:, m_pre_start_i : cl_end_i + 1]
            full_months = all_puk_m[m_pre_start_i : cl_end_i + 1]
            cl_post_i = np.arange(cl_start_i - m_pre_start_i, len(full_months))
            tr_f, dm_f, dids_f = select_comparable_donors(piv_full, tr_name, clean_puk_districts, excl_puk, pre_i, cl_post_i)
            valid_cl_post = np.array([t for t in cl_post_i if np.isfinite(tr_f[t])], dtype=int)
            cl_res = run_full_scm_suite(tr_f, dm_f, dids_f, full_months, pre_i, valid_cl_post, backdate_steps=12)
            cl_v, cl_vr = classify_scm_verdict(cl_res, None, None, False)
            cl_res["verdict"] = cl_v
            cl_res["verdict_reason"] = cl_vr
            site_out["post_closure_phase"]["all-crime"] = cl_res
            scorecard_rows.append({
                "intervention_id": iid,
                "domain": reg_it["domain"],
                "treated_unit": tr_name,
                "series": "Police.uk monthly (per-day)",
                "phase": "post_closure",
                "offence": "all-crime",
                "method": "Convex-Hull SCM",
                "effective_period": spec["puk_closure_start"],
                "n_pre": cl_res["n_pre"],
                "n_post": cl_res["n_post"],
                "pre_rmspe_rel_pct": cl_res["pre_rmspe_rel_pct"],
                "rmspe_ratio": cl_res["rmspe_ratio"],
                "estimate": cl_res["average_post_pct_change"],
                "diagnostic_p": cl_res["in_space_placebo"]["p_value_rmspe_ratio"],
                "in_time_placebo_flag": bool(cl_res["in_time_placebo"] and cl_res["in_time_placebo"]["spurious_jump_flag"]),
                "lodo_sign_flip": cl_res["lodo"]["sign_flip"],
                # The opening-period control cannot be reused for the closure window.
                "neg_control_offence": None,
                "comparison_estimate": None,
                "spillover_pct": None,
                "verdict": cl_v,
                "verdict_reason": cl_vr,
            })

        # --- 4. Home Office 11.25-Year CSP Quarterly SCM ---
        q_pre_start_i = all_csp_q.index(spec["csp_pre_start"])
        q_ev_i = all_csp_q.index(spec["csp_event"])
        q_post_end_i = all_csp_q.index(spec["csp_post_end"])
        sub_qs = all_csp_q[q_pre_start_i : q_post_end_i + 1]
        q_pre_i = np.arange(0, q_ev_i - q_pre_start_i)
        q_post_i = np.arange(q_ev_i - q_pre_start_i, len(sub_qs))

        piv_neg_csp = get_csp_piv(spec["csp_neg"]).iloc[:, q_pre_start_i : q_post_end_i + 1]
        trn_c, dmn_c, didsn_c = select_comparable_donors(piv_neg_csp, tr_name, clean_csps, excl_csp, q_pre_i, q_post_i)
        neg_csp_res = run_full_scm_suite(trn_c, dmn_c, didsn_c, sub_qs, q_pre_i, q_post_i, backdate_steps=4)
        neg_csp_pct = neg_csp_res["average_post_pct_change"]
        neg_csp_p = neg_csp_res["in_space_placebo"]["p_value_rmspe_ratio"]
        site_out["home_office_csp_quarterly"][f"negative_control__{spec['csp_neg']}"] = neg_csp_res

        for off in spec["csp_targets"]:
            piv_c = get_csp_piv(off).iloc[:, q_pre_start_i : q_post_end_i + 1]
            tr_c, dm_c, dids_c = select_comparable_donors(piv_c, tr_name, clean_csps, excl_csp, q_pre_i, q_post_i)
            res_c = run_full_scm_suite(tr_c, dm_c, dids_c, sub_qs, q_pre_i, q_post_i, backdate_steps=4)
            v_c, vr_c = classify_scm_verdict(res_c, neg_csp_pct, neg_csp_p, artifact_flag=False)
            if spec["csp_artifact"]:
                vr_c = f"Pre-artifact CSP window (<=2023-12; FY25/26 Kent 44.5% unassigned excluded): {vr_c}"
            res_c["verdict"] = v_c
            res_c["verdict_reason"] = vr_c
            res_c["negative_control_offence"] = spec["csp_neg"]
            res_c["negative_control_pct"] = neg_csp_pct
            res_c["negative_control_p"] = neg_csp_p
            site_out["home_office_csp_quarterly"][off] = res_c

            if iid == "INT-2023-BIBBY-STOCKHOLM" and off == "All recorded crime (excl. fraud)":
                parity_scm_2 = {
                    "treated": tr_c, "donor_matrix": dm_c, "donor_ids": dids_c,
                    "pre_idx": q_pre_i, "post_idx": q_post_i,
                    "py_suite": res_c,
                    "py_fit": fit_synthetic_control(tr_c, dm_c, dids_c, q_pre_i, q_post_i),
                }

            scorecard_rows.append({
                "intervention_id": iid,
                "domain": reg_it["domain"],
                "treated_unit": tr_name,
                "series": "Home Office CSP quarterly (per-day)" + (" [pre-2024 pre-artifact]" if spec["csp_artifact"] else ""),
                "phase": "opening_active",
                "offence": off,
                "method": "Convex-Hull SCM",
                "effective_period": spec["csp_event"],
                "n_pre": res_c["n_pre"],
                "n_post": res_c["n_post"],
                "pre_rmspe_rel_pct": res_c["pre_rmspe_rel_pct"],
                "rmspe_ratio": res_c["rmspe_ratio"],
                "estimate": res_c["average_post_pct_change"],
                "diagnostic_p": res_c["in_space_placebo"]["p_value_rmspe_ratio"],
                "in_time_placebo_flag": bool(res_c["in_time_placebo"] and res_c["in_time_placebo"]["spurious_jump_flag"]),
                "lodo_sign_flip": res_c["lodo"]["sign_flip"],
                "neg_control_offence": spec["csp_neg"],
                "comparison_estimate": neg_csp_pct,
                "spillover_pct": None,
                "verdict": v_c,
                "verdict_reason": vr_c,
            })

        local_scm_results[iid] = site_out

    # =========================================================================
    # B. CALLAWAY & SANT'ANNA STAGGERED COHORT EVENT STUDY (INT-COHORT-LARGE-SITES)
    # =========================================================================
    coh_reg = reg_by_id["INT-COHORT-LARGE-SITES"]
    coh_excl_puk = set(coh_reg["excluded_spillover_units"])
    coh_excl_csp = expand_csp_exclusions(coh_reg["excluded_spillover_units"]) - all_treated_local

    # 1. Police.uk Monthly Staggered Cohort (log per-day rate * 100 -> approximate % ATT!)
    coh_schedule_m = {"Folkestone and Hythe": "2020-09", "Braintree": "2023-07", "Dorset": "2023-10"}
    coh_puk_donors = [d for d in clean_puk_districts if d not in coh_excl_puk and d not in coh_schedule_m]
    coh_puk_units = list(coh_schedule_m.keys()) + coh_puk_donors
    m_to_i = {m: i for i, m in enumerate(all_puk_m)}
    coh_g_m = np.array([float(m_to_i[coh_schedule_m[u]]) if u in coh_schedule_m else np.inf for u in coh_puk_units])

    staggered_results: dict[str, Any] = {
        "id": "INT-COHORT-LARGE-SITES",
        "title": coh_reg["title"],
        "cohort_schedule": coh_reg["cohort_schedule"],
        "excluded_spillover_count": len(coh_reg["excluded_spillover_units"]),
        "police_uk_monthly_log100": {},
        "home_office_csp_quarterly_log100": {},
    }
    parity_cs_case = None

    for cat in ("all-crime", "violent-crime", "public-order", "criminal-damage-arson", "vehicle-crime"):
        piv = get_puk_piv(cat)
        # Value = 100 * log(per_day_rate + 0.05) so ATT is directly interpretable as ~% change across heterogeneous district sizes!
        mat = np.full((len(coh_puk_units), len(all_puk_m)), np.nan)
        for idx_u, u in enumerate(coh_puk_units):
            if u in piv.index:
                arr = piv.loc[u].to_numpy(dtype=float)
                mat[idx_u] = np.where(np.isfinite(arr), 100.0 * np.log(arr + 0.05), np.nan)
        cs_never = staggered_event_study_cs(
            coh_puk_units, all_puk_m, mat, coh_g_m, control_group="never_treated", min_e=-12, max_e=12, boot_reps=399, ri_reps=399, seed=SEED
        )
        cs_nyt = staggered_event_study_cs(
            coh_puk_units, all_puk_m, mat, coh_g_m, control_group="not_yet_treated", min_e=-12, max_e=12, boot_reps=199, ri_reps=199, seed=SEED + 1
        )
        cs_never["not_yet_treated_overall_post"] = cs_nyt["overall_post"]
        ri_p = cs_never["overall_post"]["p_value_ri"]
        att = cs_never["overall_post"]["att"]
        pt_pass = cs_never["pretrend"]["pass"]
        if pt_pass is False:
            v_cs, vr_cs = "PREFIT_OR_ARTIFACT_WITHHELD", f"Pre-trend joint test failed (p={cs_never['pretrend']['joint_p_value']})"
        elif ri_p is not None and ri_p <= 0.10 and cs_never["overall_post"]["p_value_analytic"] is not None and cs_never["overall_post"]["p_value_analytic"] <= 0.10:
            v_cs = "INCREASE_SURVIVES_PLACEBO" if att > 0 else "DECREASE_SURVIVES_PLACEBO"
            vr_cs = f"Dynamic gap {att:+.2f} log-pts (permutation p={ri_p:.3f}, pre-trend p={cs_never['pretrend']['joint_p_value']:.3f})"
        else:
            v_cs = "NULL_OR_INCONCLUSIVE"
            vr_cs = f"Dynamic gap {att:+.2f} log-pts (permutation p={ri_p}, pre-trend p={cs_never['pretrend']['joint_p_value']})"
        cs_never["verdict"] = v_cs
        cs_never["verdict_reason"] = vr_cs
        staggered_results["police_uk_monthly_log100"][cat] = cs_never

        # Build JS parity payload on all-crime (compact: 3 treated + 30 never-treated donors over 2019-09..2024-10)
        if cat == "all-crime":
            sub_u_idx = list(range(min(33, len(coh_puk_units))))
            t_lo = m_to_i["2019-09"]
            t_hi = m_to_i["2024-10"]
            sub_times = all_puk_m[t_lo : t_hi + 1]
            sub_mat = mat[np.ix_(sub_u_idx, range(t_lo, t_hi + 1))]
            sub_g = np.array([float(m_to_i[coh_schedule_m[coh_puk_units[i]]] - t_lo) if coh_puk_units[i] in coh_schedule_m else np.inf for i in sub_u_idx])
            py_sub_cs = staggered_event_study_cs(
                [coh_puk_units[i] for i in sub_u_idx], sub_times, sub_mat, sub_g,
                control_group="never_treated", min_e=-6, max_e=6, boot_reps=0, ri_reps=0,
            )
            p_rows = []
            for ii, ui in enumerate(sub_u_idx):
                u_name = coh_puk_units[ui]
                coh_val = coh_schedule_m.get(u_name, None)
                for tt, tm in enumerate(sub_times):
                    val = sub_mat[ii, tt]
                    if np.isfinite(val):
                        p_rows.append({"unit": u_name, "time": tm, "value": float(val), "cohort": coh_val})
            parity_cs_case = {"panel_rows": p_rows, "min_e": -6, "max_e": 6, "py_res": py_sub_cs}

        if cat != "vehicle-crime":
            scorecard_rows.append({
                "intervention_id": "INT-COHORT-LARGE-SITES",
                "domain": coh_reg["domain"],
                "treated_unit": "3-Site Cohort (Folkestone/Braintree/Dorset)",
                "series": "Police.uk monthly (100*log per-day)",
                "phase": "staggered_event_time_e0_to_12",
                "offence": cat,
                "method": "Callaway-Sant'Anna DiD",
                "effective_period": "2020-09/2023-07/2023-10",
                "n_pre": 12,
                "n_post": 13,
                "pre_rmspe_rel_pct": None,
                "rmspe_ratio": None,
                "estimate": att,
                "diagnostic_p": ri_p,
                "in_time_placebo_flag": (pt_pass is False),
                "lodo_sign_flip": False,
                "neg_control_offence": "vehicle-crime",
                "comparison_estimate": None,
                "spillover_pct": None,
                "verdict": v_cs,
                "verdict_reason": vr_cs,
            })

    # Attach vehicle-crime neg control ATT to monthly cohort scorecards
    veh_att = staggered_results["police_uk_monthly_log100"]["vehicle-crime"]["overall_post"]["att"]
    for sr in scorecard_rows:
        if sr["intervention_id"] == "INT-COHORT-LARGE-SITES" and sr["series"].startswith("Police.uk"):
            sr["comparison_estimate"] = veh_att

    # 2. Home Office CSP Quarterly Staggered Cohort (pre-Kent-artifact window <= 2023-12 for Folkestone,
    #    plus full clean 2-site 2023 cohort Braintree + Dorset through 2026-06!)
    coh_q_sched = {"Braintree": "2023-09", "Dorset": "2023-12"}
    coh_csp_donors = [c for c in clean_csps if c not in coh_excl_csp and c not in coh_q_sched and c != "Folkestone and Hythe"]
    coh_csp_units = list(coh_q_sched.keys()) + coh_csp_donors
    q_to_i = {q: i for i, q in enumerate(all_csp_q)}
    coh_g_q = np.array([float(q_to_i[coh_q_sched[u]]) if u in coh_q_sched else np.inf for u in coh_csp_units])

    for off in ("All recorded crime (excl. fraud)", "Violence against the person", "Public order offences", "Vehicle offences"):
        piv = get_csp_piv(off)
        mat = np.full((len(coh_csp_units), len(all_csp_q)), np.nan)
        for idx_u, u in enumerate(coh_csp_units):
            if u in piv.index:
                arr = piv.loc[u].to_numpy(dtype=float)
                mat[idx_u] = np.where(np.isfinite(arr), 100.0 * np.log(arr + 0.05), np.nan)
        cs_q = staggered_event_study_cs(
            coh_csp_units, all_csp_q, mat, coh_g_q, control_group="never_treated", min_e=-8, max_e=8, boot_reps=399, ri_reps=399, seed=SEED + 2
        )
        cs_q["note"] = "Two-site 2023 CSP cohort (Braintree 2023-09, Dorset 2023-12); Folkestone (Kent) evaluated on Police.uk monthly panel due to Kent FY25/26 44.5% unassigned CSP artifact."
        staggered_results["home_office_csp_quarterly_log100"][off] = cs_q

    # =========================================================================
    # C. 10-TO-18 YEAR NATIONAL INTERRUPTED TIME SERIES (HARMONIC/FE + HAC + DiD)
    # =========================================================================
    # Build national clean 43-force territorial PFA quarterly totals (57 quarters 2012-06..2026-06)
    pfa_ew = df_pfa[df_pfa["territorial_scope"] == "territorial_ew"]
    pfa_nat = pfa_ew.groupby(["offence_category", "quarter_end"])["recorded"].sum().unstack("quarter_end").reindex(columns=all_pfa_q)

    # Build 18.25-year Home Office Knife Crime series (73 quarters 2008-06..2026-06, territorial_ew excluding non-NDQIS Glos/BTP?
    # Keep all 43 territorial forces total + explicit NDQIS April 2019 break indicator!)
    kn_all = df_knife[
        (df_knife["territorial_scope"] == "territorial_ew")
        & (df_knife["offence_description"] == "All selected knife or sharp instrument offences")
    ]
    kn_qs = sorted(kn_all["quarter_end"].unique().tolist())
    kn_nat = kn_all.groupby("quarter_end")["recorded"].sum().reindex(kn_qs).to_numpy(dtype=float)
    # Match PFA negative control (Bicycle theft / Vehicle offences) over overlapping 2012-06..2026-06 for DiD
    kn_2012_idx = kn_qs.index("2012-06")
    kn_2012_y = kn_nat[kn_2012_idx:]

    # Build clean constant-panel 9-year Police.uk monthly national totals (complete E&W forces — zero GMP/D&C dropout!)
    puk_f_clean = df_puk_f[df_puk_f["force_id"].isin(clean_puk_forces)]
    puk_nat_m = puk_f_clean.groupby(["category", "month"])["count"].sum().unstack("month").reindex(columns=all_puk_m)
    puk_nat_m_rate = puk_nat_m.div(puk_days, axis=1)

    national_its_results: dict[str, Any] = {}

    # 1. INT-2024-SDS40 (2024-09, Tranches Sep & Oct 2024)
    sds_neg_q = pfa_nat.loc["Rape"].to_numpy(dtype=float) + pfa_nat.loc["Homicide"].to_numpy(dtype=float)
    sds_out: dict[str, Any] = {"id": "INT-2024-SDS40", "title": reg_by_id["INT-2024-SDS40"]["title"], "pfa_quarterly_57q": {}, "police_uk_monthly_108m": {}}
    for off in ("Shoplifting", "All burglary", "Vehicle offences", "All robbery", "Violence with injury", "Theft from the person"):
        r_its = run_seasonal_its(all_pfa_q, pfa_nat.loc[off].to_numpy(dtype=float), sds_neg_q, event_period="2024-12", freq="Q")
        sds_out["pfa_quarterly_57q"][off] = r_its
        scorecard_rows.append({
            "intervention_id": "INT-2024-SDS40",
            "domain": "national_sentencing_legislative",
            "treated_unit": "England & Wales (43 forces)",
            "series": "Home Office PFA quarterly (57q 2012-2026)",
            "phase": "post_tranche_1_2",
            "offence": off,
            "method": "Seasonal ITS + HAC + Neg-Control DiD",
            "effective_period": "2024-12",
            "n_pre": r_its["n_pre"],
            "n_post": r_its["n_post"],
            "pre_rmspe_rel_pct": None,
            "rmspe_ratio": None,
            "estimate": r_its["level_shift_pct"],
            "diagnostic_p": r_its["level_p_value_hac"],
            "in_time_placebo_flag": bool(r_its["pre_placebo_p_value"] is not None and r_its["pre_placebo_p_value"] < 0.05),
            "lodo_sign_flip": False,
            "neg_control_offence": "Homicide+Rape",
            "comparison_estimate": r_its["did_vs_negative_control"]["did_level_shift_pct"],
            "spillover_pct": None,
            "verdict": r_its["verdict"],
            "verdict_reason": r_its["verdict_reason"],
        })
    # Monthly Police.uk constant complete-force panel for SDS40 (2024-09 exact month!)
    for cat in ("shoplifting", "burglary", "vehicle-crime", "robbery"):
        r_m = run_seasonal_its(all_puk_m, puk_nat_m_rate.loc[cat].to_numpy(dtype=float), puk_nat_m_rate.loc["bicycle-theft"].to_numpy(dtype=float), event_period="2024-09", freq="M")
        sds_out["police_uk_monthly_108m"][cat] = r_m
    national_its_results["INT-2024-SDS40"] = sds_out

    # 2. INT-2024-ZOMBIE-KNIFE (2024-09-24 — 18.25-Year Knife Crime Series + NDQIS Break!)
    zk_out: dict[str, Any] = {"id": "INT-2024-ZOMBIE-KNIFE", "title": reg_by_id["INT-2024-ZOMBIE-KNIFE"]["title"], "knife_18yr_73q": {}, "pfa_quarterly_57q": {}}
    zk_neg_bike = pfa_nat.loc["Bicycle theft"].to_numpy(dtype=float)
    # Full 73-quarter 18.25-year knife crime ITS with April 2019 NDQIS structural break!
    kn_its_73 = run_seasonal_its(kn_qs, kn_nat, None, event_period="2024-12", freq="Q", ndqis_break_period="2019-06")
    # 57-quarter (2012-2026) knife crime ITS + DiD vs Bicycle theft negative control
    kn_its_57 = run_seasonal_its(all_pfa_q, kn_2012_y, zk_neg_bike, event_period="2024-12", freq="Q", ndqis_break_period="2019-06")
    zk_out["knife_18yr_73q"]["All selected knife or sharp instrument offences (73q)"] = kn_its_73
    zk_out["knife_18yr_73q"]["All selected knife or sharp instrument offences (57q w/ DiD)"] = kn_its_57
    scorecard_rows.append({
        "intervention_id": "INT-2024-ZOMBIE-KNIFE",
        "domain": "national_sentencing_legislative",
        "treated_unit": "England & Wales (43 forces)",
        "series": "Home Office knife quarterly (57q 2012-2026, NDQIS indicator)",
        "phase": "post_ban",
        "offence": "All selected knife or sharp instrument offences",
        "method": "14-year seasonal ITS + NDQIS indicator + HAC + control contrast",
        "effective_period": "2024-12",
        "n_pre": kn_its_57["n_pre"],
        "n_post": kn_its_57["n_post"],
        "pre_rmspe_rel_pct": None,
        "rmspe_ratio": None,
        "estimate": kn_its_57["level_shift_pct"],
        "diagnostic_p": kn_its_57["level_p_value_hac"],
        "in_time_placebo_flag": bool(kn_its_57["pre_placebo_p_value"] is not None and kn_its_57["pre_placebo_p_value"] < 0.05),
        "lodo_sign_flip": False,
        "neg_control_offence": "Bicycle theft",
        "comparison_estimate": kn_its_57["did_vs_negative_control"]["did_level_shift_pct"],
        "spillover_pct": None,
        "verdict": kn_its_57["verdict"],
        "verdict_reason": kn_its_57["verdict_reason"],
    })
    for off in ("Possession of weapons offences", "Violence with injury", "All robbery"):
        r_its = run_seasonal_its(all_pfa_q, pfa_nat.loc[off].to_numpy(dtype=float), zk_neg_bike, event_period="2024-12", freq="Q")
        zk_out["pfa_quarterly_57q"][off] = r_its
        scorecard_rows.append({
            "intervention_id": "INT-2024-ZOMBIE-KNIFE",
            "domain": "national_sentencing_legislative",
            "treated_unit": "England & Wales (43 forces)",
            "series": "Home Office PFA quarterly (57q 2012-2026)",
            "phase": "post_ban",
            "offence": off,
            "method": "Seasonal ITS + HAC + Neg-Control DiD",
            "effective_period": "2024-12",
            "n_pre": r_its["n_pre"],
            "n_post": r_its["n_post"],
            "pre_rmspe_rel_pct": None,
            "rmspe_ratio": None,
            "estimate": r_its["level_shift_pct"],
            "diagnostic_p": r_its["level_p_value_hac"],
            "in_time_placebo_flag": bool(r_its["pre_placebo_p_value"] is not None and r_its["pre_placebo_p_value"] < 0.05),
            "lodo_sign_flip": False,
            "neg_control_offence": "Bicycle theft",
            "comparison_estimate": r_its["did_vs_negative_control"]["did_level_shift_pct"],
            "spillover_pct": None,
            "verdict": r_its["verdict"],
            "verdict_reason": r_its["verdict_reason"],
        })
    national_its_results["INT-2024-ZOMBIE-KNIFE"] = zk_out

    # 3. INT-2023-RETAIL-PEGASUS (2023-10-23; HOCR business-robbery break 2025-06 controlled!)
    peg_neg = pfa_nat.loc["Residential burglary (incl. legacy domestic)"].to_numpy(dtype=float)
    peg_out: dict[str, Any] = {"id": "INT-2023-RETAIL-PEGASUS", "title": reg_by_id["INT-2023-RETAIL-PEGASUS"]["title"], "pfa_quarterly_57q": {}, "police_uk_monthly_108m": {}}
    for off, hocr_b in [("Shoplifting", None), ("Robbery of business property", "2025-06")]:
        r_its = run_seasonal_its(all_pfa_q, pfa_nat.loc[off].to_numpy(dtype=float), peg_neg, event_period="2023-12", freq="Q", hocr_break_period=hocr_b)
        peg_out["pfa_quarterly_57q"][off] = r_its
        scorecard_rows.append({
            "intervention_id": "INT-2023-RETAIL-PEGASUS",
            "domain": "national_sentencing_legislative",
            "treated_unit": "England & Wales (43 forces)",
            "series": "Home Office PFA quarterly (57q 2012-2026)",
            "phase": "post_pegasus",
            "offence": off,
            "method": "Seasonal ITS + HAC + Neg-Control DiD",
            "effective_period": "2023-12",
            "n_pre": r_its["n_pre"],
            "n_post": r_its["n_post"],
            "pre_rmspe_rel_pct": None,
            "rmspe_ratio": None,
            "estimate": r_its["level_shift_pct"],
            "diagnostic_p": r_its["level_p_value_hac"],
            "in_time_placebo_flag": bool(r_its["pre_placebo_p_value"] is not None and r_its["pre_placebo_p_value"] < 0.05),
            "lodo_sign_flip": False,
            "neg_control_offence": "Residential burglary",
            "comparison_estimate": r_its["did_vs_negative_control"]["did_level_shift_pct"],
            "spillover_pct": None,
            "verdict": r_its["verdict"],
            "verdict_reason": r_its["verdict_reason"] + " [NOTE: reporting-propensity confounder]",
        })
    peg_out["police_uk_monthly_108m"]["shoplifting"] = run_seasonal_its(
        all_puk_m, puk_nat_m_rate.loc["shoplifting"].to_numpy(dtype=float), puk_nat_m_rate.loc["burglary"].to_numpy(dtype=float), event_period="2023-10", freq="M"
    )
    national_its_results["INT-2023-RETAIL-PEGASUS"] = peg_out

    # 4. INT-2022-PCSC-ACT (2022-06-28)
    pcsc_out: dict[str, Any] = {"id": "INT-2022-PCSC-ACT", "title": reg_by_id["INT-2022-PCSC-ACT"]["title"], "pfa_quarterly_57q": {}}
    for off in ("Public order offences", "Violence without injury", "Criminal damage and arson"):
        r_its = run_seasonal_its(all_pfa_q, pfa_nat.loc[off].to_numpy(dtype=float), zk_neg_bike, event_period="2022-09", freq="Q")
        pcsc_out["pfa_quarterly_57q"][off] = r_its
        scorecard_rows.append({
            "intervention_id": "INT-2022-PCSC-ACT",
            "domain": "national_sentencing_legislative",
            "treated_unit": "England & Wales (43 forces)",
            "series": "Home Office PFA quarterly (57q 2012-2026)",
            "phase": "post_commencement",
            "offence": off,
            "method": "Seasonal ITS + HAC + Neg-Control DiD",
            "effective_period": "2022-09",
            "n_pre": r_its["n_pre"],
            "n_post": r_its["n_post"],
            "pre_rmspe_rel_pct": None,
            "rmspe_ratio": None,
            "estimate": r_its["level_shift_pct"],
            "diagnostic_p": r_its["level_p_value_hac"],
            "in_time_placebo_flag": bool(r_its["pre_placebo_p_value"] is not None and r_its["pre_placebo_p_value"] < 0.05),
            "lodo_sign_flip": False,
            "neg_control_offence": "Bicycle theft",
            "comparison_estimate": r_its["did_vs_negative_control"]["did_level_shift_pct"],
            "spillover_pct": None,
            "verdict": r_its["verdict"],
            "verdict_reason": r_its["verdict_reason"],
        })
    national_its_results["INT-2022-PCSC-ACT"] = pcsc_out

    # 5. INT-2025-MACHINIZE (Wave 1 2025-03, Wave 2 2025-10, Wave 3 2026-10)
    mach_out: dict[str, Any] = {"id": "INT-2025-MACHINIZE", "title": reg_by_id["INT-2025-MACHINIZE"]["title"], "pfa_quarterly_57q": {}, "police_uk_monthly_108m": {}}
    for off in ("Trafficking of drugs", "Possession of drugs", "Miscellaneous crimes against society"):
        r_its = run_seasonal_its(all_pfa_q, pfa_nat.loc[off].to_numpy(dtype=float), zk_neg_bike, event_period="2025-03", freq="Q")
        mach_out["pfa_quarterly_57q"][off] = r_its
        scorecard_rows.append({
            "intervention_id": "INT-2025-MACHINIZE",
            "domain": "local_regional_enforcement",
            "treated_unit": "England & Wales (43 forces)",
            "series": "Home Office PFA quarterly (57q 2012-2026)",
            "phase": "post_wave1",
            "offence": off,
            "method": "Seasonal ITS + HAC + Neg-Control DiD",
            "effective_period": "2025-03",
            "n_pre": r_its["n_pre"],
            "n_post": r_its["n_post"],
            "pre_rmspe_rel_pct": None,
            "rmspe_ratio": None,
            "estimate": r_its["level_shift_pct"],
            "diagnostic_p": r_its["level_p_value_hac"],
            "in_time_placebo_flag": bool(r_its["pre_placebo_p_value"] is not None and r_its["pre_placebo_p_value"] < 0.05),
            "lodo_sign_flip": False,
            "neg_control_offence": "Bicycle theft",
            "comparison_estimate": r_its["did_vs_negative_control"]["did_level_shift_pct"],
            "spillover_pct": None,
            "verdict": r_its["verdict"],
            "verdict_reason": r_its["verdict_reason"] + " [NOTE: targeted-raid selection bias]",
        })
    mach_out["police_uk_monthly_108m"]["drugs"] = run_seasonal_its(
        all_puk_m, puk_nat_m_rate.loc["drugs"].to_numpy(dtype=float), puk_nat_m_rate.loc["bicycle-theft"].to_numpy(dtype=float), event_period="2025-03", freq="M"
    )
    national_its_results["INT-2025-MACHINIZE"] = mach_out

    # Also compute clean post-2019 modern-era ITS sensitivity (2019-06..2026-06, 29q, post-NDQIS & post-2014-2018 HOCR ramp)
    i19 = all_pfa_q.index("2019-06")
    qs19 = all_pfa_q[i19:]
    kn19 = kn_nat[kn_qs.index("2019-06"):]
    bike19 = pfa_nat.loc["Bicycle theft"].to_numpy(dtype=float)[i19:]
    res_b19 = pfa_nat.loc["Residential burglary (incl. legacy domestic)"].to_numpy(dtype=float)[i19:]
    sds_neg19 = sds_neg_q[i19:]

    modern_era_sensitivity: dict[str, Any] = {
        "window": "2019-06..2026-06 (29 quarters, post-NDQIS & post-2014-2018 HOCR compliance ramp)",
        "INT-2024-SDS40": {
            off: run_seasonal_its(qs19, pfa_nat.loc[off].to_numpy(dtype=float)[i19:], sds_neg19, event_period="2024-12", freq="Q")
            for off in ("Shoplifting", "All burglary", "Vehicle offences", "Theft from the person")
        },
        "INT-2024-ZOMBIE-KNIFE": {
            "All selected knife or sharp instrument offences": run_seasonal_its(qs19, kn19, bike19, event_period="2024-12", freq="Q"),
            "Possession of weapons offences": run_seasonal_its(qs19, pfa_nat.loc["Possession of weapons offences"].to_numpy(dtype=float)[i19:], bike19, event_period="2024-12", freq="Q"),
            "Violence with injury": run_seasonal_its(qs19, pfa_nat.loc["Violence with injury"].to_numpy(dtype=float)[i19:], bike19, event_period="2024-12", freq="Q"),
        },
        "INT-2023-RETAIL-PEGASUS": {
            "Shoplifting": run_seasonal_its(qs19, pfa_nat.loc["Shoplifting"].to_numpy(dtype=float)[i19:], res_b19, event_period="2023-12", freq="Q"),
            "Robbery of business property": run_seasonal_its(qs19, pfa_nat.loc["Robbery of business property"].to_numpy(dtype=float)[i19:], res_b19, event_period="2023-12", freq="Q", hocr_break_period="2025-06"),
        },
        "INT-2025-MACHINIZE": {
            "Trafficking of drugs": run_seasonal_its(qs19, pfa_nat.loc["Trafficking of drugs"].to_numpy(dtype=float)[i19:], bike19, event_period="2025-03", freq="Q"),
            "Possession of drugs": run_seasonal_its(qs19, pfa_nat.loc["Possession of drugs"].to_numpy(dtype=float)[i19:], bike19, event_period="2025-03", freq="Q"),
        },
    }
    national_its_results["modern_era_2019_2026_sensitivity"] = modern_era_sensitivity

    # =========================================================================
    # D. CROSS-LANGUAGE PARITY AUDIT (PYTHON <-> NODE site/synthetic_control.js)
    # =========================================================================
    parity_audit = run_python_js_parity_audit(parity_scm_1, parity_scm_2, parity_cs_case)
    assert parity_audit["all_pass"], f"Python <-> JS parity FAILED: {parity_audit}"

    # =========================================================================
    # E. EXPORT SCORECARDS CSV & STRUCTURED JSON
    # =========================================================================
    # Values across designs are intentionally in different units. Label each
    # row at export so a log-point ATT is never mistaken for a percentage.
    for row in scorecard_rows:
        if row["method"] == "Convex-Hull SCM":
            metric, unit = "post_gap_vs_synthetic", "percent"
            diagnostic, comparison = "placebo_rmspe_ratio", "control_post_gap_vs_synthetic"
        elif row["intervention_id"] == "INT-COHORT-LARGE-SITES":
            metric, unit = "mean_group_time_gap", "log_points"
            diagnostic, comparison = "cohort_permutation", "control_mean_group_time_gap"
        else:
            metric, unit = "interrupted_series_level_shift", "percent"
            diagnostic, comparison = "newey_west_level", "target_vs_control_level_shift"
        has_control = row["comparison_estimate"] is not None
        row.update(estimate_metric=metric, estimate_unit=unit, diagnostic_test=diagnostic,
                   comparison_metric=comparison if has_control else None,
                   comparison_unit=unit if has_control else None)
    csv_path = RESULTS_DIR / "intervention_scorecards.csv"
    csv_fields = list(scorecard_rows[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8") as f_csv:
        w = csv.DictWriter(f_csv, fieldnames=csv_fields)
        w.writeheader()
        w.writerows(scorecard_rows)

    verdict_counts: dict[str, int] = defaultdict(int)
    for r in scorecard_rows:
        verdict_counts[r["verdict"]] += 1

    elapsed = round(time.perf_counter() - t0, 3)

    payload = {
        "schema_version": "0.3.0",
        "metadata": {
            "title": "UK Crime & Justice Open Observatory (v0.3.0) — Exploratory Intervention Comparisons Results",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "deterministic_seed": SEED,
            "runtime_seconds": elapsed,
            "n_interventions_evaluated_public": 9,
            "n_offline_partner_only_protocols": 1,
            "n_scorecard_specifications": len(scorecard_rows),
            "verdict_summary": dict(verdict_counts),
            "interpretation": (
                "Retrospective, unadjusted screens across multiple outcomes and windows. "
                "A screen cannot establish causation or rule out a change. The 48 exported rows "
                "are a selection of specifications. See the register and methods for coverage."
            ),
            "data_hygiene_gates": {
                "clean_puk_forces_108m": len(clean_puk_forces),
                "clean_puk_districts_108m": len(clean_puk_districts),
                "clean_csp_districts_45q": len(clean_csps),
                "excluded_flagged_csp_forces": sorted(flagged_csp_forces),
                "excluded_partial_puk_forces": sorted(partial_puk_forces),
                "kent_unassigned_csp_share_fy25_26_pct": 44.47,
            },
            "scientific_neutrality_guardrail": (
                "All evaluations test increases, decreases, and null outcomes symmetrically using strictly aggregate "
                "official area-level series. Area-level counts never establish individual causation or attribute crime "
                "to site residents, nationalities, or demographic groups. Prolific-offender custody-interval analysis "
                "is strictly excluded from public infrastructure (INT-OFFLINE-CUSTODY, UK GDPR Art. 10)."
            ),
        },
        "python_js_parity_audit": parity_audit,
        "local_site_synthetic_controls": local_scm_results,
        "staggered_cohort_event_study": staggered_results,
        "national_interrupted_time_series": national_its_results,
        "offline_protocol_pointer": {
            "id": "INT-OFFLINE-CUSTODY",
            "public_data_eligible": False,
            "cli_command": "node stats/compare_areas.cjs --month YYYY-MM --checked-areas --synthetic-control study.csv donor1.csv donor2.csv donor3.csv",
            "protocol_doc": "docs/CUSTODY_PROTOCOL_OFFLINE.md",
        },
    }

    json_path = RESULTS_DIR / "causal_intervention_results.json"
    json_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_path.write_bytes(json_bytes)
    sha = hashlib.sha256(json_bytes).hexdigest()

    print(f"=== UK Crime Observatory v0.3.0 — Causal Intervention Engine Complete ===")
    print(f"Runtime: {elapsed:.3f}s | Specs evaluated: {len(scorecard_rows)} | Verdicts: {dict(verdict_counts)}")
    print(f"Python <-> JS Parity: PASS={parity_audit['all_pass']} | overall_max_abs_diff={parity_audit['overall_max_abs_diff']}")
    print(f"  SCM1 (Wethersfield monthly): max_diff={parity_audit['scm_case_1_wethersfield_monthly']['max_abs_diff']}")
    print(f"  SCM2 (Bibby Stockholm CSP):  max_diff={parity_audit['scm_case_2_bibby_stockholm_csp']['max_abs_diff']}")
    print(f"  CS Staggered (3-site cohort): max_diff={parity_audit['callaway_santanna_cohort_monthly']['max_abs_diff']}")
    print(f"Outputs: {json_path} ({len(json_bytes)/1024:.1f} KB, sha256={sha[:16]}...), {csv_path} ({len(scorecard_rows)} rows)")
    print("\n=== SUMMARY SCORECARD (HEADLINE SPECS) ===")
    for r in scorecard_rows:
        if r["offence"] in ("all-crime", "All recorded crime (excl. fraud)", "All selected knife or sharp instrument offences", "Shoplifting", "Possession of weapons offences", "Trafficking of drugs", "Public order offences"):
            print(
                f"  {r['intervention_id']:24s} | {r['phase']:16s} | {r['offence']:46s} | "
                f"estimate={str(r['estimate']):>7s} {r['estimate_unit']} | p={str(r['diagnostic_p']):>6s} | {r['verdict']}"
            )


if __name__ == "__main__":
    main()
