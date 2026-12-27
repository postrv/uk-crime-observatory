# What the offence data cover

The [Home Office outcomes workbooks](https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables) published on 22 October 2026 describe crimes recorded by police in England and Wales. Each entry counts an offence. One incident can result in more than one recorded offence. The series cannot estimate unreported crime, count victims, identify suspects, or measure convictions.

## Reconciling the national headline

| Year ending June 2026 | Recorded offences excluding fraud |
|---|---:|
| 43 territorial forces in England and Wales | 5,152,584 |
| British Transport Police, shown separately | 94,066 |
| England and Wales including British Transport Police | 5,246,650 |

The total in [ONS Police Force Area Table P1](https://www.ons.gov.uk/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables) includes British Transport Police. The map and code index use the 43 territorial forces so each force has its own geographic area. A recorded offence on the rail network should not be attributed to a local force on the basis of its location.

The [Scottish Government](https://www.gov.scot/publications/recorded-crime-in-scotland-year-ending-september-2026/pages/data-and-methodology/) uses its own legislation and recording rules. The [Police Service of Northern Ireland](https://www.psni.police.uk/sites/default/files/2026-11/Police%20Recorded%20Crime%20User%20Guide.pdf) applies many similar rules, with differences in offence definitions and available outcomes. Neither series contributes to the 43-force comparisons.

## Offence detail

- The three workbooks cover nine quarters from April 2024 to June 2026. Each quarter contains 44 forces, 184 offence codes and 24 outcome types. The build reads all 1,748,736 rows. The eight codes in the historic fraud group are excluded. A separate fraud publication would be needed to cover modern fraud.
- The [code index](../site/data/code_index.json) preserves all 176 remaining Home Office labels. Column H marks 32 codes as expired. Those rows have unavailable recorded counts and can still contribute to closures. Their code-level recorded vectors are null. A further 15 of the 144 codes carrying numeric counts have zero recorded offences across the 43 forces in the latest annual window. Some cover historical classifications. There are 129 codes with a positive territorial count in the year to June 2026.
- The 28 [analysis groups](../data/all_crime_outcomes/offence_taxonomy.json) overlap. Adding their counts double-counts crimes. The custom selection with ID `indictable_serious_composite` includes violence with injury, sexual offences, robbery, burglary and other selected groups. It omits many other offences including shoplifting and drug possession. The workbooks have no mode-of-trial field. The composite cannot estimate the number of indictable offences or cases sent to the Crown Court.
- Each code has an official description, group, subgroup and a list of matching project categories. In the index, `rows[p][f][k]` corresponds to `periods[p]`, `forces[f]` and `fields[k]`. The last force is British Transport Police. Each `totals[p]` sums the other 43, including the signed values from flagged records. The corresponding `qa[p]` lists force indices with negative source cells. Check these before interpreting a rate. The 25 negative cells in the source are all pending counts in Humberside. The annual sum can obscure a negative quarter.
- Both years to June are disjoint. The years ending March 2026 and June 2026 overlap by nine months. The earlier cohort has also had more time to receive outcomes. A change between cohorts can reflect case completion, recording practice or reporting behaviour.
- The [Police.uk street feed](https://data.police.uk/docs/method/crime-street/) uses broader categories and anonymised locations. An individual Home Office offence code in this index does not identify the corresponding incidents in street data.

## How outcomes are grouped

Use column L for the cohort recorded in a given period. Column M covers investigations closed in that period, some of which began earlier. The index uses the recorded cohort. All seven outcome groups sum to that cohort's recorded total. The [Home Office user guide](https://www.gov.uk/government/statistics/police-recorded-crime-open-data-tables/police-recorded-crime-and-outcomes-open-data-tables-user-guide) explains the recording framework.

| Group | Outcome codes | Territorial count, year ending June 2026 |
|---|---|---:|
| Still awaiting an outcome | 0 | 409,552 |
| Charged or summonsed | 1 | 453,362 |
| Formal and informal out-of-court disposals | 2, 3, 6, 7, 8 | 221,467 |
| Evidential difficulties, victim support unavailable | 14, 16 | 1,247,420 |
| Evidential difficulties, suspect identified and victim supports action | 15 | 722,908 |
| Investigation complete, no suspect identified | 18 | 1,912,595 |
| Other outcomes, including offences taken into consideration | 4, 5, 9–13, 17, 20–24 | 185,280 |

The workbook places outcome 4 in its own group. The revised seven-group breakdown includes its 3,065 territorial records in **other outcomes**. The originally archived model snapshot groups them with out-of-court disposals. Use the corrected tables for those two measures.

The index separates outcome 14 (266,114 cases without an identified suspect) from outcome 16 (981,306 with an identified suspect). Both relate to lack of victim support, which can have many causes. Outcome 18 alone measures completed investigations recorded under that specific code. An outcome 1 can involve a different offence from the one originally recorded. Court results require separate data.

## Rates and comparisons

ONS Table P3 reports a mid-2025 population of 62,010,000 for England and Wales and 25,842,000 projected households. The corresponding force sums are 62,010,400 and 25,842,200 because the estimates are rounded individually. A rate per resident is an area-level indicator. It does not measure a visitor's risk or a household's probability of burglary. City of London resident rates are suppressed because its daytime population differs substantially from its resident population.

The exact comparison uses rates for the same quarter and offence code, excluding the selected force and flagged reference cells. In 69 annual comparisons a rare code has no recorded offences in any other eligible force in that quarter. The strict table retains the missing comparison. A [supplementary file](../data/all_crime_outcomes/fallback_expected.csv) preserves the matched contributions and uses the same quarter's wider category among other forces for only the unsupported observations. Its `n_fallback` column records how many offences required this substitution, at most 13 per comparison. It leaves the force's own outcome counts untouched. A broader category may have a different outcome mix.

## Reproduce the checks

From the repository root, use Python with the dependencies in [requirements.txt](../requirements.txt).

```sh
python pipeline/build_all_crime_outcomes.py
python data/all_crime_outcomes/verify_all_crime.py
python pipeline/test_offence_coverage.py -v
```

The first command rebuilds the outcome tables and code index from three hash-verified workbooks. The remaining checks use the published files alone. The coverage tests recombine the individual codes for 3,696 annual force and group records and compare all 1,035 recorded counts across 23 columns of ONS Table P1, plus 88 population and household values in P3, with reference digests from the published workbook. The ONS tables use the same underlying Home Office records. This detects extraction and grouping errors but cannot detect recording errors shared by both publications.

To additionally verify those digests directly against the original ONS workbook, place the [June 2026 XLSX](https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables/yearendingjune2026/pfatablesyejune2026.xlsx) at `data/cache/pfatablesyejune2026.xlsx` and run the tests again. The checks verify its SHA-256 digest against the [population metadata](../data/all_crime_outcomes/force_populations.json).

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
