# Comparing public appeals in v0.8.0

[Find similar reports](https://uk-crime-observatory.laurence-avent.workers.dev/find/) · [Test the evidence](https://uk-crime-observatory.laurence-avent.workers.dev/evidence/) · [Source coverage](DISCOVERY8.md) · [Background comparisons](STATISTICS8.md) · [Review guide](ENRICH8.md)

A visitor can find a published reference for their investigating officer. A highly ranked comparison can still be unrelated. The finder has no access to police intelligence, names of suspects, unpublished cases or individual criminal histories.

## A useful search

Choose the reporting force, offence and an occurrence day or range. Write down the property, damage, entry route and what you observed. Omit identifying details, personal references, addresses, names and allegations. A fictional example follows.

> A patio door was prised open. A pressure washer was taken from the garage. The drill was left behind. A camera might also be missing.

Check automatic ticks. Confirm the most reliable details individually. Untick mistakes, add omitted terms or explicitly mark known differences. The example should show the patio door, forced entry, pressure washer and garage. The drill is omitted and the camera awaits review. A damaged window alone gives no evidence of entry through it. The English and Welsh rules are incomplete. The finder can misinterpret longer accounts, especially exceptions and clauses with several subjects.

- Recognised terms are controlled labels. Narrow observations such as a cut padlock may support a broader tick like lock damage. Only the ticked label can match. An unknown or missing source tag has no evidential weight.
- Any new automatic selections are marked. Manual exclusions survive edits. A new detected contradiction returns an earlier confirmation to review. Choosing to save filters retains labels and their confirmed status locally. It never stores the narrative or street. A new description replaces the automatic part of a restored search.
- The public appeal index, source directory, small border table and area manifest come from this site. By default, a relevant date window can trigger one complete primary-force file. Disable it before choosing the area to avoid this request. Data Saver turns it off where supported. An automatic request discloses the force and ordinary connection details. Date, street, text, ticked terms and neighbouring-force choices remain in the tab.
- A monthly archive provides descriptive counts and approximate place groups. It has no exact incident dates, method or police references. Months containing the incident are withheld. No monthly row enters a police note. See [Police.uk methodology](https://data.police.uk/about/) and [local comparison details](PUBLIC_REPORTS.md).

## Ranking and abstention

1. Work from the [active index](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals). Filter by offence, inclusive incident interval, force and any requested place. Choose 31, 90, 180 or 400 days either side. The gap between two intervals is the shortest separation in days. A date window does not imply continuous coverage.
2. Group updates by canonical source or a shared typed, normalised reference in the same force and incident year. A full numeric occurrence number of nine or more digits also groups across New Year. The connections are transitive. Hold an entire group when one event is within the caution margin, one day by default. Never pool properties from different homes to create a stronger result.
3. Require a shared property or method. Shared settings alone cannot qualify. The main list requires two non-setting families, at least one term outside a fixed common list and no explicitly conflicting detail. If any scored details were confirmed, require one of them too. Strict search removes secondary overlaps. The common list comprises cash, car, jewellery, forced entry, phone, tools and bicycle. These are design choices to test.
4. Within the selected list, prefer fewer explicit conflicts, qualifying entries, more confirmed families and more distinct families. Then prefer an uncommon overlap and more distinct shared scored terms. Only the strongest weight per family contributes to the rarity score. The weight is log((N + 8) / (frequency + 4)), halved for common terms. N counts current source groups for that category excluding possible own reports. This collection is selective. Weights only describe the index.
5. A preferred place, force and smaller time gap break remaining ties. Extra forces appear separately. Keep ties at the display cut-off. A past appeal can share two objects from the same family. This is still just one kind of evidence. Review the original descriptions for substantive differences, including the type of medal or watch.
6. The secondary reading lists are outside the main results. Show earlier direct overlaps up to 400 days before the query, and up to four same-family groups that share no selected item or method. Broader comparisons respect chosen settings, conflicts, scope and date exclusions. They do not affect ranking or enter notes. Changing dates clears the draft. Conflicting and own-report entries cannot be selected. A fresh index check precedes every supported export.

[Browser implementation](../site/find/workspace.js) · [Detector](../site/find/detect.js) · [Scorer](../site/appeals.js) · [Earlier or broader reports](../site/find/related.js) · [Statistical comparisons](STATISTICS8.md)

## What changed in testing

The first two synthetic development sets contained 84 short accounts including English and Welsh. A separate set was written independently of the detector, with 48 descriptions and 120 positive labels. Actual visitors may use very different wording. The old interface required manual selection. For the table, every v0.7 suggestion counts as a predicted detail.

| Detector | Correct details | Extra details | Missed details | All labels correct |
|---|---:|---:|---:|---:|
| v0.7 suggestions | 102 | 6 | 18 | 28 / 48 |
| Frozen v0.8 draft | 106 | 3 | 14 | 35 / 48 |
| Released rules after reviewing these errors | 113 | 0 | 7 | 43 / 48 |

Only the frozen comparison measures performance before inspecting those examples. The last row reuses the test data after tuning. Exact recovery improved by 14.6 percentage points in the frozen comparison, with a paired descriptive 95% bootstrap range of 4.2 to 25.0 points. Neither text accuracy nor that interval measures investigative success. Welsh-language coverage needs fluent editorial review.

The [simulator](../pipeline/evaluate_finder8.cjs) uses 2,048 paired queries per row and 24 independent synthetic background pages. A companion can share property, method, place or timing. The scenario with a wrong field replaces one detail in the query and identifies the other as confirmed. The engine gives expected credit at the tied third position.

| Scenario | v0.7 full | v0.8 full | v0.8 main only |
|---|---:|---:|---:|
| Planted report in first three, correct details | 75.2% | 75.2% | 43.8% |
| Planted report in first three, wrong method | 42.4% | 67.4% | 4.3% |
| Planted report in first three, wrong item | 42.3% | 57.0% | 1.0% |
| No companion, any suggestion | 100% | 100% | 32.5% |

The last row measures the frequency of any result, where fewer may be preferable. The v0.7 strict filter returned a suggestion in 43.6% of those trials. More restrictive filters miss genuine planted comparisons. A broad search frequently finds a coincidental overlap. Neither experiment supplies the real prevalence of links. Prefer the [prospective blinded evaluation](STATISTICS8.md) before making claims of real-world usefulness.

## Reproduce

```sh
node --test site/test/*.test.mjs pipeline/test_prospective8.cjs
node pipeline/evaluation7.cjs --check
node pipeline/evaluate_finder8.cjs --check
node pipeline/browser_finder8.cjs http://localhost:8799/
```

The browser script needs Playwright and Chrome. Point it to a running Worker. The [v0.8 aggregate results](../site/data/evaluation8.json) are available from `/v1/matching/v8`. The earlier `/v1/matching` endpoint preserves the original v0.7 experiment. Live appeal rows are maintained separately in D1 and subject to [expiry and withdrawal](REVIEW7.md).
