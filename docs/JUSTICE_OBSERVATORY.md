# Crime severity and justice outcomes, v0.9.0

The Observatory compares outcomes at different stages of the justice system. These data describe separate populations. They do not track an individual offence through charging, trial and sentencing.

[Official source register and checksums](../data/justice/justice_manifest.json) · [Analysis code](../stats/justice_pipeline_model.py) · [43 force scorecards](../results/force_harm_scorecards.csv) · [Quarterly series](../results/justice_system_timeseries.csv) · [Full results](../results/justice_pipeline_results.json)

## What the figures measure

| Series | Geography and reference period | Unit and denominator |
|---|---|---|
| Home Office police outcomes | England and Wales, year ending June 2026 | Recorded non-fraud offences, including cases with outcomes pending |
| ONS Crime Severity Score (CSS) | England and Wales, 2024–25 | Official sentence-based weights by offence code. The separate published area score uses residents as the denominator. |
| CPS management information | England and Wales, four quarters ending June 2026 unless specified | Charges per legal charging decision on a suspect. Convictions per completed defendant prosecution. Referrals are a separate count. |
| Ministry of Justice Crown Court statistics | England and Wales, to September 2026 | Open cases at quarter end, receipts and disposals during the quarter, and time to completion for defendants |
| HMPPS and MoJ custody statistics | England and Wales, weekly snapshots to 21 December 2026 and monthly custody figures to September 2026 | People in custody and usable operational capacity on the observation date |
| Home Office asset recovery | England, Wales and Northern Ireland, 2020–21 to 2025–26 | Separate monetary amounts for orders, receipts and distributions across overlapping years |
| Home Office foreign national offender (FNO) returns | UK, through September 2026 | Completed return events. The offence breakdown ends three months earlier. |

## How much difference does weighting make?

[Figure 9](../figures/fig9_harm_vs_volume_clearance.png) compares the share of offences resulting in a charge or summons with the share of severity weight attached to those offences. The second measure is an Observatory calculation. The weights approximate severity through sentencing patterns. They cannot capture the harm experienced by an individual victim.

The [Home Office counts](../site/data/code_index.json) cover **5,152,584 offences in 43 forces**. Of 129 active codes, 128 match the [ONS weight table](../data/justice/ons_css_weights.csv) directly. The homicide group uses an explicit crosswalk between `1/4.1/4.10/4.2` and `1, 4.1/2/10`. New unmatched codes and conflicting weights stop the build. The benchmark uses **5,058,256 offences in 42 forces**. Two Humberside rows have negative pending counts. Its raw total remains visible, with invalid rows excluded from its rates and the force omitted from comparisons and year-on-year changes.

For each outcome, multiply the number of offences with that outcome in each code by its weight, sum those products and divide by the sum of weighted recorded counts. The volume measure uses a weight of one throughout. We pool counts before dividing.

| Recorded outcome | By offence count | By severity weight |
|---|---:|---:|
| Charge or summons (O1) | 8.76% | 7.71% |
| No suspect identified (O18) | 37.24% | 27.94% |
| Victim does not support further action (O14/16) | 24.28% | 27.32% |

The charge shares differ by 1.05 percentage points. The two measures ask different questions. Across the 42 included forces, Pearson correlation is 0.783 and Spearman rank correlation is 0.789. Lincolnshire and West Mercia lie above the force median by volume (9.26%) and below it by severity weight (7.57%). Bedfordshire and South Yorkshire show the reverse. Recording practice, offence mix and time available for investigations can all change the comparison. A high or low position cannot establish the quality of policing.

Each force is grouped by comparing its two unadjusted charge rates with the force medians. A rate equal to the median counts as above. The site shows these groups in plain words. The downloads and API keep the original `quadrant` values.

| Value in the data | Label on the site |
|---|---|
| `High-Volume / High-Harm` | Both rates above median |
| `High-Volume / Low-Harm` | Only unweighted rate above median |
| `Low-Volume / High-Harm` | Only weighted rate above median |
| `Low-Volume / Low-Harm` | Both rates below median |

### Uncertainty and pending cases

- The 95% simulation intervals use 2,000 independent binomial draws per code and territorial force with observed charge proportions and fixed recorded counts. The same draws feed both rates and their difference. Cells with zero or all charges are fixed in this simulation. The separate delta-method check uses a half-count correction.
- These are conditional model intervals around administrative counts. They omit clustering, missing records, changes in definitions and uncertainty in the severity weights. Extreme pending bounds assign either none or all of the pending weight to charges.
- The empirical Bayes estimates partially pool force logits using a Paule–Mandel estimate of between-force variance and delta-method within-force variances. The field `between_force_icc` reports the fitted between-force variance divided by that variance plus the median sampling variance. This is a model reliability diagnostic. It cannot isolate the contribution of institutions, policies or offence mix. Kish effective counts describe weight concentration.

