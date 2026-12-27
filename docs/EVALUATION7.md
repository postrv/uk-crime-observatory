# Testing the public appeal search

[Open the interactive evaluation](https://uk-crime-observatory.laurence-avent.workers.dev/evidence/) · [Aggregate results](../site/data/evaluation7.json) · [Search code](../site/appeals.js)

The aim is to help someone choose distinct public bulletins worth checking with an investigating officer. None of these tests identifies people, estimates common offending or measures investigation outcomes.

## Decisions for v0.7.0

- Keep a one-day caution period by default. In the frozen collection, a one-day shift forward brought back the query entry among the main suggestions 33 times out of 53 with v0.6 and zero times with v0.7. The new exclusion catches these duplicates by design. Searches with a result from a different page also fell, from 23 to 19 in this test. The date-check section keeps possible duplicates separate.
- Leave precise place matching and stricter detail requirements optional. In the two-detail simulation, top-three recovery was 74.6% under v0.6, 74.2% for v0.7 searching the whole force and 76.6% for v0.7 preferring the same town. With companions always in another town, the preference reduced recovery to 72.1%. The evidence does not support a general accuracy gain.
- Even without a companion, the default search suggested a result in 255 of 256 artificial trials. Requiring agreement across two kinds of detail cut that count to 111. The stricter option also cut two-detail recovery to 50.8% with the town preference, and cannot recover anything from one detail alone.
- Keep the [seven paraphrases](APPEALS.md) as a vocabulary demonstration. Every target came from the query's own bulletin. All seven would be held by date or shared-reference safeguards. There are no independently labelled investigations in this release. A blank real-world recovery estimate is intentional.

### Reproduce

Run these offline commands in the repository root with Node 24 or newer.

```sh
node pipeline/evaluation7.cjs --check
node --test pipeline/test_evaluation7.cjs
node pipeline/appeals_benchmark.cjs --check
```

The [evaluation generator](../pipeline/evaluation7.cjs) reads the fixed historical register in the checkout. It compares the [archived v0.6 engine](../pipeline/legacy7.cjs) with the current one. The benchmark snapshot is separate from the changing active index. Only aggregate results, the registry digest and the planned audit calendar are written to the site. Use `--write` only after reviewing the changed inputs and methods.

### Three different denominators

1. Each reviewed entry in the snapshot supplies its occurrence window, category, force and all confirmed details. The complete snapshot remains in the search, including possible self-reports. The date sensitivity run moves both ends of the window by −7, −1, 0, +1 or +7 days, omitting queries ending after the snapshot. Changes in eligible counts include both margin and grouping changes. Eligibility precedes the shared-detail requirement. “Different source page” includes any distinct page returned, regardless of relevance. Observations from the same article are dependent.
2. The synthetic experiment has 256 draws per scenario and a known target when one was planted. It measures the proportion of **all** trials recovering that target in one or three page openings. A separate measure counts searches with no suggestions. Effort is the lesser of three and the positive-scoring page count. The absent scenario has no recovery denominator. A coincidental overlap with a background page there is a distraction by construction.
3. The prospective protocol separately reports unjudged queries, externally supported queries and the subset where an eligible companion survived the published search gates. Missing targets count as misses on the all-judged denominator. Never score the absence of a later bulletin as a negative.

### Fictional trial design

For each draw an independent seed derived from 70351 and the trial number generates 24 background bulletins with one property item, one entry detail, a setting, a town drawn from six choices and a date 2–90 days before the query. The candidate window is 90 days. Common items and forced entry have deliberately higher sampling weight. A planted companion is 2–42 days earlier. It copies the item with probability 0.75, the entry detail with 0.60 and the town with 0.50. Otherwise details are drawn again and may match by chance. The alternative town is always different. These are assumptions for testing and do not represent estimated crime behaviour.

Trials reuse the same draws across scenarios. The “property only” scenario omits entry information from the query. “Cash only” also changes the linked item when copied. “Another town” always chooses an alternative. “No companion” removes the target altogether. Every method receives the same distinct, in-scope, date-eligible pool with the target position shuffled. This isolates ranking and abstention from publication gaps. Duplicate handling instead uses the full historical search above.

The comparators are shortest incident gap, exact coarse town then gap, binary controlled-tag BM25 (k1 = 1.2, b = 0.75), the former whole-force engine, the current whole-force engine, the current engine with an optional town preference, and the latter with the stricter filter. The BM25 score uses the candidate pool's tag frequencies, per-document length and mean length. IDF equals `ln((N + 1) / (df + 0.5))`. The two whole-force engines receive no place preference. The simulation supplies already-confirmed terms and does not test the quality of free-text suggestions.

Uniform ordering within a boundary tie gives exact expected credit for at least one recovered target. The paired difference compares each current option to the former whole-force search. It uses 2,000 resamples of entire trial pairs with replacement and the 2.5th and 97.5th empirical percentiles. The interval describes simulated variability conditional on this generator. It excludes uncertainty about the data-generating assumptions. Do not pool overlapping scenarios or infer performance on real cases.

## Prospective public linkage protocol

Use only permitted, reviewed public material. Do not use visitor accounts, personal descriptions, names, exact addresses or police records. Keep study files in a restricted, ignored local directory, separate from deployed assets. The [local evaluator](../pipeline/prospective7.cjs) accepts structured study codes and approved tags only. The synthetic demonstration below can be run from a fresh directory.

```sh
mkdir -p build/evaluation7
umask 077
node pipeline/prospective7.cjs example > build/evaluation7/example.json
node - <<'NODE'
const fs=require('node:fs')
const fixture=require('./build/evaluation7/example.json')
for (const k of ['plan','labels']) fs.writeFileSync('build/evaluation7/'+k+'.json',JSON.stringify(fixture[k]))
NODE
node pipeline/prospective7.cjs freeze build/evaluation7/plan.json build/evaluation7/frozen.json
```

Keep the printed digest in an independently dated log before inspecting future linkage information. The command refuses to overwrite a frozen file. Use the same checkout when scoring. Replace `DIGEST` below with that logged value.

```sh
node pipeline/prospective7.cjs score build/evaluation7/frozen.json DIGEST build/evaluation7/labels.json
node pipeline/prospective7.cjs packet build/evaluation7/frozen.json > build/evaluation7/review.json
node pipeline/prospective7.cjs agree build/evaluation7/frozen.json DIGEST build/evaluation7/left.json build/evaluation7/right.json
```

### Freeze before the outcome

- Predeclare the trial start, inclusion criteria, holdout force periods, query sampling plan, follow-up deadline, margin, three-opening budget and release criteria. Include weak descriptions and empty pools. Freeze each batch before learning outcomes. Include development families and investigation codes in the training exclusions. The checked code hash also freezes vocabulary and ranking. The digest cannot establish when facts were known. Keep source-version evidence and an independent timestamp.
- Follow the example's exact JSON fields. Study identifiers use a capital letter followed by 4–10 digits. Use independent local surrogates for each family, reference, investigation, place and query. Never use a real reference. Map all editions, syndicated copies and translations onto one family. Group shared references before analysis. Where facts cannot be assigned to one incident, abstain and log the exclusion.
- Each episode has one anchor and the complete independently captured candidate history in its force and category. Use UTC calendar dates. Record the original publication day, first observation of each version, review date and expiry separately. Do not substitute incident dates for missing publication dates. Exclude ambiguous same-day changes or record their final state only. The latest observed version supersedes the older one, even when the update has no approval. Withdrawn and unreviewed editions contain no fact payload.
- The scorer sees only coded place equality, confirmed terms, dates and synthetic placeholders for identity. The evaluator excludes the anchor family and its reference, uses a one-day margin and a 90-day window, and compares methods on the same surviving single-incident pages. A joint article cannot create multiple trial targets. Withhold an investigation from training across all days, forces, copies and edits.
- Later, let a separate reviewer assign an explicit police-stated possible association to the earlier publications. Require the separate statement to postdate the frozen query and both linked publication dates. Only candidate publications already available by the query day count towards availability. Supply the later statement's code and dates, never its language. Validate that each direction is chronologically meaningful. Reverse directions require separately frozen queries. The score reports available, captured, approved and eligible stages. It rejects contradictory dates, split family codes, future versions, development overlap and reused statements as targets. These checks depend on correct source coding.
- The empirical range resamples entire investigation-level mean differences when there are at least ten groups. With fewer groups the range stays blank. This threshold avoids displaying a near-degenerate interval for very small samples. It does not confer statistical power. The leave-one-force-out summary instead uses the query-weighted difference. Keep temporal cohorts separate. Later police statements are a selected and fallible label source.

### Independent usefulness review

Give two reviewers separate copies of the packet. Each query contributes the union of the first three positive-scoring pages per method, including all tied pages at the threshold, and one uniformly selected remaining eligible page where possible. The packet omits method, rank, original reference and source identity. The additional page checks for overlooked candidates and does not count towards the three-opening score.

Use the same checklist for both reviewers. Are the shared details specific enough to justify opening the source? Does the time and coarse place support checking it? Could it be the same incident? Mark `useful` and `possibleDuplicate` as booleans and record positive `seconds`. A duplicate receives no useful credit. The command checks packet integrity, reports disagreement and withholds comparative scores until all conflicts are reconciled. Preserve the original responses and document adjudication separately. The reported mean useful openings and possible duplicates per query integrate over boundary ties.

## Independent source checks

[Review tools](../pipeline/review7.cjs) use the source register's enabled routes by default. The release schedule starts Monday 28 December 2026. A deterministic draw assigns one weekday and one weekend day per force for each of four weeks. This is an audit design. Completed reviews require independent observation.

```sh
node pipeline/review7.cjs plan > build/evaluation7/discovery.json
node pipeline/review7.cjs discovery build/evaluation7/discovery.json
node pipeline/review7.cjs form X0001 X0002 > build/evaluation7/facts.json
node pipeline/review7.cjs facts build/evaluation7/facts-left.json build/evaluation7/facts-right.json
```

For a new cohort, append the same Monday and list of enabled slugs to both `plan` and `discovery`. Independently enumerate eligible publications on the selected day, including titles rejected by the automated filter. After 72 hours fill each observed day with the eligible count, captures within 24 and 72 hours of publication, duplicate and stale counts, and reviewer minutes. Use zero on observed quiet days. For pending or unobservable days leave the numeric fields null. Coverage uses the sum of eligible publications on observed days and stays blank when that sum is zero. Report observed and unobservable days alongside any proportion.

For fact review, stratify the sample by publisher, language, outcome and parser version. Include corrections, multiple references, grouped incidents, omitted and absent references, and removals. Two reviewers independently verify the exact force, typed verbatim reference, incident assignment, date range, place and approved concepts at the source. Mark flags true or false, using false for absent attribution fields, and record elapsed seconds. A returned reference is correct only if all four attribution checks hold and a reference actually exists. Compare omissions among cases with published references separately. Disagreement blocks precision reporting. The error flag also blocks unsupported claims or wrong attributions. A clean result never authorises automatic publication. Human approval remains mandatory.
