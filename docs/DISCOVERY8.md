# Public source discovery · v0.8.0

[Force directory](https://uk-crime-observatory.laurence-avent.workers.dev/sources/) · [Dated register](../site/data/discovery8.json) · [Existing live checks](INTAKE7.md) · [Offline study tool](../pipeline/discovery8.py)

## What the directory measures

The current status cards come from `/v1/appeal-sources`. They show what the comparison index contains and whether scheduled feed checks are healthy. The separate route study covers 48 UK forces. Click a group to narrow the directory, search a service name, then expand the force to reach its public listing and local information. A missing study file leaves the live directory usable.

On 27 December 2026 a single sample from the [public local police feed](https://v4-api.neighbourhoodalert.co.uk/RSS?IP=20) contained 499 distinct message IDs dated 23–27 December across 35 distribution hosts. Five titles included the string “appeal”. These are general messages. The numbers cannot establish the number of appeals, incidents, victims, active investigations or linked cases. Hostnames suggest distribution channels. A host cannot establish the issuing force or the jurisdiction of a crime. The register stores no individual message URLs, IDs, sender names or message contents.

| One group per force | Forces | Evidence and limitations |
|---|---:|---|
| Live reader | 3 | Cumbria, West Yorkshire and Civil Nuclear Constabulary. West Yorkshire also had a portal in this sample and is counted once. |
| Portal seen | 34 | An additional distribution host was observed for each of these provisional mappings. The official listing and local channel may publish different material. |
| Filter listed | 3 | The [provider guide](https://visavltd.zendesk.com/hc/en-gb/articles/115004864294-RSS-Feeds) gives examples for Northumbria, South Yorkshire and Wiltshire. None had a distinct host in this window. Recheck before relying on the examples. |
| Shared service | 2 | Cleveland and Norfolk have public information about local alerts. Verify which messages, if any, can be attributed to each force. |
| General updates | 1 | The [Ministry of Defence Police collection](https://www.gov.uk/government/collections/ministry-of-defence-police) provides general publication updates. |
| Manual only | 5 | Avon and Somerset, British Transport Police, City of London, Essex and Merseyside. Some routes are limited by publisher terms, geography or publication frequency. |

### Why the new channel is offline

The [public syndication guide](https://visavltd.zendesk.com/hc/en-gb/articles/115004864294-RSS-Feeds) identifies provider 20 as local police. The [member terms, page 3](https://v4.neighbourhoodalert.co.uk/CoreAttachments/TNC/Terms_and_conditions.pdf) restrict automation and bulk extraction. Clarify permission for the proposed frequency, temporary processing, derived indexing and retention before introducing automated checks. The application does not subscribe, poll this service, access accounts or copy message bodies into the search index. A missing story on a rolling feed cannot establish withdrawal.

A check of [Police.uk force profiles](https://data.police.uk/docs/method/force/) found two explicitly labelled RSS methods in 44 profiles. The [Derbyshire](https://data.police.uk/api/forces/derbyshire) and [Leicestershire](https://data.police.uk/api/forces/leicestershire) channels both returned HTTP 403 to an identified reader at the time of the study. Neither was enabled. The directory omits some known feeds, so this check cannot establish that a force has no RSS channel.

## Weekly public metadata check

The read-only [GitHub Action](../.github/workflows/source_metadata.yml) is scheduled for Thursdays at 04:41 UTC and can also be run manually. Its job summary compares public metadata with the 27–28 December 2026 reference. This automated change check is separate from the three live publication readers. It cannot add appeals or enable a feed.

- The [Police.uk directory](https://data.police.uk/docs/method/forces/) is compared against 44 known identifiers. Only identifiers in the checked-in register and current directory are eligible for [profile checks](https://data.police.uk/docs/method/force/). The monitor waits at least a second before each profile, below the [published limit](https://data.police.uk/docs/api-call-limits/). It compares explicitly labelled RSS addresses as strings. An added profile is counted and awaits review. New or changed addresses never become network targets.
- The [GOV.UK Content API](https://content-api.publishing.service.gov.uk/) check compares the [MDP collection](https://www.gov.uk/api/content/government/collections/ministry-of-defence-police) publication timestamp, document count and a digest of sorted document identifiers and public update timestamps. A change signals a collection update. It cannot establish that an appeal has been published.
- The job reads only these two API hosts, refuses redirects and never requests enclosed feeds or document links. The report contains counts, change flags and known force slugs. It has no publication permissions, external notifications or automatic source activation. Directory additions, removals or metadata changes produce a review summary. Missing responses or invalid data mark the run incomplete. A 401, 403, 429 or server error on a profile stops further checks in that run.
- Review drift against the official publication and terms before updating the frozen comparison strings or digest in [the monitor](../pipeline/discovery8_metadata.py). Keep earlier observations dated. The local equivalent is `python pipeline/discovery8_metadata.py`. For an offline test use `python -m unittest discover -s pipeline -p 'test_discovery8*.py'`.


## Compare permitted windows

Use only public RSS files you are authorised to process. Keep source files and non-public working material outside the repository. The examples use environment variables pointing to local files. Python 3.12 suffices. No package installation, credentials or model access is needed.

```sh
python pipeline/discovery8.py --check
python pipeline/discovery8.py --stdin < "$CURRENT_WINDOW"
python pipeline/discovery8.py --previous "$PRIOR_WINDOW" --stdin < "$CURRENT_WINDOW"
```

The tool makes no network calls and emits aggregate JSON. It accepts a bounded, UTF-8 RSS window on standard input, with a maximum of 4 MiB and 1,500 items. It rejects document type and entity declarations. It uses the 35 exact hostnames in the dated register and recognises HTTPS links with a numeric `/Alerts/A/` message path. Other hosts, unknown paths, ports and credentials stay unassigned. It never follows a link or loads media. Aggregate results have no message IDs, titles or links. IDs and title variants exist only during the run.

- **Distinct** counts recognised message IDs. Repeated links and translated or edited title variants collapse by ID. A message distributed through multiple known portals goes into `multiple_portals`. Separately issued IDs for the same incident can persist. Compare verified incident references before publication.
- **Headings** use a small English and Welsh screen. Sensitive or unusable headings are withheld. Update and withdrawal language, property and witness terms are tallied separately. The routine tests headings only and cannot certify safety or eligibility. Human review of permitted originals is essential. A single eligible page can describe multiple incidents.
- **Continuity** compares consecutive samples. Zero ID overlap between usable windows flags a possible gap. Some overlap does not establish complete capture. No recognised messages in either supplied window makes continuity unassessed. An invalid XML file fails the run. Reconcile missing intervals separately.
- **Publication days** come from usable, timezone-aware RSS dates in UTC. Missing, unparseable and conflicting dates stay unknown. A publication day is never substituted for an incident day. The tool compares changes in headings only. It cannot detect every edit to a source.

The parser has synthetic tests. The aggregate sample above was counted separately. Raw feed material was not retained for replay.

## Measure coverage against an independent sample

First fix the sample frame and the inclusion rule. This study targets the 34 forces with candidate hosts outside the three existing readers. Keep separate force-days for other routes if expanding the study. Start on a Monday. The example creates four weeks of randomly selected weekdays and weekend days using a fixed seed. The 272 rows are planned checks, not observations.

```sh
python pipeline/discovery8.py --plan 2027-01-04 > "$STUDY_CSV"
python pipeline/discovery8.py --review < "$STUDY_CSV"
```

Choose a new output path when creating a plan. Retain every planned row, including inaccessible periods. Use a separately enumerated set of eligible public property appeals from authorised publisher sources. Reviewers compiling this reference set should be unaware of which appeals were detected. Collapse repeated notices and translations of the same appeal before counting. Assign a page once to its earliest verified publication day in UTC. Track first observation independently from publication and incident time. Wait until 72 hours of follow-up are available before scoring a day. The design measures coverage of publicly eligible pages with reliable timestamps.

| Column | Entry |
|---|---|
| `slug`, `day` | Original force identifier and sampled UTC publication day. Keep a single row per force-day. |
| `status` | `planned`, `inaccessible`, `unassessed` or `assessed`. Leave all count fields empty unless assessed. An unresolved gap or incomplete denominator is unassessed. |
| `eligible` | Independently enumerated eligible pages. Enter 0 only after checking a complete day. |
| `found24`, `found72` | Eligible pages detected within 24 and 72 hours respectively. The later count includes earlier discoveries. |
| `reviewed`, `useful` | Distinct candidates independently reviewed for that day and how many passed the agreed eligibility rule. Avoid cherry-picking by reviewing the full screen output or an independently drawn probability sample. |
| `minutes` | Total review time in whole minutes. Round up if any review took place. |

The command reports pooled capture at both deadlines, reviewer yield, useful pages per hour, equal-force summaries, individual force totals and missing force-day status counts. Undefined ratios stay null. Equal-force estimates use only forces with a defined denominator for each measure. The current calculation weights the sampled days directly. Weekend days are deliberately oversampled. Generalising to a calendar week would require design weights. Stratified candidate sampling with unequal inclusion probabilities requires separate weighted analysis.

For at least eight observed force-week blocks the tool reports exploratory percentile ranges using 1,000 resamples of whole observed force-weeks with replacement. It omits intervals with fewer than 950 defined resamples. The intervals assume independent blocks. They do not correct for missed reference publications, systematic timing errors, correlated outages or repeated force-level policies. Always report raw denominators and gaps. A separate random review of rejected headings and bilingual duplicates can reveal misses hidden by the main screen.

The new routes never auto-publish. Check source availability, eligibility, dates, terms, actual incident references and supporting details before using the [review process](REVIEW7.md).

## Reproducible checks

```sh
python -m unittest pipeline/test_discovery8.py
node pipeline/browser_discovery8.cjs --fixture
node pipeline/browser_discovery8.cjs https://uk-crime-observatory.laurence-avent.workers.dev/
```

The browser checks require Playwright and Chrome. They exercise all six groups, force and local service search, the live filter, a missing route study, and widths of 1,280, 375 and 320 pixels. The fixture uses checked-in assets and intercepts requests. The production test reads only public endpoints.
