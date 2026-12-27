# Find public reports like yours

[Open the comparison](https://uk-crime-observatory.laurence-avent.workers.dev/find/) · [Matching](MATCHING7.md) · [Checking and withdrawing appeals](REVIEW7.md) · [UK coverage](NATIONS.md) · [Benchmark results](RESEARCH6.md)

## A search the visitor controls

Choose a force, category, date or range, and the number of days on either side. The day of discovery can differ from when a crime happened. Use the full uncertain interval. A description is optional. Confirm the suggested concepts that accurately describe what happened, or choose them manually. Exclude personal information. The tool ignores unconfirmed words and never compares the description with an anonymous monthly record.

The first screen retrieves the checked public appeals and a coverage register from the site's own origin. The optional regional download requests a whole force over HTTPS. The server can see that request and normal connection metadata. Browser code checks its digest, decompresses it and filters locally. No postcode service, external map tiles, analytics, model or search endpoint receives a query on this page. Visiting an official appeal opens the publishing force's website. The separate interactive map uses external services for its live street lookup and labels that behaviour.

The search shows the overlapping tags, missing details and additional facts. It groups equally ranked entries at the cut-off. Review the source, distinguish publication from occurrence, and select only appropriate entries for an editable note. A force reference may represent one event, several or a named operation. Never use a public comparison to identify a person. The app has no case-management access or submission function. Use the [official police contact route](https://www.police.uk/pu/contact-us/) to report a crime or provide an update.

## Monthly context

The October 2026 [Police.uk archive](https://data.police.uk/data/archive/) supplied 1,010,939 mapped rows for May through October across 43 providers with at least one usable file. Seven published categories cover burglary, vehicle crime, bicycle theft, shoplifting, theft from the person, other theft, and criminal damage and arson. Providers may have missing months. There is no Police Scotland street file here.

Each download contains arrays of month, harmonised district label or “Area unspecified”, category, approximate location label and source CSV data-row numbers. Rows missing coordinates or place text remain in the omitted counts in [the source register](../site/data/context/index.json). Counts describe published rows. The same street name can refer to multiple places and the same incident may occur in multiple public sources. No addresses, coordinates, narrative text, outcome histories, victim information or police identifiers are added. A data-row number starts at one after the header and is useful only with the exact archive version, provider and month. It cannot be quoted as a police reference.

The monthly search expands the day window to every month it touches. It withholds all months that overlap the user's own interval, then groups by month and published label within the chosen district and category. The optional street filter matches a substring. The smallest absolute month gap appears first. All groups at a given gap tie. The monthly section makes no adjustment for underlying venue traffic. It cannot establish a crime series. This is separate from the [synthetic distance experiments](RESEARCH6.md).

## Rechecking

The page saves nothing about the search by default. “Save filters locally” stores the selected force, offence, dates, published appeal place, approved tags, window, result IDs and source versions in local storage. Reopening the page reruns the appeal search against the current published index and reports additions and disappearances. If a saved filter is no longer offered the page stops. The saved search is discarded on the next visit after 30 days or via Clear all or Forget. The calendar download creates six monthly reminders containing only a generic title and site link. No background process reads a person's saved search.

The scheduled Worker checks eligible public feeds independently of visitors. Its private queue retains routing hashes and status, never visitor input. The comparison fetches the entire active index again before exporting a note. If it changes or cannot be checked, the export pauses. See the [collection policy](INTAKE7.md) and [operator guide](REVIEW7.md).

For a new monthly release, run `python pipeline/public_context.py --refresh YYYY-MM` at the project root. This reads only the required members of the public archive via bounded byte ranges. The source ETag, row counts and paths are checked. Review changes to any overlapping monthly totals against the existing coverage panel before replacing a snapshot. `python pipeline/public_context.py` verifies provider file integrity, coverage, category and source position consistency without network access. The release process requires a reviewed refresh before a new month appears here.

## How chart answers work

[The map](https://uk-crime-observatory.laurence-avent.workers.dev/#map) and [outcomes explorer](https://uk-crime-observatory.laurence-avent.workers.dev/#outcomes) retrieve the exact current force, period, category or code, outcome counts and appropriate comparison from the same data as the chart. Opening **Explain this view** offers denominator, annual change, benchmark and uncertainty questions. The local question router selects a supported topic. Unsupported questions receive a scope message. Changing the selection replaces all answers and text input. The model comparison and the unadjusted national total use different eligibility rules. Read the [methods](STATISTICAL_METHODOLOGY.md) before interpreting a flag.

The [routing experiment](../pipeline/evaluate_reading.mjs) compares local intent selection against 12 fixed examples. `node pipeline/evaluate_reading.mjs` uses no network. An optional `--workers-ai` mode uses an authorised Cloudflare account and API token to evaluate a single fixed batch through [Mistral Small 3.1](https://developers.cloudflare.com/workers-ai/models/mistral-small-3.1-24b-instruct/), capped at 140 output tokens and one attempt per UTC day per checkout. It validates the topic list and saves aggregate evaluation results under ignored build output. It cannot ingest live questions or publish prose. This command can consume billable Workers AI usage and is disabled in CI and production. A wider trial would need to establish improved reader comprehension and answer accuracy before any change to the local default.

## Verification

`node --test site/test/*.test.mjs` covers all 33,712 raw outcome cells across four source periods, including one historical period outside the default controls. It also tests date boundaries, small denominators, missing files, topic handling and exact reference exclusion. After deployment, run `node pipeline/browser_release.cjs https://uk-crime-observatory.laurence-avent.workers.dev/` with Playwright and Chrome. The December release test uses a reviewed appeal available until 25 January 2027. Update that example after the next reviewed refresh.
