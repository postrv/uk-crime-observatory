# Operational investigative value and decision-curve net benefit

Statistical significance (`p <= 0.05`) does not tell an analytical unit whether acting on a pattern screen saves or wastes analyst time. A screen that achieves high recall by flooding analysts with false leads can deliver **negative net benefit** once investigation costs and false-lead fatigue are accounted for.

This repository provides aligned, zero-dependency operational value calculators in both JavaScript and Python:

- **Universal JS module ([`site/investigative_value.js`](../site/investigative_value.js))** — browser (`window.InvestigativeValue`) and Node CJS/ESM, verified by [`site/test/investigative_value.test.mjs`](../site/test/investigative_value.test.mjs).
- **Offline Python CLI ([`stats/review_ledger.py`](../stats/review_ledger.py))** — pure Python standard-library ledger evaluator (`0` network calls) with shared metric tests against the JS module. The ledger also handles incomplete verification and stratified bootstrap intervals.

---

## Core operational metrics

Every review outcome logged in the offline ledger must keep three dispositions strictly distinct:

- `corroborated` — independent investigative corroboration of a genuine linked pattern or repeat-harm cluster.
- `false_lead` — review established no actionable link (e.g. recording batch, unrelated incidents sharing a snapped map point, benign volume fluctuation).
- `unresolved` — insufficient evidence to confirm or exclude a link. Never counted as corroborated and never silently dropped; conservative bounds report sensitivity when unresolved cases are treated as non-corroborated.

From these counts and logged `analyst_minutes`, the tools report:

1. **Empirical precision & false-lead rate** (both among resolved reviews and conservatively across all reviewed windows including unresolved).
2. **Unresolved share** of reviewed windows.
3. **Analyst minutes per corroborated discovery** (`total_analyst_minutes / corroborated`) and **yield per 100 spent analyst-hours**.
4. **Workload-matched lift** over a Simple Busy-Location Baseline (`baseline_rank_busy`) and over the expected yield from random review at the same budget.
5. **Horvitz–Thompson / stratified audit estimate of missed corroborated windows** with Wilson score and stratified bootstrap intervals. The nominal 95% ranges are approximate, especially for sparse or unequally sampled strata.

---

## Vickers–Elkin decision-curve net benefit for investigative triage

Following Vickers & Elkin (2006), let a candidate cohort contain $N$ review windows, and let a triage strategy flag windows yielding $\text{TP}$ corroborated findings and $\text{FP}$ false leads. Choose a **threshold probability** $p_t \in [0.02, 0.50]$, representing the minimum probability of a corroborated finding at which an analytical team considers spending a review slot worthwhile. Equivalently, $p_t$ fixes the team's maximum tolerable false-lead ratio:

$$\text{Max tolerable false leads per corroborated finding} = \frac{1 - p_t}{p_t}$$

For example, $p_t = 0.20$ corresponds to accepting at most $4$ false leads per corroborated discovery (odds weight $w(p_t) = \frac{p_t}{1 - p_t} = 0.25$). The dimensionless net benefit per candidate window is:

$$\text{NB}(p_t) = \frac{\text{TP}}{N} - \frac{\text{FP}}{N} \cdot \frac{p_t}{1 - p_t}$$

Scaling by the constant cohort capacity factor $\frac{6000}{m}$ (the number of review windows per $100$ analyst-hours when mean review time is $m$ minutes; default $m = 45$ min $\Rightarrow 133.\overline{3}$ windows / $100$ h) yields **net benefit scaled to 100 hours of candidate capacity**:

$$\text{NB}_{100\text{h}}(p_t) = \frac{6000}{m} \cdot \text{NB}(p_t)$$

The denominator remains the total number of candidate windows, including unreviewed ones. For example, a top-three review in the injection benchmark examines 576 of 300,370 candidate windows. The curve uses 300,370 as its denominator. For actual output per 100 hours spent, use the separate yield measure based on time logged for reviewed windows.

In the public simulator, a positive window contains at least two injected reports. A simulated miss means the window did not capture that injection. Real linkage is unknown. Targeting anchors outside the busiest 15% of locations can favour recurrence over the busy-location baseline. Several positive windows can describe the same injected series. Analyst duration is assumed. The simulation provides no estimate of time saved in police practice.

