# Accommodation and recorded crime across local areas

[Open the study](https://uk-crime-observatory.laurence-avent.workers.dev/accommodation/) · [Analysis plan](../data/accommodation/PROTOCOL.md) · [Results](../site/data/accommodation.json) · [Code](../stats/accommodation.py) · [Sources and checksums](../data/accommodation/sources.json)

## Purpose and safeguards

This exploratory study tests for statistical associations between accommodation and police recorded crime, to inform public policy. It must not be used to identify, target or harass any person, household or premises.

- The study uses local-authority totals that government already publishes. It holds no addresses, premises or coordinates.
- The website and results file contain only estimates pooled across all areas, averages for groups of areas, and national and regional totals. There are no results or rankings for individual areas.
- Recorded crime does not identify offenders or victims. Totals can include offences against people living in this accommodation, offences connected with protests, and the effects of policing and reporting.
- Increases, decreases and null results are all reported.

## Summary

- **Asylum accommodation.** Following 282 areas in England and Wales from January 2023 to June 2026, none of 12 tests shows a clear association between changes in the number of people accommodated and changes in recorded crime.
- **Raw comparisons mislead.** Areas with more asylum accommodation record more crime in 10 of 12 unadjusted comparisons. None remains after allowing for population density, unemployment, students and region.
- **Shared housing.** Across 258 English areas, those with more estimated houses in multiple occupation (HMOs) record somewhat more crime after the same adjustment. This compares different areas at one time and is weaker evidence.

## Asylum accommodation

![Estimates for asylum accommodation](../figures/fig11_asylum_accommodation_and_crime.png)

Home Office table Asy_D11 counts people receiving asylum support at each quarter end. Figures for hotel accommodation by local authority begin on 31 December 2022. Across the UK, 56,018 people were in hotels in September 2023 and 13,185 in September 2026, while dispersal housing rose from 58,444 to 72,194.

The model regresses log quarterly offences on hotel and dispersal accommodation per 1,000 residents, controlling for other accommodation types, with fixed effects for each area and for each police force in each quarter. It is weighted by population, and standard errors are clustered by area. The sample has 3,916 area-quarters in 40 police forces.

Figures are the percentage difference in offences for one more accommodated person per 1,000 residents, with 95% intervals. That is a large change: the typical movement within an area, after fixed effects, was 0.28 for hotels and 0.19 for dispersal housing.

| Outcome | Type | Main estimate | p | Holm p | Lead check | Equal weights | Annual changes | Leave one force out |
|---|---|---|---:|---:|---|---:|---:|---|
| All recorded crime | Hotel | +0.4 (−0.9 to 1.6) | 0.570 | 1.000 | −0.8 (−1.9 to 0.4) | +0.4 | +0.1 | 0.2 to 0.5 |
| All recorded crime | Dispersal | −0.9 (−2.1 to 0.2) | 0.106 | 0.985 | +1.0 (−0.7 to 2.8) | −0.4 | −0.9 | −1.2 to −0.3 |
| Violence against the person | Hotel | +0.5 (−0.1 to 1.2) | 0.098 | 0.985 | −0.5 (−1.3 to 0.3) | +0.6 | +0.5 | 0.4 to 0.7 |
| Violence against the person | Dispersal | −0.9 (−1.8 to −0.1) | 0.035 | 0.383 | +1.1 (−0.3 to 2.4) | −0.8 | −0.6 | −1.1 to −0.8 |
| Theft offences | Hotel | −0.2 (−1.8 to 1.6) | 0.863 | 1.000 | −0.9 (−2.6 to 0.8) | −0.2 | −0.2 | −0.3 to 0.2 |
| Theft offences | Dispersal | +0.2 (−2.0 to 2.5) | 0.848 | 1.000 | +2.2 (−1.3 to 5.8) | +1.2 | −0.3 | −0.3 to 1.6 |
| Shoplifting | Hotel | −2.1 (−4.7 to 0.6) | 0.124 | 0.994 | −1.5 (−5.1 to 2.2) | −0.9 | −0.7 | −2.7 to 0.7 |
| Shoplifting | Dispersal | −2.7 (−7.4 to 2.4) | 0.297 | 1.000 | −3.1 (−10.9 to 5.5) | −1.5 | −0.1 | −3.4 to −2.0 |
| Public order | Hotel | +0.6 (−0.4 to 1.6) | 0.241 | 1.000 | −1.2 (−2.7 to 0.3) | +0.5 | +1.2 | 0.4 to 0.7 |
| Public order | Dispersal | −1.6 (−2.9 to −0.4) | 0.013 | 0.151 | −2.3 (−4.6 to 0.2) | −1.4 | −0.9 | −2.0 to −1.3 |
| Criminal damage and arson | Hotel | +0.1 (−1.0 to 1.2) | 0.867 | 1.000 | +0.3 (−1.3 to 1.9) | 0.0 | +0.4 | −0.3 to 0.3 |
| Criminal damage and arson | Dispersal | −1.1 (−3.2 to 1.0) | 0.305 | 1.000 | −1.3 (−4.2 to 1.7) | −1.4 | −0.5 | −2.0 to −0.8 |

Two intervals for dispersal housing lie below zero before correction. Neither survives the Holm adjustment for 12 tests. For all recorded crime, the intervals are compatible with modest changes in either direction. The upper ends of all 12 intervals are below +2.5%.

### Differences between areas

The same exposures compared across 272 areas in the year to June 2026. Greater Manchester is absent because two of its quarters failed the coverage rule.

| Outcome | Type | Unadjusted | Adjusted |
|---|---|---|---|
| All recorded crime | Hotel | +11.3 (4.8 to 18.2) | +0.5 (−3.5 to 4.6) |
| All recorded crime | Dispersal | +14.9 (11.5 to 18.5) | −0.4 (−4.6 to 4.0) |
| Violence against the person | Hotel | +4.3 (−0.6 to 9.4) | −0.3 (−3.5 to 3.0) |
| Violence against the person | Dispersal | +16.2 (13.1 to 19.3) | +1.3 (−2.8 to 5.4) |
| Theft offences | Hotel | +22.9 (11.5 to 35.4) | +1.9 (−3.0 to 7.0) |
| Theft offences | Dispersal | +12.5 (7.8 to 17.3) | −1.5 (−6.3 to 3.7) |
| Shoplifting | Hotel | +15.3 (6.2 to 25.2) | +2.5 (−3.1 to 8.4) |
| Shoplifting | Dispersal | +17.5 (11.7 to 23.7) | −0.4 (−6.6 to 6.1) |
| Public order | Hotel | +6.1 (0.2 to 12.4) | +1.8 (−2.4 to 6.1) |
| Public order | Dispersal | +16.5 (10.9 to 22.3) | −1.1 (−7.3 to 5.5) |
| Criminal damage and arson | Hotel | +0.5 (−2.9 to 4.1) | −0.7 (−4.3 to 3.1) |
| Criminal damage and arson | Dispersal | +17.6 (13.9 to 21.5) | +2.7 (−2.0 to 7.7) |

## Houses in multiple occupation

![Estimates for shared housing](../figures/fig12_shared_housing_and_crime.png)

An HMO is a rented home shared by at least three tenants from more than one household who share facilities. Councils in England estimated 458,855 HMOs at 31 March 2025 and reported 95,217 properties holding a mandatory HMO licence. HMOs belong to the ordinary rented sector and are not a measure of asylum accommodation.

Figures are the percentage difference in offences per resident associated with twice as many HMOs per resident. The median area had 3.1 per 1,000 residents. The licensed check covers 252 areas.

| Outcome | Unadjusted | Adjusted | Holm p | Reading | Equal weights | Licensed HMOs |
|---|---|---|---:|---|---:|---|
| All recorded crime | +10.4 (8.4 to 12.5) | +3.3 (1.6 to 5.0) | <0.001 | Consistent | +3.6 | +3.3 (0.8 to 5.9) |
| Violence against the person | +6.0 (3.9 to 8.2) | +2.8 (1.0 to 4.8) | 0.006 | Consistent | +3.1 | +3.5 (1.3 to 5.6) |
| Theft offences | +16.4 (13.5 to 19.3) | +3.9 (1.7 to 6.1) | 0.001 | Consistent | +4.4 | +4.4 (1.2 to 7.8) |
| Shoplifting | +13.9 (11.1 to 16.7) | +7.7 (4.6 to 10.8) | <0.001 | Consistent | +9.7 | +9.8 (6.2 to 13.5) |
| Public order | +7.3 (4.4 to 10.3) | +2.0 (−0.6 to 4.7) | 0.128 | No clear association | +1.8 | +2.9 (−0.2 to 6.0) |
| Criminal damage and arson | +4.8 (2.7 to 6.9) | +3.5 (1.6 to 5.4) | 0.001 | Consistent | +4.1 | +3.0 (0.5 to 5.7) |

"Consistent" means only that the planned checks kept the same sign. The adjustment omits plausible confounders, including the size of the private rented sector, residential turnover, deprivation beyond unemployment, and the pull of town and city centres. The estimates are councils' own and are often rounded. About half are unchanged from one year to the next, and the [publisher's technical notes](https://www.gov.uk/government/statistics/local-authority-housing-statistics-technical-notes-2024-to-2025/local-authority-housing-statistics-technical-notes-2024-25) attribute most of the latest national fall to one council's change of method. For that reason changes over time were not modelled.

## Coverage

The 318 local authorities in England and Wales map to 298 analysis areas after combining those that share a community safety partnership and excluding the City of London and the Isles of Scilly. Force-quarters were dropped when more than 10% of offences had no assigned area: Dyfed-Powys (3), Greater Manchester (2), Humberside (14), Kent (11). Kent and Humberside therefore fall out of the main model entirely.

## Limitations

- The plan was written before outcomes were joined to exposures, but both were published on the same day.
- The window is three and a half years and mostly covers a period of falling hotel use. Effects of opening and closing accommodation are assumed to be symmetric.
- Accommodation may be withdrawn or placed in response to local conditions.
- Quarter-end counts miss short stays. Before March 2023 some people on Section 4 support in hotels were recorded under dispersal accommodation.
- An effect concentrated near particular buildings could be invisible in area totals. The study deliberately does not look below local-authority level.
- Six outcomes were tested. Others were not examined.

For comparison, [Bell, Fasani and Machin (2013)](https://doi.org/10.1162/REST_a_00337) studied the dispersal of asylum seekers in the late 1990s and early 2000s and found a modest rise in property crime and no effect on violent crime. The observatory's earlier [comparisons of three large sites](INTERVENTION_REGISTER.md#district-comparisons) found no clear change in 30 tests.

## Reproduction

```sh
python -m stats.accommodation --check
python stats/generate_accommodation_figures.py
python -m unittest pipeline/test_accommodation.py
```

`python pipeline/build_accommodation.py` downloads the sources again and rewrites the extracts in `data/accommodation/`. Those extracts restate published local-authority totals so that the results can be checked. Please do not use them to single out individual areas.
