# Statistical Methodology Specification — UK Crime & Justice Open Observatory

**Version:** `1.0.0` · **Date:** 27 December 2026 · **Deterministic Seed:** `20261227`  
**Primary Engine:** [`stats/national_observatory_model.py`](../stats/national_observatory_model.py) → [`results/national_observatory_results.json`](../results/national_observatory_results.json) & [`results/force_scorecards_ye_jun2026.csv`](../results/force_scorecards_ye_jun2026.csv)  
**Prospective Register:** [`stats/prospective_register.py`](../stats/prospective_register.py) → [`data/prospective_predictions.json`](../data/prospective_predictions.json)  
**Source Release:** Home Office Police Recorded Crime & Outcomes Open Data Tables (released `22 October 2026`, Open Government Licence v3.0) + Home Office Most Similar Forces (MSF) July 2026 Annex B + Live Police.uk Open API (`data/police_uk_health.json`).

---

## 1. Statistical Honesty & Non-Negotiable Guardrails

Every figure, API response, CSV export, and web scorecard produced by the Observatory obeys five non-negotiable statistical guardrails:

1. **Always carry period, geography, outcome code, denominator, and QA status.** Never collapse Home Office England & Wales territorial figures with Police Scotland (different statutory counting rules), PSNI (Northern Ireland), or British Transport Police (non-territorial).
2. **Never silently drop QA-flagged forces.** Humberside Police exhibits negative pending counts in Home Burglary offence code `28K` across all five quarters (`2025-06` through `2026-06`) alongside a Home Office 2024/25 comparability flag. Humberside is excluded from the 42-force hierarchical pooling and national/MSF comparator pools, **and explicitly retained as force #43 in every table with raw counts and a clear QA flag**.
3. **Always report the full four-part outcome simplex alongside worst-case pending bounds:**
   $$\text{No Suspect (Outcome 18)} + \text{Charge/Summons (Outcome 1)} + \text{Pending (Outcome 0)} + \text{Other Outcomes (14/15/16/OOCD/etc.)} = 100\%$$
   A low Outcome 18 rate caused by a `37.2%` pending backlog (e.g., Avon & Somerset Shoplifting) or heavy use of Outcome 14/16 ("evidential difficulties / victim does not support action") is **not** equivalent to high charge performance.
4. **Never infer causality, officer negligence, or hidden crime prevalence from descriptive administrative outcomes.** Police-recorded figures exclude the unreported "dark figure" (especially severe in shoplifting and rural outbuildings). High charge rates can coexist with selective reporting of CCTV-rich or detained incidents.
5. **Distinguish overlapping rolling windows from disjoint cohorts.** `March 2026` (`2025-06`..`2026-03`) and `June 2026` (`2025-09`..`2026-06`) share nine months and are **not independent**. All 2-year persistence claims use strictly disjoint annual cohorts (`YE June 2025` vs `YE June 2026`).

---

## 2. Denominators, Offence Groupings & Astra Pilot Parity

### 2.1 Three Home Office Denominators (All Preserved Separately)

For every force $j$, offence group $g$, and 12-month window $T$, the engine computes and publishes all three official denominators:

| Basis | Numerator | Denominator | Exact Interpretation & Caveat |
|---|---|---|---|
| **1. Recorded Cohort (Primary)** | Outcomes for offences recorded in $T$ (col. L) | All offences recorded in $T$ ($n_j$) | Cohort-consistent; sensitive to immature pending cases (Outcome 0). Always pair with worst-case pending bounds. |
| **2. Assigned-Only Cohort** | Outcomes for offences recorded in $T$ (col. L) | $n_j - \text{pending}_j$ | Excludes open cases; quick-to-close outcomes (e.g., rapid no-suspect closures) dominate early snapshots. |
| **3. Period Closures** | Outcomes for investigations closed in $T$ (col. M) | All investigations closed in $T$ ($m_j$) | Includes older offences recorded before $T$; useful for court/charging throughput, cannot be divided by $n_j$. |

### 2.2 Offence Group Definitions (Exact Home Office Codes)

