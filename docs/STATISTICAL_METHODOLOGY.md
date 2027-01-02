# How to interpret the Observatory

## Rolling evaluation in v0.5.0

The [eight experimental studies](EXPERIMENTS.md) cover monthly review order, spatial dispersion, temporal calibration, workload and release revisions. Their budgets and denominators differ. The signed prospective comparisons are unchanged.

## Evaluation and prospective analysis in v0.4.0

The [seasonal benchmark](SEASONAL_BENCHMARK.md) compares five rules under the same review budget, with paired uncertainty and separate sparse-area checks. The [prospective studies](PROSPECTIVE_EVENTS.md) specify a 2027 test window and evidence that would prevent a finding. The [offline pilot](BLIND_PILOT.md) tests incremental corroborated series per 100 reviewer hours on independently adjudicated material. Only a fictional pilot rehearsal has been completed.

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

The browser checks uploads for all territorial forces intersecting the search footprint on simplified boundary polygons. If the neighbourhood lookup disagrees it checks that authority too. Reports with missing geography and changes in transport police coverage can still distort local counts. Police Scotland has no territorial street series here. Northern Ireland has a separate outcome framework.

Failed or malformed requests, missing uploads, unaudited dates and unpublished months are excluded from the local panels. A successful empty response for an audited month means no reports returned by the query. Other-category comparisons use only months available in both feeds. Stored six-month comparison totals cannot be split to repair partial coverage.

### Pattern and event review

The [analyst guide](PATTERN_REVIEW.md) specifies the conditional randomisation screen, the separate 24-month query, the matched comparison around an event, the independent-area sensitivity analysis and offline case-feature comparisons. These local screens are outside the national model’s multiple-testing family.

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

The spatial report gives great-circle distances from the anchor and a Gini coefficient across occupied street locations. The displayed top decile uses linear interpolation when a tenth of the occupied points is fractional. The JSON also retains the share based on rounding the number of points up. The Clark–Evans ratio compares mean nearest-neighbour distance to a uniform spatial reference. It is shown for all reports and once per street location. Anonymisation, road layout and boundaries distort that reference, so no significance test is reported.

The proximity display compares 18 settings for the decay of distance and time and the weight for a shared street. Tied records receive the same midrank and share available top-five places. The scores describe proximity only. They cannot establish a shared offender.

Optional time windows allocate overlap to four six-hour wall-clock periods with uniform weighting. No daylight-saving correction is applied. Evidence scenarios combine assumed coverage (55%) and modelled mutual information (45%) into a unitless score. The lower and higher scenarios vary assumed weights by 20%. Their ranges have no confidence interpretation. These assumptions have no demonstrated effect on case outcomes.

## Reproduction and version history

Use the repository's [pinned dependencies](../requirements.txt) and run the following checks from the project root.

```sh
python pipeline/release.py --model
node --test site/test/*.test.mjs infra/worker/test/*.mjs
python pipeline/build_analyst_kit.py
python audit_observatory.py
```

The audit inspects the analyst kit, so build the kit first. The [build guide](../pipeline/README.md) lists the remaining checks.

The [original pilot](../data/astra_pilot_ref/README.md) covered seven groups, with a 42-force comparison pool and separate Humberside quality flags. Its [model](../stats/national_observatory_model.py), [results](../results/national_observatory_results.json) and [scorecards](../results/force_scorecards_ye_jun2026.csv) remain available for replication. Its direct standardisation applies a common burglary composition to each force. The newer comparison above applies other forces' rates to each selected force's own mix. These answer different questions.

Use [revised results](../results/all_crime_revised.json) for current comparisons. The [earlier national snapshot](../results/all_crime_observatory_results.json) remains only to reproduce the input digest of the [second forecast register](../data/prospective_predictions_v2.json). The [first register](../data/prospective_predictions.json) is also preserved.

