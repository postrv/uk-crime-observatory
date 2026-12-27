# Can local history improve the first three reviews?

**The six new areas give no clear evidence that seasonality beats simple counts.**
When reviewers could examine three distinct points, the seasonal method found
1,053 of 1,440 injected series. Counting reports in each window found 1,096.
The paired difference was −2.99 percentage points, with a 95% area-bootstrap
range of −10.28 to +5.90. Recurrence found four more series than counting,
a difference of +0.28 points with a range of −1.11 to +2.22.

These are **synthetic recoveries**. Each trial adds one simulated series to
unlabelled Police.uk reports. There is no independent evidence here about
offenders, true links, real false positives or the probability of solving a case.

## Results on the six new areas

Each review covers one anonymised point and one time window. The main comparison
keeps the best window per point. Recall is the fraction of injected series found
at least once. Mean average precision (AP) uses the entire ranked list.

| Ranking | First review | First 3 | Series found in 3 | First 5 | Mean AP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Recurrence pair excess | 59.0% | 76.4% | 1,100 | 82.3% | 0.668 |
| Window count | 58.4% | 76.1% | 1,096 | 81.7% | 0.659 |
| Flat historical rate | 54.2% | 74.0% | 1,066 | 82.4% | 0.629 |
| Seasonal historical rate | 56.0% | 73.1% | 1,053 | 80.8% | 0.630 |
| Busiest point | 47.5% | 63.9% | 920 | 73.2% | 0.565 |

The seasonal score trailed the same score with a flat rate by 0.90 percentage
points at three reviews (paired range −3.61 to +1.94). In the two new city
areas both historical methods found 304 of 480 series. The count method found
265. Results depended strongly on the mix of places and categories.

| At three distinct points | Trials | Seasonal | Flat rate | Recurrence | Count | Busiest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| New city areas | 480 | 63.3% | 63.3% | 56.5% | 55.2% | 41.0% |
| New suburban areas | 480 | 70.4% | 69.2% | 79.8% | 80.0% | 65.2% |
| New rural areas | 480 | 85.6% | 89.6% | 92.9% | 93.1% | 85.4% |
| Compact, all new areas | 720 | 89.7% | 90.1% | 90.1% | 88.2% | 75.3% |
| Dispersed, all new areas | 720 | 56.5% | 57.9% | 62.6% | 64.0% | 52.5% |
| Original city centres | 640 | 45.2% | 46.2% | 32.3% | 32.7% | 17.8% |

Each setting has only two new areas. Sparse areas give reviewers fewer
competitors and a much larger injected signal relative to background volume.
For example, Bala vehicle crime had eight evaluation reports across seven
points before injection. Its largest nominal injection adds 15 reports.
The 50-report training sensitivity removes Bala burglary (33 training reports),
Bala vehicle crime (21) and Fakenham vehicle crime (46). Over the remaining
1,200 new-area trials, three-review recall was 72.8% for recurrence, 72.4%
for count and 69.1% for seasonal. All 26 panels remain in the main results.

**Review design matters.** Letting multiple windows at the same point consume
the three slots changed new-area recall to 73.1% for recurrence, 66.3% for
count and 48.3% for busiest point. Comparing against the busiest-point rule
alone would overstate the improvement over a simple alternative.

## Evaluation design

- The two [original](../data/historical/validation_street_backgrounds.json)
  and [extension](../data/historical/validation_extension.json) files contain
  51,875 reports from ten selected areas in ten forces. Each area and category
  forms one panel, with eight original and 18 new panels. Settings are sampling
  labels. These circles do not represent their entire force or the UK.
- **Time split.** November 2023 through October 2025 supplies the 34,161
  historical reports. November 2025 through October 2026 supplies the 17,714
  evaluation reports. Rankers examine the complete evaluation year, so this
  measures retrospective review. It does not measure live detection latency.
- **Geographic split.** Six additional areas in forces absent from the
  original benchmark provide the primary comparison. Each uses its own
  two-year history. No scoring parameter is selected using evaluation
  recoveries. The original areas were already explored in v0.3 and their
  results are reported separately. Future tuning needs fresh test data.
- Each panel contributes 80 equally weighted trials, crossing ten pre-period
  volume groups, nominal sizes 4, 6, 10 and 15, and two scenarios. Each trial
  starts from the same unchanged final-year background for its panel. The
  2,080 trials reuse 26 backgrounds. The pooled summary weights panels equally.
  Every new area contributes 240 trials and every original area contributes 160.
- A point needs at least one historical report in that category to serve as an
  anchor or neighbour. We sort points by pre-period volume and break ties by
  seeded hash. Zero-based rank i among N points goes into group
  1 + floor(10i/N). Tied counts can span many groups in sparse panels.
  All groups, including the busiest tenth, contribute equally. The anchor is
  sampled uniformly within its group and shared across the two scenarios for
  each size. Locations first appearing in the evaluation year remain competitors
  but cannot be injection targets. This limits conclusions about new locations.
