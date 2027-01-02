# Analysis plan: accommodation and recorded crime across local areas

Written on 2 January 2027, after inspecting the coverage and quality of each source and before joining any accommodation figures to crime figures. The plan and the results were first published together, so readers cannot verify that order independently. Treat the study as exploratory.

## Purpose and limits

The study asks whether area-level recorded crime moves with the number of people in Home Office asylum accommodation, and whether it differs with the estimated number of houses in multiple occupation (HMOs). Increases, decreases and no clear association are all reported.

- The smallest unit is a local authority or a group of them. No address, premises or map point is used or published.
- Only estimates pooled across all areas are published. The study produces no result, ranking or chart point for an individual area.
- Recorded crime totals do not say who offended or who was harmed. They can include crimes against residents of this accommodation, protests and changes in policing and reporting.
- An association is not evidence of cause. Accommodation is not placed at random.
- An HMO is a rented home shared by at least three tenants from more than one household. HMOs are analysed separately and are not a measure of asylum accommodation.

## Areas

England and Wales. Local authorities on April 2023 boundaries are matched to Home Office community safety partnerships. Where either source combines areas, both are combined. Dorset and Bournemouth, Christchurch and Poole form one area because Christchurch changed sides in 2019. Manchester Airport is counted with Manchester. The City of London and the Isles of Scilly are excluded because resident population is an unsuitable denominator.

A police force's figures for a quarter are dropped when more than 10% of its offences in that quarter have no assigned area.

## Outcomes

Six outcomes, taken from the district comparisons already in the intervention register: all recorded crime excluding fraud, violence against the person, theft offences (the sum of burglary, vehicle offences, theft from the person, bicycle theft, shoplifting and other theft), shoplifting, public order offences, and criminal damage and arson.

## Study 1: asylum accommodation, changes within areas (primary)

- **Source.** Home Office table Asy_D11, all support types. Hotel figures by area start on 31 December 2022.
- **Period.** The 14 quarters from January 2023 to June 2026.
- **Exposure.** People accommodated per 1,000 residents, using the mid-2024 population. The value for a quarter is the mean of the counts at its start and end. An area absent from the table has zero.
- **Model.** Weighted least squares of log offences on hotel accommodation and dispersal accommodation together, with all other accommodation types as a control, an intercept for each area and an intercept for each police force in each quarter. Weights are population. Standard errors are clustered by area, with a t distribution on G − 1 degrees of freedom.
- **Inclusion.** An area needs at least eight usable quarters and, for that outcome, an average of at least 20 offences a quarter and no zero quarter.
- **Reported effect.** The percentage difference in recorded offences for one more accommodated person per 1,000 residents, 100 × (exp(b) − 1), with a 95% interval.
- **Multiple testing.** Holm adjustment across the 12 tests (two exposures, six outcomes).

### Checks

1. **Lead check.** Add both exposures measured four quarters later and test the lead term. Future accommodation cannot affect current crime, so a clear lead association suggests that areas were already on different paths.
2. **Equal weights.** Refit without population weights.
3. **Annual changes.** Regress the four-quarter change in log offences on the four-quarter change in exposures, with force-by-quarter intercepts.
4. **Influence.** Refit leaving out each police force in turn.

### Reading

- *No clear association* when the Holm-adjusted p is 0.05 or more.
- *Consistent association* when the adjusted p is below 0.05, the lead term's p is 0.05 or more, and the equal-weight, annual-change and every leave-one-force-out estimate have the same sign.
- *Fragile association* in all other cases.

## Study 2: differences between areas

For each exposure, compare areas at one point in time, first with no adjustment and then adjusting for log population density, the share of adults unemployed, the share who are full-time students (all from Census 2021) and region. The outcome is log offences per resident. Weights are population and standard errors are robust (HC3). The overall Index of Multiple Deprivation is not used because it contains a crime measure.

- **Asylum accommodation.** July 2025 to June 2026. Hotel and dispersal accommodation enter together. These comparisons are descriptive and carry no verdict.
- **HMOs (primary for HMOs).** England only. Estimated HMOs at 31 March 2025 (LAHS item f8a) per 1,000 residents, against offences from April 2024 to March 2025. The effect is the percentage difference for twice as many HMOs per resident. Zero or blank estimates are treated as missing. Holm adjustment covers the six adjusted tests. Checks: equal weights, leaving out each police force, and substituting properties holding a mandatory HMO licence (item f10a). A *consistent association* needs an adjusted p below 0.05 and the same sign in every check.

An area is included only if all four quarters are usable and it recorded at least 80 offences of that type.

Changes in HMO estimates over time are not modelled. About half of councils repeat the same estimate each year, and the publisher attributes the latest national fall mainly to one council changing its method.

## Charts

Charts show pooled estimates and averages for ten equal groups of areas. No chart shows an individual area. Context totals are given for the UK and its regions only.
