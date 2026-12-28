# Review the quality of appeal evidence

[Current projection](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals) · [Register and review decisions](REVIEW7.md) · [Offline editor tool](../pipeline/enrich8.cjs)

A public bulletin can describe several burglaries, mention an object that was used during entry, name a different item that was taken and recommend preventive measures. The comparison works best when each tag is traceable to one incident. Never assume a forced door, a stolen watch and a damaged window in the same bulletin all refer to the same home.

## Measure gaps in the current collection

From the project root run the following to read a current projection without writing it to disk.

```sh
curl --fail --silent --show-error https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals | node pipeline/enrich8.cjs --audit
```

The report separates counts of reviewed incidents and source pages. It counts each page at most once per term. A page with two separate cash thefts contributes one page and two incident mentions. Access covers routes or methods including a door, shutter or roof. Damage covers a damaged window or lock. Setting includes homes, farms, shops and other locations. Property covers remaining objects and materials. A single incident can contribute to multiple groups. These counts describe how public accounts were coded. An absent tag may mean an omission, an incomplete source, a limit of the vocabulary or an unreported fact.

The pre-release audit on 28 December 2026 compared the then-current **49 entries on 40 pages** against available police publications and the controlled vocabulary. The source check used 36 original-page views and four indexed excerpts of original force pages. Some views were cached. This check did not renew any source. Only 47 of 70 terms occurred. Thirteen entries had an access tag and four had a damage tag. Together these covered 17 entries. New reviews change the live totals.

The audit identified specific boundaries for any further corrections.

* An access route and a damaged object may be independent. A [Dorset appeal](https://news.dorset.police.uk/news-article/3657f055-e1d9-f111-9da2-6045bdd24049) mentions window damage. It does not establish entry through that window.
* The [West Moors bulletin](https://news.dorset.police.uk/news-article/1f48d414-ccd2-f111-9da2-6045bdd24049) describes different homes under one reference. It gives distinct occurrence windows for the losses of watches and a safe. Other times refer to when police received a report. Keep those dates distinct.
* A [Hampshire appeal](https://www.hampshire.police.uk/news/hampshire/news/appeals/2026/december/witness-appeal-following-burglary-in-tadley/) combines a burglary description with advice about keys and windows. General guidance cannot establish how an individual property was entered.
* A [Norfolk appeal](https://www.norfolk.police.uk/news/norfolk/news/news/2026/september/appeal-following-spixworth-burglary/) describes a rear patio door. These words can describe a single access route. Repeated descriptions of that route should not count as independent evidence.

## Prepare one redacted incident at a time

Use a permitted excerpt of a public appeal. Remove personal names, addresses, all contact details, registration numbers, unique identifiers and other sensitive material before use. Keep other incidents and unrelated preventive advice outside the input. The simple input checks cannot perform redaction. Never use a visitor’s account of a crime here. Source terms, attribution and withdrawal checks apply independently of this tool.

```sh
node pipeline/enrich8.cjs --demo
node pipeline/enrich8.cjs --approved-redacted-stdin < "$REDACTED_EXCERPT"
```

The rules produce review cues with canonical tags and original sentence offsets, measured in JavaScript UTF-16 code units with an exclusive end. Input is limited to 2,500 code units and 700 per sentence. The JSON output omits the supplied prose. Check the role of each object, distinguish an attempted entry from a completed one, exclude negated facts and confirm that a suggested access route was actually reported. A container may appear because something was stolen from it. That alone cannot establish that the container was taken. The tool can miss ambiguity, especially with compound sentences and Welsh phrases. Confirm occurrence dates and reference types separately.

An optional Apple Foundation Models pass can withhold candidates supported by the first pass. It receives eligible numbered cues and their redacted sentences. Its output can only select existing eligible identifiers. It cannot supply dates or references, approve a page or change the register. Model errors stop the draft. Use the rules alone on other systems.

```sh
mkdir -p build/appeals
swiftc -parse-as-library pipeline/assist7.swift -o build/appeals/assist7
node pipeline/enrich8.cjs --demo --model
node pipeline/enrich8.cjs --approved-redacted-stdin --model < "$REDACTED_EXCERPT"
node --test site/test/enrich8.test.mjs
```

The local editor must check every proposed term against the original and review the entire bulletin. Only the [separate approval procedure](REVIEW7.md) can change the live projection. Keep drafts and approved documents outside version control. This tool makes no network requests and has no publication path.

## Check reviewer agreement

Have two reviewers independently code the same sampled incidents before they see each other’s choices. Use one arbitrary study key per incident. Provide only sets of confirmed canonical tags. Each empty list means the reviewer confirmed no tag, while missing reviews must be tallied separately and excluded from paired analysis.

```sh
printf '%s' '[{"key":"example","left":["watches","window damage"],"right":["watches","window entry"]}]' | node pipeline/enrich8.cjs --agreement
```

The output includes exact agreement across all labels, counts of shared and one-sided positive labels per role and positive overlap. Overlap divides the count of shared positive labels by the count confirmed by either reviewer, pooled across events. It is undefined when neither reviewer has a positive label in a role. Commonly absent labels cannot artificially inflate this statistic. Report sample size and disagreement reasons alongside the estimate. Agreement alone cannot establish that reviewers were correct.
