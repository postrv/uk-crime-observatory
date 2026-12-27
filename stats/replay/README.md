# Monthly review replay

Under a budget of three points per area, category and month, pair excess recovered **1,746 of 1,920 simulated series**. Counting reports in the same two-month packets recovered **1,690**. The paired difference was **+2.92 percentage points**. Leicester and Portsmouth accounted for 52 of the 56 extra recoveries. The result supports testing those methods head to head with independent evidence. It cannot tell us whether either would find more genuine case links.

The [design](PROTOCOL.md) and [SHA-256](PROTOCOL.sha256) were saved before this analyst opened the fresh panel. This is a local record, without independent registration or a trusted timestamp. The [aggregate results](monthly_results.json) include the input, scorer and design hashes.

## What changed from v0.4

Each method gets up to three reviews **every month** within an area and category, potentially 36 in a year. The v0.4 headline allowed three distinct reviews for the entire evaluation year and could see that whole year. Here the queue only sees reports available through the decision month. The next release can revisit the same point. Different areas, outcomes, injection patterns and budgets prevent a direct comparison of the recovery percentages between versions.

The [October 2026 Police.uk archive](https://data.police.uk/data/archive/2026-10.zip) supplies **11,343** public reports in six selected circles and two categories, burglary and vehicle crime. The first 7,923 form the initial history from November 2023 through October 2025. The remaining 3,420 form the background for 12 monthly steps through October 2026. All six providers differ from the ten in the previous benchmark. These are new geographic backgrounds from the same archive vintage. A historical snapshot can include later corrections. The replay cannot reconstruct exact original publication dates or reporting delays.

## What the methods saw

1. The scorer starts with 24 complete monthly observations and only admits points with at least one report in the current month. It reads neither the future point inventory nor labels when ranking. After each decision it appends the month, including any retained additions, and drops the oldest. The last two calendar months make up the review packet.
2. **Two-month count** ranks the total x + y, where x counts current reports and y counts previous-month reports. **Pair excess** counts new pairs, x(x−1)/2 + xy. It subtracts the point’s total possible pairs over the 25 observed months multiplied by the panel-wide share of pairs occurring within the current month or across the two months. This conditions on observed volume and downweights historically busy points. It is a ranking score.
3. **Current count** ranks by x alone. **Seasonal** compares x with the calendar-month forecast from the previous 24 months, using the [v0.4 local shrinkage and signed negative-binomial score](../../docs/SEASONAL_BENCHMARK.md#local-rates-and-dispersion). All four methods see the same candidates. The seasonal and current-count rules use one month to score the two-month packet.
4. A hit requires at least one current retained addition and at least two in the packet from the same simulated series at the selected point. Count each series once, including all planned series in the denominator. A review next month with no further addition cannot rescue a missed series.

## Results

Each area and category has one untouched replay and 80 planted replays. There are 960 planted trials with 1,920 intended series, 9,172 retained additions and 1,866 series with any qualifying packet. The remaining 54 count as misses. Each scenario starts from the same unlabelled background.

| Method | By first release | By second | By third | Missed by third | Recovery |
|---|---:|---:|---:|---:|---:|
| Two-month count | 735 | 1,395 | 1,690 | 230 | 88.02% |
| Pair excess | 771 | 1,455 | 1,746 | 174 | 90.94% |
| Current count | 796 | 1,313 | 1,620 | 300 | 84.38% |
| Seasonal | 828 | 1,284 | 1,564 | 356 | 81.46% |

Cumulative figures start at the scheduled first month of each three-month span, even if nothing survived that month. Conditional on detection, the median lag was one release for both primary methods and current counting, and zero for seasonal. Seasonal recovered the most at onset but the fewest by the end. Report timing is measured in monthly steps, with no estimate of actual investigator response time.

**Paired outcomes** were 1,675 recovered by both primary methods, 71 by pair excess alone, 15 by count alone and 159 by neither. Reversing only the final tie order gave 1,738 versus 1,693 recoveries, a gap of +2.34 points. Omitting one area at a time left gaps from +1.25 to +3.50 points. These checks describe sensitivity. A nominal test treating 1,920 reused and sometimes paired injections as independent observations would overstate the evidence.

| Scenario | Intended series | Two-month count | Pair excess | Difference in points |
|---|---:|---:|---:|---:|
| One planted series | 480 | 437 | 448 | +2.29 |
| Three concurrent series | 1,440 | 1,253 | 1,298 | +3.13 |
| Historical points | 960 | 839 | 862 | +2.40 |
| Synthetic new points | 960 | 851 | 884 | +3.44 |
| Four planned additions | 960 | 755 | 797 | +4.38 |
| Eight planned additions | 960 | 935 | 949 | +1.46 |
| Burglary | 960 | 857 | 873 | +1.67 |
| Vehicle crime | 960 | 833 | 873 | +4.17 |

These rows describe overlapping views of the same trials. The three-series setting receives three quarters of the weight in the primary comparison, as each intended series counts equally. The first series is shared between the one- and three-series settings.

| Area · 320 planned series each | Two-month count | Pair excess | Extra recoveries |
|---|---:|---:|---:|
| Leicester centre | 209 | 245 | 36 |
| Portsmouth centre | 254 | 270 | 16 |
| Merrow, Guildford | 306 | 310 | 4 |
| Great Baddow, Chelmsford | 305 | 305 | 0 |
| Skipton and nearby villages | 305 | 305 | 0 |
| Ross-on-Wye and nearby villages | 311 | 311 | 0 |

The less busy circles leave little room to improve. In 20 of 144 unaltered panel-months there were at most three candidate points, so every method could review all candidates. Four had none. These sampling circles vary in radius from 2 to 14 km. Results cannot rank forces or settlements.

## Workload and stability

On the **unchanged backgrounds**, all methods filled 410 of 432 available review slots. Real links remain unknown. The following figures describe review burden only.

| Method | Repeat slots | Turnover from prior month | Slots replaced if final ties reverse |
|---|---:|---:|---:|
| Two-month count | 70 | 89.0% | 205 of 410 |
| Pair excess | 45 | 93.3% | 103 of 410 |
| Current count | 37 | 96.5% | 234 of 410 |
| Seasonal | 16 | 98.7% | 141 of 410 |

A repeat is a slot at a point selected earlier in the same panel-year. Turnover is the share of occupied slots after the first month whose points were absent from the immediately preceding queue. Reversing the hash order only changes tied scores. Turnover can be high because different points report each month. The aggregate JSON also includes workload in planted trials and substitutions relative to the unchanged queue. The 33,096 occupied slots across planted trials reuse the same backgrounds and cannot be interpreted as an annual staffing requirement.

## Limitations and next test

Each series sits at exactly one point, with four or eight planned reports placed uniformly over three months, each retained with probability 0.8. New points use synthetic identifiers with no unrelated reports. They test empty histories without selecting future sites. Real new points can have unrelated activity, and a genuine series can move between points. The compact pattern favours repeated-pair methods. Shared or shifting Police.uk anonymisation points further limit translation to real cases.

The [spatial benchmark](../../docs/SPATIAL_BENCHMARK.md) uses different areas and a workload limit. Varying retention and introducing genuine follow-up periods remain separate questions. The open backgrounds contain no verified linkage labels. No real precision, false-alarm rate, time saving or solved-case probability can be estimated here.

## Reproduction

From the repository root use Python 3.12. The original engine and its design hash are retained. Pass the pinned input and output paths explicitly. The supplementary checks cover [tie orders](ties/README.md), [dispersion](dispersion/README.md) and [queue overlap](workload/README.md).

```sh
python3 -B stats/replay/monthly_replay.py --input data/historical/validation_fresh.json --output stats/replay/monthly_results.json --check
python3 -B -m unittest discover -s stats/replay
```

For a full extraction check run `python3 -B pipeline/extract_fresh.py /path/to/2026-10.zip --check` on the pinned [Police.uk archive](https://data.police.uk/data/archive/2026-10.zip). It checks archive size and SHA-256 and reconciles 216 provider totals before filtering the approximate coordinates. Location labels are omitted. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
