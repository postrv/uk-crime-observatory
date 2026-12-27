# Can a forecast distinguish a change in reporting from a change in crime?

**A reporting delay alone produced new alerts in 6.25% of the pooled comparisons.** Moving half of one month's reports into the next month preserved the yearly count. A real alert would warrant checking the data supply and recording process before drawing conclusions about an event.

This historical benchmark compares seasonal forecasts with forecasts that borrow a seasonal pattern from similar districts. It uses [Police.uk monthly data](https://data.police.uk/data/) from November 2017 through October 2026, released under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). It leaves the [separate 2027 study](PROSPECTIVE_EVENTS.md) unchanged.

## What improved?

| Forecast | Mean absolute monthly error, reports | 90% interval coverage | Mean width, reports | Annual flags per 100 historical district–offence years | Annual flags per 100 simulated years with no shift |
|---|---:|---:|---:|---:|---:|
| Seasonal | 23.45 | 92.24% | 88.16 | 7.24 | 1.27 |
| Partially pooled | 23.30 | 92.22% | 87.54 | 7.28 | 1.18 |

Pooling reduced the average absolute error by 0.15 reports a month. The improvement was small and consistent across the 36 represented primary forces. Leaving each force out of the **summary** in turn gave reductions between 0.148 and 0.154 reports. This sensitivity check keeps the forecasts fixed. Separately, removing each of the eight comparison districts from the pooled forecast, without replacement, changed the annual decision for 5 of 3,106 rows under at least one omission. Neither check supplies a confidence interval.

A single district can have several offences flagged. Across 274 districts with at least one eligible and complete offence year, 115 (41.97%) had at least one historical flag under pooling. With synthetic no-shift histories the corresponding rate was 11.04 per 100 simulated district-years. The historical series can contain genuine changes. The synthetic histories remove dependence over time and across categories. These different reference populations help explain why the alert rates should not be interpreted as probabilities that a real event caused a change.

## Known changes on historical backgrounds

Each row below uses the same 3,106 complete historical district–offence years. The increase and decrease scenarios add or subtract 30% of observed reports each month, rounded to the nearest report with half rounded up. The change starts in month four and lasts three or nine months. We also run the unchanged series over the same dates.

| Pooled forecast | First alert in correct direction | First alert in wrong direction | No alert | Median delay among correct alerts | Correct direction absent from unchanged run¹ |
|---|---:|---:|---:|---:|---:|
| Three-month increase | 479 (15.42%) | 5 (0.16%) | 2,622 | 1 month | 13.26% |
| Three-month decrease | 287 (9.24%) | 23 (0.74%) | 2,796 | 2 months | 8.85% |
| Nine-month increase | 940 (30.26%) | 31 (1.00%) | 2,135 | 2 months | 25.47% |
| Nine-month decrease | 468 (15.07%) | 23 (0.74%) | 2,615 | 2 months | 12.91% |

¹ Share of **all** rows where the first crossing during the affected months had the right direction and the unchanged run either stayed quiet or first crossed in the other direction. A crossing at onset has delay zero. A later reversal cannot repair an earlier wrong sign. The monthly check uses the most recent three months including the current one, so early checks contain pre-change reports. The comparison resets at onset and ignores older flags. The delay measures months of data, without publication lag.

For districts averaging fewer than 20 reports a month in the training window, pooling reduced mean absolute error from 4.43 to 4.21 reports. The nine-month increase produced a correct initial direction in 23.65% of these sparse rows with a median four-month delay among hits. For other rows the figures were 32.33% and two months. Even a large and sustained artificial change could go undetected.

**Recording disruption.** In month four we defer half of the reports, rounded down, to month five. The first affected three-month total ends in month four and the last in month seven. In those four checks the pooled forecast flagged 9.18% of shifted rows and 3.67% of unaltered rows. Of all rows, 6.25% gained a flag absent on the same dates before the delay. Some previous flags disappeared, so the new-flag share differs from the net change. Missing data have a separate rule. A missing month withholds the whole annual comparison.

## Assessment design

The [source panels](../data/historical/) use harmonised districts and a primary territorial force. We sort the 43 force identifiers by the SHA-256 digest of `v5-block-` plus the identifier, then allocate alternating entries to early and late blocks. No primary force, district or calendar month occurs in both blocks. Each uses only districts assigned to that block, including for comparator selection. Linked economic conditions, border reporting and shared practices may still introduce dependence. The periods differ in geography as well as time.

| Block | Candidate districts | First 30 training months | Calibration year | Evaluation year | Sham onset | Complete rows |
|---|---:|---|---|---|---|---:|
| Early | 132 | Nov 2017 – Apr 2020 | May 2020 – Apr 2021 | May 2021 – Apr 2022 | Aug 2021 | 1,488 |
| Late | 186 | May 2022 – Oct 2024 | Nov 2024 – Oct 2025 | Nov 2025 – Oct 2026 | Feb 2026 | 1,618 |

Each block covers all 13 categories other than anti-social behaviour. A district–offence year means one district, one Police.uk category and 12 monthly observations. There are 4,134 candidate rows. Of these, 3,314 pass training checks. Holdout completeness removes another 208, leaving 3,106 rows, including 740 sparse rows. The table's unit is a reported category. Counts of incidents, population risk, convictions and individuals are separate concepts.

- A missing district cell stays missing. This is conservative where genuine zero counts may be absent. Require 13 non-ASB cells in each primary force month and a total between 35% and 250% of its median training total. This check cannot detect every partial upload. A district's own category may include reports from multiple forces.
- Fit from the first 30 months to forecast all 12 calibration months. Fit again from months 13–42 to predict the final 12. A district needs complete training to contribute a forecast or serve as a comparator. It needs a complete follow-up to be evaluated. A comparator's future availability cannot change its inclusion in a forecast.
- Use the known calendar, including leap days. Neither forecast updates within a forecast year. The first block includes pandemic restrictions and reopening. The historical district definitions, provider assignments and counts may reflect later harmonisation and revisions. This is a retrospective assessment, without a claim of original publication-time availability.
- The [aggregate output](../results/temporal_benchmark.json) records block membership, the number entering each stage by category, thresholds, results by volume and both methods' performance under every scenario. It exports no district alert list.

## Forecasts and intervals

**Seasonal forecast.** For each calendar month, let `c` be the district's historical count in that month summed over its two or three occurrences. Let `e` be the corresponding number of days and `d` the days in the forecast month. Predict `c × d / e`.

**Partially pooled forecast.** Within the same offence and block, select eight districts from other primary forces nearest in the log of training volume plus 0.5. Choose at most one district per force and break ties alphabetically. Each comparator supplies its fraction of all 30 months' reports falling in this calendar month. Let `p` be the mean of those fractions and `s` the target's total training count. A Dirichlet prior with concentration 120 and the peer shares as its mean gives a forecast of `s × (c + 120p) / (s + 120) × d / e`. Only the seasonal composition is pooled. The 120-report weight is a modelling choice. There is no claim of optimality.

**Empirical calibration.** Divide a monthly forecast residual by the square root of the predicted count plus 0.5. For a three-month check, sum observed and predicted counts over the window before applying the same formula. Estimate two cut-offs from the earlier calibration year within block, offence and training-volume stratum. If fewer than 30 complete calibration rows have that volume, use both strata of the same category and block. Each cut-off uses the value at one-based rank `ceil(0.9 × (N + 1))` from smallest to largest.

1. For monthly intervals, use the absolute monthly scores. Multiply the cut-off by the square root of the forecast plus 0.5 to get a symmetric margin. Keep non-negative integers in the interval and measure held-out coverage and width (upper minus lower).
2. For annual alerts, take one maximum absolute three-month score per calibration row, across ten overlapping windows. A held-out year is flagged if any such absolute score exceeds that threshold. This accounts empirically for repeated checks within that year. The 90% target has no distribution-free guarantee under temporal drift. No adjustment across offences or districts is applied.

**No-shift reference.** For each evaluated district and offence we generate eight synthetic histories. Each of 42 months independently draws a daily rate with replacement from the same calendar month in its 30 training months. Apply it to the destination month's days and round to a whole count. Refit on the first 30 simulated months, recompute peer selection and apply the earlier calibration cut-offs to the last 12 months. The finite pool of past values and independent draws suppress sustained changes and common shocks. The resulting null rates are conditional checks under this model. The complete-case filter and concentration on periods with working data feeds also limit generalisation.

## Reproduce

Run from the repository root with the [pinned dependencies](../requirements.txt). The [scorer](../stats/temporal_benchmark.py) reads local aggregates only. The [tests](../pipeline/test_temporal_benchmark.py) cover chronological separation, missing values, peer selection, day adjustment, rank cut-offs, sign and timing, held-out data mutation and exact replay.

```sh
python3 -B stats/temporal_benchmark.py --check
python3 -B -m unittest pipeline.test_temporal_benchmark
```
