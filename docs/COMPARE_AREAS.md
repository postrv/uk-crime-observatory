# Check a change against independent reference areas

Use the [local command](../stats/compare_areas.cjs) to compare one study area with one or more separately chosen areas. The browser compares an inner area with its surrounding ring. Nearby activity could move from one to the other. This check instead combines both parts of each search and compares their totals with other places. All calculations run locally in Node 24 using the [same event model](../site/event_study.js). No packages are required.

## Prepare the exports

1. Choose the event month from an independent dated record. Freeze the crime category, study area, comparison areas and reasons for choosing them before examining post-event counts.
2. Match areas on pre-event trends, land use, baseline volume, footfall, seasonality and reporting practice. Select places beyond plausible displacement or spillover. Check that **every pair** of full search footprints is geographically disjoint. Use the same category, shape, radius, end month and coverage period for each. Record those choices separately.
3. In **Local pattern review**, load 24 months where possible. For each area, download **Monthly CSV**. Leave the event unset or mark the same event in each file. Give each file a distinct local name. These exports omit location and offence metadata, so the program cannot verify comparability. Keep any sensitive research notes separate.

## Run the comparison

For an event in December 2024, run this command from the repository root with three matching exports.

```sh
node stats/compare_areas.cjs --month 2024-12 --checked-areas study.csv reference-a.csv reference-b.csv
```

The first file is the study. Subsequent files are references in the order supplied. The required `--checked-areas` flag affirms matching, a shared crime category and mutual non-overlap. Append `--json` for all included and omitted pairs. The CLI accepts no other CSV fields beyond `month,inner_reports,outer_reports,event_month`. Blanks in either count make the whole area-month unavailable. Zero is an observed count. Each file must contain the event month. The event column must be wholly blank or use 1 for the selected month and 0 elsewhere. Duplicate months and identical monthly total series are rejected, even if the latter arise by coincidence.

All comparisons share one calendar. If any area lacks either count for a month, the month is dropped everywhere. Gaps can sharply reduce information. The program excludes the event month, then compares the next six months with their counterparts one year earlier. It also checks the five immediately preceding months against their prior year and compares the six symmetric offsets either side of the event. The latter comparison can reflect seasonality. Gaps never extend these windows.

## Interpret the output

Each daily ratio compares later and earlier reports per day in one area. The matched ratio uses Mantel–Haenszel weighting across the complete month pairs. A value above 1 means the study area changed more positively in proportional terms than the reference. It can arise even if both areas declined. The approximate 95% interval assumes independent counts and a common ratio. Serial dependence or repeated incidents can make it too narrow. Sparse results are descriptive. The number of informative pairs excludes tables with empty row or column totals.

For multiple references, the pooled series sums their counts each month. Larger areas by report volume can dominate. The sensitivity range spans the individual seasonal estimates and is withheld if any is sparse. The omit-one range drops one informative month pair at a time. Neither range is a confidence interval. The comparisons reuse one study area and do not provide independent replications.

For example, suppose monthly study reports rise from 100 to 200 in every seasonal pair. One reference stays at 100 and another rises from 100 to 400. Relative changes are **2.00** and **0.50**. Pooling gives **0.80**, concealing a reversal across references. Report every result, including discordant and earlier differences. Avoid picking a preferred control after viewing results.

A fall in the centre, rise in the ring and stable combined area relative to other places is consistent with redistribution. Changes in reporting, police activity, visitors or anonymised locations can produce the same pattern. A quiet pre-event check cannot establish comparable underlying trends. These counts do not establish displacement, causality or who was responsible.