## Quarterly trends and their limits

[Figure 10](../figures/fig10_whole_system_justice_bottlenecks.png) shows four series with different units. Seasonal indicators cover quarters two to four. The full remand and court regressions also identify 2020-Q2 to 2021-Q2 separately. Quarterly regressions use Bartlett Newey–West standard errors with four lags and a residual degrees-of-freedom correction. The estimates describe associations. Short series and structural changes can make inference unstable.

We report a **post-hoc Holm sensitivity check** across seven quarterly contrasts. The family was selected after seeing the results. Other diagnostics, including lagged models and classical Chow tests, remain exploratory. Chow tests assume independent, equal-variance errors. They have no HAC correction.

| Contrast | Estimate | Raw p | Holm p |
|---|---:|---:|---:|
| Change in Crown Court open cases per additional person on remand in the same quarter | +2.06 | 0.0118 | 0.0354 |
| Receipts less disposals per quarter, later versus earlier period | +1,644 cases | 0.0398 | 0.0796 |
| Effective trial share, later versus earlier period | −7.09 percentage points | <0.0001 | <0.0001 |
| Median offence-to-completion time, later versus earlier period | +116.8 days | <0.0001 | <0.0001 |
| Quarterly FNO returns, 2020–22 versus 2010–19 | −645 | <0.0001 | <0.0001 |
| Quarterly FNO returns, 2023–26 versus 2010–19 | −93 | 0.403 | 0.403 |
| Quarterly trend in returns from 2023-Q1 to 2026-Q3 | +41.1 per quarter | <0.0001 | 0.00017 |

The court regressions compare 2021-Q3 to 2026-Q3 with 2016-Q1 to 2020-Q1. Historical summaries labelled pre-2020 end in 2019-Q4. Estimated shifts between periods differ from changes between two dates.

### Remand and prison capacity

Remand grew from 9,708 in December 2019 to 15,921 in September 2026. The same-quarter association with changes in open court cases varies across windows, from +4.42 before the pandemic to +1.20 in the later period. Neither lag direction shows clear evidence of predictive value over a single quarter (raw p of 0.373 and 0.366). These tests cannot establish which process drives the other. Cases awaiting trial may increase time spent on remand, while shifts in case mix can affect both counts.

The weekly estate series has 93 observations over 103 calendar weeks. The trend and lag weights use elapsed weeks and leave ten missing snapshots unfilled. On 21 December 2026 the estate held 86,160 people against 89,086 usable places, leaving 2,926 places.

### Crown Court open cases

Open cases rose from 38,362 at the end of 2019 to 83,055 at the end of September 2026. Median completion times rose from 254 to 377 days. Stage medians cannot be added to infer total duration. In 2026-Q3, 31,393 receipts less 29,224 disposals give a net flow of 2,169. The stock rose by 2,188. The panel reports the 19-case difference separately. The estimated period shift in net flow remains uncertain after adjustment for seven comparisons.

### Geographic dispersion

The coefficient of variation divides the sample standard deviation by the mean across areas. It is 0.372 for open cases per 100,000 residents in 40 proxy court areas, 0.201 for police volume charges, 0.216 for severity-weighted charges, 0.060 for CPS charging and 0.035 for CPS convictions. Different average rates, screening processes and geographic units affect these values. The comparison cannot attribute variance to particular stages.

Court totals cover 38 single-area matches, five pooled London areas and a South Wales grouping with Gwent and Dyfed-Powys. They exclude 112 cases with unknown court area. Shared totals appear in multiple dossiers and must only be counted once. Court catchments can cross police force boundaries.

### Asset recovery

In 2025–26, authorities reported £1,053.37m denied or frozen, £367.29m in confiscation orders imposed and £345.29m recovered across all channels. **Never add these amounts.** Confiscation receipts of £150.90m were 41.08% of the value of new orders in that year. Receipts can relate to older orders, so this ratio cannot measure the collection success of a given cohort.

The published series labelled 2025–26 prices reports £352.22m for 2025–26, which differs from the nominal £345.29m. We retain both published values and use nominal amounts for headline comparisons. Treat the real-terms trend cautiously pending clarification. Six annual observations are suitable for descriptive comparisons only.

### Returns