| Offence Group | Home Office Codes | YE June 2026 Clean 42-Force $n$ | Key Measurement Caveat |
|---|---|---:|---|
| **All burglary** | `28I–28L, 29B` + `28M–28P, 29C` + `30C, 30D, 31A` + 14 legacy codes (`28..31`) | `217,484` | Vulnerable to category mix distortion (direct standardisation flips 4 forces). |
| **Home burglary** | `28I, 28J, 28K, 28L, 29B` | `111,879` | Code `28K` carries Humberside's 5 negative pending cells (QA withheld). |
| **Burglary of an unconnected building** | `28M, 28N, 28O, 28P, 29C` | `37,868` | Sheds, garages, outbuildings; rare codes `28P` (`n=69`) & `29C` (`n=98`) trigger sparse MSF strata. |
| **Business and community burglary** | `30C, 30D, 31A` | `67,735` | Dominant share (`89%+`) in City of London (`n=384`). |
| **Shoplifting** | `46` | `503,528` | Severe retail dark figure; Avon & Somerset `37.22%` pending backlog distorts raw rankings. |
| **Theft from the person** | `39` | `103,983` | **`72.7%` in Metropolitan Police.** Does **not** isolate mobile phones (mixes wallets/bags; omits robbery/burglary phones). |
| **Robbery of personal property** | `34B` | `55,139` | Slow maturation (`11.59%` pooled pending, up to `24.85%` in Gwent); `41.9%` in Met Police. |

### 2.3 Exact Astra Pilot Parity Verification Gate

On every execution, `verify_astra_parity()` asserts 100% numeric equivalence with [`data/astra_pilot_ref/verify.py`](../data/astra_pilot_ref/verify.py):
- `602` rows in `outcomes.csv`, `6,450` cells in `by_code.csv`, `5` negative pending cells (all Humberside `28K`), `252` rows in `mix.csv`, `1,008` in `stability.csv`, `672` in `pending.csv`, `328` in `peers.csv`.
- **Dorset YE June 2026 benchmarks:** All burglary `74.4%` recorded (`1,736/2,333`), `80.0%` assigned-only (`1,736/2,170`), `75.1%` closures (`1,830/2,438`); Home `62.5%` (`549/879`, `70` charges); Unconnected `92.3%` (`552/598`, `5` charges, `17` pending); Business `74.2%` (`635/856`, `48` charges); Same-mix reversal `71.3%` vs pooled `71.9%`; Unconnected pending lower bound `+1.7260 pp` (vs 41 forces) and `+1.7014 pp` (vs 7 MSF peers at `85.03%`).
- Recomputed engine parity across all `292` OK `peers.csv` cells (`max abs error = 0.000000 pp`) and all `pending.csv` cells (`max abs error = 0.000052 pp`).

---

## 3. Case-Mix Standardisation & Most Similar Forces (MSF)

### 3.1 Direct Standardisation (All-Burglary Mix Reversal)

Let $w_c = \frac{\sum_{j \in \mathcal{F}_{42}} n_{j,c}}{\sum_{j \in \mathcal{F}_{42}, c'} n_{j,c'}}$ denote the pooled 42-force share of current burglary category $c \in \{\text{Home } 51.44\%, \text{Unconnected } 17.41\%, \text{Business } 31.15\%\}$ ($N = 217,482$). Force $j$'s same-mix directly standardised rate is:
$$\hat{r}_j^{\text{direct}} = \sum_{c=1}^{3} w_c \frac{y_{j,c}}{n_{j,c}}$$
Comparing $\hat{r}_j^{\text{direct}}$ against the pooled benchmark (`71.87%`) flips the sign of **four forces**: Wiltshire (`74.9% → 70.9%, −3.97 pp`), Suffolk (`73.7% → 69.7%, −3.95 pp`), Dorset (`74.4% → 71.3%, −3.10 pp`), and Essex (`71.4% → 71.9%, +0.52 pp`), while shifting City of London by `+18.77 pp` (`52.7% → 71.5%`).

### 3.2 Leave-One-Out Exact Code × Quarter Indirect Standardisation

