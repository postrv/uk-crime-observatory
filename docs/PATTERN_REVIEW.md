# Local pattern review for analysts

Use the **Local search** tab on the map. Pick one category and location, then choose **Review patterns**. The map covers six or twelve months. **Load 24 months** or **Load 36 months** issues a separate Police.uk query for one category and updates only the review panel. The saved examples stay fixed. **Monthly CSV** and **Download review brief** capture the period currently shown. The brief omits the centre, postcode, street names and record IDs. The full dossier retains search details and may contain these identifiers. Review material before sharing.

This workflow answers three different questions.

| Question | Data | Output |
| --- | --- | --- |
| Are reports concentrated in particular months at the same published locations? | Police.uk, with area and upload checks | Repeat counts, expected counts, adjusted probabilities and review periods |
| Did the local pattern change around an independently verified date? | Monthly area counts and a comparison series | Seasonal, earlier and immediate comparisons with sensitivity checks |
| Do independently confirmed and possible cases share features uncommon in ordinary local reports? | Separately prepared aggregate counts inside an authorised environment | [Offline feature comparison](REVIEW_FEATURES.md) with simultaneous bounds |

## Before opening the results

Record the following in a dated local analysis plan. Never enter operational case files, identities, accommodation addresses or private intelligence into the public application.

- State the observation that would weaken the hypothesis as well as the one that would support it. Include increases, decreases and inconclusive results.
- Set the offence category, date source, effective event month, study footprint, comparison areas, population or footfall measure if available, end month, exclusions and primary outcome.
- Choose controls outside likely spillover areas with similar land use, past trends and recording practice. Select a separate outcome expected to respond to the same reporting changes but unlikely to respond to the event. Document assumptions.
- Specify when to stop collecting data and how to handle incomplete months. Count all searches, including negative results. Reserve a later period or different area for replication.

For an **accommodation opening**, verify occupancy separately from announcements or planning permission. A change could reflect more people present, offences against residents, protests, patrols or reporting. Compare with other changes in local occupancy. Without reliable exposure data the measure is the volume of reports. It says nothing about an individual's behaviour or a group's propensity to offend.

For a **custody intervention**, use the documented start of continuous custody if available to authorised analysts. A sentence may follow remand. Avoid choosing an area because it had an unusual spike immediately beforehand. A spontaneous return towards ordinary levels can mimic a reduction. Review displacement, coincident arrests, enforcement and reporting changes. A decline cannot establish who committed earlier offences.

## Repeated reports

