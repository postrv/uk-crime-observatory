#!/usr/bin/env python3
"""England and Wales territorial police outcome comparisons.

Twenty-eight overlapping non-fraud offence groups, four outcomes and three annual
windows. Fit separate logistic random-intercept models with a leave-one-force-out
offset from code-by-quarter counts. Sparse series are shown descriptively.
Numerical quadrature gives approximate marginal intervals conditional on those
offsets. MCMC spot-checks assess numerical agreement, not predictive validity.

Keep the earlier model output anchored by the prediction register untouched.
New outputs go to all_crime_revised.json and all_crime_scorecards_ye_jun2026.csv.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.polynomial.hermite import hermgauss
from scipy import optimize, special, stats

SEED = 20261227
BASE_DIR = Path(__file__).resolve().parent.parent
ALL_CRIME_DIR = BASE_DIR / "data" / "all_crime_outcomes"
PILOT_DIR = BASE_DIR / "data" / "home_office_outcomes"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

PRIMARY_PERIODS = ("June 2026", "March 2026", "June 2025")
PERIOD_QUARTERS: dict[str, list[str]] = {
    "March 2025": ["2024-06", "2024-09", "2024-12", "2025-03"],
    "June 2025": ["2024-09", "2024-12", "2025-03", "2025-06"],
    "March 2026": ["2025-06", "2025-09", "2025-12", "2026-03"],
    "June 2026": ["2025-09", "2025-12", "2026-03", "2026-06"],
}
ALL_QUARTERS = [
    "2024-06", "2024-09", "2024-12", "2025-03", "2025-06",
    "2025-09", "2025-12", "2026-03", "2026-06",
]

# 4 primary modelled outcome dimensions mapped to CSV columns & direction of "worse"
OUTCOME_SPECS: dict[str, dict[str, Any]] = {
    "charge": {
        "obs_col": "charge",
        "exp_col": "expected_charge",
        "cl_col": "closures_charge",
        "label": "Charge or Summons (Outcome 1)",
        "higher_is_worse": False,
    },
    "no_suspect": {
        "obs_col": "no_suspect",
        "exp_col": "expected_no_suspect",
        "cl_col": "closures_no_suspect",
        "label": "Investigation Complete — No Suspect Identified (Outcome 18)",
        "higher_is_worse": True,
    },
    "victim_attrition": {
        "obs_col": "evidential_victim_nosupport",
        "exp_col": "expected_victim_nosupport",
        "cl_col": "closures_victim_nosupport",
        "label": "Evidential Difficulties: Victim Does Not Support Action (Outcomes 14 & 16)",
        "higher_is_worse": True,
    },
    "evidential_suspect_id": {
        "obs_col": "evidential_suspect_id",
        "exp_col": "expected_suspect_id",
        "cl_col": "closures_suspect_id",
        "label": "Evidential Difficulties: Suspect Identified, Victim Supports Action (Outcome 15)",
        "higher_is_worse": True,
    },
}
OUTCOME_KEYS = list(OUTCOME_SPECS.keys())

SEVEN_BUCKETS = [
    "charge",
    "oocd",
    "evidential_victim_nosupport",
    "evidential_suspect_id",
    "no_suspect",
    "other_outcomes",
    "pending",
]

GH_NODES, GH_WEIGHTS = hermgauss(15)
GH_Z = np.sqrt(2.0) * GH_NODES
GH_LOG_W_PLUS_Z2 = np.log(GH_WEIGHTS) + GH_NODES ** 2
LOG_SQRT_2 = 0.5 * math.log(2.0)
LOG_2PI = math.log(2.0 * math.pi)


def _logit(p: np.ndarray) -> np.ndarray:
    pc = np.clip(p, 1e-6, 1.0 - 1e-6)
    return np.log(pc / (1.0 - pc))


def _r4(val: float | None) -> float | None:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    return round(float(val), 4)


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    pvals = np.asarray(pvals, dtype=float)
    if pvals.ndim != 1 or np.any(~np.isfinite(pvals) | (pvals < 0) | (pvals > 1)):
        raise ValueError("Require a finite vector of p-values in [0,1]")
    m = len(pvals)
    if m == 0:
        return np.array([])
    order = np.argsort(pvals)
    ranked = pvals[order]
    q_ranked = ranked * m / np.arange(1, m + 1)
    q_ranked = np.clip(np.minimum.accumulate(q_ranked[::-1])[::-1], 0.0, 1.0)
    q = np.empty(m, dtype=float)
    q[order] = q_ranked
    return q


def prepare_screen(y, n, expected):
    """Avoid zero offsets and normal-tail tests on sparse expected counts."""
    y, n, expected = (np.asarray(v, dtype=float) for v in (y, n, expected))
    if (y.ndim != 1 or y.shape != n.shape or n.shape != expected.shape
            or not np.isfinite([y, n, expected]).all()
            or np.any((n <= 0) | (y < 0) | (y > n) | (expected < 0) | (expected > n))):
        raise ValueError("Invalid counts or expected events")
    fitted = min(y.sum(), (n - y).sum()) >= 5
    estimable = fitted & (expected > 0) & (expected < n)
    testable = estimable & (expected >= 5) & (n - expected >= 5)
    return estimable, testable


_GL_X, _GL_W = np.polynomial.legendre.leggauss(48)


def predictive_p(y, n, p0, tau):
    """Two-sided binomial tail under a fitted logistic-normal random effect.

    Integrate P(Y >= y) and P(Y <= y) separately, avoiding subtraction near 1.
    The transition in each tail can be very sharp at large exposures. Split
    the quadrature around the observed log odds and its approximate width.
    Conditional on fixed offsets and a plug-in estimate of between-force SD.
    """
    y, n, p0 = (np.asarray(x, dtype=float) for x in (y, n, p0))
    if tau == 0:
        return np.minimum(1., 2 * np.minimum(
            stats.binom.cdf(y, n, p0), stats.binom.sf(y - 1, n, p0)))
    eta0 = special.logit(p0)
    centre = (np.log((y + .5) / (n - y + .5)) - eta0) / tau
    spread = np.sqrt(1 / (y + .5) + 1 / (n - y + .5)) / tau
    edges = np.clip(np.array([np.full_like(y, -12.), centre - 9 * spread,
                              centre, centre + 9 * spread, np.full_like(y, 12.)]), -12., 12.)
    half = (np.diff(edges, axis=0) / 2)[:, :, None]
    z = edges[:-1, :, None] + half * (1 + _GL_X)
    weights = _GL_W * half * np.exp(-.5 * (z**2 + LOG_2PI))
    eta = eta0[None, :, None] + tau*z
    a, b = y[None, :, None], (n - y)[None, :, None]
    upper = special.betainc(np.maximum(a, 1), b + 1, special.expit(eta))
    lower = special.betainc(np.maximum(b, 1), a + 1, special.expit(-eta))
    up = np.where(y == 0, 1., np.sum(weights * upper, axis=(0,2)))
    lo = np.where(y == n, 1., np.sum(weights * lower, axis=(0,2)))
    return np.minimum(1., 2 * np.minimum(lo, up))


def adjust_screen(period_blocks):
    """One BY family per annual period, pooling all forces, metrics and groups.

    Composite groups and competing outcomes induce dependence. This conservative
    adjustment still relies on approximate model-based p-values. It is a screen,
    not a guarantee that the working distribution or fixed offsets are correct.
    """
    rows = [r for group in period_blocks.values() for block in group.values()
            for r in block["forces"].values() if r["p_od"] is not None]
    if rows:
        adjusted = stats.false_discovery_control([r["p_od"] for r in rows], method="by")
        for r, q in zip(rows, adjusted):
            r["fdr_q_family"] = float(q)
            r["family_flag"] = bool(q < 0.05)
    return len(rows)


def _aghq_log_post_grid_vec(
    mu_vec: np.ndarray,
    lt_vec: np.ndarray,
    y: np.ndarray,
    n: np.ndarray,
    eta0: np.ndarray,
) -> np.ndarray:
    """
    Fully vectorized 15-point Adaptive Gauss-Hermite Quadrature over M hyperparameter
    pairs (mu_vec, lt_vec) simultaneously across all J forces!
      mu_vec, lt_vec: shape (M,)
      y, n, eta0:     shape (J,)
    Returns log marginal posterior shape (M,).
    """
    tau = np.exp(lt_vec)  # (M,)
    inv_tau2 = 1.0 / (tau * tau)  # (M,)
    base = eta0[None, :] + mu_vec[:, None]  # (M, J)
    y_b = y[None, :]
    n_b = n[None, :]
    it2_b = inv_tau2[:, None]

    # 7 vectorized Newton-Raphson iterations for exact Laplace modes across (M, J)
    d = np.zeros_like(base)
    for _ in range(7):
        p = special.expit(base + d)
        g = y_b - n_b * p - d * it2_b
        h = n_b * p * (1.0 - p) + it2_b
        d = d + np.clip(g / h, -2.0, 2.0)

    p = special.expit(base + d)
    s_hat = 1.0 / np.sqrt(n_b * p * (1.0 - p) + it2_b)  # (M, J)

    # Adaptive GH nodes: (M, J, 15)
    delta = d[:, :, None] + s_hat[:, :, None] * GH_Z[None, None, :]
    eta = base[:, :, None] + delta
    log_g = (
        y_b[:, :, None] * eta
        - n_b[:, :, None] * np.logaddexp(0.0, eta)
        - 0.5 * (delta / tau[:, None, None]) ** 2
        - 0.5 * LOG_2PI
        - lt_vec[:, None, None]
    )
    log_marg_mj = LOG_SQRT_2 + np.log(s_hat) + special.logsumexp(log_g + GH_LOG_W_PLUS_Z2[None, None, :], axis=2)
    log_prior = -0.5 * (mu_vec / 1.0) ** 2 - 0.5 * (tau / 0.5) ** 2 + lt_vec
    return np.sum(log_marg_mj, axis=1) + log_prior


def fit_hierarchical_logit_normal_fast(
    y: np.ndarray,
    n: np.ndarray,
    p0: np.ndarray,
    screen_mask: np.ndarray,
) -> dict[str, Any]:
    """
    Fast vectorized Hierarchical Bayes Logit-Normal model via 15-point AGHQ
    on an 11x11 hyperparameter grid with conditional density integration.
    """
    y = np.asarray(y, dtype=float)
    n = np.asarray(n, dtype=float)
    p0_c = np.clip(np.asarray(p0, dtype=float), 1e-6, 1.0 - 1e-6)
    eta0 = _logit(p0_c)
    J = len(y)

    # 1. Approximate MAP via BFGS calling vectorized 1-element AGHQ
    def neg_obj(th: np.ndarray) -> float:
        lt_c = float(np.clip(th[1], math.log(0.005), math.log(3.0)))
        return -float(_aghq_log_post_grid_vec(np.array([th[0]]), np.array([lt_c]), y, n, eta0)[0])

    res = optimize.minimize(neg_obj, x0=np.array([0.0, math.log(0.28)]), method="BFGS")
    mu_hat = float(np.clip(res.x[0], -3.0, 3.0))
    lt_hat = float(np.clip(res.x[1], math.log(0.01), math.log(2.5)))
    tau_hat = math.exp(lt_hat)

    # 5-point stencil in ONE vectorized call for exact diagonal Hessian SEs
    em, et = 2e-3, 2e-3
    pts_m = np.array([mu_hat, mu_hat + em, mu_hat - em, mu_hat, mu_hat])
    pts_t = np.array([lt_hat, lt_hat, lt_hat, lt_hat + et, lt_hat - et])
    vals = _aghq_log_post_grid_vec(pts_m, pts_t, y, n, eta0)
    h_mm = max(-(vals[1] - 2.0 * vals[0] + vals[2]) / (em * em), 1.0)
    h_tt = max(-(vals[3] - 2.0 * vals[0] + vals[4]) / (et * et), 1.0)
    se_mu = min(max(1.0 / math.sqrt(h_mm), 0.015), 0.5)
    se_lt = min(max(1.0 / math.sqrt(h_tt), 0.04), 0.6)

    # 2. Evaluate full 11x11 = 121-point 2D hyperparameter posterior in ONE vectorized call!
    mu_grid = np.linspace(mu_hat - 4.0 * se_mu, mu_hat + 4.0 * se_mu, 11)
    lt_grid = np.linspace(
        max(math.log(0.005), lt_hat - 4.0 * se_lt),
        min(math.log(3.0), lt_hat + 4.0 * se_lt),
        11,
    )
    mm, tt = np.meshgrid(mu_grid, lt_grid, indexing="ij")
    mu_flat = mm.ravel()
    lt_flat = tt.ravel()
    log_post_flat = _aghq_log_post_grid_vec(mu_flat, lt_flat, y, n, eta0)
    post_w = np.exp(log_post_flat - special.logsumexp(log_post_flat))

    # Approximate hyperparameter marginal posterior summaries directly from 2D grid weights
    tau_flat = np.exp(lt_flat)
    mu_post_mean = float(np.sum(post_w * mu_flat))
    tau_post_mean = float(np.sum(post_w * tau_flat))

    def _weighted_quantile(vals: np.ndarray, weights: np.ndarray, q: float) -> float:
        # Combine tied grid coordinates before CDF interpolation. The quantile
        # must not depend on sort order or duplicated coordinates.
        uniq, idx = np.unique(vals, return_inverse=True)
        mass = np.bincount(idx, weights=weights)
        return float(np.interp(q, np.cumsum(mass) - 0.5 * mass, uniq))

    mu_ci95 = [_weighted_quantile(mu_flat, post_w, 0.025), _weighted_quantile(mu_flat, post_w, 0.975)]
    tau_ci95 = [_weighted_quantile(tau_flat, post_w, 0.025), _weighted_quantile(tau_flat, post_w, 0.975)]

    # Remove negligible nodes and report truncation mass.
    active = post_w > 1e-5
    w_act = post_w[active]
    w_act = w_act / np.sum(w_act)
    mu_act = mu_flat[active]       # (A,)
    tau_act = tau_flat[active]     # (A,)
    inv_2t2_act = 0.5 / (tau_act * tau_act)  # (A,)

    # 3. Deterministic numerical marginalization over theta_j = mu + delta_j
    base_map = eta0 + mu_hat
    inv_t2 = 1.0 / (tau_hat * tau_hat)
    d_modes = np.zeros(J)
    for _ in range(8):
        p_m = special.expit(base_map + d_modes)
        d_modes += np.clip((y - n * p_m - d_modes * inv_t2) / (n * p_m * (1.0 - p_m) + inv_t2), -2.0, 2.0)
    p_m = special.expit(base_map + d_modes)
    sd_modes = 1.0 / np.sqrt(n * p_m * (1.0 - p_m) + inv_t2)
    theta_modes = mu_hat + d_modes

    # A fixed minimum width in logit space makes the grid coarser than the
    # entire posterior SD for several very large forces. Scale to each force.
    G = 129
    half_w = 8.0 * sd_modes + np.minimum(3.5 * se_mu, 3.0 * sd_modes)
    lin = np.linspace(-1.0, 1.0, G)
    theta_grid = theta_modes[:, None] + half_w[:, None] * lin[None, :]  # (J, G)
    eta_jg = eta0[:, None] + theta_grid  # (J, G)
    # Likelihood depends ONLY on (J, G) — computed once!
    ll_jg = y[:, None] * eta_jg - n[:, None] * np.logaddexp(0.0, eta_jg)  # (J, G)

    # Conditional posterior p(theta_j | y_j, mu_a, tau_a): shape (A, J, G)
    log_cond = ll_jg[None, :, :] - ((theta_grid[None, :, :] - mu_act[:, None, None]) ** 2) * inv_2t2_act[:, None, None]
    log_cond -= special.logsumexp(log_cond, axis=2, keepdims=True)
    # Marginalize over hyperparameter posterior weights w_act -> approximate posterior density q_jg (J, G)
    q_jg = np.tensordot(w_act, np.exp(log_cond), axes=(0, 0))  # (J, G)
    q_jg /= np.sum(q_jg, axis=1, keepdims=True)

    # Numerical posterior summaries on probability (%) & gap (pp) scales
    p_grid_pct = 100.0 * special.expit(eta_jg)  # (J, G), strictly increasing in g!
    gap_grid_pp = p_grid_pct - 100.0 * p0_c[:, None]
    cdf_jg = np.cumsum(q_jg, axis=1)
    cdf_jg[:, -1] = 1.0

    shrunk_mean = np.sum(q_jg * p_grid_pct, axis=1)
    shrunk_gap_mean = shrunk_mean - 100.0 * p0_c
    shrunk_lo = np.empty(J)
    shrunk_hi = np.empty(J)
    p_gt2 = np.empty(J)
    p_gt5 = np.empty(J)
    p_lt_neg2 = np.empty(J)
    p_lt_neg5 = np.empty(J)

    for j in range(J):
        cj = cdf_jg[j]
        pj = p_grid_pct[j]
        gj = gap_grid_pp[j]
        # Mid-cell CDF for smooth quantile & exceedance interpolation
        cj_mid = cj - 0.5 * q_jg[j]
        shrunk_lo[j] = float(np.interp(0.025, cj_mid, pj))
        shrunk_hi[j] = float(np.interp(0.975, cj_mid, pj))
        p_gt2[j] = float(1.0 - np.interp(2.0, gj, cj_mid, left=0.0, right=1.0))
        p_gt5[j] = float(1.0 - np.interp(5.0, gj, cj_mid, left=0.0, right=1.0))
        p_lt_neg2[j] = float(np.interp(-2.0, gj, cj_mid, left=0.0, right=1.0))
        p_lt_neg5[j] = float(np.interp(-5.0, gj, cj_mid, left=0.0, right=1.0))

    v_j = 1.0 / np.maximum(n * p0_c * (1.0 - p0_c), 1e-6)
    shrinkage_weights = (tau_hat ** 2) / (tau_hat ** 2 + v_j)

    # 4. Conditional working funnel. Exclude sparse cells *before* estimating
    # heterogeneity, and never give them a normal-approximation significance flag.
    raw_p = y / n
    var_bin = p0_c * (1.0 - p0_c) / n
    z_bin, z_od, q_bin, q_od, p_od = [np.full(J, np.nan) for _ in range(5)]
    mask = np.asarray(screen_mask, dtype=bool)
    k = int(mask.sum())
    tau_od = phi_win = None
    if k >= 5:
        z = (raw_p[mask] - p0_c[mask]) / np.sqrt(var_bin[mask])
        z_bin[mask] = z
        q_bin[mask] = bh_fdr(2.0 * stats.norm.sf(np.abs(z)))
        z_win = np.clip(z, *np.percentile(z, [10, 90]))
        # Winsorisation itself shrinks the normal second moment. Restore the
        # theoretical scale E[min(Z²,c²)] with Z standard normal, c=qnorm(.90).
        c = special.ndtri(0.9)
        moment = 0.8 - 2.0 * c * stats.norm.pdf(c) + 0.2 * c ** 2
        corrected_ss = float(z_win @ z_win / moment)
        phi_win = corrected_ss / k
        wp = (n * p0_c * (1.0 - p0_c))[mask]
        denom = float(wp.sum() - (wp @ wp) / wp.sum())
        tau2_od = max(0.0, (corrected_ss - (k - 1)) / denom)
        tau_od = math.sqrt(tau2_od)
        var_od = var_bin + tau2_od * (p0_c * (1.0 - p0_c)) ** 2
        z_od[mask] = (raw_p[mask] - p0_c[mask]) / np.sqrt(var_od[mask])
        p_od[mask] = predictive_p(y[mask], n[mask], p0_c[mask], tau_od)
        q_od[mask] = bh_fdr(p_od[mask])

    return {
        "hyperparameters": {
            "n_forces_modelled": J,
            "mu_post_mean": round(mu_post_mean, 4),
            "mu_ci95": [round(mu_ci95[0], 4), round(mu_ci95[1], 4)],
            "tau_post_mean": round(tau_post_mean, 4),
            "tau_ci95": [round(tau_ci95[0], 4), round(tau_ci95[1], 4)],
            "tau_spiegelhalter_winsorized": _r4(tau_od),
            "winsorized_phi": _r4(phi_win),
            "integration_method": "deterministic_aghq_15_grid_11x11_marginal_129",
            "discarded_mass": float(np.sum(post_w[~active])),
            "max_marginal_edge_mass": float(np.max(q_jg[:, 0] + q_jg[:, -1])),
            "n_screened": int(np.isfinite(p_od).sum()),
            "active_hyper_nodes": int(np.sum(active)),
        },
        "shrunken_mean_pct": shrunk_mean,
        "shrunken_ci95_low_pct": shrunk_lo,
        "shrunken_ci95_high_pct": shrunk_hi,
        "shrunken_gap_pp": shrunk_gap_mean,
        "shrunken_gap_ci95_low_pp": shrunk_lo - 100.0 * p0_c,
        "shrunken_gap_ci95_high_pp": shrunk_hi - 100.0 * p0_c,
        "shrinkage_weight": shrinkage_weights,
        "z_binomial": z_bin,
        "fdr_q_binomial": q_bin,
        "z_overdispersed": z_od,
        "fdr_q_overdispersed": q_od,
        "p_overdispersed": p_od,
        "prob_excess_gt_2pp": p_gt2,
        "prob_excess_gt_5pp": p_gt5,
        "prob_deficit_lt_neg2pp": p_lt_neg2,
        "prob_deficit_lt_neg5pp": p_lt_neg5,
    }


def mcmc_cross_validate_vec(
    y: np.ndarray,
    n: np.ndarray,
    p0: np.ndarray,
    exact_fit: dict[str, Any],
    seed: int,
) -> dict[str, Any]:
    """
    Vectorized 4-chain Interwoven Metropolis-within-Gibbs MCMC cross-validation
    (all 4 chains stepped simultaneously in NumPy — ~0.35s per offence!).
    """
    y = np.asarray(y, dtype=float)
    n = np.asarray(n, dtype=float)
    p0_c = np.clip(np.asarray(p0, dtype=float), 1e-6, 1.0 - 1e-6)
    eta0 = _logit(p0_c)
    J = len(y)
    C = 4
    n_warmup = 1000
    n_keep = 1500
    thin = 2
    n_total = n_warmup + n_keep * thin

    rng = np.random.default_rng(seed)
    mu = rng.normal(0.0, 0.15, size=C)
    lt = math.log(0.28) + rng.normal(0.0, 0.2, size=C)
    tau = np.exp(lt)
    delta = rng.normal(0.0, 0.1, size=(C, J))

    step_d = np.clip(1.8 / np.sqrt(n * p0_c * (1.0 - p0_c) + 1.0 / (0.30 ** 2)), 0.02, 0.5)[None, :]
    y_b = y[None, :]
    n_b = n[None, :]
    e0_b = eta0[None, :]

    chains_p = np.empty((C, n_keep, J), dtype=float)
    chains_mu = np.empty((C, n_keep), dtype=float)
    chains_tau = np.empty((C, n_keep), dtype=float)

    keep_i = 0
    lo_lt, hi_lt = math.log(0.005), math.log(3.0)
    for it in range(n_total):
        # 1. Vectorized MH update for (C, J) deltas
        d_prop = delta + rng.normal(0.0, step_d, size=(C, J))
        eta_c = e0_b + mu[:, None] + delta
        eta_p = e0_b + mu[:, None] + d_prop
        inv_2t2 = 0.5 / (tau * tau)[:, None]
        ll_c = y_b * eta_c - n_b * np.logaddexp(0.0, eta_c) - (delta * delta) * inv_2t2
        ll_p = y_b * eta_p - n_b * np.logaddexp(0.0, eta_p) - (d_prop * d_prop) * inv_2t2
        acc = np.log(rng.uniform(size=(C, J))) < (ll_p - ll_c)
        delta = np.where(acc, d_prop, delta)

        # 2. Conjugate Gibbs update for mu (centered interweaving)
        theta = mu[:, None] + delta
        t2 = tau * tau
        prec_mu = J / t2 + 1.0
        mean_mu = np.sum(theta, axis=1) / (t2 * prec_mu)
        mu_new = rng.normal(mean_mu, 1.0 / np.sqrt(prec_mu))
        delta = theta - mu_new[:, None]
        mu = mu_new

        # 3. Centered MH for log_tau
        lt_p = lt + rng.normal(0.0, 0.18, size=C)
        in_b = (lt_p > lo_lt) & (lt_p < hi_lt)
        tau_p = np.exp(np.clip(lt_p, lo_lt, hi_lt))
        ss = np.sum(delta * delta, axis=1)
        lp_c = -J * lt - 0.5 * ss / (tau * tau) - 0.5 * (tau / 0.5) ** 2 + lt
        lp_p = -J * lt_p - 0.5 * ss / (tau_p * tau_p) - 0.5 * (tau_p / 0.5) ** 2 + lt_p
        acc_t = in_b & (np.log(rng.uniform(size=C)) < (lp_p - lp_c))
        lt = np.where(acc_t, lt_p, lt)
        tau = np.exp(lt)

        # 4. Non-centered interweaving move on log_tau
        if it % 2 == 0:
            z_nc = delta / tau[:, None]
            lt_p = lt + rng.normal(0.0, 0.12, size=C)
            in_b = (lt_p > lo_lt) & (lt_p < hi_lt)
            tau_p = np.exp(np.clip(lt_p, lo_lt, hi_lt))
            eta_c = e0_b + mu[:, None] + tau[:, None] * z_nc
            eta_p = e0_b + mu[:, None] + tau_p[:, None] * z_nc
            lp_c = np.sum(y_b * eta_c - n_b * np.logaddexp(0.0, eta_c), axis=1) - 0.5 * (tau / 0.5) ** 2 + lt
            lp_p = np.sum(y_b * eta_p - n_b * np.logaddexp(0.0, eta_p), axis=1) - 0.5 * (tau_p / 0.5) ** 2 + lt_p
            acc_nc = in_b & (np.log(rng.uniform(size=C)) < (lp_p - lp_c))
            lt = np.where(acc_nc, lt_p, lt)
            tau = np.exp(lt)
            delta = np.where(acc_nc[:, None], tau[:, None] * z_nc, delta)

        if it >= n_warmup and (it - n_warmup) % thin == 0:
            chains_p[:, keep_i, :] = 100.0 * special.expit(e0_b + mu[:, None] + delta)
            chains_mu[:, keep_i] = mu
            chains_tau[:, keep_i] = tau
            keep_i += 1

    def split_rhat(arr_2d: np.ndarray) -> float:
        half = arr_2d.shape[1] // 2
        split = np.vstack([arr_2d[:, :half], arr_2d[:, half : 2 * half]])
        n_s = split.shape[1]
        W = float(np.mean(np.var(split, axis=1, ddof=1)))
        B = float(n_s * np.var(np.mean(split, axis=1), ddof=1))
        return math.sqrt((((n_s - 1) / n_s) * W + B / n_s) / max(W, 1e-12))

    rhats = [split_rhat(chains_mu), split_rhat(chains_tau)] + [split_rhat(chains_p[:, :, j]) for j in range(J)]
    mcmc_means = np.mean(chains_p.reshape(-1, J), axis=0)
    mcmc_lo = np.percentile(chains_p.reshape(-1, J), 2.5, axis=0)
    mcmc_hi = np.percentile(chains_p.reshape(-1, J), 97.5, axis=0)

    max_mean_diff = float(np.max(np.abs(mcmc_means - exact_fit["shrunken_mean_pct"])))
    max_lo_diff = float(np.max(np.abs(mcmc_lo - exact_fit["shrunken_ci95_low_pct"])))
    max_hi_diff = float(np.max(np.abs(mcmc_hi - exact_fit["shrunken_ci95_high_pct"])))
    max_rhat = float(max(rhats))

    return {
        "n_chains": C,
        "post_warmup_draws_per_chain": n_keep,
        "max_split_rhat": round(max_rhat, 5),
        "tau_mcmc_mean": round(float(np.mean(chains_tau)), 4),
        "tau_aghq_mean": exact_fit["hyperparameters"]["tau_post_mean"],
        "max_abs_mean_diff_pp": round(max_mean_diff, 4),
        "max_abs_ci95_low_diff_pp": round(max_lo_diff, 4),
        "max_abs_ci95_high_diff_pp": round(max_hi_diff, 4),
        "parity_pass": bool(max_rhat < 1.01 and max_mean_diff < 0.35),
    }


def load_peer_mapping(pilot_dir: Path) -> dict[str, list[str]]:
    peers_map: dict[str, list[str]] = {}
    with (pilot_dir / "peers.csv").open(encoding="utf-8") as inp:
        for row in csv.DictReader(inp):
            f = row["force"]
            if f not in peers_map:
                peers_map[f] = [p.strip() for p in row["peers"].split("|") if p.strip()]
    assert len(peers_map) == 41
    return peers_map


def compute_9q_trends(
    q_df: pd.DataFrame,
    offence_ids: list[str],
    forces: list[str],
) -> dict[tuple[str, str], dict[str, Any]]:
    """
    Compute 9-quarter (2024-06..2026-06) volume & descriptive Period-Closures
    outcome trajectory diagnostics + step-change detector for all (offence_id, force).
    """
    q_idx_map = {q: i for i, q in enumerate(ALL_QUARTERS)}
    trends: dict[tuple[str, str], dict[str, Any]] = {}

    for (oid, f), grp in q_df.groupby(["offence_id", "force"], sort=False):
        g = grp.sort_values("quarter_end")
        qs = g["quarter_end"].tolist()
        if qs != ALL_QUARTERS:
            raise ValueError(f"Invalid quarter coverage for {oid} / {f}")
        t = np.array([q_idx_map[q] for q in qs], dtype=float)
        rec = g["recorded"].to_numpy(dtype=float)
        cl = g["closures"].to_numpy(dtype=float)
        qa_ok = (g["qa"] == "OK").to_numpy()

        # Recorded volume trend (annualized % change via log-linear OLS on positive quarters)
        # & quarterly overdispersion ratio phi = var/mean
        mean_rec = float(np.mean(rec))
        var_rec = float(np.var(rec, ddof=1)) if len(rec) > 1 else 0.0
        vol_phi = round(var_rec / mean_rec, 2) if mean_rec > 0 else None
        if np.sum(rec > 0) >= 4 and mean_rec > 0:
            slope_q, _ = np.polyfit(t, np.log(rec + 0.5), 1)
            vol_ann_pct = round(100.0 * (math.exp(4.0 * slope_q) - 1.0), 2)
        else:
            vol_ann_pct = None

        # Exploratory split: max absolute standardized shift across k=3..6
        # (e.g. catches April 2025 HOCR business-robbery step-change!)
        best_cp_q = None
        best_cp_z = 0.0
        best_cp_ratio = None
        if mean_rec >= 2.0 and len(rec) == 9 and qa_ok.all():
            for k in (3, 4, 5, 6):
                m1 = float(np.mean(rec[:k]))
                m2 = float(np.mean(rec[k:]))
                pooled_m = max(mean_rec, 1.0)
                # Overdispersion-safe SE using max(Poisson var, empirical within-half var)
                v1 = float(np.var(rec[:k], ddof=1)) if k > 1 else pooled_m
                v2 = float(np.var(rec[k:], ddof=1)) if (9 - k) > 1 else pooled_m
                se_diff = math.sqrt(max(m1, v1) / k + max(m2, v2) / (9 - k) + 1e-6)
                z_cp = (m2 - m1) / se_diff
                if abs(z_cp) > abs(best_cp_z):
                    best_cp_z = z_cp
                    best_cp_q = ALL_QUARTERS[k]
                    best_cp_ratio = round(m2 / max(m1, 0.5), 2)

        # Descriptive Period-Closures outcome slopes (pp per year via volume-weighted WLS)
        cl_slopes: dict[str, float | None] = {}
        for ok_key, spec in OUTCOME_SPECS.items():
            cl_y = g[spec["cl_col"]].to_numpy(dtype=float)
            valid = (cl > 0) & qa_ok
            if np.sum(valid) >= 4 and np.sum(cl[valid]) >= 20:
                tv = t[valid]
                yv = 100.0 * cl_y[valid] / cl[valid]
                wv = cl[valid]
                t_bar = float(np.sum(wv * tv) / np.sum(wv))
                y_bar = float(np.sum(wv * yv) / np.sum(wv))
                denom = float(np.sum(wv * (tv - t_bar) ** 2))
                slope_q_pp = float(np.sum(wv * (tv - t_bar) * (yv - y_bar)) / denom) if denom > 0 else 0.0
                cl_slopes[f"{ok_key}_closures_slope_pp_yr"] = round(4.0 * slope_q_pp, 2)
            else:
                cl_slopes[f"{ok_key}_closures_slope_pp_yr"] = None

        # YoY disjoint volume % change (YE June 2026 vs YE June 2025)
        vol_25 = float(np.sum(rec[1:5]))  # 2024-09..2025-06
        vol_26 = float(np.sum(rec[5:9]))  # 2025-09..2026-06
        yoy_vol_pct = round(100.0 * (vol_26 - vol_25) / vol_25, 2) if vol_25 >= 10 else None

        trends[(oid, f)] = {
            "quarterly_recorded": [int(x) for x in rec],
            "quarterly_closures_charge_pct": [
                round(100.0 * float(c_ch / c_tot), 2) if c_tot > 0 else None
                for c_ch, c_tot in zip(g["closures_charge"].to_numpy(dtype=float), cl)
            ],
            "yoy_volume_change_pct": yoy_vol_pct,
            "volume_annualized_slope_pct": vol_ann_pct,
            "volume_dispersion_phi": vol_phi,
            "step_changepoint_quarter": best_cp_q if abs(best_cp_z) >= 2.5 else None,
            "step_changepoint_z": round(best_cp_z, 2) if abs(best_cp_z) >= 2.5 else None,
            "step_changepoint_ratio": best_cp_ratio if abs(best_cp_z) >= 2.5 else None,
            "small_n_trend_warning": bool(vol_26 < 100),
            **cl_slopes,
        }
    return trends


def main() -> None:
    t0 = time.perf_counter()

    # 1. Load inputs
    taxonomy = json.loads((ALL_CRIME_DIR / "offence_taxonomy.json").read_text(encoding="utf-8"))
    pops_doc = json.loads((ALL_CRIME_DIR / "force_populations.json").read_text(encoding="utf-8"))
    pops = pops_doc["forces"]
    peers_map = load_peer_mapping(PILOT_DIR)

    df_out = pd.read_csv(ALL_CRIME_DIR / "all_crime_outcomes.csv")
    df_q = pd.read_csv(ALL_CRIME_DIR / "all_crime_quarterly.csv")
    df_btp = pd.read_csv(ALL_CRIME_DIR / "btp_outcomes.csv")

    fallback = pd.read_csv(ALL_CRIME_DIR / "fallback_expected.csv")
    fallback_index = {(r.year_ending, r.offence_id, r.force): r._asdict()
                      for r in fallback.itertuples(index=False)}
    if len(fallback_index) != len(fallback):
        raise ValueError("Duplicate fallback expectations")
    cat_list = taxonomy["categories"]
    offence_ids = [c["id"] for c in cat_list]
    offence_meta = {c["id"]: c for c in cat_list}
    all_forces = sorted(df_out["force"].unique().tolist())
    assert len(all_forces) == 43 and len(offence_ids) == 28

    # Index quarterly data cleanly for fast quarter-stratified MSF peers & rare-stratum fallback
    # q_index[(oid, q, f)] -> dict
    q_index: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in df_q.itertuples(index=False):
        q_index[(row.offence_id, row.quarter_end, row.force)] = {
            "recorded": int(row.recorded),
            "pending": int(row.pending),
            "charge": int(row.charge),
            "no_suspect": int(row.no_suspect),
            "evidential_victim_nosupport": int(row.evidential_victim_nosupport),
            "evidential_suspect_id": int(row.evidential_suspect_id),
            "qa_ok": row.qa == "OK",
        }

    # Index annual outcomes: ann_index[(period, oid, f)] -> row dict
    ann_index: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in df_out.itertuples(index=False):
        ann_index[(row.year_ending, row.offence_id, row.force)] = row._asdict()

    # 2. Compute 9-quarter trend & change-point diagnostics across all 28 x 43
    trends_9q = compute_9q_trends(df_q, offence_ids, all_forces)

    # 3. Screen 336 panels for sufficient support, then fit eligible panels
    #    + 8 stratified 4-chain MCMC cross-validations on flagship national indictable offences!
    mcmc_targets: set[tuple[str, str]] = {
        ("rape", "victim_attrition"),
        ("rape", "charge"),
        ("violence_with_injury", "charge"),
        ("violence_with_injury", "victim_attrition"),
        ("vehicle_offences", "no_suspect"),
        ("trafficking_of_drugs", "charge"),
        ("possession_of_weapons", "charge"),
        ("all_recorded_crime", "charge"),
    }
    mcmc_validation: dict[str, Any] = {}

    # Full computed grid: model_store[period][oid][outcome_key] -> dict
    model_store: dict[str, dict[str, dict[str, Any]]] = {p: {} for p in PRIMARY_PERIODS}
    n_models_fitted = 0

    for period in PRIMARY_PERIODS:
        qs = PERIOD_QUARTERS[period]
        for oid in offence_ids:
            # Identify eligible forces for this (period, oid):
            # Exclude QA negative-source-cell forces and zero-recorded forces from hierarchical fitting
            # (both are retained explicitly in output with transparent qa_status!)
            eligible_forces: list[str] = []
            force_prep: dict[str, dict[str, Any]] = {}

            for f in all_forces:
                r = ann_index[(period, oid, f)]
                qa_raw = r["qa"]
                rec_n = int(r["recorded"])
                is_neg_qa = "Negative" in qa_raw
                is_zero = rec_n <= 0

                # Compute expected counts for each outcome + expected pending
                exp_counts: dict[str, float | None] = {}
                exp_pending: float | None = None
                stratum_mode = "exact_code_quarter"
                n_fallback = 0

                if is_neg_qa:
                    qa_status = "QA_WITHHELD_NEGATIVE_SOURCE_CELLS"
                    stratum_mode = "withheld_qa"
                    for ok_key in OUTCOME_KEYS:
                        exp_counts[ok_key] = None
                elif is_zero:
                    qa_status = "ZERO_RECORDED_IN_PERIOD"
                    stratum_mode = "zero_denominator"
                    for ok_key in OUTCOME_KEYS:
                        exp_counts[ok_key] = None
                else:
                    qa_status = "OK"
                    if qa_raw == "OK" and pd.notna(r["expected_charge"]) and pd.notna(r["expected_pending"]):
                        for ok_key, spec in OUTCOME_SPECS.items():
                            exp_counts[ok_key] = float(r[spec["exp_col"]])
                        exp_pending = float(r["expected_pending"])
                    else:
                        # Retain exact code x quarter comparators for all supported
                        # exposures. Only the isolated, unmatched codes use the
                        # broader leave-one-out category rate for that quarter.
                        ref = fallback_index[(period, oid, f)]
                        n_fallback = int(ref["n_fallback"])
                        if not 0 < n_fallback <= rec_n:
                            raise ValueError("Invalid fallback exposure")
                        stratum_mode = "exact_with_quarter_category_fallback"
                        exp_pending = float(ref["expected_pending"])
                        for ok_key, spec in OUTCOME_SPECS.items():
                            exp_counts[ok_key] = float(ref[spec["exp_col"]])
                    eligible_forces.append(f)

                # Quarter-stratified Home Office Annex B MSF 7-peer expected counts
                msf_exp: dict[str, float | None] = {k: None for k in OUTCOME_KEYS}
                msf_exp_pend: float | None = None
                msf_available = False
                msf_peers = peers_map.get(f, [])
                if qa_status == "OK" and f in peers_map:
                    ok_msf = True
                    m_acc = {k: 0.0 for k in OUTCOME_KEYS}
                    mp_acc = 0.0
                    for q in qs:
                        nq = q_index[(oid, q, f)]["recorded"]
                        if nq <= 0:
                            continue
                        p_cells = [q_index[(oid, q, p)] for p in msf_peers if q_index[(oid, q, p)]["qa_ok"]]
                        p_den = sum(c["recorded"] for c in p_cells)
                        if p_den <= 0:
                            ok_msf = False
                            break
                        mp_acc += nq * sum(c["pending"] for c in p_cells) / p_den
                        for ok_key, spec in OUTCOME_SPECS.items():
                            oc = spec["obs_col"]
                            m_acc[ok_key] += nq * sum(c[oc] for c in p_cells) / p_den
                    if ok_msf:
                        msf_available = True
                        msf_exp = m_acc
                        msf_exp_pend = mp_acc

                force_prep[f] = {
                    "row": r,
                    "qa_status": qa_status,
                    "ho_exact_qa": qa_raw,
                    "stratum_mode": stratum_mode,
                    "n_fallback": n_fallback,
                    "exp_counts": exp_counts,
                    "exp_pending": exp_pending,
                    "msf_available": msf_available,
                    "msf_peers": msf_peers,
                    "msf_exp": msf_exp,
                    "msf_exp_pend": msf_exp_pend,
                }

            # Fit each of the 4 outcome dimensions across eligible_forces
            out_blocks: dict[str, Any] = {}
            for ok_key in OUTCOME_KEYS:
                spec = OUTCOME_SPECS[ok_key]
                obs_col = spec["obs_col"]
                cl_col = spec["cl_col"]
                higher_worse = spec["higher_is_worse"]

                y_arr = np.array([force_prep[f]["row"][obs_col] for f in eligible_forces], dtype=float)
                n_arr = np.array([force_prep[f]["row"]["recorded"] for f in eligible_forces], dtype=float)
                e_arr = np.array([force_prep[f]["exp_counts"][ok_key] for f in eligible_forces], dtype=float)
                estimable, screen = prepare_screen(y_arr, n_arr, e_arr)
                fit = None
                selected = np.flatnonzero(estimable)
                elig_idx = {eligible_forces[i]: j for j, i in enumerate(selected)}
                if len(selected):
                    y_fit, n_fit = y_arr[selected], n_arr[selected]
                    p0_fit = e_arr[selected] / n_fit
                    fit = fit_hierarchical_logit_normal_fast(
                        y_fit, n_fit, p0_fit, screen[selected])
                    n_models_fitted += 1
                    if period == "June 2026" and (oid, ok_key) in mcmc_targets:
                        mcmc_key = f"{oid}__{ok_key}"
                        mcmc_validation[mcmc_key] = mcmc_cross_validate_vec(
                            y_fit, n_fit, p0_fit, fit, seed=SEED + 500 + len(mcmc_validation) * 73
                        )
                raw_pcts = 100.0 * y_arr / n_arr
                pend_arr = np.array([force_prep[f]["row"]["pending"] for f in eligible_forces], dtype=float)

                forces_out: dict[str, dict[str, Any]] = {}
                for f in all_forces:
                    fp = force_prep[f]
                    r = fp["row"]
                    n_f = int(r["recorded"])
                    y_f = int(r[obs_col])
                    pend_f = int(r["pending"])
                    cl_f = int(r["closures"])
                    cl_y = int(r[cl_col])

                    if f not in elig_idx:
                        forces_out[f] = {
                            "qa_status": fp["qa_status"],
                            "model_status": "SPARSE_OUTCOME" if fp["qa_status"] == "OK" else fp["qa_status"],
                            "stratum_mode": fp["stratum_mode"],
                            "n_fallback": fp["n_fallback"],
                            "assigned_only_pct": _r4(100*y_f/(n_f-pend_f)) if n_f>pend_f else None,
                            "p_od": None,
                            "family_flag": False,
                            "fdr_q_family": None,
                            "ho_exact_qa": fp["ho_exact_qa"],
                            "recorded": n_f,
                            "observed": y_f,
                            "pending": pend_f,
                            "raw_pct": _r4(100.0 * y_f / n_f) if n_f > 0 else None,
                            "closures_pct": _r4(100.0 * cl_y / cl_f) if cl_f > 0 else None,
                            "exp_pct": None,
                            "raw_gap_pp": None,
                            "shrunk_pct": None,
                            "ci95": None,
                            "shrunk_gap_pp": None,
                            "shrunk_gap_ci95": None,
                            "shrink_w": None,
                            "z_bin": None,
                            "fdr_q_bin": None,
                            "z_od": None,
                            "fdr_q_od": None,
                            "p_gt2": None,
                            "p_gt5": None,
                            "p_lt_neg2": None,
                            "p_lt_neg5": None,
                            "pend_min_pp": None,
                            "pend_max_pp": None,
                            "pend_robust_worse": None,
                            "pend_robust_better": None,
                            "msf_exp_pct": None,
                            "msf_gap_pp": None,
                            "msf_min_pp": None,
                            "msf_max_pp": None,
                        }
                        if fp["qa_status"] == "OK":
                            ey, ep = fp["exp_counts"][ok_key], fp["exp_pending"]
                            forces_out[f].update(
                                exp_pct=_r4(100 * ey / n_f),
                                raw_gap_pp=_r4(100 * (y_f - ey) / n_f),
                                pend_min_pp=_r4(100 * (y_f - ey - ep) / n_f),
                                pend_max_pp=_r4(100 * (y_f - ey + pend_f) / n_f),
                            )
                        continue

                    idx = elig_idx[f]
                    exp_y = fp["exp_counts"][ok_key]
                    exp_p = fp["exp_pending"]
                    raw_pct = 100.0 * y_f / n_f
                    exp_pct = 100.0 * exp_y / n_f
                    raw_gap = 100.0 * (y_f - exp_y) / n_f
                    p_min = 100.0 * (y_f - exp_y - exp_p) / n_f
                    p_max = 100.0 * (y_f - exp_y + pend_f) / n_f
                    pr_worse = bool(p_min > 0.0) if higher_worse else bool(p_max < 0.0)
                    pr_better = bool(p_max < 0.0) if higher_worse else bool(p_min > 0.0)

                    if fp["msf_available"]:
                        me = fp["msf_exp"][ok_key]
                        mp = fp["msf_exp_pend"]
                        msf_ep = 100.0 * me / n_f
                        msf_g = 100.0 * (y_f - me) / n_f
                        msf_min = 100.0 * (y_f - me - mp) / n_f
                        msf_max = 100.0 * (y_f - me + pend_f) / n_f
                    else:
                        msf_ep = msf_g = msf_min = msf_max = None

                    forces_out[f] = {
                        "qa_status": "OK",
                        "model_status": "FITTED",
                        "n_fallback": fp["n_fallback"],
                        "family_flag": False,
                        "fdr_q_family": None,
                        "p_od": float(fit["p_overdispersed"][idx]) if np.isfinite(fit["p_overdispersed"][idx]) else None,
                        "ho_exact_qa": fp["ho_exact_qa"],
                        "stratum_mode": fp["stratum_mode"],
                        "recorded": n_f,
                        "observed": y_f,
                        "pending": pend_f,
                        "raw_pct": _r4(raw_pct),
                        "assigned_only_pct": _r4(100.0 * y_f / (n_f - pend_f)) if (n_f - pend_f) > 0 else None,
                        "closures_pct": _r4(100.0 * cl_y / cl_f) if cl_f > 0 else None,
                        "exp_pct": _r4(exp_pct),
                        "raw_gap_pp": _r4(raw_gap),
                        "shrunk_pct": _r4(fit["shrunken_mean_pct"][idx]),
                        "ci95": [_r4(fit["shrunken_ci95_low_pct"][idx]), _r4(fit["shrunken_ci95_high_pct"][idx])],
                        "shrunk_gap_pp": _r4(fit["shrunken_gap_pp"][idx]),
                        "shrunk_gap_ci95": [
                            _r4(fit["shrunken_gap_ci95_low_pp"][idx]),
                            _r4(fit["shrunken_gap_ci95_high_pp"][idx]),
                        ],
                        "shrink_w": _r4(fit["shrinkage_weight"][idx]),
                        "z_bin": _r4(fit["z_binomial"][idx]),
                        "fdr_q_bin": float(fit["fdr_q_binomial"][idx]) if np.isfinite(fit["fdr_q_binomial"][idx]) else None,
                        "z_od": _r4(fit["z_overdispersed"][idx]),
                        "fdr_q_od": float(fit["fdr_q_overdispersed"][idx]) if np.isfinite(fit["fdr_q_overdispersed"][idx]) else None,
                        "p_gt2": _r4(fit["prob_excess_gt_2pp"][idx]),
                        "p_gt5": _r4(fit["prob_excess_gt_5pp"][idx]),
                        "p_lt_neg2": _r4(fit["prob_deficit_lt_neg2pp"][idx]),
                        "p_lt_neg5": _r4(fit["prob_deficit_lt_neg5pp"][idx]),
                        "pend_min_pp": _r4(p_min),
                        "pend_max_pp": _r4(p_max),
                        "pend_robust_worse": pr_worse,
                        "pend_robust_better": pr_better,
                        "msf_exp_pct": _r4(msf_ep),
                        "msf_gap_pp": _r4(msf_g),
                        "msf_min_pp": _r4(msf_min),
                        "msf_max_pp": _r4(msf_max),
                    }

                out_blocks[ok_key] = {
                    "national_summary": {
                        "n_clean_forces": len(eligible_forces),
                        "total_recorded": int(np.sum(n_arr)),
                        "total_observed": int(np.sum(y_arr)),
                        "pooled_pct": _r4(100.0 * float(np.sum(y_arr) / np.sum(n_arr))),
                        "pooled_pending_pct": _r4(100.0 * float(np.sum(pend_arr) / np.sum(n_arr))),
                        "force_median_pct": _r4(float(np.median(raw_pcts))),
                        "force_iqr_pct": [
                            _r4(float(np.percentile(raw_pcts, 25))),
                            _r4(float(np.percentile(raw_pcts, 75))),
                        ],
                        "force_min_pct": _r4(float(np.min(raw_pcts))),
                        "force_max_pct": _r4(float(np.max(raw_pcts))),
                        "force_min_name": eligible_forces[int(np.argmin(raw_pcts))],
                        "force_max_name": eligible_forces[int(np.argmax(raw_pcts))],
                        "n_fdr05_od": int(np.sum(fit["fdr_q_overdispersed"] < 0.05)) if fit else 0,
                        "n_fdr05_bin": int(np.sum(fit["fdr_q_binomial"] < 0.05)) if fit else 0,
                        "n_pend_robust_worse": int(sum(1 for r in forces_out.values() if r["pend_robust_worse"])),
                        "n_pend_robust_better": int(sum(1 for r in forces_out.values() if r["pend_robust_better"])),
                    },
                    "hierarchical_model": fit["hyperparameters"] if fit else {
                        "n_forces_modelled": 0, "n_screened": 0,
                        "status": "SPARSE_OUTCOME"},
                    "forces": forces_out,
                }

            model_store[period][oid] = out_blocks

    screen_sizes = {t: adjust_screen(groups) for t, groups in model_store.items()}

    # 4. Attach Disjoint 2-Year Persistence (YE June 2025 vs YE June 2026) onto June 2026 records
    for oid in offence_ids:
        for ok_key in OUTCOME_KEYS:
            higher_worse = OUTCOME_SPECS[ok_key]["higher_is_worse"]
            f25 = model_store["June 2025"][oid][ok_key]["forces"]
            f26 = model_store["June 2026"][oid][ok_key]["forces"]
            for f in all_forces:
                r25 = f25[f]
                r26 = f26[f]
                if r25["model_status"] != "FITTED" or r26["model_status"] != "FITTED":
                    tier = "QA_ZERO_OR_SPARSE_EXCLUDED"
                    p2 = {"tier": tier, "ye25_gap_pp": None, "ye25_pend_min_pp": None, "ye25_pend_max_pp": None}
                else:
                    g25, g26 = r25["raw_gap_pp"], r26["raw_gap_pp"]
                    same_worse = (g25 > 0 and g26 > 0) if higher_worse else (g25 < 0 and g26 < 0)
                    same_better = (g25 < 0 and g26 < 0) if higher_worse else (g25 > 0 and g26 > 0)
                    pr_worse_2 = bool(r25["pend_robust_worse"] and r26["pend_robust_worse"])
                    pr_better_2 = bool(r25["pend_robust_better"] and r26["pend_robust_better"])
                    if pr_worse_2:
                        tier = "PERSISTENT_2YR_PENDING_ROBUST_WORSE"
                    elif pr_better_2:
                        tier = "PERSISTENT_2YR_PENDING_ROBUST_BETTER"
                    elif same_worse:
                        tier = "PERSISTENT_2YR_WORSE_PENDING_SENSITIVE"
                    elif same_better:
                        tier = "PERSISTENT_2YR_BETTER_PENDING_SENSITIVE"
                    else:
                        tier = "TRANSIENT_OR_MIXED"
                    p2 = {
                        "tier": tier,
                        "ye25_recorded": r25["recorded"],
                        "ye25_raw_pct": r25["raw_pct"],
                        "ye25_gap_pp": g25,
                        "ye25_shrunk_gap_pp": r25["shrunk_gap_pp"],
                        "ye25_pend_min_pp": r25["pend_min_pp"],
                        "ye25_pend_max_pp": r25["pend_max_pp"],
                        "yoy_gap_delta_pp": _r4(g26 - g25),
                        "pr_worse_2yr": pr_worse_2,
                        "pr_better_2yr": pr_better_2,
                    }
                r26["persistence_2yr"] = p2

    # 5. National 7-Bucket Outcome Anatomy (YE June 2026, all 28 offences + BTP companion)
    btp_jun = {r["offence_id"]: r for r in df_btp[df_btp["year_ending"] == "June 2026"].to_dict("records")}
    national_anatomy: list[dict[str, Any]] = []
    for oid in offence_ids:
        meta = offence_meta[oid]
        # Sum across all 43 territorial forces (raw total) AND clean forces (no negative cells)
        rows_43 = [ann_index[("June 2026", oid, f)] for f in all_forces]
        tot_rec_43 = sum(int(r["recorded"]) for r in rows_43)
        tot_cl_43 = sum(int(r["closures"]) for r in rows_43)
        b_counts = {b: sum(int(r[b]) for r in rows_43) for b in SEVEN_BUCKETS}
        b_pcts = {f"{b}_pct": _r4(100.0 * b_counts[b] / tot_rec_43) if tot_rec_43 > 0 else 0.0 for b in SEVEN_BUCKETS}
        cl_chg_pct = _r4(100.0 * sum(int(r["closures_charge"]) for r in rows_43) / tot_cl_43) if tot_cl_43 > 0 else None
        btp_r = btp_jun.get(oid)
        national_anatomy.append({
            "offence_id": oid,
            "offence": meta["name"],
            "ho_offence_group": meta["ho_offence_group"],
            "indictable_scope": meta["indictable_scope"],
            "is_composite": meta["is_composite"],
            "police_uk_category": meta["police_uk_category"],
            "territorial_43_recorded": tot_rec_43,
            "territorial_43_closures": tot_cl_43,
            "closures_charge_pct": cl_chg_pct,
            "buckets_count": b_counts,
            "buckets_pct": b_pcts,
            "dominant_attrition_driver": max(
                ["no_suspect", "evidential_victim_nosupport", "evidential_suspect_id", "pending"],
                key=lambda k: b_counts[k],
            ),
            "btp_recorded": int(btp_r["recorded"]) if btp_r else 0,
            "btp_charge_pct": _r4(100.0 * btp_r["charge"] / btp_r["recorded"]) if (btp_r and btp_r["recorded"] > 0) else None,
        })

    # 6. National-First Cross-Offence Anomaly Discovery (ALL 28 offences, de-centring Dorset!)
    atomic_ids = [c["id"] for c in cat_list if not c["is_composite"]]
    discovery_lists: dict[str, list[dict[str, Any]]] = {
        "worst_charge_deficits": [],
        "worst_no_suspect_outliers": [],
        "worst_victim_attrition_outliers": [],
        "worst_evidential_suspect_id_outliers": [],
        "positive_deviants_charge": [],
    }
    by_offence_highlights: dict[str, dict[str, Any]] = {}

    for oid in offence_ids:
        om = offence_meta[oid]
        ch_f = model_store["June 2026"][oid]["charge"]["forces"]
        ns_f = model_store["June 2026"][oid]["no_suspect"]["forces"]
        va_f = model_store["June 2026"][oid]["victim_attrition"]["forces"]
        si_f = model_store["June 2026"][oid]["evidential_suspect_id"]["forces"]

        # Per-offence top worst & best (min n threshold adapts for Homicide/Unlawful driving)
        min_n = 15 if oid in ("homicide", "unlawful_driving_death_injury") else 100
        ok_ch = [
            (f, r) for f, r in ch_f.items()
            if r["family_flag"] and r["recorded"] >= min_n
        ]
        ok_ns = [(f, r) for f, r in ns_f.items() if r["family_flag"] and r["recorded"] >= min_n]
        ok_va = [(f, r) for f, r in va_f.items() if r["family_flag"] and r["recorded"] >= min_n]

        top_ch_best = sorted(
            [x for x in ok_ch if x[1]["pend_robust_better"]],
            key=lambda x: (x[1]["persistence_2yr"].get("pr_better_2yr", False), x[1]["shrunk_gap_pp"]),
            reverse=True,
        )[:4]
        top_ch_worst = sorted(
            [x for x in ok_ch if x[1]["pend_robust_worse"]],
            key=lambda x: (x[1]["persistence_2yr"].get("pr_worse_2yr", False), -x[1]["shrunk_gap_pp"]),
            reverse=True,
        )[:4]
        top_ns_worst = sorted(
            [x for x in ok_ns if x[1]["pend_robust_worse"]],
            key=lambda x: (x[1]["persistence_2yr"].get("pr_worse_2yr", False), x[1]["shrunk_gap_pp"]),
            reverse=True,
        )[:4]
        top_va_worst = sorted(
            [x for x in ok_va if x[1]["pend_robust_worse"]],
            key=lambda x: (x[1]["persistence_2yr"].get("pr_worse_2yr", False), x[1]["shrunk_gap_pp"]),
            reverse=True,
        )[:4]

        def _pack(f: str, r: dict[str, Any]) -> dict[str, Any]:
            return {
                "force": f,
                "recorded": r["recorded"],
                "raw_pct": r["raw_pct"],
                "exp_pct": r["exp_pct"],
                "shrunk_gap_pp": r["shrunk_gap_pp"],
                "pend_min_pp": r["pend_min_pp"],
                "pend_max_pp": r["pend_max_pp"],
                "msf_gap_pp": r["msf_gap_pp"],
                "z_od": r["z_od"],
                "fdr_q_od": r["fdr_q_od"],
                "fdr_q_family": r["fdr_q_family"],
                "pending_pct": _r4(100.0 * r["pending"] / r["recorded"]),
                "persistence_tier": r["persistence_2yr"]["tier"],
                "ye25_gap_pp": r["persistence_2yr"].get("ye25_gap_pp"),
            }

        by_offence_highlights[oid] = {
            "offence": om["name"],
            "top_positive_deviants_charge": [_pack(f, r) for f, r in top_ch_best],
            "top_worst_charge_deficits": [_pack(f, r) for f, r in top_ch_worst],
            "top_worst_no_suspect": [_pack(f, r) for f, r in top_ns_worst],
            "top_worst_victim_attrition": [_pack(f, r) for f, r in top_va_worst],
        }

        # Populate cross-offence national discovery lists from ATOMIC offences (preventing composite duplication!)
        if oid not in atomic_ids:
            continue

        for f in all_forces:
            rc, rn, rv, rs = ch_f[f], ns_f[f], va_f[f], si_f[f]
            if rc["qa_status"] != "OK" or rc["recorded"] < 150:
                continue
            pend_pct = 100.0 * rc["pending"] / rc["recorded"]

            # Cross-group lists are conservative exploratory screens. Both
            # cohorts must retain the direction under worst-case pending allocation.
            if rc["family_flag"] and rc["persistence_2yr"].get("pr_worse_2yr", False):
                discovery_lists["worst_charge_deficits"].append({
                    "force": f, "offence_id": oid, "offence": om["name"], **_pack(f, rc)
                })

            # 2. Positive-Deviant High-Charge Leaders
            if rc["family_flag"] and rc["persistence_2yr"].get("pr_better_2yr", False) and rc["shrunk_gap_pp"] >= 2.5 and pend_pct < 20.0:
                discovery_lists["positive_deviants_charge"].append({
                    "force": f, "offence_id": oid, "offence": om["name"], **_pack(f, rc)
                })

            # 3. Worst No-Suspect Outliers (2-yr pending-robust worse)
            if rn["family_flag"] and rn["persistence_2yr"].get("pr_worse_2yr", False) and rn["shrunk_gap_pp"] >= 3.0:
                discovery_lists["worst_no_suspect_outliers"].append({
                    "force": f, "offence_id": oid, "offence": om["name"], **_pack(f, rn)
                })

            # 4. Worst Victim Attrition (O14+16) Outliers (2-yr pending-robust worse on victim-facing offences,
            #    excluding Theft from the Person where London's 72.7% O18 volume skews national O14+16 baseline)
            victim_facing = {
                "rape", "other_sexual_offences", "violence_with_injury", "violence_without_injury",
                "stalking_and_harassment", "robbery_personal", "robbery_business", "home_burglary", "public_order",
            }
            if oid in victim_facing and rv["family_flag"] and rv["persistence_2yr"].get("pr_worse_2yr", False) and rv["shrunk_gap_pp"] >= 4.0:
                discovery_lists["worst_victim_attrition_outliers"].append({
                    "force": f, "offence_id": oid, "offence": om["name"], **_pack(f, rv)
                })

            # 5. Worst Suspect-ID Evidential Difficulties (O15) Outliers (2-yr pending-robust worse)
            if rs["family_flag"] and rs["persistence_2yr"].get("pr_worse_2yr", False) and rs["shrunk_gap_pp"] >= 3.5:
                discovery_lists["worst_evidential_suspect_id_outliers"].append({
                    "force": f, "offence_id": oid, "offence": om["name"], **_pack(f, rs)
                })

    # Rank each national discovery list cleanly
    discovery_lists["worst_charge_deficits"].sort(
        key=lambda x: (x["persistence_tier"] == "PERSISTENT_2YR_PENDING_ROBUST_WORSE", -(x["pend_max_pp"] or 0), -x["shrunk_gap_pp"]),
        reverse=True,
    )
    discovery_lists["positive_deviants_charge"].sort(
        key=lambda x: (x["shrunk_gap_pp"], x["pend_min_pp"] or 0), reverse=True
    )
    discovery_lists["worst_no_suspect_outliers"].sort(
        key=lambda x: (x["pend_min_pp"] or 0, x["shrunk_gap_pp"]), reverse=True
    )
    discovery_lists["worst_victim_attrition_outliers"].sort(
        key=lambda x: (x["pend_min_pp"] or 0, x["shrunk_gap_pp"]), reverse=True
    )
    discovery_lists["worst_evidential_suspect_id_outliers"].sort(
        key=lambda x: (x["pend_min_pp"] or 0, x["shrunk_gap_pp"]), reverse=True
    )

    # 7. Build 43 Force Profiles (per-100k rates, cross-offence summary, anomalies, positive deviants, 9q slopes)
    force_profiles: dict[str, Any] = {}
    for f in all_forces:
        pinfo = pops[f]
        pop_val = int(pinfo["population_mid2025"])
        hh_val = int(pinfo["households_2025_proj"])
        sup_pc = bool(pinfo["suppress_per_capita_default"])

        all_c = ann_index[("June 2026", "all_recorded_crime", f)]
        ind_c = ann_index[("June 2026", "indictable_serious_composite", f)]
        all_tr = trends_9q[("all_recorded_crime", f)]
        ind_tr = trends_9q[("indictable_serious_composite", f)]

        adverse_list = []
        pos_list = []
        qa_flags = []
        per100k_summary: dict[str, float | None] = {}

        for oid in atomic_ids:
            rc = model_store["June 2026"][oid]["charge"]["forces"][f]
            rn = model_store["June 2026"][oid]["no_suspect"]["forces"][f]
            rv = model_store["June 2026"][oid]["victim_attrition"]["forces"][f]
            rec_n = rc["recorded"]
            per100k_summary[oid] = None if sup_pc else round(100000.0 * rec_n / pop_val, 2)

            if rc["qa_status"] != "OK":
                qa_flags.append({"offence_id": oid, "qa_status": rc["qa_status"]})
                continue

            if rc["family_flag"] and rc["persistence_2yr"].get("pr_better_2yr", False) and rc["shrunk_gap_pp"] >= 2.0:
                pos_list.append({
                    "offence_id": oid, "offence": offence_meta[oid]["name"], "metric": "charge",
                    "raw_pct": rc["raw_pct"], "shrunk_gap_pp": rc["shrunk_gap_pp"],
                    "pend_min_pp": rc["pend_min_pp"],
                })
            if rc["family_flag"] and rc["persistence_2yr"].get("pr_worse_2yr", False) and rc["shrunk_gap_pp"] <= -2.0:
                adverse_list.append({
                    "offence_id": oid, "offence": offence_meta[oid]["name"], "metric": "charge",
                    "raw_pct": rc["raw_pct"], "shrunk_gap_pp": rc["shrunk_gap_pp"],
                    "pend_max_pp": rc["pend_max_pp"],
                })
            if rn["family_flag"] and rn["persistence_2yr"].get("pr_worse_2yr", False) and rn["shrunk_gap_pp"] >= 3.0:
                adverse_list.append({
                    "offence_id": oid, "offence": offence_meta[oid]["name"], "metric": "no_suspect",
                    "raw_pct": rn["raw_pct"], "shrunk_gap_pp": rn["shrunk_gap_pp"],
                    "pend_min_pp": rn["pend_min_pp"],
                })
            if rv["family_flag"] and rv["persistence_2yr"].get("pr_worse_2yr", False) and rv["shrunk_gap_pp"] >= 4.0:
                adverse_list.append({
                    "offence_id": oid, "offence": offence_meta[oid]["name"], "metric": "victim_attrition",
                    "raw_pct": rv["raw_pct"], "shrunk_gap_pp": rv["shrunk_gap_pp"],
                    "pend_min_pp": rv["pend_min_pp"],
                })

        adverse_list.sort(key=lambda x: abs(x["shrunk_gap_pp"]), reverse=True)
        pos_list.sort(key=lambda x: x["shrunk_gap_pp"], reverse=True)

        force_profiles[f] = {
            "force": f,
            "pfa_code": pinfo["pfa_code"],
            "police_uk_id": pinfo["police_uk_id"],
            "population_mid2025": pop_val,
            "households_2025_proj": hh_val,
            "suppress_per_capita_default": sup_pc,
            "denominator_caveat": pinfo["denominator_caveat"],
            "msf_peers": peers_map.get(f, []),
            "all_recorded_crime_ye26": {
                "recorded": int(all_c["recorded"]),
                "rate_per_100k": None if sup_pc else round(100000.0 * all_c["recorded"] / pop_val, 2),
                "charge_pct": _r4(100.0 * all_c["charge"] / all_c["recorded"]),
                "no_suspect_pct": _r4(100.0 * all_c["no_suspect"] / all_c["recorded"]),
                "victim_attrition_pct": _r4(100.0 * all_c["evidential_victim_nosupport"] / all_c["recorded"]),
                "evidential_suspect_id_pct": _r4(100.0 * all_c["evidential_suspect_id"] / all_c["recorded"]),
                "pending_pct": _r4(100.0 * all_c["pending"] / all_c["recorded"]),
                "yoy_volume_change_pct": all_tr["yoy_volume_change_pct"],
                "charge_closures_slope_pp_yr": all_tr["charge_closures_slope_pp_yr"],
                "qa_status": model_store["June 2026"]["all_recorded_crime"]["charge"]["forces"][f]["qa_status"],
            },
            "indictable_serious_ye26": {
                "recorded": int(ind_c["recorded"]),
                "rate_per_100k": None if sup_pc else round(100000.0 * ind_c["recorded"] / pop_val, 2),
                "charge_pct": _r4(100.0 * ind_c["charge"] / ind_c["recorded"]),
                "no_suspect_pct": _r4(100.0 * ind_c["no_suspect"] / ind_c["recorded"]),
                "victim_attrition_pct": _r4(100.0 * ind_c["evidential_victim_nosupport"] / ind_c["recorded"]),
                "evidential_suspect_id_pct": _r4(100.0 * ind_c["evidential_suspect_id"] / ind_c["recorded"]),
                "pending_pct": _r4(100.0 * ind_c["pending"] / ind_c["recorded"]),
                "yoy_volume_change_pct": ind_tr["yoy_volume_change_pct"],
                "charge_closures_slope_pp_yr": ind_tr["charge_closures_slope_pp_yr"],
                "qa_status": model_store["June 2026"]["indictable_serious_composite"]["charge"]["forces"][f]["qa_status"],
            },
            "per_100k_by_atomic_offence": per100k_summary,
            "n_persistent_adverse": len(adverse_list),
            "n_persistent_positive_deviant": len(pos_list),
            "top_persistent_adverse": adverse_list[:6],
            "top_persistent_positive_deviants": pos_list[:6],
            "qa_flagged_offences": qa_flags,
        }

    # 8. Export flat CSV: results/all_crime_scorecards_ye_jun2026.csv (1,204 rows = 43 x 28)
    csv_path = RESULTS_DIR / "all_crime_scorecards_ye_jun2026.csv"
    csv_fields = [
        "year_ending", "force", "pfa_code", "offence_id", "offence", "ho_offence_group",
        "indictable_scope", "is_composite", "qa_status", "ho_exact_qa",
        "recorded", "population_mid2025", "rate_per_100k", "rate_per_10k_households",
        "per_capita_suppressed",
        "pending_pct", "oocd_pct", "other_outcomes_pct",
        "charge_raw_pct", "charge_closures_pct", "charge_exp_pct", "charge_shrunk_pct",
        "charge_ci95_low", "charge_ci95_high", "charge_shrunk_gap_pp", "charge_z_od",
        "charge_fdr_q_od", "charge_pend_min_pp", "charge_pend_max_pp", "charge_msf_gap_pp",
        "charge_persistence_tier", "charge_ye25_gap_pp",
        "no_suspect_raw_pct", "no_suspect_exp_pct", "no_suspect_shrunk_pct",
        "no_suspect_ci95_low", "no_suspect_ci95_high", "no_suspect_shrunk_gap_pp",
        "no_suspect_z_od", "no_suspect_fdr_q_od", "no_suspect_pend_min_pp",
        "no_suspect_pend_max_pp", "no_suspect_msf_gap_pp", "no_suspect_persistence_tier",
        "victim_attrition_raw_pct", "victim_attrition_exp_pct", "victim_attrition_shrunk_pct",
        "victim_attrition_shrunk_gap_pp", "victim_attrition_z_od", "victim_attrition_fdr_q_od",
        "victim_attrition_pend_min_pp", "victim_attrition_pend_max_pp",
        "victim_attrition_msf_gap_pp", "victim_attrition_persistence_tier",
        "evidential_suspect_id_raw_pct", "evidential_suspect_id_exp_pct",
        "evidential_suspect_id_shrunk_pct", "evidential_suspect_id_shrunk_gap_pp",
        "evidential_suspect_id_z_od", "evidential_suspect_id_fdr_q_od",
        "evidential_suspect_id_pend_min_pp", "evidential_suspect_id_pend_max_pp",
        "evidential_suspect_id_msf_gap_pp", "evidential_suspect_id_persistence_tier",
        "yoy_volume_change_pct", "volume_9q_slope_pct_yr", "charge_9q_closures_slope_pp_yr",
        "no_suspect_9q_closures_slope_pp_yr", "victim_attrition_9q_closures_slope_pp_yr",
        "step_changepoint_quarter", "high_pending_warning", "small_n_warning",
    ]

    csv_fields += ["stratum_mode", "n_fallback"]
    csv_fields += [f"{k}_{suffix}" for k in OUTCOME_KEYS
                   for suffix in ("model_status", "p_od", "fdr_q_family")]
    csv_fields += [f"{k}_ci95_{suffix}" for k in ("victim_attrition", "evidential_suspect_id")
                   for suffix in ("low", "high")]
    csv_rows = 0
    with csv_path.open("w", newline="", encoding="utf-8") as out_f:
        w = csv.DictWriter(out_f, fieldnames=csv_fields)
        w.writeheader()
        for oid in offence_ids:
            om = offence_meta[oid]
            for f in all_forces:
                ann = ann_index[("June 2026", oid, f)]
                pinfo = pops[f]
                pop_v = int(pinfo["population_mid2025"])
                hh_v = int(pinfo["households_2025_proj"])
                sup_pc = bool(pinfo["suppress_per_capita_default"])
                rec_n = int(ann["recorded"])
                rc = model_store["June 2026"][oid]["charge"]["forces"][f]
                rn = model_store["June 2026"][oid]["no_suspect"]["forces"][f]
                rv = model_store["June 2026"][oid]["victim_attrition"]["forces"][f]
                rs = model_store["June 2026"][oid]["evidential_suspect_id"]["forces"][f]
                tr = trends_9q[(oid, f)]

                pend_pct = _r4(100.0 * ann["pending"] / rec_n) if rec_n > 0 else None
                oocd_pct = _r4(100.0 * ann["oocd"] / rec_n) if rec_n > 0 else None
                oth_pct = _r4(100.0 * ann["other_outcomes"] / rec_n) if rec_n > 0 else None
                r100k = None if sup_pc else round(100000.0 * rec_n / pop_v, 2)
                r10k_hh = (
                    None if (sup_pc or oid not in ("home_burglary", "burglary_unconnected"))
                    else round(10000.0 * rec_n / hh_v, 2)
                )

                w.writerow({
                    "year_ending": "June 2026",
                    "stratum_mode": rc["stratum_mode"],
                    "n_fallback": rc["n_fallback"],
                    **{f"{key}_{fld}": row[fld]
                       for key, row in zip(OUTCOME_KEYS, (rc, rn, rv, rs))
                       for fld in ("model_status", "p_od", "fdr_q_family")},
                    **{f"{key}_ci95_{suffix}": row["ci95"][i] if row["ci95"] else None
                       for key, row in (("victim_attrition", rv), ("evidential_suspect_id", rs))
                       for i, suffix in enumerate(("low", "high"))},
                    "force": f,
                    "pfa_code": pinfo["pfa_code"],
                    "offence_id": oid,
                    "offence": om["name"],
                    "ho_offence_group": om["ho_offence_group"],
                    "indictable_scope": om["indictable_scope"],
                    "is_composite": om["is_composite"],
                    "qa_status": rc["qa_status"],
                    "ho_exact_qa": rc["ho_exact_qa"],
                    "recorded": rec_n,
                    "population_mid2025": pop_v,
                    "rate_per_100k": r100k,
                    "rate_per_10k_households": r10k_hh,
                    "per_capita_suppressed": sup_pc,
                    "pending_pct": pend_pct,
                    "oocd_pct": oocd_pct,
                    "other_outcomes_pct": oth_pct,
                    "charge_raw_pct": rc["raw_pct"],
                    "charge_closures_pct": rc["closures_pct"],
                    "charge_exp_pct": rc["exp_pct"],
                    "charge_shrunk_pct": rc["shrunk_pct"],
                    "charge_ci95_low": rc["ci95"][0] if rc["ci95"] else None,
                    "charge_ci95_high": rc["ci95"][1] if rc["ci95"] else None,
                    "charge_shrunk_gap_pp": rc["shrunk_gap_pp"],
                    "charge_z_od": rc["z_od"],
                    "charge_fdr_q_od": rc["fdr_q_od"],
                    "charge_pend_min_pp": rc["pend_min_pp"],
                    "charge_pend_max_pp": rc["pend_max_pp"],
                    "charge_msf_gap_pp": rc["msf_gap_pp"],
                    "charge_persistence_tier": rc["persistence_2yr"]["tier"],
                    "charge_ye25_gap_pp": rc["persistence_2yr"].get("ye25_gap_pp"),
                    "no_suspect_raw_pct": rn["raw_pct"],
                    "no_suspect_exp_pct": rn["exp_pct"],
                    "no_suspect_shrunk_pct": rn["shrunk_pct"],
                    "no_suspect_ci95_low": rn["ci95"][0] if rn["ci95"] else None,
                    "no_suspect_ci95_high": rn["ci95"][1] if rn["ci95"] else None,
                    "no_suspect_shrunk_gap_pp": rn["shrunk_gap_pp"],
                    "no_suspect_z_od": rn["z_od"],
                    "no_suspect_fdr_q_od": rn["fdr_q_od"],
                    "no_suspect_pend_min_pp": rn["pend_min_pp"],
                    "no_suspect_pend_max_pp": rn["pend_max_pp"],
                    "no_suspect_msf_gap_pp": rn["msf_gap_pp"],
                    "no_suspect_persistence_tier": rn["persistence_2yr"]["tier"],
                    "victim_attrition_raw_pct": rv["raw_pct"],
                    "victim_attrition_exp_pct": rv["exp_pct"],
                    "victim_attrition_shrunk_pct": rv["shrunk_pct"],
                    "victim_attrition_shrunk_gap_pp": rv["shrunk_gap_pp"],
                    "victim_attrition_z_od": rv["z_od"],
                    "victim_attrition_fdr_q_od": rv["fdr_q_od"],
                    "victim_attrition_pend_min_pp": rv["pend_min_pp"],
                    "victim_attrition_pend_max_pp": rv["pend_max_pp"],
                    "victim_attrition_msf_gap_pp": rv["msf_gap_pp"],
                    "victim_attrition_persistence_tier": rv["persistence_2yr"]["tier"],
                    "evidential_suspect_id_raw_pct": rs["raw_pct"],
                    "evidential_suspect_id_exp_pct": rs["exp_pct"],
                    "evidential_suspect_id_shrunk_pct": rs["shrunk_pct"],
                    "evidential_suspect_id_shrunk_gap_pp": rs["shrunk_gap_pp"],
                    "evidential_suspect_id_z_od": rs["z_od"],
                    "evidential_suspect_id_fdr_q_od": rs["fdr_q_od"],
                    "evidential_suspect_id_pend_min_pp": rs["pend_min_pp"],
                    "evidential_suspect_id_pend_max_pp": rs["pend_max_pp"],
                    "evidential_suspect_id_msf_gap_pp": rs["msf_gap_pp"],
                    "evidential_suspect_id_persistence_tier": rs["persistence_2yr"]["tier"],
                    "yoy_volume_change_pct": tr["yoy_volume_change_pct"],
                    "volume_9q_slope_pct_yr": tr["volume_annualized_slope_pct"],
                    "charge_9q_closures_slope_pp_yr": tr["charge_closures_slope_pp_yr"],
                    "no_suspect_9q_closures_slope_pp_yr": tr["no_suspect_closures_slope_pp_yr"],
                    "victim_attrition_9q_closures_slope_pp_yr": tr["victim_attrition_closures_slope_pp_yr"],
                    "step_changepoint_quarter": tr["step_changepoint_quarter"],
                    "high_pending_warning": bool(pend_pct is not None and pend_pct >= 15.0),
                    "small_n_warning": bool(rec_n < 150),
                })
                csv_rows += 1

    assert csv_rows == 43 * 28 == 1204

    # 9. Build compact structured JSON payload (keeping June 2026 full + March 2026 / June 2025 slimmed)
    #    Attach 7-bucket anatomy + 9q trends + per-100k per offence-force inside June 2026 context
    ye26_force_anatomy: dict[str, dict[str, Any]] = {}
    for oid in offence_ids:
        ye26_force_anatomy[oid] = {}
        for f in all_forces:
            ann = ann_index[("June 2026", oid, f)]
            rec_n = int(ann["recorded"])
            pinfo = pops[f]
            sup_pc = bool(pinfo["suppress_per_capita_default"])
            tr = trends_9q[(oid, f)]
            ye26_force_anatomy[oid][f] = {
                "recorded": rec_n,
                "closures": int(ann["closures"]),
                "rate_per_100k": None if sup_pc else round(100000.0 * rec_n / pinfo["population_mid2025"], 2),
                "buckets_pct": {
                    b: _r4(100.0 * ann[b] / rec_n) if rec_n > 0 else None for b in SEVEN_BUCKETS
                },
                "trend_9q": {
                    "yoy_vol_pct": tr["yoy_volume_change_pct"],
                    "vol_slope_pct_yr": tr["volume_annualized_slope_pct"],
                    "charge_cl_slope_pp_yr": tr["charge_closures_slope_pp_yr"],
                    "no_suspect_cl_slope_pp_yr": tr["no_suspect_closures_slope_pp_yr"],
                    "victim_attrition_cl_slope_pp_yr": tr["victim_attrition_closures_slope_pp_yr"],
                    "changepoint_q": tr["step_changepoint_quarter"],
                    "changepoint_ratio": tr["step_changepoint_ratio"],
                },
            }

    elapsed = round(time.perf_counter() - t0, 3)

    payload = {
        "schema_version": "2.0.0",
        "metadata": {
            "title": "England and Wales police outcomes · territorial force comparisons",
            "source_release_date": "2026-10-22",
            "deterministic_seed": SEED,
            "n_outcome_panels": len(offence_ids)*len(PRIMARY_PERIODS)*len(OUTCOME_KEYS),
            "n_tests_by_period": screen_sizes,
            "screen": "Benjamini-Yekutieli across eligible forces, groups and outcomes in each annual period.",
            "p_od": "Twice the smaller inclusive binomial tail, capped at 1, integrated over a normal log-odds deviation with estimated winsorised between-force SD. z_od is a descriptive linearised residual.",
            "n_offences": len(offence_ids),
            "n_atomic_offences": len(atomic_ids),
            "n_forces": len(all_forces),
            "n_hierarchical_models_fitted": n_models_fitted,
            "primary_periods": list(PRIMARY_PERIODS),
            "quarterly_trend_window": [ALL_QUARTERS[0], ALL_QUARTERS[-1]],
            "outcome_dimensions": {k: v["label"] for k, v in OUTCOME_SPECS.items()},
            "source_release": {
                "outcomes": "Home Office Police Recorded Crime & Outcomes Open Data Tables (22 Oct 2026, OGL v3.0)",
                "populations": pops_doc["source"]["dataset"],
                "msf_peers": "Home Office Most Similar Forces July 2026 Annex B",
            },
            "methodological_guardrails": [
                "Never drop QA-flagged force cells silently: Humberside negative Outcome-0 pending cells are withheld from pooled expectations and displayed with explicit QA status.",
                "Never rank forces on immature cohorts without inspecting pending shares (e.g. Rape 34.1% pending, Homicide 35.5% pending, Avon & Somerset Shoplifting 37.2% pending) and worst-case pending bounds.",
                "Closure trends measure the mix of decisions made in each quarter, including older investigations.",
                "Posterior intervals and model-based screens condition on benchmark rates. They omit benchmark uncertainty and are exploratory.",
                "No model for panels with fewer than five events or non-events, or for boundary expectations. Funnel screens require five expected events and non-events and five testable forces.",
                "City of London resident population (15,600) is suppressed from default per-100k rates (ONS [u1] convention) due to >500k daytime workers.",
                "Proactive enforcement offences (Drug trafficking, Drug possession, Weapons possession) reflect police stop/search and disruption activity, not independent market prevalence.",
            ],
        },
        "verification": {
            "mcmc_cross_validation": mcmc_validation,
            "all_mcmc_pass": bool(all(v["parity_pass"] for v in mcmc_validation.values())),
            "max_mcmc_split_rhat": round(max(v["max_split_rhat"] for v in mcmc_validation.values()), 5),
            "csv_export_path": "results/all_crime_scorecards_ye_jun2026.csv",
            "csv_export_rows": csv_rows,
        },
        "offence_taxonomy": [
            {
                "id": c["id"],
                "name": c["name"],
                "ho_offence_group": c["ho_offence_group"],
                "indictable_scope": c["indictable_scope"],
                "police_uk_category": c["police_uk_category"],
                "is_composite": c["is_composite"],
                "v01_pilot_offence": c["v01_pilot_offence"],
                "offence_codes_count": c["offence_codes_count"],
                "caveats": c["caveats"],
            }
            for c in cat_list
        ],
        "national_outcome_anatomy_ye_jun2026": national_anatomy,
        "national_anomaly_discovery": {
            "counts": {k: len(v) for k, v in discovery_lists.items()},
            "top_worst_charge_deficits": discovery_lists["worst_charge_deficits"][:15],
            "top_worst_no_suspect_outliers": discovery_lists["worst_no_suspect_outliers"][:15],
            "top_worst_victim_attrition_outliers": discovery_lists["worst_victim_attrition_outliers"][:15],
            "top_worst_evidential_suspect_id_outliers": discovery_lists["worst_evidential_suspect_id_outliers"][:15],
            "top_positive_deviants_charge": discovery_lists["positive_deviants_charge"][:15],
            "by_offence_highlights": by_offence_highlights,
        },
        "force_profiles": force_profiles,
        "ye26_force_anatomy": ye26_force_anatomy,
        "periods": model_store,
    }

    json_path = RESULTS_DIR / "all_crime_revised.json"
    json_bytes = json.dumps(payload, allow_nan=False, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_path.write_bytes(json_bytes)
    sha = hashlib.sha256(json_bytes).hexdigest()

    print(f"=== UK Crime Observatory v0.2.0 — All-Crime Statistical Engine Complete ===")
    print(f"Runtime: {elapsed:.3f}s (<35s budget: {'PASS' if elapsed < 35 else 'FAIL'}) | Models fitted: {n_models_fitted}")
    print(f"Outputs: {json_path} ({len(json_bytes)/1024/1024:.2f} MB, sha256={sha[:16]}...), {csv_path} ({csv_rows} rows)")
    print("\n8-Model 4-Chain MCMC Cross-Validation:")
    for mk, mv in mcmc_validation.items():
        print(
            f"  {mk:40s} | Rhat={mv['max_split_rhat']:.5f} | tau: MCMC={mv['tau_mcmc_mean']:.4f} vs AGHQ={mv['tau_aghq_mean']:.4f} "
            f"| max_mean_diff={mv['max_abs_mean_diff_pp']:.4f}pp | pass={mv['parity_pass']}"
        )
    print("\nTop 8 Worst Charge Deficits (2-yr pending-robust, atomic offences):")
    for i, x in enumerate(discovery_lists["worst_charge_deficits"][:8], 1):
        print(f"  {i}. {x['force']:22s} | {x['offence']:32s} | chg={x['raw_pct']:5.1f}% (exp {x['exp_pct']:5.1f}%) | gap={x['shrunk_gap_pp']:+5.1f}pp | max={x['pend_max_pp']:+5.1f}pp | z_od={x['z_od']:+5.2f}")
    print("\nTop 8 Worst Victim Attrition O14+16 Outliers (2-yr pending-robust):")
    for i, x in enumerate(discovery_lists["worst_victim_attrition_outliers"][:8], 1):
        print(f"  {i}. {x['force']:22s} | {x['offence']:32s} | o14+16={x['raw_pct']:5.1f}% (exp {x['exp_pct']:5.1f}%) | gap={x['shrunk_gap_pp']:+5.1f}pp | min={x['pend_min_pp']:+5.1f}pp | z_od={x['z_od']:+5.2f}")
    print("\nTop 8 Positive-Deviant High-Charge Forces (2-yr pending-robust, atomic offences):")
    for i, x in enumerate(discovery_lists["positive_deviants_charge"][:8], 1):
        print(f"  {i}. {x['force']:22s} | {x['offence']:32s} | chg={x['raw_pct']:5.1f}% (exp {x['exp_pct']:5.1f}%) | gap={x['shrunk_gap_pp']:+5.1f}pp | min={x['pend_min_pp']:+5.1f}pp | z_od={x['z_od']:+5.2f}")


if __name__ == "__main__":
    main()
