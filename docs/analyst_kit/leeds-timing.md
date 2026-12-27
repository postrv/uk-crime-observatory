# Leeds shoplifting example

**April 2026 is a demonstration cut-off only. No event is asserted.** This exercise compares the same six calendar months a year apart, then compares the consecutive six months either side of April. The relative change differs between the two methods. It cannot establish that any particular event occurred or caused the difference.

Exploratory analysis of public Police.uk reports. Counts describe reports in an area. They cannot establish a common offender, the involvement of residents or who caused a change.

- shoplifting · west-yorkshire · 2024-11 to 2026-10
- Police.uk history · data snapshot 2026-12-27T13:41:42.082Z · upload audit 2026-12-27T13:08:31Z
- Search radius 0.5 km (inscribed octagon). Inner circle 250 m. Comparison covers the remainder. Centre omitted from this brief.
- Missing months for repeat analysis — none. Labelled transport police reports excluded — 2.
- British Transport Police coverage changes during this period. Check comparisons near rail stations.

## Repeated reports

Reports used — 3144. Other reports omitted by the test — 0.
Within each category, 999 shuffles preserve monthly totals and totals at each anonymised street point. A report can belong to several pairs. One-sided Holm adjustment covers two tests within this search only.

- Same month — 21,929 pairs, 18,840.74 expected, 1.16×, p 0.001, adjusted p 0.002. Omit-one point range 1.14× to 1.19×.
- Adjacent months — 37,611 pairs, 34,823.48 expected, 1.08×, p 0.001, adjusted p 0.002. Omit-one point range 1.07× to 1.10×.

Largest positive contributions, selected after inspection. Individual windows are untested.

- shoplifting · 2025-01 · 161 contributing reports across 13 points · 1773 pairs vs 1,216.23 expected.
- shoplifting · 2026-08 / 2026-09 · 284 contributing reports across 14 points · 2345 pairs vs 1,863.98 expected.
- shoplifting · 2026-09 · 124 contributing reports across 10 points · 1061 pairs vs 730.64 expected.
- shoplifting · 2025-07 / 2025-08 · 285 contributing reports across 12 points · 2205 pairs vs 1,880.97 expected.
- shoplifting · 2026-07 / 2026-08 · 293 contributing reports across 11 points · 2423 pairs vs 2,126.11 expected.

## Event comparison

Event month 2026-04 excluded. Ratios use month-stratified Mantel–Haenszel pooling. 1 means no differential change. Approximate 95% intervals assume independent counts and a common ratio. They can be too narrow.

### Same months a year earlier

- 6 informative of 6 complete pairs. Matched ratio 1.52×. Interval 1.25× to 1.86×. Omit-one range 1.41× to 1.65×.
- Inner count 276 → 440 (1.59× per-day ratio). Outer count 431 → 453 (1.05× per-day ratio).
- Relative change was higher in 5 month pairs, lower in 1 and equal in 0.
- Matched months — 2025-05 → 2026-05, 2025-06 → 2026-06, 2025-07 → 2026-07, 2025-08 → 2026-08, 2025-09 → 2026-09, 2025-10 → 2026-10

### Earlier trend check

- 5 informative of 5 complete pairs. Matched ratio 1.13×. Interval 0.90× to 1.41×. Omit-one range 1.01× to 1.24×.
- Inner count 281 → 288 (1.02× per-day ratio). Outer count 385 → 343 (0.89× per-day ratio).
- Relative change was higher in 3 month pairs, lower in 2 and equal in 0.
- Matched months — 2024-11 → 2025-11, 2024-12 → 2025-12, 2025-01 → 2026-01, 2025-02 → 2026-02, 2025-03 → 2026-03

### Months either side

- 6 informative of 6 complete pairs. Matched ratio 1.24×. Interval 1.02× to 1.50×. Omit-one range 1.11× to 1.33×.
- Inner count 330 → 440 (1.32× per-day ratio). Outer count 418 → 453 (1.07× per-day ratio).
- Relative change was higher in 4 month pairs, lower in 2 and equal in 0.
- Matched months — 2026-03 → 2026-05, 2026-02 → 2026-06, 2026-01 → 2026-07, 2025-12 → 2026-08, 2025-11 → 2026-09, 2025-10 → 2026-10


## Monthly reports

| Month | Inner | Outer |
|---|---:|---:|
| 2024-11 | 70 | 69 |
| 2024-12 | 63 | 54 |
| 2025-01 | 57 | 108 |
| 2025-02 | 53 | 66 |
| 2025-03 | 38 | 88 |
| 2025-04 | 44 | 84 |
| 2025-05 | 38 | 63 |
| 2025-06 | 43 | 55 |
| 2025-07 | 70 | 85 |
| 2025-08 | 43 | 92 |
| 2025-09 | 40 | 61 |
| 2025-10 | 42 | 75 |
| 2025-11 | 61 | 75 |
| 2025-12 | 65 | 65 |
| 2026-01 | 59 | 79 |
| 2026-02 | 53 | 62 |
| 2026-03 | 50 | 62 |
| 2026-04 | 67 | 52 |
| 2026-05 | 48 | 75 |
| 2026-06 | 66 | 85 |
| 2026-07 | 73 | 73 |
| 2026-08 | 82 | 80 |
| 2026-09 | 73 | 55 |
| 2026-10 | 98 | 85 |

## Checks for the reviewing analyst

- Confirm completeness, duplicates and changes in recording or patrol activity before reviewing incidents.
- Use authorised records to compare occurrence windows, locations, entry methods, targets and distinctive property. Keep confirmed links separate from hypotheses.
- Check how common each feature is among comparable reports. Record contradictions and seek independent corroboration before linking cases.
- For an event, verify its effective date independently. Check earlier trends, changes in footfall, enforcement, reporting and displacement into the comparison area.

Source — https://data.police.uk/about/ · Contains public sector information licensed under the Open Government Licence v3.0.
