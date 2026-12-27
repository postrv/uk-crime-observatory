# District follow-up for 2027

**Pending.** The [register](../data/prospective_events_v4.json) fixes three comparisons for January through December 2027. The [snapshot](../results/prospective_events_v4.json) contains forecasts, earlier checks and historical replays. No 2027 outcomes have been scored.

The question is whether each district’s recorded daily rate changes unusually relative to other districts. All three events had already happened when this protocol was written. Earlier data informed study design. Only the follow-up window is prospective. The dates below document public milestones. They do not mark a new treatment in 2027.

| District and Police.uk category | Public milestone | Earlier annual count | Prior relative trend per year | Comparison offence |
|---|---|---:|---:|---|
| Dorset · burglary | [9 July 2026 account of the county and BCP investigation teams](https://www.dorset.pcc.police.uk/news-and-newsletters/dorset-pcc-news-blog/2026/07/good-safe-summer-how-dorset-police-is-tackling-burglary/) | 688 | −3.84% | Public order |
| Worthing · shoplifting | [22 April 2026 police update on easier reporting and patrols](https://www.sussex.police.uk/news/sussex/news/news/officers-tackling-shoplifting-with-targeted-action-in-worthing/) | 1,851 | −14.89% | Vehicle crime |
| Braintree · public order | [12 July 2023 first arrivals at Wethersfield](https://www.gov.uk/government/news/asylum-seekers-arrive-at-wethersfield-accommodation-site) | 714 | −3.70% | Vehicle crime |

The annual counts cover November 2025 through October 2026. Dorset here excludes Bournemouth, Christchurch and Poole. Burglary covers the full Police.uk category. Worthing’s earlier trend exceeds the 10% limit, so it will remain in the family and be reported but cannot trigger a flag. Even a large gap could reflect recording, reporting, patrols, protests, economic conditions or other events. These district totals provide no evidence about individuals, particular premises or demographic groups.

## What is frozen

The protocol dated 27 December 2026 uses [Police.uk](https://data.police.uk/data/) monthly panels through October 2026. November and December form a two-month gap before the holdout. The scorer checks the register SHA-256 and the register checks the bytes of the six historical inputs. The snapshot includes a digest of the scorer. The release history provides the public timing record. A checksum alone cannot establish when a protocol was fixed.

Register SHA-256 is `f797fe39fbad634b5154f6aaf4b425b9ebcff73c5bb0b4024013a94fd86294d6`.

1. **Comparison districts.** Use the four complete November–October years before the gap. Exclude all three target forces, all targets and every named neighbouring district. Require complete primary and comparison-offence data, at least 100 reports per year for each offence and usable force totals. Select 79 districts nearest in the two log four-year counts, with a 0.5 offset and alphabetical tie-breaking. The register lists every selected district. Match on volumes alone, without looking at future growth.
2. **Reporting checks.** Sum the 13 non-ASB Police.uk force categories each month. Require each category and a total between 0.35 and 2.5 times the force’s historical monthly median. A missing district cell stays missing. Both the primary outcome and comparison offence must be complete. No replacement districts are allowed. Withhold a study if the target fails or fewer than 60 comparison districts remain. Publish all exclusions. Withheld rows keep a place in the three-test family with p set to one for adjustment. This rule handles incomplete uploads but cannot rule out changes in reporting.
3. **Primary measure.** For each district calculate the natural log of the daily count ratio between the holdout and the last baseline year, adding 0.5 to each annual numerator before dividing by calendar days. Subtract the mean log growth of the reporting comparison districts. Transform the difference back with 100 × (exp(difference) − 1). A gap of +15% means the target’s growth factor was 15% above the comparison geometric mean. Rates have a time denominator only.
4. **Rank and family decision.** Treat each reporting district in turn as the focal district and calculate its absolute log gap against all others. Count ties and the study district in the numerator. Divide by the number of districts including the study district. Apply Holm once across all three two-sided ranks at 5%. With 79 comparisons the minimum attainable rank is 1/80. Valid statistical inference would require exchangeable growth under the null. Matching on volume, geographic dependence and non-random assignment make this a review screen.
5. **Earlier patterns.** Regress the target-minus-comparison log daily rate on four annual time points. A relative trend greater than 10% in either direction blocks a flag. Also compare January–December 2024 and 2025 with the November–October year ending before each, allowing the same two-month gap. Block if either absolute gap reaches 15% with rank at most 0.05. These checks reuse the baseline comparison pool and may include real events.
6. **Robustness.** Require an absolute growth gap of at least 15% and the same minimum in the same direction after removing each reporting comparison district in turn. Block if the comparison offence moves in the same direction by at least 60% of the primary gap with rank at most 0.10. Comparison offences can themselves change. Percentage checks use four decimal places. Rank adjustments use unrounded values.
7. **Neighbouring areas.** Compare the pooled count of the named neighbouring districts with the same comparison trend. An opposing gap of at least 15% prompts a displacement check. Missing ring data produce an unavailable result. These are selected neighbours, with shared exposure possible in Adur and BCP. A change there cannot establish displacement.

A flag asks an analyst to inspect the data and alternative explanations. The three decisions share one annual evaluation. Do not restart the analysis with different thresholds, geographic definitions or stopping dates after seeing the results. Register any separate research question prospectively.

## Historical replay

Four overlapping training periods end in October 2021 through October 2024. For each, the scorer selects comparison districts using only the prior 48 months, skips two months and holds out a full calendar year. The 12 district-years cover 2022 through 2025. All 12 could be evaluated. Between 61 and 79 comparisons remained, and none of the 12 passed every check. The median absolute growth gap was 9.29%. Ring estimates were unavailable for Dorset in 2022–24.

The growth gaps use comparison districts’ **same-year** counts. Two separate forecasts use only data available before each gap.

| Forecast | Median absolute error across 12 district-years |
|---|---:|
| Carry forward the previous daily rate, allowing for leap years | 122.50 reports |
| Extrapolate the district’s four-year log daily trend by 14 months between period centres | 276.79 reports |

The simpler forecast performed better here. The small sample, different offence volumes and overlapping training windows limit generalisation. Historical files include later harmonisation and revisions. The replay is not a reconstruction of each original publication vintage. During design, requiring all 79 comparison districts to report would have withheld 11 of 12 replays. That observation informed the 60-district minimum. This retrospective design choice means replay results cannot validate calibration on fresh data. The tests also check that altering the two-month gap and holdout cannot affect earlier forecasts, pre-trends or matching.

## Retrospective v0.3 sensitivity

The [scorer](../stats/prospective_events.py) reconstructs full-precision ranks for 26 synthetic-control diagnostics and four cohort permutations. It refits the 18 national level tests on the 57-quarter series and checks agreement with each [published scorecard](../results/intervention_scorecards.csv) at its original precision. The following three previously flagged rows all fall short after adjustment across the 48 exported diagnostics.

| Recorded outcome | Raw p | Holm p | Bonferroni p |
|---|---:|---:|---:|
| Machinize · possession of drugs | 0.001506 | 0.06324 | 0.07228 |
| Retail plan · shoplifting | 0.014766 | 0.56109 | 0.70875 |
| Retail plan · robbery of business property | 0.017676 | 0.63634 | 0.84845 |

Four other rows pass Holm on the primary diagnostic alone but fail earlier placebo checks. Two rows reuse the same violence-with-injury series and policy period. Rounding before adjustment would also incorrectly pass the knife series. The 48 rows are a selection from a larger analysis, and the diagnostics test different questions. This sensitivity calculation cannot correct selection of models, validate their assumptions or establish causation.

## Reproduce and score

From the project root with the [project dependencies](../requirements.txt) installed, check the published snapshot and run the tests.

```sh
python -B stats/prospective_events.py --check
python -B -m unittest pipeline.test_prospective_events
```

After the end of 2027 and publication of the final month, prepare calendar-year-only CSVs from the [official archive](https://data.police.uk/data/). Use the same categories and harmonised district boundaries as the [historical ingestion code](../pipeline/ingest_police_uk_history.py). The scorer accepts the exact headers of the existing district and force panels.

```text
month,district_harmonised,primary_force_id,primary_force_name,boundary_harmonised,category,count
month,force_id,force_name,category,count
```

Use one aggregate row per month, category and area. Use YYYY-MM dates and non-negative integer counts. Preserve missing cells. Supply the public release URL and retain the source archive for review. The scorer records supplied CSV hashes. It cannot independently authenticate their provenance, so verify the official release separately. No case-level records, addresses or personal data are needed.

```sh
python -B stats/prospective_events.py \
  --districts district_2027.csv --forces force_2027.csv \
  --source https://data.police.uk/data/ \
  --output district_followup_2027.json
```

The command refuses to overwrite a result and requires both panels to span all twelve months. Publish all three rows together, including exclusions and failed checks, alongside the original register. Keep any later correction as a distinct version.
