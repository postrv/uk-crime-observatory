# How to use UK trends

[Open UK trends](https://uk-crime-observatory.laurence-avent.workers.dev/#nations) · [Source and checksum register](../site/data/nations.json) · [Build and verification](../pipeline/nations_v6.py)

Choose a source, place, offence, measure and period. Select a bar to move the end of the chart. The date menu also moves forward. **Keep this view to compare** holds the current explanation beside a second selection. **Download selected series** exports the time series up to the selected period with quality flags and a publisher link. The chosen source and area appear in the page URL, for example `/?source=psni&area=...#nations`, so you can share that view. The area is left out when it is the source's default, and an unrecognised value opens the default. Offence, measure and period choices stay in the page. The browser requests one public dataset per source.

This is a release snapshot captured on 27 December 2026. Different rows have different end dates. Only compare figures with compatible reporting rules, geography and time basis. No source here establishes a link between individual incidents.

| Series | Geography | Reporting period | Measures |
| --- | --- | --- | --- |
| [Police.uk archive](https://data.police.uk/data/archive/) | 43 territorial providers in England and Wales plus BTP and PSNI | Nov 2017 – Oct 2026 | 14 street categories including antisocial behaviour |
| [District extracts](../data/historical/police_uk_district_monthly_2017_2026.csv) | 317 harmonised district labels, England and Wales | Nov 2017 – Oct 2026 | Published street rows with an assigned small area |
| [Greater Manchester Police](https://www.gmp.police.uk/police-forces/greater-manchester-police/areas/greater-manchester-force-content/sd/stats-and-data/neighbourhood-crime/) | 13 policing districts, Unknown and force total | Oct 2019 – Sep 2026 | Six neighbourhood crime groups |
| [PSNI](https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/police-recorded-crime-statistics) | 11 districts and Northern Ireland | Dec 2024 – Nov 2026 | 19 categories including the total. Recorded crimes, sanctions, published sanction rate |
| [Scottish Government](https://data.gov.scot/dataset/recorded_crimes_and_offences) | 32 councils and Scotland | 1996/97 – 2025/26 | 60 available labels across years. Counts and rates per 10,000 |
| [Police Scotland](https://www.scotland.police.uk/about-us/how-we-do-it/crime-data/) | 357 distinct named council and ward combinations over time, 32 unassigned groups and 32 derived council sums | Apr 2019 – Dec 2025 | Eight groups, two broad totals and four selected categories. Separate recorded and detected series |

## How comparisons work

The large number is the source value for that selection. Changes compare the same calendar month in the prior year or the preceding financial year. For percentage rates the change uses percentage points. For other values the relative change uses the earlier value as denominator, omitting a percentage change when that baseline is zero. When all 24 monthly count cells pass the checks, two consecutive 12-month sums give longer context. This comparison is withheld for rate series. A year-on-year comparison uses the two endpoints and does not imply completeness between them.

| Question | Interpretation |
| --- | --- |
| Same source, area, offence and recording basis over time | Comparable subject to completeness, class changes, geography and recording practice |
| Housebreaking in Scotland versus burglary elsewhere | Approximate topic only. Legal definitions and source scope differ |
| PSNI sanction rates versus charge outcomes or Scottish detections | No equivalent common measure. The numerator dates and outcomes differ |
| Sum across sources or rank all UK districts | Unavailable. Police.uk overlaps GMP and PSNI. Other jurisdictions retain different classifications |

Charts display at most 24 periods. The table and CSV give the full selected history. A missing category cell remains blank. A partial upload, absent provider or disagreement between the street archive and availability check prevents display for that month. An available month with a provider warning can show a count with its warning but blocks automatic comparisons. Backfilled months use the revised snapshot and the table labels them. The raw source panel JSON retains published counts under flags for audit. Never sum overlapping labels.

## Specific checks

### England and Wales

The [coverage ledger](../data/historical/police_uk_monthly_coverage_2017_2026.json) and [API availability snapshot](../data/police_uk_health.json) disagree on five of 1,080 overlapping provider months. The October 2026 archive lacks South Wales, although the later check reports availability. The same happens for BTP in February 2025. Cumbria in August 2025 and September 2026, and Sussex in January 2026 have archived rows despite an API gap. The register shows the two observations independently. The availability check is a snapshot of provider publication, not a count of crimes. Historical years before the overlap use archive checks alone.

The district extract sums rows assigned to a district across providers. Its quality flag follows the original primary territorial provider, so it cannot detect every partial contribution at borders. Geography follows the [original harmonisation](../pipeline/ingest_police_uk_history.py) plus an explicit alias for [Vale of Glamorgan, W06000014](https://www.ons.gov.uk/explore-local-statistics/areas/W06000014-vale-of-glamorgan). The two spellings occur in 27 of the same months across providers. The original South Wales files in the October 2023 release overlap in 24 months, share 76 small-area codes and share zero non-empty crime IDs between labels. These are complementary row counts. Blank crime IDs do not permit an incident identity check. Summing by month and category preserves 94,551 records. May 2023 has 461 + 402 = 863 and June has 928. The old CSV remains untouched. This correction addresses a specific naming problem. The other district labels remain subject to historical boundary and source limitations.

Greater Manchester district totals including unknown locations match the force for all 504 category months displayed. The workbook has all-zero values in all six groups for August and September 2019. It also contains spreadsheet errors after September 2026. Both ranges are excluded. The original police recording dates can differ from occurrence dates.

### Northern Ireland

The [PSNI monthly release](https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/police-recorded-crime-statistics) was published on 17 December 2026. The first pivot cache behind the crime table supplies both counts and the published percentage. A rate compares sanctions applied that month, including on older crimes, with crimes recorded in that period. It can exceed 100%. A zero denominator leaves 285 rate cells blank.

PSNI explains that recent totals can include records awaiting classification or district allocation. Seven national monthly counts exceed the sum of the districts. The November 2026 difference is eight. In 26 recent all-crime cells the published percentage differs from direct division by more than rounding would explain. The viewer preserves those official rates, flags the discrepancy and withholds automatic comparisons. It does not infer the cause of the disagreement.

### Scotland

The [annual Scottish release](https://data.gov.scot/dataset/recorded_crimes_and_offences) is the official count by year of recording. It is published under the Open Government Licence. All other populated annual count groups reconcile across councils except theft by opening lockfast places in 1999/2000. Clackmannanshire is missing and the remaining sum differs from the national figure. The viewer flags that category and year.

[Police Scotland ward management data](https://www.scotland.police.uk/about-us/how-we-do-it/crime-data/) are provisional. Recorded counts use the raised date. Detected counts use the detection date. Never divide the two to estimate a cohort detection rate. The compiler sums eight published groups plus two broad bundles, groups 1–5 and 6–8. Four additional filters use the source labels for robbery, shoplifting and theft from a motor vehicle, plus labels containing “housebreaking” including attempts. These filters overlap the broader groups. Unknown locations remain visible. The ward names are preserved within each council, with an initial dot removed from Other / Unknown. The Western Isles council is aligned to Na h-Eileanan Siar.

The annual panel stores 1,515 paired council, group and year observations for 2019/20 to 2024/25 where all 12 management months are present. Select a council and an individual broad group to see the paired figures. Differences are a quality check only. Revisions, mapping and dates can differ. Local boundaries may also change over time. Police Scotland advises caution comparing pandemic years.

## Reproduce

From the repository root with Python 3.12, the first command is offline. The second rechecks 36 South Wales monthly files with temporary read-only range downloads. The third rebuilds all panels, using a local cache and SHA-256 checks for the 17 pinned publisher files. Add `--refresh` to the third command to redownload them. Unknown file revisions stop the build.

```sh
python pipeline/nations_v6.py --check
python pipeline/nations_v6.py --check --audit-vale
python pipeline/nations_v6.py --build
```

The [publisher manifest](../data/nations_sources_v6.json) identifies the original downloads, lengths and digests. The [release catalogue](../site/data/nations.json) gives generated hashes, date spans and source conflicts. Series are indexed by area name and then zero-based category and measure separated by a dot. Each array aligns with the dates array. An absent key or null value represents no available cell. Source rights and attribution remain with each publisher.