Each register links ten specifications in order using SHA-256. Verification checks the contents against the published commitment, and the generators refuse to overwrite an existing register. Independent publication history is needed to establish when a forecast was public. Score only against the stated release and denominator. Leave ambiguous thresholds inconclusive, document revisions separately and keep pilot prediction 05 on hold pending clarification of its conflicting date labels.

## 10. Quasi-experimental policy evaluation and retrospective validation

The [intervention register](../data/intervention_register.json) and [notes](INTERVENTION_REGISTER.md) describe five national comparisons, three district studies and a pooled analysis of the same districts. The [engine](../stats/causal_intervention_engine.py) uses aggregate recorded offences. These retrospective comparisons explore several outcomes, dates and windows without an adjustment across the study. A flag calls for review. A failed screen leaves the question open. Neither can identify who committed an offence. Individual custody analysis stays [offline](CUSTODY_PROTOCOL_OFFLINE.md).

The [48 scorecards](../results/intervention_scorecards.csv) select results from the [full model output](../results/causal_intervention_results.json). Read `estimate` alongside `estimate_metric` and `estimate_unit`. The `diagnostic_test` field identifies the test behind `diagnostic_p`. For synthetic controls and pooled comparisons, `comparison_estimate` is the comparison offence's own change. For national models, it is the target's change relative to the comparison offence. Blank fields indicate unavailable or inapplicable checks. See [Figure 7](../figures/fig7_synthetic_control_interventions.png).

### Data coverage

- Police.uk spans November 2017 to October 2026. The monthly national comparison uses 33 England and Wales forces with complete records. There are 249 eligible districts before study-specific exclusions. District all-crime counts exclude antisocial behaviour. Folkestone and Hythe's missing October 2023 upload stays missing.
- Home Office Community Safety Partnership (CSP) series cover 45 quarters ending June 2015 to June 2026. Excluding five forces with high unassigned shares leaves 252 eligible comparison areas. In Kent, 44.47% of 2025/26 records lacked a CSP assignment. The Folkestone and Hythe quarterly study stops in December 2023.

### Synthetic controls

The engine fits a weighted average of up to 60 comparison areas of similar pre-event volume. Weights are nonnegative, sum to one and use a ridge penalty of 0.000001. Local series divide counts by calendar days in each period. They have no population denominator. Excluding listed neighbours reduces the risk of spillovers without ruling them out.

For each comparison area the engine repeats the fit as if that area experienced the event. It retains placebos whose pre-event root mean squared prediction error (RMSPE) is at most five times the study area's. Each rank divides one plus the number of equally or more extreme placebos by one plus the number retained. The CSV reports the post/pre RMSPE ratio rank. The chart also reports the two-sided gap rank.

The screen requires adequate fit, both ranks at most 0.10, an RMSPE ratio of at least 1.5 and no sign reversal when removing each donor with at least 0.5% weight. It checks for a similar break 12 months or four quarters earlier and for a comparable movement in vehicle offences. None of the three opening studies passed. Post-closure comparisons reuse the pre-opening fit and cannot isolate a closure effect.

### Staggered openings

Group-time differences compare each district with never-treated districts relative to the period before opening. The scale is 100 times the natural log of daily counts plus 0.05 inside the logarithm. The monthly study pools three districts over months −12 through +12. The mean all-crime gap in months 0 through 12 was −6.33 log points (399 permutations, p = 0.1825). The quarterly check covers Braintree and Dorset only.

Each cohort contains a single treated district. The analytic intervals and pre-trend diagnostics rely on variance approximations that omit shared-baseline dependence. Treat the plotted bands as exploratory. The permutation ranks assume exchangeable districts despite observational assignment. A failure to detect a pre-trend cannot establish parallel trends. Python and JavaScript agreement on three examples checks implementation consistency.

### National interrupted time series

The model fits log quarterly counts or log daily counts by month with trend, seasonality, a pandemic indicator, a level shift and a slope change where supported. It uses Newey–West standard errors. A flag requires a level shift and a same-direction shift relative to a comparison series, both with p below 0.05, and no detected earlier placebo break. Other policies, enforcement and recording changes can move both series.