- **Compact** uses one point, one or two consecutive months and full retention.
  **Dispersed** uses the anchor and its one or two nearest historical neighbours,
  two or three consecutive months and independent 80% retention per report.
  Point weights are 65/35 or 55/28/17. Month draws are uniform within a
  randomly placed span. The nearest-neighbour fallback exceeds 450 metres
  in 127 of 720 dispersed new-area trials. Points may receive no additions.
  There is no minimum retained count. In 41 new-area trials no single eligible
  window contained two additions. Those trials count as misses.
- Both scenarios are illustrative. The assumed sizes, frequencies, retention
  and location weights are design choices. The results cannot estimate the
  prevalence of genuine linked series among police reports.

## Rankings

Every method sees all nonempty point-windows in one category, with 12 single
months and 11 consecutive month pairs available per point. The final tie-break
uses a fixed hash of the panel, point and window, independent of injection labels.

1. **Window count** ranks by the number of reports in the window.
2. **Busiest point** ranks by total evaluation-year volume at the point, then
   window count.
3. **Recurrence** ranks by observed minus expected pairs, then observed pairs.
   For same-month windows the observed count is choose(x, 2). For adjacent
   months it is x times y, with x and y the point's counts. The expectation is
   choose(point total, 2) times the corresponding panel-wide month-pair count,
   divided by choose(panel total, 2). All margins come from the reviewed year.
   This uses the [existing pair statistic](RETROSPECTIVE_VALIDATION.md) as
   a continuous score. It omits v0.3's permutation-based priority flag.
   The repeated-window sensitivity keeps this same scoring rule.
4. **Flat historical rate** and **seasonal historical rate** rank by the
   signed half deviance below, then window count. Only the forecast differs.

### Local rates and dispersion

For a point with n reports across two historical years, the estimated annual
volume is A = (n + 0.5) / 2. The half-count regularises empty histories.
The flat monthly mean is A / 12. For calendar month m let x and y count
reports at that point in the two historical years. Let p be the share of
that calendar month in the same panel's full training history, after adding
one report per calendar month. The seasonal monthly mean is

    A × (x + y + 24p) / (n + 24).

The fixed weight of 24 reports shrinks sparse month profiles towards their
local category profile. Both methods have exactly the same annual total.
The model has only two observations of each calendar month per point.

For each panel estimate extra-Poisson variation using within-point differences
between matched historical calendar months. Sum over points and months.

    d = max(0, Σ[(x − y)² − x − y]) / Σ[2xy].

Use d = 0 if the denominator vanishes. For a window of width w, sum the
monthly forecasts to get μ. Use the working variance μ + αμ², where
α = d / w + 1 / (n + 0.5). The first term approximates averaging equal-rate
independent months. The second allows more rate uncertainty at sparse points.
For observed window count c > 0, rank by

    sign(c − μ) × [c log(c / μ) − (c + 1/α) log((c + 1/α) / (μ + 1/α))].

This is a descriptive negative-binomial score. Changes in recording, local
conditions and coarsening can all affect the ranking. The score supplies no
calibrated probability of a genuine link.

## Measurement and uncertainty

A review succeeds only when the chosen window contains at least two retained
injected reports at its point. A same-month pair also qualifies within a
two-month window containing that month. Each trial contributes at most one
series recovery to recall. Precision divides successful reviews by actual
reviews, so overlapping windows can increase precision without finding an
additional series. Background-only windows count as misses for this task even
if a genuine undiscovered link exists.

AP sums precision at each successful rank and divides by the number of
eligible targets. Under one review per point, the denominator counts points
with any qualifying window. Selecting the wrong window at one of those
points misses that target. Under repeated reviews the denominator counts
qualifying windows. Trials with no qualifying target contribute zero. The
reported AP averages over all trials using the exact queue order, including
tie-breaks, without fractional credit for ties.

The 95% ranges use 2,000 paired bootstrap resamples of entire areas with
replacement, retaining all categories and injections within each area. Each
draw recomputes recall and method differences on the same resample. Endpoints
are the nearest ranks at 2.5% and 97.5%. Single-area groups have null ranges.
With few areas, especially two per setting, these ranges describe sensitivity
to the chosen backgrounds. They do not capture uncertainty about the injection
model, the single simulation seed or national representativeness. Subgroups
are exploratory and have no multiple-comparison adjustment.

## Reproduction

Run from the repository root with Python 3.12 and its standard library.

```sh
python3 -m unittest pipeline.test_seasonal_benchmark
python3 stats/seasonal_benchmark.py --check
```

The [runner](../stats/seasonal_benchmark.py) uses seed 20261228 and no network.
Omit `--check` to regenerate the [aggregate JSON](../results/seasonal_benchmark.json).
The input digests and per-panel training and evaluation counts are under
`design`. Use `by_split.held_out` for the six-area primary summary and
`held_out.by_scenario`, `held_out.by_setting` or `held_out.by_category` for
its breakdowns. The top-level `overall` pools both sets. Rates and paired
differences are fractions. Multiply differences by 100 for percentage points.
No ranked locations or case-level recommendations appear in the output.
