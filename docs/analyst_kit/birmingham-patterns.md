# Local pattern review

Exploratory analysis of public Police.uk reports. Counts describe reports in an area. They cannot establish a common offender, the involvement of residents or who caused a change.

- vehicle-crime · west-midlands · 2026-05 to 2026-10
- Saved example · data snapshot 2026-12-27T12:08:02Z · upload audit 2026-12-27T01:43:30Z
- Search radius 1.609 km (one-mile query). Inner circle 805 m. Comparison covers the remainder. Centre omitted from this brief.
- Missing months for repeat analysis — none. Labelled transport police reports excluded — 0.
- Some records lack a provider label. Transport police coverage may vary.

## Repeated reports

Reports used — 639. Other reports omitted by the test — 0.
Within each category, 999 shuffles preserve monthly totals and totals at each anonymised street point. A report can belong to several pairs. One-sided Holm adjustment covers two tests within this search only.

- Same month — 431 pairs, 262.23 expected, 1.64×, p 0.001, adjusted p 0.002. Omit-one point range 1.20× to 1.70×.
- Adjacent months — 473 pairs, 423.15 expected, 1.12×, p 0.008, adjusted p 0.008. Omit-one point range 1.03× to 1.15×.

Largest positive contributions, selected after inspection. Individual windows are untested.

- vehicle-crime · 2026-10 · 83 contributing reports across 23 points · 265 pairs vs 72.41 expected.
- vehicle-crime · 2026-09 / 2026-10 · 130 contributing reports across 29 points · 247 pairs vs 129.08 expected.
- vehicle-crime · 2026-09 · 59 contributing reports across 22 points · 64 pairs vs 56.65 expected.
- vehicle-crime · 2026-07 / 2026-08 · 68 contributing reports across 22 points · 69 pairs vs 67.33 expected.
- vehicle-crime · 2026-07 · 29 contributing reports across 11 points · 32 pairs vs 30.92 expected.

## Monthly reports

| Month | Inner | Outer |
|---|---:|---:|
| 2026-05 | 27 | 60 |
| 2026-06 | 26 | 75 |
| 2026-07 | 36 | 55 |
| 2026-08 | 32 | 66 |
| 2026-09 | 46 | 77 |
| 2026-10 | 65 | 74 |

## Checks for the reviewing analyst

- Confirm completeness, duplicates and changes in recording or patrol activity before reviewing incidents.
- Use authorised records to compare occurrence windows, locations, entry methods, targets and distinctive property. Keep confirmed links separate from hypotheses.
- Check how common each feature is among comparable reports. Record contradictions and seek independent corroboration before linking cases.
- For an event, verify its effective date independently. Check earlier trends, changes in footfall, enforcement, reporting and displacement into the comparison area.

Source — https://data.police.uk/about/ · Contains public sector information licensed under the Open Government Licence v3.0.
