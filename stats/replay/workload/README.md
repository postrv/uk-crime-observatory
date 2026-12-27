# Would all three methods send the same work?

**Check the candidate population before choosing the trial sites.** In 72 area-months of public burglary reports, only 41 offered eight active points. Count and recurrence chose exactly the same two points in 22 of those 41 comparisons. If a candidate must already contain two reports, just 12 of 72 comparisons qualify, with nine identical selections. No suburban or rural comparison met that stricter threshold in either offence group.

## What the check measures

Use the unaltered [monthly background](../README.md) without planted reports. At each monthly step each of three methods selects up to two active points from the same list. Each point represents one two-month review packet. Report the proportion reaching eight eligible points, the minimum needed to ensure space for two random reviews outside the union of up to six ranked selections. Count the size of that union once and allow two audit packets. No sample was sent to a reviewer.

| Group | Steps with eight active points | Identical count and recurrence selections among those steps | Mean unique reviews with audit | Steps with eight active points each containing at least two reports |
|---|---:|---:|---:|---:|
| All | 86 / 144 | 46 / 86 | 5.58 | 32 / 144 |
| Burglary | 41 / 72 | 22 / 41 | 5.61 | 12 / 72 |
| Vehicle crime | 45 / 72 | 24 / 45 | 5.56 | 20 / 72 |
| City | 48 / 48 | 29 / 48 | 5.88 | 32 / 48 |
| Suburban | 27 / 48 | 9 / 27 | 5.56 | 0 / 48 |
| Rural | 11 / 48 | 8 / 11 | 4.36 | 0 / 48 |

Among the 86 qualifying steps there were 172 selections per method. Of these, 123 were shared between count and recurrence. Recurrence added 49 selections to count, and seasonality added 87 to their combined list. That made 308 unique queue packets plus 172 audits. Reversing the final tie order reduced identical primary choices from 46 to 36 and increased total reviews from 480 to 483. This measures overlap and capacity only.

**Implication for design.** The seasonal comparator adds workload. Consider a future two-method design with the same separate audit and explicit time accounting. It would have removed 87 of 480 packets here but also changed the sample outside the union. The existing three-method kit would need a separately validated change. Do not drop controls after looking at returns.

These public months overlap and are repeated observations from six selected circles. They cannot be treated as independent trial blocks. Recorded burglary includes more than residential burglary. A published approximate point can collapse unrelated addresses or fragment a series. Single reports can yield a candidate in the first design, with no guarantee of a plausible lead. The two-report rule is a stress test. Neither proxy defines the eligible population for a live review.

From this directory, run `python3 -B -m unittest -v test_workload` and `python3 -B workload.py --check`. The [calculation](workload.py) verifies both tie orders against the locked monthly scorer and saves only [aggregates](aggregate.json).
