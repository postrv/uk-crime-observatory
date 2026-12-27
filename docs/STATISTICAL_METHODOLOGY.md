# How to interpret the Observatory

The force explorer compares recorded offences and their published police outcomes. The local map answers a different question about reports near a selected location. A force comparison can suggest an audit question. It cannot establish how officers handled a particular crime, identify an offender or measure the likelihood of conviction.

[Coverage and definitions](COVERAGE.md) · [Current model](../stats/all_crime_observatory_model.py) · [Force scorecards](../results/all_crime_scorecards_ye_jun2026.csv) · [Local calculations](../site/interrogate_engine.js)

## What a flagged comparison means

In the **year ending June 2026**, Greater Manchester recorded 1,065 burglaries of unconnected residential buildings. Of these, 154 had a charge or summons and 27 were pending. The raw charge rate was 14.46%. At the same mix of offence codes and quarters, the other eligible forces would imply 1.98%. The raw gap was 12.48 percentage points.

| Check | Result for Greater Manchester | Interpretation |
|---|---:|---|
| Smoothed charge rate | 13.95% | Model estimate, with a 95% credible interval of 11.94% to 16.11% |
| Smoothed gap | +11.98 points | Measured against a fixed case-mix benchmark |
| Raw gap under extreme assignments of pending cases | +8.36 to +15.02 points | The direction survives both extremes |
| Raw gap against similar forces | +12.44 points | A second comparison using a different group of forces |
| Earlier year ending June 2025 | +2.83 points | Same direction in a separate cohort, with a smaller difference |

The comparison survives the adjustment for multiple searches described below. A useful next check would examine how these offences are classified and whether groups of linked cases account for the difference. Neither of those explanations can be resolved from the published counts. Missing Greater Manchester street uploads also prevent local corroboration during the affected months.

## Sources, geography and time

The [Home Office workbooks](https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables) published on 22 October 2026 cover offences through June 2026. The 43 territorial forces in England and Wales recorded **5,152,584 offences excluding fraud** in the latest annual window. British Transport Police contributed another 94,066, shown [separately](../data/all_crime_outcomes/btp_outcomes.csv). Scotland and Northern Ireland have separate series.

The [index](../site/data/code_index.json) contains 176 non-fraud offence codes. Of these, 32 are expired, 144 have numeric recording data and 129 have a positive territorial count in the year ending June 2026. The 28 [analysis groups](../data/all_crime_outcomes/offence_taxonomy.json) overlap. Adding them together double-counts offences. “Selected serious offences” is a project selection. The workbooks do not identify legal mode of trial.

The [annual tables](../data/all_crime_outcomes/all_crime_outcomes.csv) contain four windows ending in March and June of 2025 and 2026. The model uses the two June windows and March 2026. March and June of the same year overlap by nine months. The two June windows share no months, although the older cohort has had longer to receive outcomes.

### Choosing the denominator

| Question | Numerator | Denominator |
|---|---|---|
| What share of offences recorded in this period have a given outcome? | Recorded cohort with that outcome, column L | All recorded offences in the cohort, including pending |
| What share of assigned outcomes is of this type? | Same numerator | Recorded cohort less pending |
| What share of decisions made this period is of this type? | Investigations closed with that outcome, column M | All investigations closed in this period, including older cases |

The first is the primary rate. The second can favour outcomes assigned quickly. The third describes decisions made during the period. A charge or summons is a police outcome. Court records are necessary to measure convictions.

Counts sum across seven groups. Four are modelled separately, each against the rest of its cohort.

| Modelled outcome | Home Office code | Interpretation |
|---|---|---|
| Charge or summons | 1 | A charge may concern a different offence from the one first recorded |
| Investigation complete, no suspect identified | 18 | Other outcomes can also involve an unidentified suspect |
| Evidential difficulties involving lack of victim support | 14 and 16 | The codes differ on whether a suspect was identified. They cannot establish why support was unavailable |
| Evidential difficulties with an identified suspect and victim support | 15 | The data cannot establish where the evidential difficulty arose |