| Example | Modelled level shift | Why the result depends on the specification |
|---|---:|---|
| Knife offences, 73 quarters from 2008 | −11.39% (p = 0.0248) | No paired comparison across the full series |
| Knife offences, 57 quarters from 2012 | −22.04% (p = 0.0011) | The scorecard uses this window. Relative to bicycle theft the shift was −4.21% (p = 0.331) |
| Knife offences, 29 quarters from 2019 | −3.64% (p = 0.1909) | The earlier placebo showed a break (p = 0.0249) |
| Retail plan, shoplifting, 57 quarters | +29.72% (p = 0.0148) | The shorter 29-quarter model also detects an earlier placebo break (p = 0.0023). Reporting can change |
| Machinize, trafficking, 57 quarters | +67.42% (p = 0.0001) | An earlier placebo break (p = 0.0209) clouds interpretation. A 29-quarter model estimates +39.24%. Targeted enforcement can raise recorded offences |

### Retrospective validation and decision-curve net benefit

The [validation benchmark](../stats/retrospective_validation.py) compares the [recurrence screen](../site/recurrence.js) with ranking by busiest location and with random selection. It uses 37,311 Police.uk reports from November 2023 to October 2026 in four city centres, covering eight force and category panels. The run is deterministic (`seed = 20261227`, 999 permutations). Each of 192 trials adds one synthetic series inside a 12-month block. The trials reuse 24 backgrounds, so they are neither independent investigations nor a test on unseen forces. Anchors exclude the busiest 15% of locations, which can favour recurrence over the busy-location baseline. See the [full account](RETROSPECTIVE_VALIDATION.md).

- **Flag rates.** When month labels are shuffled, the Holm-adjusted screen at $\alpha = 0.05$ flags 9 of 240 six-month windows (3.8%) and 3 of 120 twelve-month windows (2.5%). On observed windows without injected cases it flags 43 of 48 and 24 of 24. Shuffling two-month blocks leaves 93.8% and 100% flagged. Repeat venues, seasonal surges and recording batches can all produce this. The true links are unknown, so these are flag rates and cannot be read as false-positive rates.
- **Recovery of simulated series.** Reviewing the top one, three and five windows recovers 17.7%, 28.6% and 36.5% of injected series. The busy-location baseline recovers 9.4% at each budget and random selection 0.4% to 2.0%. Between 11.4% and 17.7% of reviewed windows are positive. Top-five recovery falls from 54.2% when a series sits on one point to 18.8% when it is spread over two or three points with some reports missing. It is 0% in central Leeds.
- **Average precision proxy.** The legacy `mean_auprc` field holds a proxy that gives tied positions fractional credit. Its mean is 0.134 for recurrence and 0.064 for busy locations across the 191 trials with a positive window. Read the recovery counts first.
- **Assumed review time.** At an assumed 45 minutes per window, the simulated time per recovered series is 254, 471 and 617 minutes, against 480, 1,440 and 2,400 for busy locations. These figures restate the recovery counts. No police time was measured.
- **Decision-curve net benefit.** The [investigative value framework](INVESTIGATIVE_VALUE.md) weighs $FP$ false leads against $TP$ positive windows at a threshold probability $p_t$. The denominator $N$ is every candidate window, including those never reviewed (300,370 here). Multiplying by $6000/m$, the number of $m$-minute windows in 100 hours, scales the result to 100 hours of candidate capacity:

$$\mathrm{NB}_{100\mathrm{h}}(p_t) = \frac{6000}{m}\left(\frac{\mathrm{TP}}{N} - \frac{\mathrm{FP}}{N}\cdot\frac{p_t}{1-p_t}\right).$$

This scale preserves the ordering of strategies on one cohort. It does not measure output per 100 hours actually spent. At $p_t = 0.10$, which accepts nine false leads per positive window, the scaled net benefit is +0.0073, +0.0130 and +0.0064 for the top one, three and five windows. Busy locations range from −0.0006 to −0.0064 and reviewing everything gives −14.37. Among the thresholds tested from 0.02 upwards, the recurrence values stay positive up to 0.16, 0.14 and 0.10 respectively.

