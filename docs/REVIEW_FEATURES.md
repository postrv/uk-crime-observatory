# Compare case groups using counts only

An authorised analyst can use [this offline tool](../stats/review_features.py) to ask whether a feature observed in an independently confirmed series also appears unusually often in a separate group under review. Local background counts help show how common the feature is in comparable incidents. The tool produces no case rankings or estimates of a common offender.

The public Police.uk feed lacks the detailed observations needed here. Work inside an approved environment. Keep operational data, group definitions and reports outside the repository, the public site and any synchronised folder. The CLI reads a local aggregate CSV, prints its report to standard output and makes no network requests. The minimum denominator provides no guarantee of anonymity. Small numerators, group definitions and repeated comparisons can still disclose information.

## Try the synthetic example

From the repository root, run with Python 3.12. Only the standard library is needed.

```sh
python3 stats/review_features.py docs/example_features.csv --held-out LOCK_DAMAGE WINDOW_ENTRY NIGHT_00_06
```

Append `--json` for machine-readable output. Omitting `--held-out` checks the file and suppresses every feature. List only pre-specified codes kept separate from the selection of both groups. The declaration records an analyst decision that the software cannot verify.

In the [fictional example](example_features.csv), lock damage was recorded in 80 of 100 assessed known cases, 65 of 100 candidates and 120 of 600 background cases. The candidate excess is **45 percentage points**, with simultaneous bounds of **+23.77 to +63.54 points**. Night-time reports have a candidate excess of 6.54 points with bounds of −18.69 to +30.89. Window entry is withheld because only 17 candidates were assessed. These results suggest reviewing how consistently investigators recorded damage across the groups. They provide no basis for linking an individual incident to the series.

## Define the comparison before inspecting features

1. Freeze the question, time window, geography, offence definition, data cut, group criteria and held-out features. Keep the dated protocol separately in the approved environment. Record changes and failed comparisons.
2. Define a **known** group with independent corroboration, a disjoint **candidate** group chosen without the tested features, and a disjoint **background** sample of comparable local incidents. Use the same offence mix, season, property or target type, evidence availability and recording process wherever possible. Deduplicate reports and define one unit per incident.
3. Exclude features used for search, screening, confirmation, matching or subsequent filtering, including close proxies. For example, if investigators selected cases for damaged locks, withhold lock damage and features that reveal that selection. If the original differences have already been inspected, freeze a fresh protocol and use independent data.
4. Have reviewers code features using the same rules in every group, blinded to group membership where feasible. Check agreement with a second reviewer. Document assessment coverage against each group's full eligible count separately. Unknown, ambiguous and unassessed observations stay out of the denominator. An absence of notes is insufficient to count a negative.
5. Examine recording differences, missing evidence and alternative explanations first. Replicate any pattern in an independent period or sample. A similar excess across two groups could reflect a common offence subtype, standard equipment, shared reporting practices or an area-wide change.

## Prepare the aggregate CSV

Use the exact seven columns in the example. Each row contains one fixed code followed by three pairs of counts in known, candidate and background order. Each pair counts positive observations and all assessed observations, including positives. Enter `0,0` for a group with no assessments. Each count must be a non-negative decimal integer of at most seven digits, without leading zeroes. Codes can appear at most once. Omitted codes retain their place in the multiplicity adjustment.

| Code | Positive observation |
| --- | --- |
| LOCK_DAMAGE | Physical damage to a lock recorded in connection with the incident |
| WINDOW_ENTRY | Entry through a window established |
| VEHICLE_DAMAGE | Physical damage to a vehicle established |
| PROPERTY_REMOVED | At least one item of property removed |
| MULTIPLE_ITEMS | At least two separate items removed |
| WEAPON_RECORDED | A weapon used or displayed in the incident |
| NIGHT_00_06 | The entire occurrence window falls from midnight to before 06:00 local time |
| WEEKEND | The entire occurrence window falls on Saturday or Sunday local time |

For time features, exclude uncertain windows spanning both possible classifications. Use occurrence time, excluding the report or discovery time as a substitute. Count each assessed incident once per feature. Never enter names, incident references, locations, dates or narratives. The CSV parser rejects extra fields, unrecognised codes and malformed counts. The program suppresses the entire feature if any group has fewer than 20 assessed incidents. This display threshold is a practical safeguard with no claim of adequate power.

## Read the uncertainty

Prevalence is the fraction positive among assessed incidents in each group. The excess subtracts background prevalence in percentage points. The tool inverts binomial tails to obtain [Clopper–Pearson intervals](https://nvlpubs.nist.gov/nistpubs/TechnicalNotes/NIST.TN.2119.pdf#page=23). A [Bonferroni adjustment](https://itl.nist.gov/div898/handbook/prc/section4/prc473.htm) allocates 0.05 across all eight codes and three group prevalences, giving each tail probability 0.05 / 48. To bound an excess, subtract the upper background limit from the lower group limit and the lower background limit from the upper group limit.

These conservative bounds give at least 95% simultaneous coverage for the fixed family under the binomial assumptions. The features can overlap. Each prevalence still requires independent observations with the same probability in the assessed group. Cases from a single series can be strongly dependent through repeated sites, investigation teams or shared events. In that setting treat the counts as descriptive and seek independent replication across series before interpreting uncertainty. Aggregates cannot recover dependence, verify selection, correct missing assessments or evaluate combinations of features. Repeated searches over dates, cohorts and locations fall outside this adjustment.