For hierarchical modelling, each force $j \in \mathcal{F}_{42}$ is benchmarked at its **own** offence-code and recording-quarter mix using the remaining 41 clean forces:
$$E_j^{(m)} = \sum_{q \in T} \sum_{c \in \mathcal{C}_g} n_{j,q,c} \cdot \frac{\sum_{i \neq j} y_{i,q,c}^{(m)}}{\sum_{i \neq j} n_{i,q,c}}, \qquad p_{0,j}^{(m)} = \frac{E_j^{(m)}}{n_j}$$
Where a single legacy-code cell has zero exposure outside force $j$ (precisely 2 cells nationwide in `All burglary`: Metropolitan Police `2025-09/28F` [`n=1`] and Gloucestershire `2026-06/28E` [`n=1`]), the engine preserves `astra_exact_qa = "No comparable stratum"` while pooling that single legacy offence against the quarter's 41-force group rate (`expected_stratum_mode = "exact_with_1_legacy_fallback"`).

### 3.3 Home Office July 2026 MSF 7-Peer Comparator

Using the exact 41-force Home Office July 2026 Annex B peer lists (`peers.csv`; City of London has no MSF group; Humberside excluded from both target and peer pools, leaving 6–7 clean peers per force), we compute the exact indirect MSF expected count $E_{j,\text{MSF}}^{(m)}$ across all 7 offence groups and both windows. When a rare sub-code (`28P`/`29C`) has zero offences in force $j$'s 7 peers during one quarter, `msf_strict_qa = "No comparable stratum"` is preserved alongside a quarter-stratified category-pooled MSF fallback (`msf_stratum_mode = "exact_with_quarter_group_fallback"`). Note: MSF groups were constructed on weighted crime & ASB prevalence rather than investigative outcomes, so MSF gaps serve as a structured sensitivity check rather than a causal benchmark.

---

## 4. Full Hierarchical Bayesian Logit-Normal Model (AGHQ + MCMC Verified)

To eliminate small-denominator noise (e.g., City of London `11/11 = 100.0%` in Unconnected Buildings or `21/28 = 75.0%` in Home Burglary) while preserving true institutional signal, we fit a **Hierarchical Logit-Normal Random-Effects Model with Exact Case-Mix Offset** independently for each `(period, offence_group, metric)` across the $J = 42$ clean forces:

$$y_j \mid p_j \sim \operatorname{Binomial}(n_j, p_j), \qquad \operatorname{logit}(p_j) = \eta_{0,j} + \mu + \delta_j, \qquad \delta_j \sim \mathcal{N}(0, \tau^2)$$
$$\eta_{0,j} = \operatorname{logit}(p_{0,j}), \qquad \mu \sim \mathcal{N}(0, 1^2), \qquad \tau \sim \operatorname{HalfNormal}(0, 0.5^2)$$

### 4.1 Fast Exact Adaptive Gauss-Hermite Quadrature (AGHQ) & Full Posterior Sampling

