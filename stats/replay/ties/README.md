# How much difference do ties make?

**Pair excess retained a 2.50 percentage point advantage over counting with a recent-report tie-breaker in the single-point simulation.** The gap was 1.55 points for burglary and 3.45 for vehicle crime. On historical points the gap was 1.44 points, compared with 3.56 on synthetic new points with no unrelated background. This is an exploratory breakdown of a known result on reused simulations.

| Ranking rule | By release one | By release two | By release three | Change from previous row at release three |
|---|---:|---:|---:|---:|
| Two-month count | 722.08 | 1,391.34 | 1,691.02 | — |
| Count, favouring more recent reports on ties | 758.47 | 1,399.84 | 1,692.24 | +0.06 pp |
| Raw pairs involving a current report | 728.21 | 1,402.61 | 1,695.68 | +0.18 pp |
| Pair excess adjusted for historical activity | 766.67 | 1,451.63 | 1,740.30 | +2.32 pp |

Entries are **expected recoveries out of 1,920 planted series**. Fractional values come from averaging over possible rankings. The original fixed tie order reproduced 1,690 for count and 1,746 for pair excess. Historical adjustment accounts for the largest change in this particular sequence of comparisons. This also favours planted points with little history. The simulation does not establish its value for real links.

## Differences by area

The same pair excess versus count-with-recency comparison gave +9.73 pp in Leicester, +4.60 in Portsmouth, +0.89 in Merrow, +0.12 in Great Baddow, −0.05 in Ross-on-Wye and −0.26 in Skipton. With each area omitted in turn the pooled difference ranged from +1.06 to +3.06 pp. This range describes influence. It is not a confidence interval. New areas and dispersed series are important checks before generalising.

## Calculation

Each month has three slots. With A strictly higher scores and T tied candidates including the target, selection probability is (3 − A) / T clipped to [0, 1]. An ineligible month gives zero. For a given series, multiply the monthly miss probabilities and subtract from one to get recovery by the chosen release. Sum across series by linearity of expectation. Within-month selections compete for slots. The calculation only assumes independent tie orders **between** releases and queues that do not adapt to prior choices. The script uses exact rational arithmetic until output.

The [protocol](PROTOCOL.md) fixes this analysis after seeing the first replay. The [results](aggregate.json) include the monthly input, engine, protocol and script digests. Run with Python 3.12 from this directory.

```sh
python3 -B -m unittest -v test_ties
python3 -B ties.py --check
```