The remaining groups are pending, out-of-court disposals and other outcomes. Outcome 4, offences taken into consideration, now falls under other outcomes. The change moves 3,065 territorial records between groups without changing the overall total. See the [full reconciliation](COVERAGE.md#how-outcomes-are-grouped).

Per-resident rates use the [ONS estimates](../data/all_crime_outcomes/force_populations.json) for mid-2025. Area population provides imperfect exposure for commuters and visitors. City of London resident rates are suppressed. Household rates apply only where the denominator is appropriate for residential premises.

## Comparing forces

### Adjust for differences in offence mix

For force $j$, split each group by offence code and recording quarter, denoted by $s$. Multiply each local count $n_{js}$ by the rate among the other eligible forces in that stratum, then add the expected counts.

$$E_j = \sum_s n_{js}\frac{\sum_{i\ne j} y_{is}}{\sum_{i\ne j} n_{is}}, \qquad p_{0j} = E_j / n_j.$$

The raw gap in percentage points is $100(y_j-E_j)/n_j$. Adjusting for offence code and quarter leaves other differences in reporting, available evidence and enforcement activity unresolved.

- **Source quality.** The workbooks contain 25 negative pending cells, all in Humberside. The affected figures are flagged even when a positive annual total masks a negative quarter. The model excludes affected comparisons and zero denominators. Descriptive national totals preserve the source values.
- **Sparse comparisons.** An isolated code may have no recorded cases in any other eligible force that quarter. The strict data retain the missing comparison. For the model, only those observations use the broader group's rate in the same quarter among other eligible forces. The [fallback table](../data/all_crime_outcomes/fallback_expected.csv) records the affected count as `n_fallback`. This occurred in 17 force and group combinations in the latest annual window.
- **Similar forces.** A second benchmark uses the July 2026 Home Office Most Similar Forces lists. It matches the quarter and broad group. Missing peer exposure can leave the comparison unavailable. The peer lists do not match investigative circumstances.

### Account for pending cases

Let $P_j$ be the local pending count and $E_j^{P}$ the expected pending count from the same benchmark. With assignments and denominators otherwise fixed, the possible raw gaps fall between

$$L_j = 100(y_j-E_j-E_j^{P})/n_j, \qquad U_j = 100(y_j-E_j+P_j)/n_j.$$

The lower extreme assigns every comparator pending case and no local pending case to the outcome. The upper extreme reverses the allocation. These are **sensitivity bounds**. They do not quantify sampling error, reopened cases or revisions. A gap is robust to pending assignments when the entire range is above or below zero. Two-year robustness requires that condition in the same direction for both years ending June. The output also distinguishes same-direction raw gaps that are sensitive to pending cases.

### Smooth the rates

Each outcome, offence group and model period forms one panel. The model allows a common shift $\mu$ and a force deviation $\delta_j$ around the benchmark.

$$y_j\mid p_j \sim \mathrm{Binomial}(n_j,p_j), \qquad
\mathrm{logit}(p_j)=\mathrm{logit}(p_{0j})+\mu+\delta_j.$$

$$\mu\sim N(0,1^2), \qquad \delta_j\sim N(0,\tau^2), \qquad \tau\sim\mathrm{HalfNormal}(0.5).$$

Smaller samples generally receive more smoothing. The separate outcome models need not sum to 100%. Use raw counts for composition. Intervals condition on the estimated benchmarks and the working independence assumptions. Repeated offences and common recording practices can make uncertainty larger.

Of 336 panels, **330 received a model fit**. Panels require at least five observed events and five non-events across eligible forces. The six omitted panels cover homicide outcomes 14 and 16 combined, and outcome 18, across three periods. Cells with expected rates of zero or one also receive no fit. Raw counts remain available.

The implementation approximates the marginal posterior using 15-point adaptive Gauss–Hermite quadrature, an 11 by 11 grid for the mean and log standard deviation, and a 129-point adaptive conditional grid for each force. The [revised output](../results/all_crime_revised.json) records the mass discarded when pruning grid nodes. Finite integration grids introduce numerical error.

Eight panels underwent four-chain Markov chain Monte Carlo checks. The maximum split $\hat R$ was 1.00467 and the largest difference in posterior mean rates was 0.1683 percentage points. The thresholds were 1.01 and 0.35 points. Agreement on these selected panels checks numerical implementation. Predictive accuracy requires a later, independent evaluation.

### Screen for unusual differences

A force needs at least five expected events and five expected non-events to enter the statistical screen. A panel needs at least five such forces. The screen is separate from smoothing.

1. Estimate between-force variation using binomial residuals capped at their 10th and 90th percentiles, correcting the second moment for the effect of capping under a normal reference. The resulting `z_od` is a descriptive standardised residual.
2. Integrate the inclusive upper and lower binomial tails over a normal log-odds deviation centred on the benchmark with that estimated standard deviation. Twice the smaller tail, capped at one, gives `p_od`. The integration treats the fitted spread and offsets as fixed.
3. Adjust the probabilities within a panel using Benjamini–Hochberg (`fdr_q_od`). For the main screen, use [Benjamini–Yekutieli](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.false_discovery_control.html) across all eligible force, group and outcome combinations in each period (`fdr_q_family`). This more conservative procedure accommodates dependence among valid input tests. The estimated reference distribution makes these results exploratory.

| Year ending | Eligible tests | Adjusted values below 0.05 |
|---|---:|---:|
| June 2025 | 4,421 | 3 |
| March 2026 | 4,430 | 4 |
| June 2026 | 4,415 | 5 |

The family covers one annual release window. It excludes ad hoc searches on the street map and future releases. A flag warrants review of the underlying counts and assumptions. It gives no probability of misconduct.

### Follow changes over time

The [nine-quarter series](../data/all_crime_outcomes/all_crime_quarterly.csv) covers April 2024 to June 2026. The volume trend fits a line to log(count + 0.5) when at least four quarters are positive. The outcome trend fits quarterly closure percentages, weighted by the number closed, with at least four usable quarters and 20 closures. Both are annualised. Closure trends can shift when older cases clear.

An exploratory change indicator compares splits after quarters three through six. It retains the largest absolute standardised shift if it reaches 2.5. Searching several splits increases the chance of a large value. Seasonality, changes in definitions and backlogs can all produce such a pattern.

## Reading a local report

The [Police.uk street API](https://data.police.uk/docs/method/crime-street/) supplies anonymised locations, broad categories and the latest published status. A street record cannot identify its precise address or reliably isolate an individual Home Office code. For example, theft from the person includes property other than phones. Live queries use the visitor's browser. The six examples use stored snapshots.

### Coverage before counts

The anchor point selects a force using simplified boundary polygons, with a neighbourhood lookup as a fallback. A search area may cross a boundary or include transport police reports. The upload matrix checks the anchor force, so it cannot guarantee complete reporting throughout the area. Police Scotland has no territorial street series here. Northern Ireland has a separate outcome framework.

Failed or malformed requests, missing uploads, unaudited dates and unpublished months are excluded from the local panels. A successful empty response for an audited month means no reports returned by the query. Other-category comparisons use only months available in both feeds. Stored six-month comparison totals cannot be split to repair partial coverage.

### Monthly comparisons

Let $Y$ be the target count, $X$ the sum across $B$ observed earlier months and $S=X+Y$. The monthly ratio is $BY/X$ for a positive baseline. A companion daily ratio divides each period's count by its calendar days before comparison.

Under independent Poisson counts with equal monthly exposure and a constant rate, $Y\mid S$ has a binomial distribution with probability $1/(B+1)$. The [conditional two-rate method](https://stat.ethz.ch/R-manual/R-patched/library/stats/html/poisson.test.html) uses this distribution for a two-sided test. Transform the Clopper–Pearson endpoints $p$ to $Bp/(1-p)$ to obtain the 95% ratio interval. This includes uncertainty in the earlier counts. When both counts are zero no test is reported.

The **NB2 sensitivity check** estimates $\alpha=\max(0,(s^2-\bar x)/\bar x^2)$ from at least three earlier months. When estimated dispersion is positive and both counts are at least five, the approximate log-ratio variance is $1/Y+1/X+\alpha(1+1/B)$. Otherwise sparse overdispersed intervals are withheld. At zero estimated extra dispersion the Poisson interval is reused. This plug-in method omits uncertainty in the dispersion estimate.

The cumulative sum uses a baseline scale estimated from adjacent months with a Poisson floor. Gaps interrupt the recurrence. Its score and the approximate minimum detectable ratio at 80% power are diagnostics. These short series cannot distinguish a lasting change from seasonal patterns or repeated searches.

### Outcomes by crime month

Exclude anti-social behaviour from outcome denominators, including in all-category searches. Keep unknown status separate from “under investigation”. Each point shows the share explicitly under investigation for a **different crime month** with a Wilson interval under independence. The API supplies a snapshot, so the points cannot estimate investigation duration. A separate sensitivity range assigns either none or all of the pending and unknown cases to the no-suspect category.

The local no-suspect share has its own Wilson interval. The force figure supplies context only because the windows, definitions and populations differ. For broad violence and sexual offences, the force context pools original counts across seven groups. Drug offences pool possession and trafficking.

The other-category comparison excludes the selected category and anti-social behaviour. A two-by-two Fisher test describes the pooled difference under independence, with a large-sample approximation for very wide tables. Where individual reports are available, the month-adjusted comparison weights the other categories to the target's distribution of crime months. Months lacking a comparison are omitted and the excluded count is reported. Other differences in offence mix remain.

### Locations and scenarios

The spatial report gives great-circle distances from the anchor and a Gini coefficient across occupied street locations. The Clark–Evans ratio compares mean nearest-neighbour distance to a uniform spatial reference. It is shown for all reports and once per street location. Anonymisation, road layout and boundaries distort that reference, so no significance test is reported.

The proximity display compares 18 settings for the decay of distance and time and the weight for a shared street. Tied records receive the same midrank and share available top-five places. The scores describe proximity only. They cannot establish a shared offender.

Optional time windows allocate overlap to four six-hour wall-clock periods with uniform weighting. No daylight-saving correction is applied. Evidence scenarios combine assumed coverage (55%) and modelled mutual information (45%) into a unitless score. The lower and higher scenarios vary assumed weights by 20%. Their ranges have no confidence interpretation. These assumptions have no demonstrated effect on case outcomes.

## Reproduction and version history

Use the repository's [pinned dependencies](../requirements.txt) and run the following checks from the project root.

```sh
python pipeline/release.py --model
node --test site/test/*.mjs infra/worker/test/*.mjs
python audit_observatory.py
```

The [original pilot](../data/astra_pilot_ref/README.md) covered seven groups, with a 42-force comparison pool and separate Humberside quality flags. Its [model](../stats/national_observatory_model.py), [results](../results/national_observatory_results.json) and [scorecards](../results/force_scorecards_ye_jun2026.csv) remain available for replication. Its direct standardisation applies a common burglary composition to each force. The newer comparison above applies other forces' rates to each selected force's own mix. These answer different questions.

Use [revised results](../results/all_crime_revised.json) for current comparisons. The [earlier national snapshot](../results/all_crime_observatory_results.json) remains only to reproduce the input digest of the [second forecast register](../data/prospective_predictions_v2.json). The [first register](../data/prospective_predictions.json) is also preserved.

Each register links ten specifications in order using SHA-256. Verification checks the contents against the published commitment. Independent publication history is needed to establish when a forecast was public. Score only against the stated release and denominator. Leave ambiguous thresholds inconclusive, document revisions separately and keep pilot prediction 05 on hold pending clarification of its conflicting date labels.
