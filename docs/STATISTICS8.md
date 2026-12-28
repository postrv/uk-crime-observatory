# What a shared detail can tell us

[Public finder](https://uk-crime-observatory.laurence-avent.workers.dev/find/) · [Browser calculation](../site/find/background.js) · [Offline evaluator](../pipeline/prospective8.cjs) · [Earlier prospective protocol](EVALUATION7.md)

The finder compares published descriptions. A small number of overlaps can reflect limited publishing, partial tagging or ordinary coincidence. A report about stolen valuables can be useful context for a different theft even if the indexed objects differ. Only explicit, matching items and methods count towards the figures below. Broader examples, records outside the selected dates and monthly location statistics are separate.

## Reading the finder

The count is the number of **appeal groups** containing at least one entry that shares a ticked item or method without a ruled-out detail. Its denominator includes every eligible group in the selected window and area, including groups with missing tags, known conflicts or no matching details. The stricter main-list count is shown separately when requested.

1. Apply the same current-version, expiry, source, offence, occurrence interval, margin and force filters as the finder. Exclude the whole connected group if any eligible version could be the visitor’s report under the date rule. The date rule cannot remove every possible duplicate.
2. Group by shared publication URL or normalised typed reference within the force and incident year. A bulletin describing a window break in one incident and a stolen watch in another cannot establish that both occurred together. The full-detail check requires one entry with both tags.
3. Settings do not qualify. Multiple entry methods provide at most one kind of evidence. The main list requires two kinds, at least one detail outside the common list and, when there are confirmed scored details, a confirmed overlap. Missing tags are unknown.
4. Count the same overlap pattern among other forces over the same category and date window. Exclude all selected forces, even for a narrower place search. Keep groups that span two comparison forces out of this reference set. Source availability and publication practices vary by force.

### A finite comparison

If the selected area has `n` eligible groups and the external set contains `K` qualifying groups among `N`, a uniform sample without replacement of the same size has probability

```text
1 − choose(N − K, n) / choose(N, n)
```

of containing at least one qualifying group. The event is any conflict-free item or method overlap, or a main-list overlap under the strict filter. This is an exact calculation for that particular collection. It does not estimate the chance that crimes are linked. It assumes equal sampling across groups, including when one publisher contributes many more pages. There is no evidence that police publications represent a random sample of all crimes.

The browser withholds the percentage unless there are at least 30 outside groups, five other forces, five qualifying groups, five nonqualifying groups and enough groups for a nonempty draw. These are transparency safeguards, with no statistical guarantee. Counts remain available on sparse searches. When every single-force omission also passes the safeguards, the finder can show how much the percentage changes across those omissions. This range measures sensitivity to publisher mix. Repeated choices of tags, places and dates mean these figures should never be presented as significance tests.

## Review an approved snapshot

Use Node 24 or newer. The optional `replay` command is read-only. Give it the public projection on standard input and the exact UTC assessment day. No raw rows, locations, URLs, tags or references appear in its output.

```sh
set -o pipefail
curl --fail --silent --show-error https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals | node pipeline/prospective8.cjs replay /dev/stdin "$(date -u +%F)"
node --test site/test/background8.test.mjs pipeline/test_prospective8.cjs
```

Each reviewed entry supplies its exact indexed details, incident interval and preferred place. The replay uses the same force, a 90-day window and a one-day caution margin. It reports how many searches could compare a distinct entry, had any overlap, met the main-list requirement, contained access information, had a publication date, supported a background percentage or returned their own source row. `meanAcrossGroups` gives each connected category group equal influence, averaging within a group before averaging across groups. This replay has no independent outcome labels. It leaves recovery blank.

In the **pre-release v0.7 check on 28 December 2026 UTC**, 49 entries from 40 groups yielded 31 searches with an eligible alternative and 19 with at least one shared detail. None met the v0.8 main-list rule or the display safeguards for a percentage. No source row returned itself. Seventeen entries had an access term and 34 had a publication date. The changing index can produce different counts. The historical 53-entry file in Git is a separate benchmark with a different eligibility history.

## A prospective evaluation without private records

The experimental policies below run **offline only**. Use a dedicated, ignored study directory with restricted permissions. Never put visitor descriptions, identifying records, links, actual police reference numbers or precise addresses in these files. Only rights-cleared, independently coded public material belongs in a real study. The supplied example is entirely fictional.

### Three disjoint periods

* **Fit** uses reviewed public groups approved before `calibrationStart`. Supply one distinct family per independently coded investigation.
* **Calibration** uses separate public groups first published on or after `calibrationStart` and approved before `study.start`. This leaves earlier editions out of the later reference period. Choose comparable calendar spans before looking at outcomes. The force and category must match those of the comparison.
* **Assessment** starts on `study.start`. Each query uses a frozen, independently enumerated candidate history as it was known by the query day. All methods share the same candidate pool. The evaluator excludes repeated query families, training overlap, future observations, unreviewed and superseded editions, withdrawals, expired material, shared references, the anchor itself and its date margin. As in [the underlying v0.7 protocol](EVALUATION7.md), code all versions, translations and syndicated copies into the same family first. Exclude unresolved multi-incident assignments and log exclusions. A digest records file integrity. External dated evidence is still needed to establish what was known at freeze time.

Use the example’s exact JSON structure. Assign study codes consisting of one capital letter and 4–10 digits. Keep a restricted mapping offline. `study` follows the v0.7 plan format. Each `background` row carries family, reference and investigation surrogates, force slug, category, publication, first observation, approval and controlled tags. Include only groups current at the relevant cutoff. Reserve `study.trainingFamilies` and `study.trainingGroups` for other excluded development material. The evaluator adds the background exclusions itself. Rebuild a study if a held-out record is subsequently found to overlap the development set. Log amendments separately.

### Policies on the same pages

| Output key | Rule |
|---|---|
| `current`, `strict` | Frozen v0.7 comparison with place preference and its optional two-kind rule |
| `reviewed`, `primary` | v0.8 search with the coded query terms confirmed, full list or main list only |
| `shrunk` | Smoothed tag rarity with one contribution per detail family |
| `dated` | Same smoothed score with date and coarse place multipliers |
| `calibrated` | Same order as dated, abstaining on a query if the reference pool is insufficient or its maximum-score tail exceeds 0.10 |

The reference frequency outside the force is `p = (1 + groups carrying term) / (2 + groups)` within the offence category in the fitting period. With `k` local occurrences in `m` local groups, the smoothed rate is `(k + 12p) / (m + 12)`. Score a shared term by the smaller of 3 and the negative natural logarithm of this rate. Halve common terms, ignore settings and sum the strongest term in each family. The dated variant multiplies by `2^(-gapDays / 45)` and by 1.3 for an equal coded place. The gap is the shortest distance between the incident intervals. These weights are predeclared experiments. They have no fitted interpretation as odds of linkage.

### Accounting for the best of many comparisons

The offline calibration holds the actual eligible candidate slots and their date/place multipliers fixed. Assign whole tag sets from separate, same-force and same-category calibration groups to those slots uniformly without replacement. This preserves co-occurrence and missing tags within the borrowed description. The calculation requires at least 30 calibration groups and at least as many groups as slots. It does not assume independent terms. It does assume donor descriptions are exchangeable between slots. Seasonal change and local differences in reporting can violate that assumption.

Let `T` be the highest observed dated score rounded to integer millionths. Sort the slot multipliers from largest to smallest. For zero-based slot `i`, let `C_i` count donors whose rounded score in that slot is **strictly below** `T`. These acceptable sets are nested, so every previously assigned acceptable donor removes exactly one option. With `N` donors the probability that at least one score reaches or exceeds `T` is

```text
1 − product over i of max(0, C_i − i) / (N − i)
```

Tests compare the calculation with exhaustive assignments, including ties. The resulting tail describes a fixed, finite donor catalogue. Even a tail of zero can simply mean that a description was absent from a small archive. The 0.10 abstention rule is an experimental threshold with no error-rate guarantee. Report the number of calibratable queries, the fraction with any overlap under a random draw, observed overlap counts and the number passing. Never use the tail as a visitor-facing confidence score.

### Freeze, review and score

Run these commands from the repository root in a new directory. The example uses a 30-day observation horizon. Set that horizon and sampling plan in advance for each real study.

```sh
umask 077
mkdir -p build
D=$(mktemp -d ./build/study8.XXXXXXXX)
node pipeline/prospective8.cjs example > "$D/example.json"
node - "$D" <<'NODE'
const fs=require("node:fs"),d=process.argv[2];
const fixture=JSON.parse(fs.readFileSync(d+"/example.json"));
for(const key of ["plan","labels"])fs.writeFileSync(d+"/"+key+".json",JSON.stringify(fixture[key]));
NODE
node pipeline/prospective8.cjs freeze "$D/plan.json" "$D/sealed.json" > "$D/receipt.json"
SEAL=$(node -p 'JSON.parse(require("fs").readFileSync(process.argv[1])).digest' "$D/receipt.json")
node pipeline/prospective8.cjs packet "$D/sealed.json" "$SEAL" > "$D/packet.json"
node pipeline/prospective8.cjs score "$D/sealed.json" "$SEAL" "$D/labels.json" 2027-03-01
```

Keep the receipt independently before learning outcomes. The freeze refuses to overwrite an earlier file. At follow-up an independent reviewer checks for explicit, later police statements associating the earlier published incidents. Supply only the coded statement, investigation and targets with dates as in the example. The scoring day must allow the whole horizon for every query. An observed statement beyond its predeclared window is ineligible. Unjudged queries remain unknown. Missing or ineligible targets count as misses in all-judged recovery. The eligible-only measure isolates ranking on available targets.

Report top-one and top-three expected recovery with equal ordering within boundary ties, mean requested page openings and abstentions. Each investigation enters its earliest query month as a whole. Paired differences to v0.7 resample investigation-level mean differences 2,000 times with replacement when there are at least ten groups. The empirical 2.5th and 97.5th percentiles describe variation in these selected labels. They exclude uncertainty about missing publications and the label process.

For usefulness review, give two independent reviewers separate copies of the masked packet. It includes the union of all top-three boundary ties across methods and one uniformly selected remaining eligible page per query when possible. The reviewer sees coded dates, place equality and controlled terms, without the source identities, methods or ranks. Fill `useful`, `possibleDuplicate` and `seconds` for each row. Use the [same checklist](EVALUATION7.md) for both reviewers.

```sh
node pipeline/prospective8.cjs agree "$D/sealed.json" "$SEAL" "$D/left.json" "$D/right.json"
```

Disagreement blocks comparative metrics. A possible duplicate receives no useful credit. The estimated useful share of all eligible pages weights the random audit row by the size of the remaining set, and each pooled page by one. Report the underlying review volume and time. With one sampled remainder per query this estimate can vary substantially. None of these public-source measures establishes that two incidents have the same offender.