1. **Exact Marginal Likelihood via 15-Point Adaptive Gauss-Hermite Quadrature (Liu & Pierce 1994):** For any $(\mu, \log\tau)$, we locate every force's exact conditional mode $\hat{\delta}_j$ and curvature $\hat{s}_j = [n_j \hat{p}_j(1-\hat{p}_j) + \tau^{-2}]^{-1/2}$ via 7 vectorized Newton-Raphson iterations, then integrate $\delta_j$ on the adaptive nodes $\delta_{j,k} = \hat{\delta}_j + \sqrt{2}\hat{s}_j z_k$. Unlike non-adaptive quadrature (which suffers integration ripples when $n_j > 20,000$ makes the likelihood far narrower than $\tau$), AGHQ is machine-precision exact across all $n_j \in [10, 10^6]$.
2. **Hyperparameter Uncertainty Propagation:** After locating the MAP $(\hat{\mu}, \log\hat{\tau})$ via BFGS, we evaluate the exact marginal posterior $p(\mu, \log\tau \mid y)$ over a $15 \times 15 = 225$-point grid spanning $\pm 4.2$ Hessian standard errors, draw $S = 3,000$ independent $(\mu^{(s)}, \tau^{(s)})$ pairs, and draw $\delta_j^{(s)} \mid y_j, \mu^{(s)}, \tau^{(s)}$ via exact vectorized inverse-CDF sampling on an 81-point adaptive grid ($\pm 7\hat{s}_j$). Every posterior summary has **exact `ESS = 3,000`** with zero autocorrelation.
3. **Posterior Summaries:** From $p_j^{(s)} = \operatorname{expit}(\eta_{0,j} + \mu^{(s)} + \delta_j^{(s)})$ and $\Delta_j^{(s)} = 100(p_j^{(s)} - p_{0,j})$, we report the shrunken posterior mean, 95% credible interval, analytical shrinkage weight $W_j = \hat{\tau}^2 / (\hat{\tau}^2 + [n_j p_{0,j}(1-p_{0,j})]^{-1})$, and exact exceedance probabilities $P(\Delta_j > +2\text{pp} \mid y)$, $P(\Delta_j > +5\text{pp} \mid y)$, $P(\Delta_j < -2\text{pp} \mid y)$, and $P(\Delta_j < -5\text{pp} \mid y)$.

### 4.2 Independent 4-Chain MCMC Cross-Validation Gate

Every execution cross-validates the fast AGHQ sampler against an independent **4-chain Interwoven Metropolis-within-Gibbs MCMC** (`1,200` warmup + `2,000` thinned post-warmup draws per chain = `8,000` draws) on two flagship YE June 2026 offences:

| Flagship Offence (`no_suspect`, YE June 2026) | Max Split-$\hat{R}$ (4 chains) | $\hat{\tau}_{\text{MCMC}}$ | $\hat{\tau}_{\text{AGHQ}}$ | Max Force Mean Diff | Parity Gate (`Rhat<1.01`, `diff<0.25pp`) |
|---|---:|---:|---:|---:|---|
| **Home burglary** ($J=42$, $n=111,879$) | `1.00242` | `0.35391` | `0.35553` | `0.0687 pp` | **PASS** |
| **Unconnected residential building** ($J=42$, $n=37,868$) | `1.00203` | `0.51234` | `0.50984` | `0.1604 pp` | **PASS** |

### 4.3 YE June 2026 National Hyperparameter & Dispersion Summary (42 Clean Forces)

| Offence Group | Total $n$ | Outcome 18 Pooled (Median) | $\hat{\tau}_{\text{Bayes}}$ | $\hat{\tau}_{\text{OD}}$ (Spiegelhalter) | Charge Pooled (Median) | FDR $q<0.05$ (OD / Binom) |
|---|---:|---:|---:|---:|---:|---:|
| **All burglary** | `217,484` | `71.87%` (`69.77%`) | `0.332` | `0.229` | `6.15%` (`6.07%`) | `6 / 33` |
| **Home burglary** | `111,879` | `67.80%` (`63.46%`) | `0.356` | `0.267` | `5.82%` (`6.01%`) | `4 / 34` |
| **Unconnected building** | `37,868` | `86.68%` (`87.74%`) | `0.510` | `0.350` | `2.32%` (`1.80%`) | `6 / 23` |
| **Business & community** | `67,735` | `70.32%` (`69.47%`) | `0.328` | `0.217` | `8.84%` (`9.25%`) | `4 / 27` |
| **Shoplifting** | `503,528` | `51.43%` (`49.36%`) | `0.411` | `0.288` | `24.21%` (`27.43%`) | `4 / 36` |
| **Theft from the person** | `103,983` | `84.25%` (`65.62%`) | `0.731` | `0.974` | `0.93%` (`1.54%`) | `3 / 40` |
| **Robbery (personal)** | `55,139` | `51.35%` (`37.43%`) | `0.483` | `0.371` | `6.05%` (`7.57%`) | `6 / 37` |

---

## 5. Dual Funnel-Plot Z-Scores, Multiplicity (FDR) & Pending-Bound Proof

### 5.1 Classical Binomial vs. Spiegelhalter Overdispersed Funnel Z-Scores

