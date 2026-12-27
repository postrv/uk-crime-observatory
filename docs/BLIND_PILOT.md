# Blinded review of competing queues

**Status** The kit is ready for an offline rehearsal with fictional data. No partner has been recruited, no police evidence has been reviewed and no operational benefit has been established. A positive result would justify testing the frozen method again in an independent setting. It cannot identify an offender or support an automated referral.

## Try the rehearsal

Run from the kit or repository root with Python 3.10 or newer. Only the standard library is needed. Use an empty destination name. The program refuses to overwrite previous draws.

```sh
python3 -B stats/blind_pilot.py allocate docs/pilot_frame.csv RUN \
  --budget 2 --audit 2 --seed 271828 --primary recurrence --minimum 1
python3 -B stats/blind_pilot.py score RUN/private/allocation.json docs/pilot_returns.csv
python3 -B -m unittest discover -s pipeline -p test_blind_pilot.py -v
```

The [invented frame](pilot_frame.csv) contains 32 windows in four blocks. Three queues select eight windows each. After overlap, the union contains 16 windows. The audit adds eight. The [fictional returns](pilot_returns.csv) record 678 minutes of work, four distinct new series in the union and one more in the audit. A series crosses two blocks, leaving three units for resampling. The expected decision is **`withheld_few_blocks`**. The toy difference in yield should never be quoted as operational evidence.

## Agree before drawing a real sample

1. The partner nominates a data owner, an allocation custodian, blinded reviewers, an independent adjudicator and a statistician. Obtain documented approval for the purpose, access, evidence standard, data protection, retention, incident handling and publication review. Rehearse the full process with the fictional files first.
2. Use the partner's approved offline environment. Keep every input, crosswalk, packet, review, plan, log and raw result there. Use a restricted directory outside any repository, sync folder or web root. The [script](../stats/blind_pilot.py) uses local files and makes no network calls. It does not manage encryption, access or deletion. Even opaque codes can be sensitive. Never send these files to the Observatory.
3. Before seeing outcomes, sign and timestamp a protocol fixing the eligible population, as-of date, previously known series, definitions of independent series and corroboration, evidence cut-off, follow-up period, staffing, reviewer assignment and time accounting. Define one primary lead per candidate window in advance so the maximum yield is one series. Document tie-breaking and handle competing leads consistently. Use an unresolved outcome if the protocol cannot distinguish them.
4. Reserve whole new places and future periods for evaluation. Keep correlated windows, overlapping periods and known dependencies in the same block. Blocks should be substantively independent, comparable review workloads. Plan sample size and precision using realistic workload and uncertainty assumptions. The software requires twenty blocks after merging. Perform a separate power calculation for the chosen minimum effect.
5. Freeze all three ranking implementations, input vintage, training cut-offs, exclusions, point reuse rules and deterministic tie-breaks. Rank **the same complete set** of eligible windows within each block by window count, recurrence and seasonal excess. Include low-ranked candidates. Omitting them changes the audit population. This tool accepts ranks prepared by the partner and cannot verify how they were produced.
6. Choose one primary challenger (`recurrence` or `seasonal`) against `count`. Set a positive minimum worthwhile improvement in **additional distinct new series per 100 investigator hours** and the same top-`k` review budget per queue per block. Choose the audit size separately. Cost the worst case of three times `k` plus the audit per block, allowing for follow-up. Record the statistician's rationale before locking the draw. Do not choose the winner after comparing reports.

## Draw and conceal the allocation

The custodian creates a UTF-8 CSV with the exact header below, no additional columns or free text.

```csv
window_id,block_id,count_rank,recurrence_rank,seasonal_rank
```

- Issue a unique opaque `W` plus 12 lowercase hexadecimal digits per window and `B` plus eight per block. Use randomly assigned study codes. Never encode case references, addresses, dates, coordinates or other source identifiers. The validator checks format only.
- Each rank column is a permutation of integers from 1 through the block size with 1 first. Every block needs at least `k` candidates. Use positive integers for `--budget` and `--audit`. Generate a fresh private unsigned 64-bit seed independently after freezing ranks. The public rehearsal seed is for demonstrations only.
- Run `allocate` as above in the restricted environment using the agreed options, frame path and an unused directory. Record the script version, Python version, protocol, input checksums and printed `plan_sha256` independently in a locked register. Keep the seed and `private/allocation.json` restricted to the custodian until returns close. That file includes the full frame, selections, queue overlaps and sampling probabilities. The scorer repeats the draw and checks its digest. Compare the digest with the independent record too. A checksum by itself cannot prevent substitution.
- Each top-`k` window enters with probability 1 and is reviewed once even if several queues selected it. In a block with `N` remaining windows, the custodian draws `m = min(audit, N)` without replacement. Each remaining window has probability `m/N` if `N` is positive. The tool records an empty audit when the whole block was selected.
- Give reviewers a separate copy of the blank `packets.csv` and keep the original folder private. It contains shuffled opaque packet codes and empty return fields. The custodian uses a separate approved internal lookup to route each code to a standardised evidence packet inside the partner system. This step is manual. Conceal queue, scores, ranks, sampling status, block, selection reason and other reviewers' findings. Balance assignment across reviewers without showing the allocation. Log unavoidable clues, spillover between reviews and any broken masking.

