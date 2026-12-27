# What changes when an archive is revised?

**Two of 130 comparable monthly queues changed membership for each of the four ranking methods.** Each method placed 371 selections across the queues. Two selections dropped out and two entered. The revised archive also filled a provider gap that would otherwise be easy to overlook. Treating that later upload as available in July would add two comparisons that could not have been run from July's snapshot.

The [aggregate results](../results/vintages.json) compare eleven earlier [Police.uk archives](https://data.police.uk/data/archive/) with the [October 2026 reference archive](https://data.police.uk/data/archive/2026-10.zip). We retrieved the files retrospectively on 27 December 2026. A vintage is the archive labelled with the month being scored. That label refers to the latest data month. It does not tell us when the public could obtain the data. Archive objects can be replaced. The dates below are the providers' storage object modification times in UTC. The October reference was last modified on 8 December 2026. We lack independently observed first publication dates.

## Changes in provider totals

Each row compares that month's all-category street CSV totals over the same providers on each side. The volume columns cover whole providers. The final column counts changes in selected sets for the recurrence ranking within the six sampled circles and two categories. The other rankings gave the same monthly numbers of changed sets. Each archive link downloads a large ZIP.

| Data month | Object modified | Matched providers | Earlier rows | October rows | Changed queues |
|---|---|---:|---:|---:|---:|
| [2025-11](https://data.police.uk/data/archive/2025-11.zip) | 2026-01-05 | 6 | 53,512 | 53,512 | 0 |
| [2025-12](https://data.police.uk/data/archive/2025-12.zip) | 2026-02-02 | 6 | 51,749 | 51,749 | 0 |
| [2026-01](https://data.police.uk/data/archive/2026-01.zip) | 2026-02-26 | 6 | 51,375 | 51,375 | 0 |
| [2026-02](https://data.police.uk/data/archive/2026-02.zip) | 2026-04-08 | 6 | 49,329 | 49,329 | 0 |
| [2026-03](https://data.police.uk/data/archive/2026-03.zip) | 2026-04-29 | 6 | 57,738 | 57,738 | 0 |
| [2026-04](https://data.police.uk/data/archive/2026-04.zip) | 2026-06-03 | 6 | 57,135 | 55,117 | 2 |
| [2026-05](https://data.police.uk/data/archive/2026-05.zip) | 2026-07-07 | 6 | 61,702 | 61,717 | 0 |
| [2026-06](https://data.police.uk/data/archive/2026-06.zip) | 2026-07-29 | 6 | 61,922 | 61,922 | 0 |
| [2026-07](https://data.police.uk/data/archive/2026-07.zip) | 2026-09-03 | 5 | 61,093 | 61,093 | 0 |
| [2026-08](https://data.police.uk/data/archive/2026-08.zip) | 2026-09-30 | 6 | 64,485 | 64,485 | 0 |
| [2026-09](https://data.police.uk/data/archive/2026-09.zip) | 2026-11-05 | 6 | 59,664 | 59,664 | 0 |

Across 65 matched provider-months, totals fell from 629,704 to 627,701. Both changes were in West Mercia. April moved from 8,456 to 6,438 rows and May from 9,089 to 9,104. The original July ZIP contained no North Yorkshire street CSV for July. The reference archive supplied 6,077 rows. Both sides exclude that provider from July's comparison. For the two selected categories in matched circles, the comparable current-month totals changed from 3,057 to 3,053 reports. These are changes to published files. The comparison cannot identify why the revisions occurred.

## Replay

1. Read the current month and preceding 24 months from the earlier archive. Independently take those **same 25 months** from the reference archive, dropping all later months before ranking. Use the [six area definitions](../data/historical/validation_fresh.json), burglary and vehicle crime. No reports are planted. The October extraction reproduces all 216 provider totals and all 36-month point profiles in the frozen background up to a permutation of point labels.
2. The candidate definition and four [monthly ranking methods](../stats/replay/README.md) are fixed. Each method selects at most three points with a current report per area and category. A point groups matching published coordinates and location text. A stable opaque label replaces file-order indices to keep ties comparable across uploads. Consequently this audit can resolve ties differently from the separate planted-series experiment. Reverse tie order as a second check. Each method still changes two queues.
3. Withhold both categories if either history contains an absent file, no records or a provider total under 15% of its observed 25-month median. This is a screen for unusually small uploads. Other incompleteness may go undetected. A missing whole archive is listed separately. Never substitute a later upload or a zero. A true zero within a qualifying provider's small circle remains usable.
4. Count changes in queue membership, ignoring permutations within the same selected set. Row revisions, point distributions and ranking changes are different quantities. Eight panels changed somewhere in their 24-month history. Two changed their current point distributions. Those panels need not be the same.
5. There were 1,649 valid member comparisons across the overlapping 25-month windows. Sixteen provider totals changed. Every one of those CSV files differed in at least one byte. CSVs include fields such as outcomes and may change in ordering or formatting. A byte difference alone cannot demonstrate a count change. These overlapping comparisons are dependent and should not be added to the 65 target-month comparisons.

Neither a changed selection nor an unchanged one establishes a link between cases. Six selected English circles give limited evidence about other areas, other offences or later releases.

## Reproduce from the checkout

Run with Python 3.12 and the standard library. The first two commands require no network access.

```sh
python3 -B pipeline/vintages.py --check
python3 -B -m unittest pipeline.test_vintages
```

For each [snapshot](../data/historical/vintages/) the [capture script](../pipeline/vintage_capture.py) requests the ZIP directory and the relevant byte ranges only. It checks the archive object identity and the returned ranges, then verifies each extracted member through the ZIP reader. The snapshot records the public URL, object modification time, file size, ETag, hash of the final MiB, and SHA-256 of every included uncompressed member. The ETag is an object identifier. No whole-ZIP hash is inferred from these parts. The member path is `YYYY-MM/YYYY-MM-<force>-street.csv`. Missing members are represented by null. Only public count histories keyed by opaque point labels are retained. No incident IDs, location strings, ranked locations or coordinate lists are exported by this audit.

To compare a fresh retrieval to the frozen snapshots, use a new directory. The reference needs all 36 months. Earlier snapshots need only 25. If a hash differs, inspect the source metadata before attributing a difference to recording practices.

```sh
python3 -B pipeline/vintage_capture.py 2026-07 --output build/recheck-archives --history 25
python3 -B pipeline/vintage_capture.py 2026-10 --output build/recheck-archives --history 36
cmp data/historical/vintages/2026-07.json build/recheck-archives/2026-07.json
cmp data/historical/vintages/2026-10.json build/recheck-archives/2026-10.json
```

## Continuing observation

The [read-only scheduled workflow](../.github/workflows/vintages.yml) runs on the 16th of each month at 08:27 UTC and supports a manual run. The workflow has read access to repository contents and previous Action runs. It rechecks the pinned release and restores the last successful default-branch observation if still available. The [monitor](../pipeline/vintage_monitor.py) retains **all** snapshots from November 2025 onwards, verifies the carried snapshot hashes, and fetches any missing public vintages after the frozen release. For new observations it captures all 36 months so each can later serve as a reference. It checks the latest object again even when its month has already been observed.

Each artifact contains the cumulative snapshots, an observation ledger with retrieval dates and hashes, a log of files fetched or carried forward, and a comparison of the latest eleven preceding months. Artifacts are retained for up to 90 days. Each successful run refreshes the cumulative copy. If previous artifacts expire, the released snapshots remain in Git and the monitor recaptures any additional vintages still listed by Police.uk. Earlier observation times and superseded files cannot be recovered from a new capture alone.

A missing monthly archive, changed upload of a retained latest snapshot or retrieval failure fails the check. A replacement is saved separately for inspection. A missing individual provider is reported as a gap within the comparison. The workflow has no repository write or deployment step. Run locally from the repository root using a new output directory, optionally supplying a prior successful artifact directory with `--previous`.

```sh
python3 -B pipeline/vintage_monitor.py --output build/vintage-observation
```

For a release update, review the captured objects, preserve prior calendar snapshots and explicitly adopt a new reference together with reconciled coverage and input data. Monthly observations can miss interim replacements. The public release stays on its pinned comparison until deliberately refreshed.

Contains public sector information from Police.uk licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
