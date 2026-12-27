# Police outcomes in England and Wales

A reproducible local pilot for a UK crime evidence service · 27 December 2026

## Reproduce the analysis

The CSVs are ready to use. To rebuild, use Python 3.10 or later in a fresh virtual environment. Run the commands from this directory with assertions enabled. A fresh run downloads approximately 95 MB of public statistics to a local cache. No credentials are needed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python build.py
.venv/bin/python mix.py
.venv/bin/python stability.py
.venv/bin/python pending.py
.venv/bin/python peers.py
.venv/bin/python verify.py
```

The [Home Office outcomes release](https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables) updated 22 October 2026 contains a separate workbook for each financial year. The scripts pin the exact March 2025, March 2026 and June 2026 files and the [July 2026 Most Similar Forces annexes](https://www.gov.uk/government/publications/most-similar-forces) by SHA-256 digest. The archive contains derived aggregates and code, with links to the originals. The June workbook supplies only April–June 2026. For the year ending June, use the previous year's financial quarters 2–4 plus quarter 1 of the current financial year. Each of the three download scripts accepts a cache folder as its first argument.

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Source organisations do not endorse these calculations. This is an exploratory snapshot. Review the [definitions](https://www.gov.uk/government/statistics/police-recorded-crime-open-data-tables/police-recorded-crime-and-outcomes-open-data-tables-user-guide) before comparing.

## Files and statistical units

- **by_code.csv** holds 6,450 force × quarter × offence code cells. The first quarter ends June 2025. The earlier workbook is read separately for the annual stability check.
- **outcomes.csv** has 602 rows, spanning 43 territorial forces, seven overlapping offence selections and two overlapping 12-month windows. British Transport Police has no comparable territory. The two windows share nine months, so do not treat them as independent. All burglary includes the subgroups and legacy codes. Do not sum all the rows. Current home codes are 28I through 28L plus 29B, unconnected residential buildings 28M through 28P plus 29C, and business/community 30C, 30D and 31A. Includes attempts. Codes 46, 39 and 34B cover shoplifting, theft from the person and personal robbery. None isolates phones.
- **outcomes.json** nests the same figures by period, offence and force. Values follow the numeric columns of outcomes.csv from recorded to expected_pending in order. Use the CSV for quality flags.
- **mix.csv** directly standardises each force to the same pooled proportions of the three current burglary groups. For each outcome, sum the three force rates times those three common weights. Excludes legacy codes and Humberside. The 42-force pool includes the selected force. This answers what the force rate would be at a fixed broad mix. The reference set supplies 217,482 burglaries for the year to June 2026.
- **stability.csv** uses different questions and weights. It covers two disjoint years ending June 2025 and June 2026 for the same 42 forces, four offence groups and three metrics. For each target force, apply the other 41 forces' combined outcome rate within each exact offence code and quarter to the target force's recorded count in that cell. Sum across cells and divide by total target records. The result answers what the pooled rate would be at the target force's mix. This is indirect standardisation. Expect differences from the direct result.
- **pending.csv** varies the allocation of the outstanding cases in stability.csv. The lower bound subtracts the weighted pending share of the other forces from the observed gap. The upper adds the target force's pending share. Denominators and all recorded decisions stay fixed. These are logical bounds on that specific source of uncertainty. They exclude subsequent revisions, missing crimes, misclassification, reopening, variability over time and sampling uncertainty. Each outcome is considered separately.
- **peers.csv** checks the year to June 2026 against [Home Office Annex B](https://www.gov.uk/government/publications/most-similar-forces/most-similar-forces-user-guide), with the same indirect method and bounds. These neighbours were designed for weighted crime and antisocial behaviour, so this is a sensitivity check for outcomes. The group for Dorset is West Mercia, Warwickshire, Devon and Cornwall, Cheshire, Avon and Somerset, Suffolk and Gloucestershire. No group for City of London. Humberside is excluded from both sides, leaving 41 target forces and six or seven peers each. Cells without comparable exposure are blank. Check qa and n_peers. Gaps are percentage points.

## Three questions with different denominators

1. Of all offences **recorded** in the year, how many have this outcome in the October release? Sum column L for code 18 or 1 and divide by all L. Code 0 is pending, code 18 means investigation complete with no suspect identified. Code 1 includes alternative charges or summonses. Other reasons an investigation stopped, including code 14, stay separate from 18.
2. Of that **same cohort with an assigned outcome**, how many have it? Divide the same numerator by all L less code 0. Quicker-to-resolve cases can dominate.
3. Of **investigations closed** in the year, how many have it? Use column M for numerator and denominator. This includes investigations of offences recorded earlier. Code 0 has no closure. For Dorset eight legacy closures in the June window account for the difference between all closures and the three modern groups.

The [Home Office has consulted on changing the headline measure](https://www.gov.uk/government/statistics/crime-outcomes-in-england-and-wales-2025-to-2026/user-engagement-exercise). Preserve these series separately. Their units are police-recorded offences and outcomes. They cannot supply a conviction probability or count distinct offenders.

## Data quality

Humberside has negative source values for pending, code 28K, in all five quarters in by_code.csv. Its earlier workbook also flags comparability. Retain the original signed counts, withhold affected comparisons and display the flag. In outcomes.csv only, expected counts use all other territorial forces with the affected cells excluded. These reference fields therefore differ from the constant panel in stability.csv. Blank expectations indicate a flagged cohort or a missing comparison stratum. The public-facing comparison should hide affected recorded rates and show reported closures separately.

One unusually high share of pending shoplifting records can also move a pooled benchmark. For example, Avon and Somerset has 37.2% pending in the year to June 2026. Never interpret an immediate recorded-cohort rate as final. Low denominators deserve explicit warnings. A fine-grained model should enforce minimum precision before public release.

These checks were chosen after seeing the Dorset data. They can prioritise an audit. They cannot establish causation, negligence, hidden crime, or a statistically exceptional force. Freeze future hypotheses and evaluate on new periods before publishing claims about persistence.