Public data rarely reveal linked offending. In a selected sample of 19 convicted residential burglary series from the parent project's Phase 4 audit, two had a public appeal before a later offence. Testing linkage properly requires police-held records inside an authorised offline environment.

## 11. ONS harm-weighted clearance and whole-system justice bottlenecks

Version 0.9.0 adds a whole-system [justice pipeline engine](../stats/justice_pipeline_model.py) ([methodology & unit charter](JUSTICE_OBSERVATORY.md), [43-force scorecards](../results/force_harm_scorecards.csv), [quarterly system panel](../results/justice_system_timeseries.csv), [results JSON](../results/justice_pipeline_results.json), [Figure 9](../figures/fig9_harm_vs_volume_clearance.png), [Figure 10](../figures/fig10_whole_system_justice_bottlenecks.png)) linking six OGL v3.0 government releases while strictly separating incompatible statistical units (offences, suspects/defendants, court cases, prison stocks, immigration returns and non-additive POCA stages).

### Harm-weighted clearance estimator and Empirical Bayes shrinkage

For each territorial force $j$ and active non-fraud Home Office offence code $c$ in the year ending June 2026 (`129` positive codes, `100.000%` of `5,152,584` E&W offences mapped unambiguously to official ONS Crime Severity Score weights $w_c > 0$ from [`ons_css_weights.csv`](../data/justice/ons_css_weights.csv)), define total harm $W_j = \sum_c w_c n_{jc}$ and total volume $N_j = \sum_c n_{jc}$, excluding negative-pending code rows (Humberside `28K` and `62A`, with Humberside withheld from the 42-force clean benchmark while preserving raw counts). For outcome counts $y_{jc}$ (charge/summons `O1`, no suspect `O18`, or victim non-support `O14+O16`):

$$\hat p^{\text{harm}}_j = 100 \cdot \frac{\sum_c w_c y_{jc}}{W_j}, \qquad \Delta^{\text{vol}-\text{harm}}_j = \hat p^{\text{vol}}_j - \hat p^{\text{harm}}_j.$$

The difference of 1.05 percentage points compares two summaries of the same 5,058,256 recorded offences in the 42 included forces. The charge or summons share is 8.76% by count and 7.71% by severity weight. The Observatory applies the published weights. ONS does not publish this charge measure.

With recorded counts fixed, 2,000 binomial simulations per code and force feed both estimates and their difference. The simulation holds all-zero and all-charged cells fixed. A separate delta-method check uses a half-count correction. The model also reports extreme assignments of pending outcomes, weight concentration and empirical Bayes estimates. Recording errors, uncertainty in the weights and dependence between reports fall outside the simulation intervals.

### Quarterly comparisons and separate populations

The [justice analysis](JUSTICE_OBSERVATORY.md) gives sources, model specifications, alternative windows and raw and adjusted results. The post-hoc Holm check covers seven comparisons. The change in receipts less disposals has adjusted p = 0.0796. Quarterly changes in remand and open Crown Court cases are associated (adjusted p = 0.0354). Neither model identifies a causal direction.

CPS percentages use legal charging decisions and completed prosecutions as their respective denominators. Same-year confiscation receipts and orders can concern different cohorts. The returns data count completed events and lack a matching eligible population. Court areas can span more than one police force. Repeated court totals in force dossiers must be counted only once.

## 12. Accommodation and recorded crime

The [accommodation study](ACCOMMODATION_STUDY.md) estimates pooled associations across local areas. For asylum accommodation it fits log quarterly offences on people accommodated per 1,000 residents with area and force-by-quarter fixed effects, population weights and area-clustered standard errors. For houses in multiple occupation it compares areas in one year with covariate adjustment and HC3 standard errors. Each family of tests has its own Holm adjustment. The [analysis plan](../data/accommodation/PROTOCOL.md) fixes the outcomes, exclusions and checks.