With large police-force denominators ($n_j \in [500, 93\,195]$), classical binomial funnel intervals flag tiny operationally trivial gaps. Following **Spiegelhalter (2005, *Statistics in Medicine*)**, we report both:

1. **Classical Binomial Z-score:**
   $$z_j^{\text{bin}} = \frac{\hat{p}_j - p_{0,j}}{\sqrt{p_{0,j}(1-p_{0,j})/n_j}}$$
2. **Spiegelhalter 10%-Winsorized Overdispersion-Adjusted Z-score:** Winsorizing $z_j^{\text{bin}}$ at the 10th/90th percentiles prevents extreme institutional outliers (such as Metropolitan Police Shoplifting) from inflating the dispersion estimate and masking themselves. The moment-matched additive logit-scale variance $\hat{\tau}_{\text{OD}}^2 = \max\!\left(0,\; \frac{\sum (z_{j,\text{win}}^{\text{bin}})^2 - (J-1)}{\sum w_j - (\sum w_j^2)/(\sum w_j)}\right)$ with $w_j = n_j p_{0,j}(1-p_{0,j})$ yields:
   $$z_j^{\text{OD}} = \frac{\hat{p}_j - p_{0,j}}{\sqrt{\frac{p_{0,j}(1-p_{0,j})}{n_j} + \hat{\tau}_{\text{OD}}^2 \big[p_{0,j}(1-p_{0,j})\big]^2}}$$
3. **Multiplicity Control:** Exact two-sided normal $p$-values are adjusted across all $J = 42$ clean forces via the **Benjamini–Hochberg step-up FDR** procedure (`fdr_q_binomial`, `fdr_q_overdispersed`).

### 5.2 Exact Worst-Case Pending-Bounds Proof

Holding denominators $n_j$ and all already-assigned decisions fixed, suppose every pending offence in force $j$ ($P_j$) and every weighted pending offence in the comparator pool ($E_j^{\text{pend}}$) is eventually assigned to outcome $m$ or not-$m$ in the most adversarial possible way:
- **Lower bound on gap (`pending_min_gap_pp`):** Assume `0` of force $j$'s pending offences receive outcome $m$, while `100%` of the comparator's expected pending offences receive outcome $m$:
  $$\Delta_{j,\min} = \frac{100}{n_j}\Big(y_j - E_j^{(m)} - E_j^{\text{pend}}\Big)$$
- **Upper bound on gap (`pending_max_gap_pp`):** Assume `100%` of force $j$'s pending offences receive outcome $m$, while `0%` of the comparator's expected pending offences receive outcome $m$:
  $$\Delta_{j,\max} = \frac{100}{n_j}\Big(y_j - E_j^{(m)} + P_j\Big)$$
Because $E_j^{\text{pend}} \ge 0$ and $P_j \ge 0$, it holds unconditionally that $\Delta_{j,\min} \le \Delta_j^{\text{obs}} \le \Delta_{j,\max}$ with bound width $\frac{100}{n_j}(P_j + E_j^{\text{pend}})$. A force is classified **`2YR_DISJOINT_PENDING_ROBUST`** if and only if $\Delta_{j,\min} > 0$ (for Outcome 18 excess, or $\Delta_{j,\max} < 0$ for Charge deficit) in **both** disjoint cohorts (`YE June 2025` and `YE June 2026`). These bounds cover only pending-case assignment uncertainty; they do not cover retroactive reclassification, reopening, or unreported offences.

---

## 6. Module 2 (`Recovery Intelligence`) — Carns Phase 4 Engine Integration

The verified statistical engines built for Founding Case Study #1 (Carns Phase 4, deterministic seed `20261224`) integrate directly into Module 2 inside a **strictly separate, partner-hosted UK GDPR Art. 10 environment** at **£0 marginal compute cost** (`<0.5s` per query in pure NumPy/SciPy):

