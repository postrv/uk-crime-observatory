# Comparing public appeals in v0.7.0

[Find public reports](https://uk-crime-observatory.laurence-avent.workers.dev/find/) · [Force coverage](https://uk-crime-observatory.laurence-avent.workers.dev/sources/) · [Evaluation](https://uk-crime-observatory.laurence-avent.workers.dev/evidence/) · [Search code](../site/appeals.js)

A public appeal can be worth showing to an officer. Two descriptions sharing details cannot establish a common offender or prove a series. Public appeals are highly selective. Search can return suggestions even when no related incident exists. A force with no eligible page may still be investigating similar reports.

## Visitor workflow

- Report or update the incident using the [official police route](https://www.police.uk/pu/contact-us/). Never wait for search results. Omit identifying details, allegations, exact addresses, serial numbers and personal references from the comparison.
- Select the force and offence. Enter the day the incident happened or the interval from last seen to loss noticed. A reporting or recording date may differ. Compare 31, 90 or 180 days either side. Choose the caution period separately.
- Confirm items and methods. A limited English and Welsh vocabulary suggests English labels. Longest matching phrases take precedence. Local clause checks can suppress negatives and ambiguous terms but can also miss details or suggest an object merely present. Review every choice. Only selected terms enter scoring. A separate list records what the visitor can explicitly rule out.
- A selected place in the main force breaks ties by default. Untick the preference to require an exact place label there. Add bordering forces or one other force explicitly. Additional forces are searched in full and presented separately. A common incident category is required throughout.
- If desired, ask for at least two kinds of detail. This can hide genuinely useful single-detail appeals, including a distinctive item. It is a stricter filter, not validated evidence of a link.
- Review each original source. Check that the reference and the incident it describes still correspond. Only explicitly selected entries from the independent suggestions can enter a note. The note preserves the force, place, occurrence window, reference type and text, common details, explicit differences, omissions, publication date when known, review date and source link.
- The fictional example uses invented records relative to today and does not contact any example source. Its note is a preview only. Changing any input returns to the active collection.

## How to read the counts

**Indexed** counts current entries for the selected forces, category and place scope. **In range** counts entries no more than the selected number of calendar days from the incident interval. **Set aside** counts entries from groups affected by the date rule. **Eligible** is the remainder before checking details. The number of suggested groups can be smaller because entries may share a bulletin, have insufficient overlap or fail the strict filter.

The public directory records the availability of source routes. An accessible listing does not imply a reviewed appeal. Search reads only the active, approved projection at [the appeals API](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals). The older [vocabulary experiment](../pipeline/appeals_benchmark.cjs) uses a frozen register and different scoring. Its top-k results cannot measure this search's accuracy.

## Grouping and date safeguards

1. Retain valid records in the chosen category with approved review intervals covering the search day. A missing publication date is allowed. Known publication dates must be between occurrence and review. Dates use UTC calendar days.
2. Group by source URL and also connect bulletins with the same force, occurrence start year, reference type and reference. Ignore an initial “Shared” type prefix, case and repeated whitespace. Keep the published reference verbatim when displaying it. These connections are transitive. A correction or translation can share a group. A bulletin may describe unrelated incidents or combine facts across incidents. Coarse identifiers can collide, and updates across years can be missed.
3. The date gap is zero for overlapping occurrence windows. Otherwise use the shortest gap between their inclusive endpoints. Hold the whole group if any current member has a gap up to the selected margin. The default is one day. Other settings are zero, three or seven days. This check precedes place filtering, so a different published place cannot hide an overlap elsewhere in the group. The caution period never adds candidates outside the requested search window.
4. Entries in held groups that share qualifying details appear in **Check dates first**. They are excluded from note selection. Even outside that section a possible own report can still appear if dates are wrong, references change or a force publishes two descriptions independently.

## Detail scoring

Only one non-setting detail is required by default. Setting terms such as a shop or garage may appear among the shared details, but never add points. Group the rest into access methods, valuables, money, vehicles, tools, electronics, personal belongings and other items. These are editorial groupings. They are not estimates of statistical independence.

For each term calculate `ln((N + 8) / (n + 4))`. N counts current distinct groups in this category outside the caution groups across the collection, measured at search time. n counts groups mentioning the term. The symmetric four-count smoothing limits the effect of small samples. Rarity in this publication collection cannot establish rarity among all crimes.

Apply half weight to cash, car, jewellery, forced entry, phone, tools and bicycle. This is a fixed, transparent judgement about broad terms. Within each kind retain the maximum contribution, then sum across kinds and round to a millionth. Details from different incidents are never combined to boost an entry. A single kind made up entirely of those broad terms gets a common-overlap warning.

Order by fewer explicit differences, then freedom from that warning, then higher score, preferred place, main force and smaller date gap. Missing information is unknown. Only terms the visitor explicitly ruled out and the appeal lists count as differences. Show the best entry in each group and expand the others separately. Within each geographical section the first three groups and any ties at the boundary appear before the expandable remainder. The score is a sorting rule. It has no probability interpretation.

## Geography, privacy and updates

Border suggestions use shared vertices in the [generalised force boundaries](../site/data/uk_pfa_boundaries.geojson). The City of London and Metropolitan areas are linked explicitly because the simplified polygons omit their shared edge. This approach can miss neighbours or include areas meeting at a point. It measures neither exact distance nor journey time. The source contains National Statistics and OS data © Crown copyright and database right 2026 under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Monthly Police.uk records are optional. Loading the whole file discloses the selected force and ordinary request metadata to this server. A second district in that file can be selected by hand for comparison. District filters and place text stay in the tab. No district is inferred from a town name. Each group retains its own monthly file positions, which cannot be used as police references. Monthly rows never enter the appeal ranking.

At startup and before each note export the browser fetches the whole active catalogue with caching disabled. A changed version, different contents, UTC date rollover, expired selection or failed request blocks output. Active tabs also periodically recheck the catalogue while displaying results. These checks cannot recall a saved document or detect a withdrawal the Observatory has not yet learned about.

No search is saved by default. Saving stores the filters and representative entry IDs on the device until explicitly cleared or on the first visit after 30 days. Written descriptions, district filters, street text, notes and monthly files are excluded from storage. Reopening the page reapplies filters to the active index. Saving a filter does not start monitoring. The calendar reminder contains no search criteria.

## Reproduction

Run from the repository root. The browser check requires Playwright and Chrome plus a running Worker with the D1 schema. It uses a real initial page load and then intercepts the index in the test browser only to exercise fictional records, failures and same-day removals. No updates are submitted.

```sh
node --test site/test/appeals.test.mjs
node pipeline/appeals_benchmark.cjs --check
node pipeline/browser_release.cjs http://127.0.0.1:8797/ --find-only
```