## Return the evidence

Reviewers complete the following columns in the supplied order. The independent adjudicator resolves discrepancies under the frozen evidence rule while still blinded. Use the same follow-up cut-off for every queue and audit packet. Assess an independent double-reviewed subset and document disagreements and adjudications internally.

| Field | Required entry |
| --- | --- |
| `packet_id` | Unchanged supplied token, one return per packet |
| `disposition` | `confirmed` for a corroborated link under the protocol, `rejected` for a reviewed and dismissed lead, `unresolved` for insufficient evidence after review |
| `series_id` | Only for confirmed links. Use `S` plus 12 lowercase hexadecimal digits. Use the same opaque key for the same independent series across all queues, blocks and audits |
| `new_at_lock` | Only for confirmed links. Enter `1` if the series was unknown at the pre-review lock and `0` if previously known. All occurrences must agree |
| `analyst_minutes` | Total positive whole person-minutes for that packet, including investigation, follow-up and adjudication. Sum across staff. Use the same rounding and shared-cost rules everywhere |

Keep reasons and source evidence in the authorised case system. A geographic coincidence alone cannot confirm a linkage. Count duplicates through the shared series key. Never classify a skipped review as a rejection or an unresolved investigation. Leave all four return fields blank for a missed packet. Close and lock the return file before unblinding. The custodian runs `score` against this completed CSV in place of the fictional returns.

## Interpret the aggregate report

**Workload and overlap.** `actual_reviews` counts each completed packet once, including audits. `queue_union` excludes audits. Each queue is separately charged the full observed minutes for each of its windows, including shared and unresolved ones. Minutes across queues therefore overlap. The estimate assumes the same time and evidence would have been available under each queue independently. Shared learning or a common adjudication process can violate that assumption. This paired comparison on one reviewed sample cannot establish the causal effect of deployment.

**Primary effect.** Within each queue count each distinct confirmed series that was new at lock once. Exclude prior discoveries and repeated hits from the numerator. Compute `6000 × new_series / minutes` for each queue and subtract the count rate from each challenger's rate. Report shared windows and common, unique and duplicate discoveries alongside that difference. Only the preselected comparison drives the decision.

**Unresolved reviews.** The lower limit grants every unresolved count window one additional independent series and awards the challenger none. The upper limit reverses those assumptions. Hold actual time fixed. Shared or duplicate windows can make these extremes unattainable, so treat them as conservative limits. If even one packet lacks a return, including an audit packet, time is unknown and the tool withholds all comparisons. Blank and absent packets both count as missing.

**Sampling uncertainty.** Join blocks transitively when a confirmed series crosses boundaries, including prior and audit links. Resample whole joined blocks with replacement in pairs across policies for 2,000 seeded draws. Recompute the pooled rates and both unresolved limits each time. The central 95% percentile interval describes the observed difference. The wider sensitivity range runs from the lower 2.5th percentile of worst-case differences to the upper 97.5th percentile of best-case differences. These are exploratory bootstrap estimates. Sparse outcomes, dominant blocks, hidden dependence and a nonrepresentative frame limit inference.

**Decision.** Withhold for incomplete returns, fewer than 20 joined blocks or a collapsed primary interval. Otherwise `replication_warranted` requires both the observed worst-case difference and the lower sensitivity endpoint to exceed the signed minimum. `below_minimum` requires both the best-case difference and the upper sensitivity endpoint below it. All other results are `inconclusive`. Treat the other challenger as exploratory. Review protocol breaches before accepting any decision.

**Unflagged windows.** The audit reports observed additional distinct series and a Horvitz–Thompson estimate of positive windows whose new series was absent from the confirmed queue union. Sum `N/m` for each such sampled window in its block. A second estimate treats every unresolved audit as another positive. The full range also allows all unsampled windows to be positive or negative. These are window totals conditional on the reviewed union. Unknown series multiplicities preclude expanding them into a distinct-series total or a recall estimate.

Before any external release, have the partner approve a disclosure-controlled aggregate summary, suppress small cells and combinations, and include exclusions, workload, overlap, unresolved limits, precision, masking failures and the original decision rule. The raw JSON contains small counts and is for internal use. Retire all files and crosswalks according to the agreed retention schedule.
