# Do wider review windows find more dispersed series?

## Design locked before inspecting the extract

This is a local specification dated 27 December 2026. It is not an independent registration. Keep the first run, including losses. The primary comparison is **multiscale versus point recovery by release three**, paired over all planned series at a budget of 16 newly opened reports per panel and month. Use an equal number of concentrated and dispersed series. Record release-by-release recovery, gained and lost series, actual report openings and recoveries per 100 openings. Results describe the simulations only.

- Use six selected circles, each from a provider outside the preceding 16 areas. City samples are Brighton and Hull (2 km). Suburban samples are Mickleover and Allt-yr-yn (2.5 km). Rural samples are Keswick and Louth (14 km). These are descriptive settings. Each has burglary and vehicle crime as separate panels in the October 2026 Police.uk archive. The initial 24 months supply historical points and the last 12 months provide ten three-month starts.
- For each panel take anchors with at least three other distinct historical coordinates within 450 m. Use the three nearest to each anchor. For each start and three replicates, seed a random permutation, pick the first anchor and a second whose four points are disjoint. Omit a first anchor if no disjoint partner exists. Count excluded support. No use of future point presence to locate a series.
- Plant two competing series of eight planned reports each. Assign months uniformly over the three steps and retain reports independently with probability 0.8. On identical timed draws, compare placement at a single anchor with allocation of two planned reports per point across the four coordinates in random order. Keep every intended series in the denominator, including ones with fewer than two retained reports.
- At each step consider the active coordinates with a current report. For each, construct packets containing the previous and current reports within 0, 150 or 400 metres. Score observed pairs involving a current report less the expectation conditional on packet neighbourhood volume over 25 months and the panel's timing distribution. Rank this excess per report, then raw excess, then current count, then smaller radius and finally a fixed deterministic hash. All four methods use these rules, either at one radius or over all three together. Fit only on the previous 24 months and current observations. Apply no outcome-based tuning.
- Skip packets with fewer than two reports or exceeding the remaining monthly budget after accounting for overlap with packets already selected that month. Ignore packets adding no new reports. Charge the same report at most once per month. Charge a reread the following month. No carry-over of unused slots. Record time scenarios of 5 and 15 minutes per opening, without an extra charge for opening a packet. The primary budget is 16 reports and sensitivities are 8 and 32.
- A hit requires a selected packet with two retained reports from the same series including one current report. Unrelated reports do not count. Credit each series once. Record the paired gains and losses and leave out each area in turn. Use the same scorer on unchanged backgrounds for workload and overlap, with no assumed negatives. Exposure of unrelated reports is not a false-positive estimate.

## Results

**Opening larger groups of reports did not improve overall recovery.** With 16 openings available each month, ranking all three radii together recovered 1,187 of 1,440 planned series, compared with 1,359 for individual points. The multiscale approach gained 43 series the point approach missed, but displaced 215 others. The net change was −11.94 percentage points. Leaving out each area in turn gave a range from −15.08 to −7.67 points. The comparison is exploratory and this is a sensitivity range, not a confidence interval.

| Radius | By first release | By second | By third | Runs finding both series | Report openings | Series per 100 openings |
|---|---:|---:|---:|---:|---:|---:|
| Single point | 650 | 1,205 | 1,359 | 645 | 21,677 | 6.27 |
| 150 m | 694 | 1,180 | 1,329 | 622 | 25,245 | 5.26 |
| 400 m | 673 | 1,037 | 1,160 | 493 | 28,043 | 4.14 |
| All radii | 688 | 1,058 | 1,187 | 513 | 28,217 | 4.21 |

Earlier exposure and total recovery tell different stories. At 150 m the first release included 44 more hits than point review. By the third, it had found 30 fewer. A 150 m radius found 648 of 720 dispersed series versus 640 for points, but gave up 38 recoveries among concentrated series. The pooled result assumes both types occur equally often. We do not know their real mix. Avoid choosing a rule based on which subgroup happened to favour it.

| Monthly cap | Point | 150 m | 400 m | All radii |
|---|---:|---:|---:|---:|
| 8 reports | 1,195 | 1,149 | 977 | 1,124 |
| 16 reports | 1,359 | 1,329 | 1,160 | 1,187 |
| 32 reports | 1,392 | 1,429 | 1,294 | 1,330 |

