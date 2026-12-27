# Comparing public police appeals

[Try the private comparison](https://uk-crime-observatory.laurence-avent.workers.dev/find/) · [Reviewed facts and sources](../site/data/appeals.json) · [Search code](../site/appeals.js) · [Benchmark results](../site/data/appeals-benchmark.json)

## What can I ask an officer to check?

Give the officer the **reference exactly as the force publishes it**, the link, the date or date range, the facts you share and any differences. Ask whether the information could assist the investigation. Several incidents can share one reference. An operation name refers to an investigation. A reference in an appeal is separate from the anonymous public IDs and file positions in the monthly data.

[Report or update an existing crime](https://www.police.uk/pu/contact-us/) through the official route. Do not wait for a comparison. Check the original source is still relevant before sharing. No report is sent automatically. No need to include names, identification numbers, allegations or street addresses in this search.

## What is covered?

The first sample, checked on 27 December 2026, contains **53 entries from 43 official source pages across 17 forces** in England, Wales, Scotland and Northern Ireland. It is deliberately selective. Some organisations publish many detailed appeals. Others publish few or remove them. It cannot estimate local prevalence or the probability of a link. Each entry expires after 30 calendar days including its check date. This first set therefore stops appearing after 25 January 2027 unless reviewed again. There is no automatic presumption of continuing validity.

- The catalogue stores coarse places, property-related facts, short original summaries, official URLs and the reference type. A grouped account can describe several incidents without assigning each fact to an individual event. For example, [Sussex’s rural investigation](https://www.sussex.police.uk/news/sussex/news/witness-appeals/police-are-investigating-burglaries-at-six-farms-in-wealden/) is one group entry with an operation name.
- The [Hampshire appeal](https://www.hampshire.police.uk/news/hampshire/news/appeals/2026/december/witness-appeal-following-recent-burglary-reports-in-basingstoke-hart-and-rushmoor/) gives distinct incident references. The [Aberdeen appeal](https://www.scotland.police.uk/what-s-happening/news/2026/september/appeal-following-linked-high-value-housebreakings-in-aberdeen/) gives a shared reference. A [Gwent appeal](https://www.gwent.police.uk/news/gwent/news/news/2026/october/witness-appeal-following-report-of-a-burglary-in-abergavenny/) uses a log number. [PSNI’s Holywood appeal](https://www.psni.police.uk/latest-news/appeal-information-following-burglary-holywood-saturday-morning-12th-december) illustrates the distinction between an occurrence window, a report and a publication.
- Occurrence dates retain the precision given by police. The reference itself may contain a different date. Where the official page lacks an exact publication date, the field stays empty. The published category is a search aid based on the description. Scottish housebreaking, for example, can be found under burglary. It does not harmonise legal definitions or create new monthly observations.

## How comparison works

1. Suggested words map to an explicit local vocabulary. For example, “cashpoint” can suggest “cash machine”. Longer phrases are checked first. A limited set of phrases such as “left behind” can suppress a suggestion. This does not guarantee correct interpretation. Only details you check are used. The raw description never enters the ranking function.
2. Restrict entries to one selected force, one offence category, an optional listed place, and an inclusive date window either side of the user’s dates. No precise positioning is attempted. A gap of zero means the date intervals overlap. Hold such entries aside, along with other entries sharing that source and reference, since this could be the same report. That conservative rule can also hide a genuinely different incident. One distinctive property or method term must match. A general setting such as “home” or “shop” alone is insufficient.
3. Sort by number of distinct shared details. Break ties first by the rarity of the shared details and then by the shortest gap in days between the occurrence windows. Each tag contributes `ln((N + 8) / (n + 4))` to the tie-breaker, where N is the number of active source pages for the category across the collection and n counts those mentioning the tag. Adding four pseudo-counts on either side of presence limits the influence of rare terms. Count each page once. Equally ranked entries share a tier and the initial display includes ties at the cut-off.
4. Unconfirmed fields remain unknown. Additional details in the official record may point away from a connection. Ranking makes no inference about identity or guilt. The system cannot know what police have already checked. The monthly search is independent. It never infers a link between a point and an appeal.

## A deliberately narrow test of retrieval

In three sources the police described a possible connection between incidents. We prepared seven short paraphrases of the public property and method details. We removed the query entry each time and looked for a second entry from that source among 43 other burglary entries. Each ranker sees only the paraphrased query and candidate tag arrays. It cannot see dates, places, URLs, force, reference, order, names, common article wording, or the target labels. There are **three independent source groups at most**, and some observations within a group repeat nearly the same facts.

The [fixed harness](../pipeline/appeals_benchmark.cjs) compares literal BM25 with BM25 over approved semantic equivalents. Both use k1 = 1.2 and b = 0.75. Entries with zero score receive no credit. Where ties cross the cut-off, credit averages over uniform tie orders. This test isolates the vocabulary. The visitor search additionally applies the specific area, date, self-report and coverage rules above.

| Result among seven queries | First result | First three | First five |
|---|---:|---:|---:|
| Literal wording | 3 | 5 | 5 |
| Local concepts | 5 | 5 | 5 |

Both methods failed on both [Cinderford](https://www.gloucestershire.police.uk/news/gloucestershire/2026/may/appeal-for-witnesses-to-two-linked-burglaries-in-the-forest-of-dean/) queries. The reported entry methods differed. The gain in first position came from [East Lothian](https://www.scotland.police.uk/what-s-happening/news/2026/april/appeal-for-information-following-break-ins-in-east-lothian/), while both methods succeeded in Aberdeen. There is no observed top-three advantage. See the [full results](../site/data/appeals-benchmark.json).

This is an exploratory retrospective test using the same published articles to select groups and describe the events. The test has no independent prospective ground truth, and the vocabulary was written with access to this sample. The police’s stated belief can be wrong. Other pairs are unlabelled. These results cannot estimate precision, criminal linkage or investigation outcomes. An independent evaluation would freeze the retrieval rules and use separately published descriptions predating later force statements, keeping later edits and duplicate publications out of the candidate pool.

## Source review and removals

Run commands at the repository root with the project’s Python requirements and Node. Only discovery and probing contact official sources.

```sh
python pipeline/appeals.py --discover
python pipeline/appeals.py --stage
python pipeline/appeals.py --probe
```

Discovery currently checks the public first pages of [PSNI](https://www.psni.police.uk/latest-news), [Police Scotland](https://www.scotland.police.uk/what-s-happening/news/) and [Avon and Somerset](https://www.avonandsomerset.police.uk/news/category/appeals/). The discovery command prints unseen property-related URLs for local review. The staging command merges them into `build/appeals/reading-list.txt`, ignored by Git and outside the website. It excludes published URLs, external hosts and query strings, and keeps previous candidates if a feed is unavailable. Only URL lines are retained. No articles, people, photographs or metadata are auto-published. A listing can omit relevant pages. The other forces currently need manual discovery.

The probe uses allowlisted article URLs and reports reference checks by entry ID. It returns nonzero when pages need attention. Some force websites block scripted reads. On the initial run, 18 pages returned the reference and 25 required manual inspection. Official source text was checked separately for each entry. A failed probe does not prove withdrawal. A successful string check cannot confirm present case status or renew the expiry. If a page is withdrawn or unsafe to quote, remove all entries for the source promptly, rebuild, deploy and check the public file.

A maintainer reviewing a source should check terms, minimise detail, use the force’s wording for the reference, and compare each fact with the current article. Avoid creating an entry from a publication or report date alone, or inferring what was stolen. Never import names, photos, personal quotations, addresses, registration numbers, distinctive personal allegations, or private submissions. Keep reviewed changes in the same schema as the register in a local JSON array under `build/appeals/`. Preserve existing entry IDs on correction and never reuse them. Recheck all rows from the same article together.

```sh
python pipeline/appeals.py --merge-reviewed build/appeals/reviewed.json
```

For removal, `python pipeline/appeals.py --withdraw ENTRY_ID` removes the complete source associated with that ID. Use `python pipeline/appeals.py --prune` to drop expired entries from the snapshot. Search withholds expired entries regardless of pruning. After an edit, regenerate the masked test file with `node pipeline/appeals_benchmark.cjs --write` and review the updated denominator and any eliminated groups. Run the release checks below before publication.

```sh
python pipeline/appeals.py --check
python -m unittest discover -s pipeline -p test_appeals.py
node pipeline/appeals_benchmark.cjs --check
node --test site/test/appeals.test.mjs
```

The register is an independently compiled factual index. The source pages and their original material belong to the respective publishers.