The [Police.uk disclosure rules](https://data.police.uk/about/) reduce dates to months and move locations to shared map points. A repeated point can cover unrelated addresses. The [street API](https://data.police.uk/docs/method/crime-street/) uses its own identifiers. Neither monthly co-occurrence nor an API ID establishes an operational case link. The [College of Policing review of repeat victimisation](https://www.college.police.uk/guidance/neighbourhood-crime/interventions-situational-crime-prevention) motivates checking possible repeat harms. Exact sequencing and precise distance require more detailed records.

[The recurrence calculation](../site/recurrence.js) counts unordered pairs within the same published street ID and category. It tests two timings, the same calendar month and consecutive calendar months. It never closes gaps in the calendar. A group of 10 reports at one point in a month contributes 45 pairs, so one busy point can dominate.

Within each category, let S be the number of pairs sharing a point, T the number satisfying the timing rule regardless of point and N the report count. Under exchangeable month assignments the expected count is S × T / choose(N, 2). Sum across categories. The procedure shuffles month labels 999 times with fixed category, point and month margins. The upper-tail probability is (1 + draws at least as large as observed) / 1,000. Holm adjustment covers the two timings in a single search. Trying multiple places, categories or periods adds further chances to find an apparent excess. The adjusted p-value cannot establish the probability of a link.

In the [four-city benchmark](RETROSPECTIVE_VALIDATION.md), 43 of 48 six-month windows and all 24 annual windows passed the 5% screen before any artificial reports were added. Genuine links are unknown in these data, so the fraction of false alarms is unknown. The test compares timing with shuffled months. A low p-value alone is a poor reason to open an investigation. Use a fixed review budget, record independent evidence and sample unflagged periods as well.

At least 20 reports, three distinct published points and three populated months are required. Above 15,000 incoming reports the browser withholds the pair screen. A statistic with no variation in shuffles gets no p-value. Removing each point and recomputing the ratio checks concentration dependence. No further tests are performed for those omissions.

The table shows up to five positive contributions by observed minus expected pairs. Each requires at least three contributing points and five contributing reports per displayed month. A report can contribute to multiple periods. The selected windows have no separate probability assessment. Verify merged records, delayed uploads, changes in map points and repeat victims before considering a linked series.

In the saved **Birmingham vehicle crime** example, May–October 2026, 639 reports generated 431 same-month pairs against 262.23 expected. The adjacent-month result is more sensitive to a single location. Its ratio of 1.12 falls as low as 1.03 after deleting one point. A useful internal question is whether the October excess is concentrated in one recording batch, car park or repeat victim. Public points cannot resolve the answer.

## Monthly contrasts

[Coverage](../site/area_coverage.js) requires each territorial force intersecting the search shape, along with any conflicting centre assignment, to have uploaded. Boundaries are simplified. Failed, malformed and unaudited months remain gaps. An observed zero requires a successful query. Labelled transport police reports are excluded from this review. Saved records lacking provider type are flagged. If a report cannot be assigned to either zone, that month is withheld from the area contrast. The report can still enter the repeat screen with a valid street ID.

The inner circle has half the search radius rounded to the nearest metre. The outer area is the rest of the original query, which is a one-mile circle or an inscribed octagon. Those areas have different sizes and populations. The plot uses daily report counts to account for calendar length. It cannot estimate population risk.

[The event model](../site/event_study.js) omits month zero. It never searches for the most favourable date. With 24 complete months, an event six months before the last month permits all planned comparisons.

| Comparison | Month pairs relative to the event | Use |
| --- | --- | --- |
| Seasonal | +1 to +6 versus −11 to −6 | Same calendar months a year apart |
| Earlier change | −5 to −1 versus −17 to −13 | Did the areas already differ in how they were changing? |
| Immediate | +1 versus −1 through +6 versus −6 | Shorter descriptive comparison, exposed to seasonal changes |

Drop both sides of an incomplete pair. For each pair let a and b be inner counts later and earlier, c and d the corresponding outer counts, and N their sum. The matched relative change is sum(a × d / N) divided by sum(b × c / N). Calendar days cancel within each cross-product. An increase in the relative measure can occur when both counts decline. Inspect each area's totals and daily ratios first. Tables with empty margins add no information. No pseudocounts are added.

[The Mantel–Haenszel interval](https://www.statsmodels.org/stable/generated/statsmodels.stats.contingency_tables.StratifiedTable.html) uses the Robins–Breslow–Greenland variance and assumes independent counts and a common ratio. It is approximate. It is withheld below three informative pairs, either weighted sum below five or any of the four cells totalling under ten across informative pairs. A separate range refits after dropping each informative pair. Correlated months, repeat victims and unmeasured changes may make the interval too narrow. A small earlier difference does not establish parallel trends.

For an independent comparison and displacement check, [use the offline area tool](COMPARE_AREAS.md). Compare every preselected area, retain conflicting results and account for any other interventions. See [Lopez Bernal, Cummins and Gasparrini on control selection](https://doi.org/10.1093/ije/dyy135). The short matched contrast cannot establish the causal effect of an opening, custody, patrols or a policy.

## Hand-off and validation

Record the exact query privately if a colleague needs to reproduce it. Attach the aggregate brief to an approved internal review. For each review window, record data issues, whether any independent corroboration exists, alternative explanations, contradictions and the outcome of review. Keep confirmed, possible, rejected and unresolved links distinct. Treat the absence of a known link as unresolved unless evidence excludes it.

Before operational use, evaluate the screen on historical cases whose links were independently established. Keep whole series together, set aside later periods and additional forces, and compare against workload-matched random samples and a simple busy-location baseline. Report confirmed series recovered, missed series, false leads, unresolved cases and analyst minutes per corroborated finding. Audit a sample of unflagged periods to avoid verifying only the positives. Software tests and agreement with statistical reference implementations do not measure investigative effectiveness.