At the largest cap the 150 m approach recovered 37 extra series overall. Its efficiency still trailed individual points at 3.52 versus 4.91 series per 100 reports. The primary comparison uses the same **capacity**, while actual consumption differs. Multiscale selection opened 30.2% more reports than point review at the primary cap despite avoiding 9,103 repeated openings within months. A broad packet can win early and consume capacity needed for a second lead. The result cautions against replacing a simple queue with the multiscale score.

### What a review costs

An opening represents reading a single report. A packet is one selected radius around a current report and covers the current and previous months. Overlapping packets share report IDs within a monthly review. A packet competes at its full average score and gets charged only for incremental openings. We never count a newly assembled pair across separate packets as a direct hit. The scoring rule prioritises all eligible packets, even when their estimated excess is non-positive. It is a capacity simulation, without a significance threshold.

If every opening took five minutes, the 720 short simulations would use 1,806 hours for points and 2,351 for multiscale review. Fifteen minutes would triple these figures. These are invented conversion factors. They omit travel, administrative overhead, follow-up and any difference in report complexity. The output records previously dated reports separately. Those reports may or may not have been read in a prior month.

The same methods were replayed for the full 12 months on unaltered backgrounds. Out of 2,304 possible openings, point choices used 921, 150 m used 1,218, 400 m used 1,328 and multiscale used 1,337. Unknown links on those backgrounds mean that real errors, investigative value and time savings cannot be measured here.

### Who was represented

The 8,855 underlying public reports came from [Police.uk](https://data.police.uk/data/) under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Centre, radius and provider definitions are in the [extraction script](../pipeline/extract_spatial.py). Each provider's 36 monthly street totals were reconciled before filtering by category and circle. Rows without published coordinates do not enter the graph. The compact [input](../data/historical/validation_spatial.json) stores report-to-point membership and distance-ordered neighbours by band. Integer point keys are local to each panel. Coordinates that coincide are merged. No street names, exact dates, labels for genuine links or person-level data are used. Published coordinates are approximate and do not identify premises.

| Descriptive setting | Historical coordinates | Eligible as first anchor | Share | Point hits | All-radii hits |
|---|---:|---:|---:|---:|---:|
| City | 1,491 | 1,483 | 99.5% | 445 | 330 |
| Suburban | 845 | 810 | 95.9% | 450 | 377 |
| Rural | 362 | 143 | 39.5% | 464 | 480 |

All 12 panels contributed. Of 2,698 historical coordinates counted separately by area and category, 2,440 had enough neighbours and 2,436 had a disjoint second group. One rural panel had only four eligible first anchors, so extensive reuse was unavoidable. Wider packets can work in the dense pockets that qualify even while most rural points never enter the experiment. The circles cannot support national, rural or force-level performance claims. A follow-up should deliberately sample isolated locations, varied timing and distances beyond this graph.

### Reproducibility and assumptions

1. Build each panel from November 2023 through October 2026. Use only the first 24 months to choose anchors. Drop later points from the distance-sorted neighbourhoods before taking each anchor's nearest three. The scoring engine sees only prior and current report counts. Scanning an empty future neighbour contributes zero. This is chronological replay of one archive vintage, which can contain later revisions.
2. Ten start dates × three replicates × two dispersion settings × 12 panels give 720 replays. Each contains two competing series and lasts three steps. There were 9,302 retained additions out of 11,520 planned. Each arm reuses timing and retention from its paired arm. Series and replay months are dependent. A test treating 1,440 series as independent would be misleading.
3. Write C(n) = n(n−1)/2. For a packet with x current and y previous reports and n total over 25 months, observed pairs are C(x+y) − C(y). The expected count under random timing conditional on the margins is C(n) × [C(X)+XY] / C(N), where capital letters denote panel totals. The primary ordering divides the difference by x+y. All methods observe the same history. The excess is a ranking statistic and does not give a linkage probability.
4. The [results](../results/spatial_benchmark.json) contain the SHA-256 hashes of the design prefix above this results section, the input, archive and [scorer](../stats/spatial_benchmark.py). These are integrity checks only. The design was recorded locally without an independent timestamp. The scorer keeps no ranked sites or case-level outputs.

From the repository root with Python 3.12, reproduce the output offline and run the checks.

```sh
python3 -B stats/spatial_benchmark.py --check
python3 -B -m unittest discover -s pipeline -p test_spatial_benchmark.py
```

For an optional full source check, supply the [pinned October archive](https://data.police.uk/data/archive/2026-10.zip) to `python3 -B pipeline/extract_spatial.py /path/to/2026-10.zip --check`.
