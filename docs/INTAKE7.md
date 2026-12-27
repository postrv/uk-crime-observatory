# Public appeal discovery and editorial review

[Live source register](https://uk-crime-observatory.laurence-avent.workers.dev/sources/) · [Aggregate API](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeal-sources) · [Reviewed catalogue](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals)

The [source registry](../site/data/appeal-sources.json) covers the [45 territorial and three special police forces](https://www.police.uk/pu/find-a-police-force/). A force can have previously reviewed items even when current automated discovery is unavailable. A quiet feed, a failed check, a pending decision and an area with no published comparison have different meanings. These statistics cannot measure the incidence of crime.

## Scope on 27 December 2026

The one-time HTML status in the registry describes a listing check from one environment. It says nothing about ongoing feed health. Only three explicitly offered feeds enter the scheduled internal reader.

| Publisher | Scope and reason |
|---|---|
| [West Yorkshire Police](https://www.westyorkshire.police.uk/rss-feeds) | Dedicated appeal RSS. [Terms](https://www.westyorkshire.police.uk/legal-disclaimer) restrict downloaded material to personal or internal use. The news HTML check declined automated access. Only the separately advertised RSS feed is used. |
| [Cumbria Constabulary](https://www.news.cumbria.police.uk/news) | The newsroom offers general RSS. Internal screening of feed links only. [Terms](https://www.cumbria.police.uk/hyg/terms-conditions/) allow links and restrict copying. |
| [Civil Nuclear Constabulary](https://www.gov.uk/search/news-and-communications.atom?organisations%5B%5D=civil-nuclear-constabulary) | General government communications in Atom format. Most GOV.UK material is covered by the [Open Government Licence](https://www.gov.uk/help/terms-conditions). Check exceptions before using any source. |

The reader never fetches the articles, stores text or pictures from the feed, republishes a title, or automatically approves a record. Source links, interpretation and permission to quote individual facts require separate checks. Official source materials retain their respective rights. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) where applicable.

All other publishers remain manual. The code includes bounded HTML adapters for [Scotland's archive](https://www.scotland.police.uk/what-s-happening/news/) and [PSNI's paginated list](https://www.psni.police.uk/latest-news), tested on synthetic material. The first covers this month and the previous one. The second covers two pages. Neither executes while permission is unconfirmed. [PSNI's terms](https://www.psni.police.uk/terms-conditions) distinguish personal use from direct linking. Its [robots file](https://www.psni.police.uk/robots.txt) specified 60 seconds between checks on the audit date. [Avon and Somerset](https://www.avonandsomerset.police.uk/help/terms-and-conditions/) and [Gloucestershire](https://www.gloucestershire.police.uk/hyg/terms-conditions/) have specific retrieval restrictions. Do not add their material to the live system while a review is pending.

## Scheduling and failures

[The scheduled Worker](../infra/worker/src/index.js) checks for expiry and due work every five minutes. Each enabled source targets six hours between checks. No browser action invokes discovery. Apply [intake.sql](../infra/intake.sql) before [appeals.sql](../infra/appeals.sql) to a new D1 database. Both migrations are additive and repeatable. The release uses [D1 batches](https://developers.cloudflare.com/d1/worker-api/d1-database/#batch) to commit candidates, validators, dates and checkpoints together. No paid model or external queue is needed.

1. Acquire a per-host lease in D1. Consult robots instructions on each due check before reading the allowed listing. Apply the configured minimum delay and stricter applicable published delays. Reject redirection, unexpected content, oversize bodies, unsafe XML declarations and foreign article hosts. Do not send credentials. The limits are 512,000 bytes of robots instructions and 2 MiB per listing.
2. Use response validators on single-page checks. The first six hours of each UTC day use unconditional checks for reconciliation. The URL key is a SHA-256 digest of the canonical article URL with query and fragment removed. An article can move between pages or have a changing title. Dedupe by URL across the checked pages. A maximum of ten recent URL hashes track overlap. Missing overlap raises a persistent gap warning. It cannot prove that an appeal was missed.
3. Look for English and Welsh property terms in headings and suppress high-risk topics. Include withdrawal indicators and one deterministic sample of otherwise eligible off-keyword records per changed check when available. The sample varies with date and feed order. It helps spot missed wording but does not constitute a random survey of all local publications. Restrict dated screening to the previous 30 days. Undated records need review. Recheck accepted candidates if their listing text changes, even when an edited heading falls outside the screen.
4. Store only the routing hash, a change fingerprint, force, queue reason, dates and review decision for each candidate. Never log source titles, names, article links, raw feeds or user queries. A source edit or possible withdrawal associated with an active candidate puts the matching publication on hold. A source vanishing from a rolling feed is inconclusive. Changes confined to article text, updates with a different URL, or corrections on manually covered forces still require human review.
5. Purge candidates after 60 days without a new observation and aggregate check rows after 90 days. A successful empty shortlist still advances the check. Failed parses and failed transactions cannot advance the last successful checkpoint.

| State | Operator response |
|---|---|
| `manual` or `pending` | Review the official route or await a first scheduled result. |
| `ok` or `unchanged` | Check queue age. `items` counts unique recognised links on the last valid listing. A 304 retains that count. |
| `unavailable` | Transport, rate limit or upstream failure. The service backs off to a maximum of 96 hours and respects a longer Retry-After. |
| `blocked` or `review` | Automatic attempts stop for this source. Review permissions, markup and limits. Once resolved, reset that source's state to `unavailable` and `next_due` to zero in the operator database. |
| `gap` | Compare a permitted independent archive against the missing interval and record what remains unknown. Only a reviewer can clear `gap_since` after reconciliation. |
| `stale` | No recent successful result after two ordinary polling intervals. Check the cron and D1 availability. |

Public responses expose aggregate counts and timestamps, never the private candidate list. In particular, queue counts include audit samples and possible withdrawals. They cannot be used as counts of new property appeals.

## Review procedure

Use a restricted database session to read pending routing keys. Prioritise withdrawals, then the oldest items. No personal case information is needed to run these checks.

```sql
SELECT slug, key, kind, published, first_seen, last_seen
FROM intake_candidates
WHERE decision='pending'
ORDER BY kind='withdrawal' DESC, first_seen;
```

The [offline helper](../infra/worker/src/intake-resolve.js) accepts an authorised local copy or stream of the same publisher feed on standard input. It makes no network request. With no key, it prints only keys. Supplying a key prints just the matching link locally. Keep this out of public build logs, issue trackers and Git. Never circumvent a restriction to recover a link. If the entry has disappeared, mark it unverified until checked independently.

```sh
node infra/worker/src/intake-resolve.js west-yorkshire "$KEY" < "$PRIVATE_FEED"
```

Check the original source, current status, reuse terms, reference type, occurrence interval and each recorded fact before considering approval. Distinguish a publication date from an event date or last edit. A police bulletin may describe several incidents or use a shared reference. Keep the entire bulletin together. Use the [review utility](../pipeline/appeal_review.py) to prepare an approved page, dismiss unsuitable entries or withhold every affected source key. Approval requires an explicit review and a dated replacement document. You can suppress an existing page immediately while investigating an uncertainty.

The release's supported evidence is **source availability and review status**. To measure capture independently, sample a weekday and a weekend per route each week, enumerate eligible sources separately, and keep missed, inaccessible and unassessed periods separate. Compare the time of first observation with a reliable publication time only. Reconcile a sample of dismissed material against the original page. Report the number of independent force-days assessed and the fraction of eligible pages found in 24 and 72 hours. Track review time separately.

## Local verification

Run `node --test infra/worker/test/intake.mjs` from the project root with Node 24 or later. The suite uses synthetic data and a disposable SQLite database. It tests the two migrations, host contention, robots, XML and HTML, Welsh vocabulary, title changes, holds, denial handling, retries, stale checks, gaps, retention and transaction failures. No real publisher is contacted by these tests.
