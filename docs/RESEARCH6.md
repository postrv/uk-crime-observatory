# How reliable are the signals?

[Explore the four research views](https://uk-crime-observatory.laurence-avent.workers.dev/#research) · [Download the aggregate results](../site/data/research6.json) · [Live API](https://uk-crime-observatory.laurence-avent.workers.dev/v1/research)

In a test with one fictional incident and no related incident to find, a proximity search still offered suggestions in all 1,440 attempts. Restricting the search to nearby points with little prior activity reduced this to **496 suggestions in 1,440 attempts**. A precise-looking shortlist can still be unhelpful. The exercise assumes a fully published incident month and 80% visibility for the competing synthetic series. Real relationships among public background records are unknown.

These are exploratory evaluations on published aggregates. They cannot measure the chance that real cases are connected, that a police record can be identified, or that an investigation will succeed. No release decision about a trend alert or case follows from this benchmark alone.

## Searching before the incident month is public

[Query replay](../stats/query6.py) uses the [six-area spatial study](SPATIAL_BENCHMARK.md), with burglary and vehicle crime in each area, 8,855 background records, ten start dates and three seeded draws. Two planted series compete in each draw. Both concentrated and four-point placements are retained. Each series contributes a query, giving 1,440 planned attempts per scenario. Only a companion from the **same inserted series** counts as recovery. We never count the query itself.

| Eight planned incidents | Other member visible | Recovered within three openings | Recovered with restricted search |
|---|---:|---:|---:|
| Two months behind, 80% visibility | 462 of 1,440 | 31.51% | 24.32% |
| Full incident month, 80% visibility | 1,388 of 1,440 | 95.28% | 81.44% |
| Full incident month, 20% visibility | 874 of 1,440 | 58.17% | 42.36% |

Eight closely spaced reports favour proximity. With only **two** planned incidents and the full incident month available, distance recovery falls to 51.45% at high visibility and 11.60% at low visibility. Treat this as a reason to test sparse and isolated cases before claiming any investigative value.

### How to read the controls

- **Incident count.** Select one slot uniformly from each original eight before retention and independently of its month. For one, two or four incidents keep that slot and the next slots cyclically in the original shuffled schedule. The competing series keeps all eight. Reuse the same planned slots across conditions. The visitor supplies the query regardless of publication. This assumes a known approximate location at the inserted public point.
- **Visibility.** Original seeded retention is 80% per planted report. The low-visibility scenario retains a quarter of those survivors. Public background counts are fixed. Visibility and delays are assumptions. A missing companion counts as a miss on the all-attempts denominator.
- **Lag.** Search the last three published months ending two months before, one month before, or at the end of the query month. Late-month publication may introduce later incidents from the same month. The first event in a short series cannot have an earlier companion. Point support is defined on the base study’s first 24 months. The source is a revised archive, so this is a hypothetical delay test.
- **Ranking.** Compare recency alone with distance bands followed by recency. The bands use the same point, up to 150 m, up to 400 m, up to 450 m and all other points in the sample circle. One alternative breaks remaining ties by lower count over the 18 months preceding the search window. Another moves the query to the nearest other historically supported point. This is an artificial displacement. The restricted search keeps only candidates within 150 m at points with two or fewer prior reports over those 18 months.
- **Review effort.** Allow one, three or five openings. Exact ties share credit by averaging the chance of at least one recovery over every uniform tie order using a hypergeometric calculation. Only the restricted rule may actively abstain. The other rules return all available records up to the limit. The implementation ranks synthetic benchmark records separately from the public appeals search.
- **Retrospective comparison.** Selecting the final visible member after the series ends yields 99.20% three-opening recovery across all planned high-visibility series of eight. The data-rich query and artificial clustering make this easier than searching immediately. Repeated areas, placements and windows are dependent. The view gives leave-one-area-out ranges for the original eight-member case.

### What the archive itself tells us

For every consecutive pair of [month-labelled captures](VINTAGES.md) from November 2025 to October 2026, take each distinct location in the earlier month and check for that public point and category in the next month’s capture. Separate this from revisions of the earlier month. We require both versions of the first month and the new month, each with at least 35% of the provider’s median volume in the earlier archive. Four of 132 area–offence comparisons were withheld. New records appeared at **333 of 2,704** earlier point–month observations. This is repeat public geography in a separate set of six areas. The captures cannot establish when someone first saw a release.

A [second audit](../pipeline/research6_fields.py) covered all 41 available October 2026 street files from the [Police.uk ZIP](https://data.police.uk/data/archive/2026-10.zip). All 399,612 rows excluding antisocial behaviour had a 64-character ID. None contained descriptive Context. Of the 393,277 rows with coordinates, 179,051 shared provider, month, category, coordinates and location label with a different ID. Counts describe rows, including repeated IDs. The cause of conflicting identifiers is unknown. See the [field summary](../data/historical/research6_fields.json) and [public data definitions](https://data.police.uk/docs/method/crime-street/).

## Testing trend forecasts across five years

The [rolling evaluation](../stats/rolling6.py) uses five annual assessment periods ending in October 2022 through October 2026. Across 317 harmonised district labels, 13 offence categories and five periods, 16,467 of 20,605 possible rows had usable training data. Of those, 15,582 also had complete follow-up, representing 307 labels and 42 primary forces at least once. Fourteen categories in the source include antisocial behaviour, which is excluded here.

| Forecast | Mean monthly absolute error | Nominal 90% coverage | Mean interval score | Historical flags | Correct rise | Correct fall |
|---|---:|---:|---:|---:|---:|---:|
| Seasonal | 21.12 | 89.87% | 142.11 | 10.94% | 34.73% | 18.44% |
| Partially pooled | 20.98 | 89.83% | 141.78 | 10.99% | 34.94% | 18.82% |
| Recent level with dispersion | 19.27 | 85.35% | 115.99 | 18.64% | 42.88% | 45.64% |

**Retain the pooled comparator.** Updating the level improved absolute error and recovered more simulated declines. It also missed the coverage target and generated more historic flags. In the low-volume stratum, correct decline detection went from 3.42% to 23.68%. Historic flags there rose from 10.09% to 13.64%.

1. Apply the [district alias mapping](../pipeline/nations_v6.py) to the archived district panel in memory. Preserve absence when every underlying cell is absent. The original primary-force assignment, historical boundaries and volume-based inclusion derive from the complete historical extraction. Assessments are chronological conditional on that fixed frame. They do not replay the exact district boundaries and publication state at each earlier date.
2. In each 54-month window, split primary forces deterministically into two groups. Train on the first 30 donor months and calibrate on their following 12. Forecast the final 12 months for the other group from months 13–42, using only donors for peer information. Swap the groups and repeat. Use the [existing completeness checks](TEMPORAL_BENCHMARK.md), keeping every missing district cell missing. At most one peer comes from each of eight other forces. No held-out force supplies peers or thresholds for its own assessment.
3. The seasonal and pooled forecasts use the existing day adjustment and prior of 120 reports. The experimental forecast keeps the pooled seasonal shape and sets annual volume halfway between its projection and the previous year’s day-adjusted count. Use variance **μ + αμ²** with an additional 0.5 floor in the residual denominator. Estimate α from squared differences in matching months one year apart, subtracting Poisson noise and dividing by the corresponding sum of factorial second moments. Apply day ratios to older counts and squared ratios to their variance terms. Bound the estimate to [0, 1] and average it with the median peer estimate. This is a working variance model. The predictive thresholds come from observed forecast errors.
4. Calibrate separately by offence and training volume below or above 20 per month, pooling volume groups when fewer than 30 calibration rows are available. For the first two models take the empirical 90th percentile of absolute monthly residuals for the band, and of annual maximum absolute rolling three-month residuals for the alert. The new model uses separate lower and upper 95th percentiles. Each uses order statistic ceil((n+1)p), capped at n. Round the bounds inwards to included integers and cap the lower bound at zero. The 90% interval score equals width plus 20 times the distance outside the band. Smaller scores favour narrower, better-calibrated ranges.
5. Impose ±30% changes from month four through month twelve on the same backgrounds. Measure the first direction during the change, delay in observable months and the share whose correct direction was absent from the unchanged run. Move half the fourth month’s count to the fifth in a separate delay test. No change is attributed to a real event. The annual historical flag count can include genuine changes.
6. To equalise effort, plant rises and falls in separate random 5% samples of each assessment year, rounding down. Rank all rows by maximum threshold-scaled absolute three-month departure ending in months four through twelve. The sign of that peak defines direction. Select the top 10% each year, averaging boundary ties and sharing allocation across methods. Over 128 repetitions, 28.06% of the experimental model’s 1,556 review slots per repetition found the imposed direction against 23.25% for pooling. Detection of imposed increases fell from 30.87% to 27.49% in this equal-budget test.
7. For uncertainty, resample entire primary forces 2,000 times, retaining all paired annual errors and reporting the central 95% of the resulting differences. Shared shocks and donor reuse constrain interpretation. The full panel’s monthly absolute error difference for the new method versus pooling was −1.71 reports, with a descriptive resampling range of −2.33 to −1.10.

## When a visitor scans several categories

For the pooled model take each calibration district’s largest threshold-scaled three-month departure across all eligible offence categories. Use at least 1 and otherwise the empirical 90th percentile of those district maxima to gate a multi-offence scan in assessment forces. Historical alerts fell from 770 to 266 of 1,360 evaluated district-years. The latter is 19.56%, above 10%. This is a diagnostic for a single district and year. It cannot calibrate unrestricted exploration across arbitrary places or time windows.

Hold pooled forecasts fixed and draw daily rates from matching calendar months in the 30-month training history. Apply the same calendar path across all sampled districts and offences so shared shocks can survive. Round to current calendar counts. For one-month blocks use 512 paths and report Monte Carlo standard error in percentage points. Three-month and six-month blocks permit just 36 and six paths respectively. Enumerate each set exactly. Zero Monte Carlo error in that case says nothing about real-world uncertainty. These paths reuse training data and can favour the fitted forecast.

The [separate original-panel sensitivity check](../stats/sensitivity6.py) preserves the earlier 8-draw benchmark and refits a synthetic history for each repetition. Holding six-month blocks together within each district and offence instead of sampling individual months changed simulated flags from 1.18 to 3.71 per 100 rows. The two experiments answer different questions. Neither can reveal a real false-positive rate.

## Reproduction

With Python 3.12 and the pinned [dependencies](../requirements.txt), run from the repository root.

```sh
python -B -m unittest pipeline.test_research6
python -B -m stats.research6 --check
node --check site/research6.js
```

Omit `--check` to regenerate the local aggregate bundle. Optional network verification of the October field summary uses `python -B -m pipeline.research6_fields --check`. The published inputs are [Police.uk](https://data.police.uk/about/) data under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The frozen 2027 register and its inputs remain unchanged.