- **Reich–Porter (2015) CRP Bayesian Crime Linkage:** Out-of-sample validation across `19` zero-overlap court-convicted UK burglary series (`118` pairs) achieved `Hits@1 = 89.5%`, `Hits@5 = 94.7%`, `MRR = 0.9269 [0.807, 1.000]`, beating `Nearest-by-Time` (`p = 0.0214`) and `Nearest-by-Distance` (`p = 0.0004`), while estimating `P(DOR-15 singleton) = 80.8%–95.0%` (`max Rhat = 1.0007`). Because `89.5%` (`17/19`) of series lacked pre-linkage public appeals, this engine is deployed **strictly inside internal police RMS**, never for public attribution.
- **Log-Normal Competing-Risks Survival Clock (Aalen–Johansen CIF):** Validated on `n = 62` primary UK & Commonwealth recovery cases (`2005–2026`; Exponential rejected $\Delta\text{AICc} = 41.90, p = 2.0\times 10^{-10}$; medals vs watches `[dumped+online]` vs `[pawn+raid]` $\text{OR} = 36.7, p = 0.00098$) to calibrate lawful, item-specific alert horizons without reporting raw archival shares as unconditional victim recovery odds.
- **Prior-Robust Bayesian VoI / EVSI (`1,000` Dirichlet + `±25%` likelihood perturbations):** Decouples scene-evidence triage (`CCTV/ANPR 0.381b`, `DNA/footwear 0.369b`) from recovery triage (`disposal sighting 0.700b`, `serial/hallmark match 0.261b`) to power the 48-hour Assisted First-Report Evidence Checklist pilot.

---

## 7. Cryptographic Prospective Prediction Register Protocol

To prevent post-hoc hypothesis fishing (*HARKing*), [`stats/prospective_register.py`](../stats/prospective_register.py) commits **10 falsifiable quantitative predictions** (`PRED-2026-01` through `PRED-2026-10`) prior to the release of Home Office `YE September 2026` (Jan 2027), `YE December 2026` (Apr 2027), `YE June 2027` (Oct 2027), and Police.uk `2026-11..2027-01` updates:

1. **Genesis Commitment:** `genesis_hash = SHA256(canonical_json(genesis_seed))`, anchoring the exact SHA-256 digests of `results/national_observatory_results.json` and `data/police_uk_health.json`.
2. **Linear Hash Chain:** For each prediction $i = 1, \dots, 10$,
   $$h_{\text{payload},i} = \text{SHA256}(\text{canonical\_json}(\text{spec}_i)), \qquad h_{\text{chain},i} = \text{SHA256}(h_{\text{chain},i-1} \mathbin{\|} \text{"|"} \mathbin{\|} h_{\text{payload},i})$$
   where $h_{\text{chain},0} = \text{genesis\_hash}$ and $\text{root\_hash} = h_{\text{chain},10}$.
3. **Immutable Audit Rule:** Falsified predictions are never edited or deleted; adjudications are appended as new hash-chained records once official releases arrive.
   - **Genesis Hash (`2026-12-27`):** `14741f7b5a9bda9ef981d38ea135ccf2fc491cae6f2a25b0dfac7b25bb14b012`
   - **Root Hash (`PRED-2026-01..10`):** `7df9bcb1a3fc3d9581d42259376e56fa69ea9061fc2b3af0dca8fe00a46f55ea`

---

## 8. Runtime Benchmark & GitHub Actions Budget

| Pipeline Script | Hardware Benchmark (Standard CPU) | GitHub Actions `ubuntu-latest` (2-vCPU) Est. | Budget (`<30s`) |
|---|---:|---:|---|
| `stats/national_observatory_model.py` (28 AGHQ models × 3,000 draws + 2× 4-chain MCMC cross-val + parity + CSV/JSON) | **`11.09 s`** | `~15–19 s` | **PASS** |
| `stats/prospective_register.py` (10-entry SHA-256 chain + self-verify) | `0.11 s` | `<0.3 s` | **PASS** |
| `stats/generate_figures.py` (4 × 300-DPI PNG plates) | `3.10 s` | `~5 s` | **PASS** |
| **Total End-to-End Statistical Refresh** | **`14.30 s`** | **`~20–24 s`** | **PASS (`<30s`)** |
