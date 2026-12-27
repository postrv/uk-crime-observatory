# How much does a single map point matter?

**Under these simulated conditions, splitting the same reports across four nearby points cut count-based recovery from 91.1% to 36.9%.** The paired difference was −54.27 percentage points, with 521 losses and no gains. Leaving one area out at a time gave differences from −55.38 to −52.25 points. That range describes sensitivity to area selection.

| Planned points | Direct hit possible | Count direct hits | Recurrence direct hits | Count, two visible anywhere | Count, two visible at different points |
|---:|---:|---:|---:|---:|---:|
| 1 | 935 | 875 | 876 | 878 | 0 |
| 2 | 824 | 710 | 712 | 745 | 502 |
| 4 | 442 | 354 | 364 | 503 | 436 |

Every cell uses the same 960 intended series. A direct hit requires a selected point to contain at least two planted reports across the current and previous month, including one current report. **Two visible** counts distinct planted reports anywhere in the selected packets over three releases. Viewing the same report twice counts once. An earlier report can be visible again when the current report is unrelated. Visibility alone cannot establish a link or tell us whether an analyst would notice one.

Part of the decline follows directly from the definition. Four planned reports divided equally across four points cannot produce a direct pair. In those 480 trials, 126 exposed two reports somewhere in the count queue. Among the other 480 trials with eight planned reports, direct count hits still declined from 475 at one point to 354 at four (99.0% to 73.8%). Distinguish the limits of the packet definition from ranking performance.

## Design and limits

The [fixed design](PROTOCOL.md) reuses the [monthly engine](../monthly_replay.py) and the same six-area extract. Burglary and vehicle crime give 12 panels. Each has ten possible three-month starts, two sizes and four replicates. A single series is added per run. We retain each planned report independently with probability 0.8 and share timing, losses and anchor across the three allocations. All arms retain 4,565 reports. Only 588 of 960 four-point draws still occupy all four points after losses.

Each arm samples the same eligible set. Among 3,109 historical coordinates counted separately by panel, 2,793 had three distinct historical neighbours within 450 metres. Coverage was 99.6% in city, 93.5% in suburban and 54.3% in rural panels. All 12 panels qualified. The first 24 months alone determine this support. The last 12 months are replayed chronologically, with up to three active points selected per panel per month. The published points are approximate. This artificial equal split cannot estimate the frequency or cause of real dispersion. Results reuse one data vintage and a small set of backgrounds.

## Reproduce locally

From this directory with Python 3.12 and its standard library, run

```sh
python3 -B -m unittest -v test_dispersion
python3 -B dispersion.py --check
```

Omit `--check` to regenerate [aggregate.json](aggregate.json). It includes the two other rankers, size breakdowns, coverage and checksums. The local protocol lock records the intended analysis before the first dispersion run. The inputs and engine were already available. This is an exploratory stress test.