The Home Office reports 5,995 UK FNO returns in the year to September 2026. The period comparison above concerns quarterly means. Its unadjusted 95% interval spans roughly −314 to +128 events per quarter. A return to the earlier level remains unproven. The separate `Ret_02d` offence and sentence breakdown covers **5,962** returns in the year to June 2026. The two breakdowns describe the same people and must remain separate.

The published tables lack a matched eligible cohort denominator and an FNO-specific split by route. Annual returns divided by a point-in-time prison population cannot estimate a removal rate. FOI campaign CAMP-05 requests aggregate eligibility and timing information. CAMP-06 addresses asset recovery separately.

## Data coverage grades and force dossiers

These grades reflect the Observatory's ability to obtain and reconcile selected public data. The weighting is an editorial choice. Publication delays, website access policies and upstream data errors can all reduce the score. The grades do not assess police effectiveness or integrity.

| Component | Maximum | Calculation |
|---|---:|---|
| Police.uk street data | 30 | Fraction of 108 months present |
| Police.uk stop and search | 20 | Fraction of 24 months available |
| Home Office outcome checks | 20 | Withheld if negative source cells occur |
| Geographic assignment | 20 | Full points through 1% unassigned in 2025–26, declining linearly to zero at 15% |
| Appeal discoverability | 10 | 10 for an active feed or accessible listing with a recognised adapter, 6 for a community-alert route, 3 for a manual portal, otherwise zero |

Grades start at 90 for A, 80 for B, 70 for C and 60 for D. Lower scores receive F. Of 43 forces, 31 receive A, seven B, three C, one D and one F. Access to a listing does not imply permission for automated use.

The 46 dossiers include 43 territorial forces in England and Wales plus British Transport Police, Police Scotland and the Police Service of Northern Ireland. The latter three remain outside the benchmark. The City of London uses within-offence rates only because daytime activity makes resident comparisons unreliable.

## Recovery kit and approximate distances

### Stolen property recovery kit

The [recovery kit](https://uk-crime-observatory.laurence-avent.workers.dev/recover/) helps someone look for stolen property and prepare a summary for the police or an insurer. It offers seven profiles: watches, medals and militaria, jewellery, bicycles, electronics, tools and rural equipment, and vehicles and parts. Each profile lists identifiers to record, preservation steps, suitable marketplaces and property registers.

- **Local only.** The [engine](../site/recover/recovery_engine.js) runs in the browser and stores nothing. The page's content security policy sets `connect-src 'none'`. Opening a search link sends its keywords to that website.
- **Search links.** The kit builds a query of up to 160 characters from the brand, model and distinctive features. Every link must use HTTPS and a host on a fixed allowlist.
- **Privacy screen.** Search links are withheld if the terms appear to contain an email address, UK postcode, UK phone number, long identifier such as an IMEI or VIN, or a crime reference. The screen can miss sensitive details.
- **Evidence sheet.** The date, force, crime reference and notes go only into the plain-text sheet, which the user can download, print or copy.

The kit does not monitor listings or send alerts. Its follow-up routine is a suggestion. The Observatory has no evidence about when or where a stolen item will be listed, and a similar listing does not establish ownership or wrongdoing.

### Place distances and road corridors

The [place list](../site/data/uk_town_centroids.json) holds 391 approximate places with coordinates rounded to 0.01°, roughly 1 km. Of these, 283 come from ONS built-up areas, 82 from OS Open Names and 26 in Northern Ireland from [GeoNames](https://www.geonames.org/export/) under CC BY 4.0. The [builder](../pipeline/build_uk_town_centroids.py) assigns each place to a police force.

The [distance engine](../site/corridor.js) measures straight-line (haversine) distance between place centres. Forty hand-drawn road lines, each with a buffer of 12 to 16 km, give nearby places a shared label. A force dossier uses the engine to show the spread of places named in that force's current appeals. A road label appears only when at least two distinct places fall within its buffer. Broad areas represented by a single town, such as London, are left out, as are places that share a name with one in another force. The same data are available from `/v1/corridors` and in the offline analyst kit.

These distances cannot locate an incident, show a travel route or indicate a common offender.

## Reproduction

Run from the repository root with the pinned Python dependencies. The simulation seed is 20261227. The results reuse the release manifest timestamp for reproducible offline builds.

```sh
python data/justice/verify_justice.py
python stats/justice_pipeline_model.py
python stats/generate_v9_figures.py
python -m unittest pipeline/test_justice_data.py pipeline/test_justice_pipeline.py
```

To check the committed results without overwriting them, run `python pipeline/test_release_integrity.py --replay-justice`. It verifies the CSV checksums and compares a fresh run with the published values, allowing for small rounding differences between platforms.
