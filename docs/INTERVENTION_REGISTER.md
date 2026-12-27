# UK Crime Observatory intervention register

Version 0.3.0 · [Machine-readable register](../data/intervention_register.json) · [Methods](STATISTICAL_METHODOLOGY.md) · [Model outputs](../results/causal_intervention_results.json) · [Scorecards](../results/intervention_scorecards.csv)

## How to read the register

Nine public comparisons use aggregate police-recorded crime. The tenth entry describes an offline procedure. The pooled comparison reuses three districts. These are retrospective studies. The register records competing explanations for increases, decreases and little change. It does not establish that the designs were locked before inspection of the outcomes.

The linked sources in each entry document the policy or event. An announcement, first operational use, model start and publication can fall in different periods. A date on the first of a month can represent month-level timing. Quarter labels refer to the month in which the quarter ends. The [analysis code](../stats/causal_intervention_engine.py) specifies which observations enter each fit.

## National comparisons

| ID | Timing used to interpret the event | First modelled post quarter | Main limitation |
|---|---|---|---|
| `INT-2024-SDS40` | Release tranches in September and October 2024 | December 2024 | Other policies changed at the same time. Aggregate categories do not identify people released |
| `INT-2024-ZOMBIE-KNIFE` | September 2024 change after a surrender scheme | December 2024 | The full knife series spans 73 quarters. The paired comparison in the scorecard uses the 57 quarters also available for bicycle theft |
| `INT-2023-RETAIL-PEGASUS` | October 2023 retail crime action plan | December 2023 | Changes in reporting, police attendance or recording can affect recorded shoplifting |
| `INT-2022-PCSC-ACT` | June 2022 commencement milestone | September 2022 | Other provisions commenced later and mobility changed after the pandemic |
| `INT-2025-MACHINIZE` | March 2025 enforcement wave reported in April | March 2025 | Intelligence-led operations select premises for attention. Recorded offences cannot establish sector-wide prevalence |

The [seasonal models](STATISTICAL_METHODOLOGY.md#national-interrupted-time-series) use England and Wales series. The Police.uk monthly checks cover 33 forces with complete uploads. The national models cannot separately identify the consequences of simultaneous policies. The Machinize model uses the first wave as its reference point. Later waves appear in the chronology only.

## District comparisons

| ID | District | Opening used in monthly model | Other milestones and limitations |
|---|---|---|---|
| `INT-2023-WETHERSFIELD` | Braintree | July 2023 | The March announcement preceded occupancy |
| `INT-2023-BIBBY-STOCKHOLM` | Dorset | October 2023 | The model uses sustained occupation after brief boarding in August. Residents departed in November 2024. The lease ended in January 2025 |
| `INT-2020-NAPIER-BARRACKS` | Folkestone and Hythe | September 2020 | Pandemic restrictions overlap the opening. Use ended in December 2025. Missing Police.uk data and unassigned Kent records limit comparisons |
| `INT-COHORT-LARGE-SITES` | The three districts above | September 2020, July 2023 and October 2023 | The quarterly comparison includes Braintree and Dorset alone, in quarters ending September and December 2023 respectively |

District outcomes cover a much wider area than a single site. They can include unrelated incidents and changes in reporting or police deployment. They cannot identify the people involved or attribute offending to residents or groups. The listed neighbour exclusions reduce potential spillovers, but changes may extend beyond the excluded areas. Vehicle crime is a comparison outcome and could itself change. The two post-closure checks compare counts with a model fitted before opening. They do not measure the independent effect of closure.

## Offline custody work

`INT-OFFLINE-CUSTODY` is marked `public_data_eligible: false`. Keep personal records and custody dates off public infrastructure. Authorised partners can consult the [offline protocol](CUSTODY_PROTOCOL_OFFLINE.md) and [area comparison guide](COMPARE_AREAS.md) for work with approved aggregate counts.

```sh
node stats/compare_areas.cjs --month YYYY-MM --checked-areas --synthetic-control study.csv donor1.csv donor2.csv donor3.csv
```