Because $\frac{6000}{m} > 0$ is a fixed constant across every strategy on the same cohort, $\text{NB}_{100\text{h}}(p_t)$ preserves every proper decision-curve dominance property:

- **Review-None** has $\text{NB}_{100\text{h}}(p_t) = 0$ everywhere.
- **Review-All** crosses $0$ at exactly $p_t = \pi$ (the cohort base rate of corroborated windows).
- For resolved binary outcomes, a screening strategy with at least one reviewed window has strictly positive net benefit if and only if its precision exceeds $p_t$ ($\text{PPV} > p_t$).
- **Modelled equivalent analyst hours saved per 100 candidate windows** relative to Review-All is $100 \cdot (\text{NB}_{\text{screen}} - \text{NB}_{\text{all}}) \cdot \frac{1 - p_t}{p_t} \cdot \frac{m}{60}$.

---

## Breakeven false-lead tolerance frontier

Given a screen's sensitivity $Se$ and false-positive rate $\text{FPR} = 1 - Sp$, algorithmic triage strictly beats **both** Review-None and Review-All at threshold $p_t$ if and only if the local base rate $\pi$ lies inside the operating band:

$$\pi_{\min}(p_t) = \frac{p_t \cdot \text{FPR}}{p_t \cdot \text{FPR} + (1 - p_t) \cdot Se} \;<\; \pi \;<\; \frac{p_t \cdot Sp}{p_t \cdot Sp + (1 - p_t) \cdot (1 - Se)} = \pi_{\max}(p_t)$$

Outside this band — when linked series are extremely rare ($\pi \le \pi_{\min}$) or when false-positive rates are high ($Se \le \text{FPR}$) — screening wastes analyst capacity compared with not running the screen (or reviewing all high-priority queues directly when $\pi \ge \pi_{\max}$).

---

## Using the offline review ledger CLI

Prepare a local aggregate CSV inside an approved environment with exact columns:

```text
window_id,flagged_by_screen,sampled_unflagged_audit,disposition,analyst_minutes,baseline_rank_busy[,stratum]
```

- `window_id`: unique opaque code (`^[A-Za-z0-9_-]{1,32}$`). Never include street names, postcodes, crime numbers or identities.
- `flagged_by_screen`, `sampled_unflagged_audit`: mutually exclusive `0` or `1`.
- `disposition`: `corroborated`, `false_lead`, or `unresolved` for reviewed windows; `not_reviewed` (or blank) with `analyst_minutes=0` for unreviewed windows.
- `analyst_minutes`: integer `0..10000`.
- `baseline_rank_busy`: positive integer rank under the simple busy-location baseline (1 = busiest).

Run on the [fictional synthetic ledger](example_review_ledger.csv):

```sh
python3 stats/review_ledger.py docs/example_review_ledger.csv
python3 stats/review_ledger.py docs/example_review_ledger.csv --minutes-per-window 45 --json
```

If your operational CSV records only reviewed and audited rows (omitting `not_reviewed` rows), supply the total unflagged cohort count explicitly via `--total-unflagged N`.

### Verification-bias guardrails

If zero unflagged windows are audited (`NO_UNFLAGGED_AUDIT`) or fewer than 20 unflagged windows are audited (`UNDERPOWERED_UNFLAGGED_AUDIT`), the tool emits an explicit warning. Without an adequately powered stratified audit of unflagged windows, missed series, cohort prevalence and Review-All net benefit cannot be reliably estimated.

### Handling partial verification

Provide exactly one reviewed window per busy rank from 1 through K, where K is the number flagged by the screen. Missing or duplicated ranks and unreviewed top-K windows suppress the busy baseline, its decision curve and comparative lift. A reviewed but unresolved window is retained separately. Estimating outcomes at busy sites from the average unflagged rate could erase differences between the strategies.

Within each stratum the audit assumes a representative random sample with known population size. When a non-empty stratum has no audit, the ledger warns and withholds cohort prevalence, the review-all comparator and the breakeven band. Any remaining missed-window estimates cover sampled strata only. Repeat the audit for full coverage before interpreting the bounds. A count of missed windows cannot establish the number of distinct missed series.
