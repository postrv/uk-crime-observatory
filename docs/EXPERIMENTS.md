# What can an analyst learn from a fixed review budget?

[Open the interactive experiments](https://uk-crime-observatory.laurence-avent.workers.dev/#experiments) · [Aggregate API](https://uk-crime-observatory.laurence-avent.workers.dev/v1/experiments) · [Metrics CSV](https://uk-crime-observatory.laurence-avent.workers.dev/downloads/experiment_metrics.csv)

Version 0.5.0 runs eight reproducible public-data experiments. The known links are simulated. A hit means that a review window captured a specified planted pattern. No actual series labels, individual records from investigators or operational judgements enter the benchmarks. These results cannot estimate cases solved, effects on crime or the probability of a genuine link.

## How to read the results

| Question | Evidence | Consequence |
|---|---|---|
| Which reports surface first? | In the [monthly replay](../stats/replay/README.md) recurrence captured 1,746 of 1,920 series, compared with 1,690 for count. Seasonal ranking led at onset. | Time to first detection and final coverage favour different methods. Two cities account for 52 of the 56 extra recoveries. |
| Do ties explain the gain? | [Averaging over tie orders](../stats/replay/ties/README.md) leaves a 2.50 percentage point advantage over counting with a current-month tie-breaker, 1.55 points for burglary. | New simulated points lack unrelated history, which can favour the adjusted score. |
| Does distance matter? | In the [dispersion check](../stats/replay/dispersion/README.md), distributing eight planned reports across four points reduced count recovery from 475 to 354 of 480 trials. | Some allocations make a same-point pair impossible. |
| Is a larger radius worth the work? | On six different areas the [multiscale comparison](SPATIAL_BENCHMARK.md) found 688 vs 650 series in the first month, then 1,187 vs 1,359 by month three. At the same limit of 16 report openings, it gained 43 and lost 215. | Keep the point comparator. Only 39.5% of rural points met the geographical support requirement. |
| Do we have enough candidates? | With a two-report minimum, [overlapping two-month windows](../stats/replay/workload/README.md) yielded eight candidates in just 32 of 144 area–category months. | Compare coverage separately in quiet areas. |
| Can waiting longer help? | The [capacity simulation](../stats/replay/capacity.py) below also compares disjoint review periods and the cost of adding a third method. | Report elapsed time, eligible decisions and coverage together. |
| Did an event change crime? | In the [district benchmark](TEMPORAL_BENCHMARK.md) pooling modestly improved absolute forecast error, but moving half a single month to the next created new alerts in 6.25% of comparisons. | Check reporting and displaced activity. A flag alone cannot identify an event's effect. |
| Would revisions change the data? | [Eleven archived comparisons](VINTAGES.md) found two changes to each ranking's 130 matched lists. An unavailable file ruled out two further comparisons. | Store each source vintage and preserve omissions. Archive metadata cannot prove the exact publication time. |

The monthly study uses 11,343 burglary and vehicle crime reports in six English circles. The spatial study uses 8,855 reports from six different areas in England and Wales. These are selected locations, not nationally representative samples. Both use the October 2026 [Police.uk](https://data.police.uk/data/) archive. Published coordinates are approximate. Neither study can be compared directly with the [v0.4 annual benchmark](SEASONAL_BENCHMARK.md) because placement, number of reviews and the definition of a hit differ. The [2027 follow-up](PROSPECTIVE_EVENTS.md) remains locked and unscored.

## Coverage, delay and cost

The capacity check uses disjoint periods in the same twelve panels as the monthly replay. Each panel concerns one area and recorded offence category. Choose the shortest of 1, 2, 3, 6 and 12 months for which the median training period contains at least eight distinct qualifying points, or twelve if none qualifies. Use only the first 24 months to choose. Apply that width without refitting over the following year. These windows differ from the rolling two-month workload test.

At a minimum of two reports per point, fixed one-month windows offered eight points in 8 of 144 decisions. Adaptive periods yielded 25 eligible decisions out of 39, covering 89 of 144 calendar months. Five panels pooled an entire year. The rural gain was a single twelve-month decision. Coverage can rise simply by waiting.

For the separate fictional workload simulation, each of 40 independent groups has 12 candidates. Count, recurrence and optionally a third ranking share a first selection and each adds a different candidate. Randomly draw two further reviews from outside their union. A dropped ranking's candidate returns to the audit pool. All comparisons use the same seeded random draws. The two- and three-method designs require 200 and 240 reviews respectively. This is a cost comparison. Adding the third method cannot change the two primary choices in complete runs.

| Scenario | Signal probability, count / recurrence exclusive choices | Conditional documentation, count / recurrence | Base minutes |
|---|---:|---:|---:|
| Equal | 10% / 10% | 80% / 80% | 30 |
| Higher yield | 10% / 16% | 80% / 80% | 30 |
| Evidence quality gap | 10% / 10% | 60% / 95% | 30 |
| Longer reviews | 10% / 16% | 80% / 80% | 60 |

The common and third-method choices have 10% signal probability. Residual candidates have 2%. Both have 80% documentation conditional on signal. Multiply base time by a uniform draw from 0.6 to 1.4, round to whole minutes and add 15 minutes for a signal. A signal without corroboration stays unresolved and receives no confirmed credit. Missing reviews withhold the entire run. Compare complete returns, 0.5% independent gaps, and 0.5% probability of losing a whole group. Conditional summaries only use complete runs.

For each of 1,000 seeded simulations per configuration the exact two-sided sign test counts which of the two exclusive selections has the only confirmed signal. Positive and negative flags use a 5% threshold under independent symmetric signs. This diagnostic measures confirmation counts. It does not test rates per hour. Evidence availability can shift the apparent winner. Under equal assumptions the distributions have appreciable Monte Carlo uncertainty for rare flags. No simulation estimates real selection quality.

## Reproduce offline

From a checkout of this tag with Python 3.12 and the repository requirements installed, run

```sh
python3 -B pipeline/check_experiments.py
python3 -B pipeline/publish_experiments.py
git diff --exit-code -- site/data site/downloads
```

The [publishing script](../pipeline/publish_experiments.py) loads eight explicit sources and produces a nested JSON file and a long CSV containing numeric leaves. Paths use slash separators. Array positions are zero based. The table preserves each experiment's units. Use the JSON for labels, omitted values and provenance. The API adds a release and asset digest. For local viewing the analyst archive contains `experiments.html` with embedded results.

The [vintage workflow](../.github/workflows/vintages.yml) checks archive updates monthly. New observations stay separate from the pinned release. Source material contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
