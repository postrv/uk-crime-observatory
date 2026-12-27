# Retrospective validation of recurrence screening

Before any recurrence screen is used operationally to guide analyst review, it must be evaluated retrospectively against historical cases whose links were independently established (see [Local pattern review](PATTERN_REVIEW.md#hand-off-and-validation)). Agreement with statistical reference implementations and passing unit tests establish software correctness only; they do **not** measure investigative effectiveness.

This repository provides two complementary validation components:

1. **Authorised Police Partner Offline Harness ([`stats/validate_partner_series.py`](../stats/validate_partner_series.py))** — a pure Python standard-library CLI (`0` external dependencies, `0` network calls) designed to run strictly inside approved police analytical environments on local anonymised aggregate ground-truth tables.
2. **Public Semi-Synthetic & Null-Calibration Benchmark ([`stats/retrospective_validation.py`](../stats/retrospective_validation.py))** — a reproducible benchmark (`seed=20261227`) on real 36-month multi-force Police.uk anonymised street-level backgrounds comparing flag rates with shuffled timing and measuring recovery of synthetic series in fixed periods. These public reports lack verified linkage labels.

---

## Legal and data-protection boundary (DPA 2018 / UK GDPR Art. 10)

- **No personal data** (offender names, victim details, addresses, PNC IDs, case narratives or operational intelligence) may enter this repository, the public website, or any synced folder.
- Authorised police partners running `stats/validate_partner_series.py` must work strictly offline inside approved police infrastructure and supply only opaque non-identifying codes (`incident_id`, `site_id`, `series_id`).
- The CSV parser enforces strict opaque-token validation (`^[A-Za-z0-9_-]+$`), rejects extra columns, spaces, free text, malformed dates and contradictory statuses, and **never echoes raw rejected cell values** in error messages.

---

## Input schema for authorised partners

Supply a UTF-8 CSV with the exact six columns below (plus optional 7th column `force_id` for cross-force holdout):

| Column | Format | Rules |
| --- | --- | --- |
| `incident_id` | Opaque token (`^[A-Za-z0-9_-]{1,32}$`) | Unique per row; never a live crime reference or personal ID |
| `site_id` | Positive integer or opaque token (`^[A-Za-z0-9_-]{1,24}$`) | Snapped street ID or anonymised location code |
| `month` | `YYYY-MM` | Calendar month of incident |
| `category` | Lowercase slug (`^[a-z][a-z0-9_-]{1,39}$`) | Offence category (e.g. `burglary`, `vehicle-crime`, `shoplifting`) |
| `series_id` | Empty `""` or opaque token (`^[A-Za-z0-9_-]{1,32}$`) | Empty for background incidents; shared opaque code for linked series |
| `confirmation_status` | `confirmed \| possible \| rejected \| unresolved` | Must stay identical for all rows sharing a `series_id`; background rows may be `unresolved` or `rejected` (blank normalises to `unresolved`) |
| `force_id` *(optional)* | Lowercase slug (`^[a-z0-9][a-z0-9_-]{0,39}$`) | Required for `--holdout-split cross-force` or `both` |

Keep `confirmed`, `possible`, `rejected` and `unresolved` strictly distinct. The absence of a known link is treated as `unresolved`, never as confirmed non-linkage unless investigation excluded it.

---

## Try the fictional synthetic example

Run from the repository root (or an extracted Analyst Kit folder) using Python 3.10+ / 3.12 stdlib only:

```sh
python3 stats/validate_partner_series.py docs/example_partner_series.csv
python3 stats/validate_partner_series.py docs/example_partner_series.csv --review-budget 10
python3 stats/validate_partner_series.py docs/example_partner_series.csv --holdout-split cross-force --holdout-forces beta_force
python3 stats/validate_partner_series.py docs/example_partner_series.csv --json
```

The [fictional example](example_partner_series.csv) contains two synthetic forces (`alpha_force`, `beta_force`), chronic Poisson hotspot streets, ordinary residential streets, training-period series, one boundary-straddling series (`SER-BND-01`), five held-out confirmed series, one `possible` series and one `rejected` series.

---

## Anti-leakage holdout rules

The harness enforces **whole-series-grouped holdout**:

- **Temporal holdout (`--holdout-split temporal`, default):** Reserves later calendar months (default last 40%, minimum 3 months, or explicit `--cutoff-month YYYY-MM`) strictly for evaluation.
- **Cross-force holdout (`--holdout-split cross-force`):** Reserves one or more whole forces (`--holdout-forces`) strictly for evaluation.
- **Combined holdout (`--holdout-split both`):** Evaluates only on later months inside held-out forces, while train consists strictly of earlier months inside non-held-out forces.
- **Boundary quarantine:** Any linked series whose incidents span the temporal cutoff or force boundary is quarantined from **both** train and test and reported explicitly in `holdout.quarantined_boundary_series`. The evaluation keeps unassigned background incidents within the test region. It removes quarantined series, including their incidents within test months.

---

## Screen parity and head-to-head baselines

On the held-out split, `stats/validate_partner_series.py` runs a **Python implementation of [`site/recurrence.js`](../site/recurrence.js)** (same-month and adjacent-month unordered pairs preserving category × site × month margins, non-consecutive month gap barrier, Mulberry32 `0x5e1734ad` partial Fisher-Yates shuffles for `B = 999` draws, Holm step-down across the two timings, and exact leave-one-site-out sensitivity).

It compares the recurrence screen head-to-head at the **exact same review budget `K`** against:

1. **Simple Busy-Location Baseline:** Ranks top locations by raw incident count across the evaluation period (breaking ties by window count) without temporal burst conditioning. This directly tests whether margin-conditioned recurrence adds value over simply inspecting chronic hotspots.
2. **Workload-Matched Random Sampling:** Computes the **exact closed-form hypergeometric expectation** of distinct confirmed series recovered when sampling $K$ of $M$ candidate windows uniformly without replacement:
   $$\mathbb{E}[\text{series recovered} \mid K] = \sum_{g=1}^{G} \left(1 - \frac{\binom{M - m_g}{K}}{\binom{M}{K}}\right)$$
   alongside a deterministic 500-draw Monte Carlo 95% interval.

Both **site-window triage** (authorised offline location-period ranking) and **period-window triage** (exact [`site/recurrence.js`](../site/recurrence.js) calendar windows, tracking whether the public `sites >= 3` disclosure safeguard suppresses concentrated 1–2 site series) are reported.

---

## Auditing unflagged periods

Evaluating only flagged windows introduces verification bias and hides missed series. Use `--audit-unflagged-frac` (default `0.25`) to draw a deterministic stratified sample of unflagged windows and compute a Horvitz–Thompson estimate of missed positive windows and approximate uncertainty bounds (see [Operational investigative value](INVESTIGATIVE_VALUE.md)). If zero or fewer than 20 unflagged windows are audited, the tool emits an explicit methodological warning.

---

## Empirical benchmark on real 36-month Police.uk backgrounds (`2023-11..2026-10`)

Running [`stats/retrospective_validation.py`](../stats/retrospective_validation.py) (`seed=20261227`, `B=999` permutations matching [`site/recurrence.js`](../site/recurrence.js)) on `37,311` real Police.uk anonymised street-level events across 4 distinct E&W forces with 36/36 complete uploads (`West Midlands`, `West Yorkshire`, `Avon and Somerset`, `Northumbria`; 8 force-category panels) yields the reproducible results in [`results/retrospective_validation_results.json`](../results/retrospective_validation_results.json):

### A. Flag rates with shuffled timing and in observed reports

| Horizon | Exchangeable month-label null (Holm $\alpha=0.05$) | Real un-injected Police.uk windows | Mean same-month ratio |
| --- | ---: | ---: | ---: |
| **6-month windows** | `9/240` (**3.8%**, calibrated $\le 5\%$) | `43/48` (**89.6%**, 95% CI `[77.8%, 95.5%]`) | `1.42` |
| **12-month windows** | `3/120` (**2.5%**, calibrated $\le 5\%$) | `24/24` (**100.0%**, 95% CI `[86.2%, 100.0%]`) | `1.55` |

The simulated null flag rates are consistent with the nominal 5% threshold. The observed urban windows frequently pass the same screen. The 95% Wilson ranges treat windows as independent, although windows share city environments. Repeat victimisation, retail surges, recording batches and genuine series could all contribute. Public labels cannot distinguish these explanations or measure the false-positive rate. A low p-value alone is insufficient to prioritise review.

### B. Injecting artificial series into four city-centre backgrounds

For each of eight city-category combinations, three non-overlapping annual blocks each support eight simulations. The **192 trials reuse 24 backgrounds**. They do not represent 192 independent police investigations or a test on previously unseen forces.

Each trial adds one synthetic series of 4, 6, 10 or 15 reports. **The anchor is drawn from the bottom 85% of locations by background volume.** This can favour the recurrence method because the comparison strategy ranks by busiest location. Ties in background counts use the location key. The compact scenario uses one point and full reporting. The diluted scenario uses two or three points, preferring neighbours within 450 m and falling back to the nearest available. Its reporting probability is 80%, with a minimum of two reports retained. These assumptions are illustrative.

The offline ranking uses location and month windows. The public interface displays pooled periods and cannot reproduce that ranking directly. A window counts as positive when it contains at least two injected reports at the location. Several overlapping windows can count the same series. Recall counts each injected series once, while precision and decision curves count windows. For example, the top-three strategy finds **84 positive windows covering 55 series** across 576 reviews. All times assume 45 minutes per reviewed window. A background-only window scores as a miss for this simulation even if it could contain a genuine undetected link.

| Review budget | Recurrence Screen recall | Busy-Location Baseline recall | Exact Random recall | Recall lift vs Busy / Random | Recurrence minutes / series |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Top-1** | **17.7%** (`prec 17.7%`) | 9.4% (`prec 9.4%`) | 0.4% | **1.89×** / **42.9×** | `254 min` |
| **Top-3** | **28.6%** (`prec 14.6%`) | 9.4% (`prec 9.2%`) | 1.2% | **3.06×** / **23.3×** | `471 min` |
| **Top-5** | **36.5%** (`prec 11.4%`) | 9.4% (`prec 8.6%`) | 2.0% | **3.89×** / **17.9×** | `617 min` |
| **Mean AP proxy** | **0.134** | 0.064 | 0.0042 | **2.08×** / **32.3×** | — |

The legacy JSON field `mean_auprc` is a **fractional-tie average precision proxy**. It assigns tied positions fractional positive credit. For two tied items with one positive, the proxy is 0.50 whereas averaging exact average precision across random tie orders gives 0.75. The random reference is the mean positive fraction. These comparisons use the 191 trials with at least one positive window. The proxy uses excess counts or location volume alone, whereas the top-K rankings also use the flag or other tie-breakers. Interpret the top-K recovery counts first.

- **Snap-point dilution penalty:** Top-5 recall falls from **54.2%** (`AP proxy 0.208`) for compact 1-site series to **18.8%** (`AP proxy 0.059`, still `6.0×` above Busy Baseline `3.1%`) when Police.uk snapping splits a series across 2–3 nearby anchors with 20% reporting attrition.
- **Series-size dose response (Top-5):** `25.0%` (`size=4`, vs Busy `0.0%`), `33.3%` (`size=6`), `39.6%` (`size=10`), `47.9%` (`size=15`, vs Busy `22.9%`).
- **Background-volume drowning:** Top-5 recall reaches **75.0%** in moderate-volume Northumbria (`robbery`, `vehicle-crime`), **39.6%** in West Midlands (`burglary`, `vehicle-crime`) and **31.2%** in Avon & Somerset (`burglary`, `shoplifting`), but drops to **0.0%** in ultra-high-volume Leeds City Centre (`3,000–4,300` events/yr of shoplifting and violent crime), where 4–15 extra incidents are indistinguishable from ambient noise without MO/property fields.
- **Decision-curve net benefit (`p_t = 0.10`):** Recurrence Screen delivers positive net benefit (`+0.006` to `+0.013` per 100 hours of candidate capacity) while Busy-Location (`-0.001` to `-0.006`) and Review-All (`-14.37`) are negative.

---

## What public Police.uk data can and cannot recover

Even when an episodic linked series produces a detectable temporal burst on public Police.uk snapped street points:

- **Monthly date coarsening** collapses day-of-week, time-of-day and exact sequential ordering into calendar months.
- **Map-point snapping** pools unrelated premises onto shared street anchors and splits nearby series addresses across distinct snapped points.
- **Absence of MO, property, forensic and suspect fields** prevents confirming whether co-occurring reports share an offender, a repeat victim, a recording batch or unrelated opportunists.
- **Public appeals lag or omit most series:** In the parent Phase 4 retrospective audit of convicted residential burglary series, only **2 of 19** convicted series had a public police appeal issued prior to subsequent offences — in that selected sample. Independent validation requires police-held linkage records.
