# UK Crime & Justice Open Observatory

[Public site](https://uk-crime-observatory.laurence-avent.workers.dev/) · [Documentation index](docs/README.md) · [Coverage](docs/COVERAGE.md) · [Statistical methods](docs/STATISTICAL_METHODOLOGY.md) · [Source checks](https://github.com/postrv/uk-crime-observatory/tree/public-data)

## [Version 0.10.0](https://github.com/postrv/uk-crime-observatory/releases/tag/v0.10.0)

- [Is recorded crime linked to asylum accommodation or shared housing?](https://uk-crime-observatory.laurence-avent.workers.dev/accommodation/) Across 282 areas from 2023 to 2026, changes in the number of people in asylum accommodation show no clear association with recorded crime in any of 12 tests. Areas with more shared housing record somewhat more crime, but that comparison between areas is weaker evidence. The study informs policy with pooled results only and holds no addresses. [Write-up](docs/ACCOMMODATION_STUDY.md) · [Asylum figure](figures/fig11_asylum_accommodation_and_crime.png) · [Housing figure](figures/fig12_shared_housing_and_crime.png)
- The [main page](https://uk-crime-observatory.laurence-avent.workers.dev/) loads each workspace the first time it opens, which roughly halves the uncompressed data fetched on a first visit. A workspace that fails to load offers a retry and leaves the others usable. The Back button returns to the previous tab.
- Links now keep the chosen view. Examples include [court and prison figures](https://uk-crime-observatory.laurence-avent.workers.dev/?view=courts#justice), [Northern Ireland trends](https://uk-crime-observatory.laurence-avent.workers.dev/?source=psni#nations) and [an FOI draft for one force](https://uk-crime-observatory.laurence-avent.workers.dev/?campaign=CAMP-01&authority=dorset_police#foi). Every page shares the same navigation, and force dossiers link to the same force in other tools where data exists.
- Quick search (`⌘K`, `Ctrl+K` or `/`) covers every tab and section, ranks exact offence codes first and uses a [compact index](site/data/search_index.json). It is available on the main page, force dossiers, matching tests and methods.
- Local search keeps a point picked on the map when filters change, shows Police.uk data-quality notices and names the actual recipient of an FOI draft. The outcomes table exports to CSV. The asset recovery chart now shows its largest value in full.
- The [report finder](https://uk-crime-observatory.laurence-avent.workers.dev/find/) still opens its example and monthly context when the live index is unavailable. The [recovery kit](https://uk-crime-observatory.laurence-avent.workers.dev/recover/) recognises more crime references and identifiers before a search leaves the browser.
- The API caches static data, supports `HEAD` and rejects unknown query parameters. When WhatDoTheyKnow blocks automated checks, FOI confirmation reports that it is unavailable and keeps the reservation. The [source catalogue](data/sources_catalog.json) covers the justice, UK trends and place sources now in use, and continuous integration checks that rebuilt data matches the committed files.

## [Version 0.9.0](https://github.com/postrv/uk-crime-observatory/releases/tag/v0.9.0)

- [Compare charge rates and crime severity](https://uk-crime-observatory.laurence-avent.workers.dev/#justice). Across 5,058,256 recorded offences in 42 England and Wales forces, 8.76% had a charge or summons. Weighting those offences by ONS severity gives 7.71%. Two inconsistent source rows put Humberside outside the pooled comparison. See [methods and limitations](docs/JUSTICE_OBSERVATORY.md), [the force chart](figures/fig9_harm_vs_volume_clearance.png) and [quarterly trends](figures/fig10_whole_system_justice_bottlenecks.png).
- [Browse 46 printable force dossiers](https://uk-crime-observatory.laurence-avent.workers.dev/dossier/). See police outcomes, CPS decisions, court caseloads and reviewed public appeals where available. The sources have separate populations and time periods. The grades measure data coverage. Scotland, Northern Ireland and British Transport Police have separate series.
- [Prepare a stolen property search](https://uk-crime-observatory.laurence-avent.workers.dev/recover/). Seven checklists and search builders run locally. Opening an external link shares the search terms with that provider. Town distances and schematic road labels cannot establish a route or a link between incidents.
- Use `⌘K`, `Ctrl+K` or `/` on the main page or directory to find places, offences and tools. The [OpenAPI description](https://uk-crime-observatory.laurence-avent.workers.dev/v1/openapi.json) covers 31 paths, including reservation operations.

## [Version 0.8.0](https://github.com/postrv/uk-crime-observatory/releases/tag/v0.8.0)

- [Find public reports](https://uk-crime-observatory.laurence-avent.workers.dev/find/). Confirm automatic suggestions individually and check earlier appeals up to 400 days away. Relevant regional files load automatically with opt-out. [Matching and privacy](docs/MATCHING8.md)
- [Inspect all 48 source routes](https://uk-crime-observatory.laurence-avent.workers.dev/sources/). Three existing feeds support scheduled intake. Additional public syndication remains separate pending a permissions check. [Discovery and the weekly metadata monitor](docs/DISCOVERY8.md)
- [Test extraction and ranking](https://uk-crime-observatory.laurence-avent.workers.dev/evidence/). Inspect synthetic descriptions, 8,192 simulations, background comparisons and an offline prospective evaluator. [Statistical design](docs/STATISTICS8.md) · [Source review tools](docs/ENRICH8.md)
- On 28 December 2026 the release snapshot included 54 reviewed entries on 44 pages from 15 forces. The [current register](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals) changes as checks expire or sources are corrected. Similar reports cannot establish a common offender.

## [Version 0.7.0](https://github.com/postrv/uk-crime-observatory/releases/tag/v0.7.0)

- [Compare public reports](https://uk-crime-observatory.laurence-avent.workers.dev/find/) with confirmed property and method details. Check dates, source groups, conflicting evidence and nearby forces before selecting a short note for the investigating officer. [Matching rules](docs/MATCHING7.md) · [Privacy](docs/PUBLIC_REPORTS.md)
- [Inspect all 48 force routes](https://uk-crime-observatory.laurence-avent.workers.dev/sources/). Three advertised feeds enter a private D1 review queue. Every publication requires human review. [Intake](docs/INTAKE7.md) · [Decisions and withdrawals](docs/REVIEW7.md)
- [Test the matcher](https://uk-crime-observatory.laurence-avent.workers.dev/evidence/). Explore date errors, no-companion controls, retrieval under missing detail and paired uncertainty. [Prospective protocol](docs/EVALUATION7.md)
- [Explore local UK trends](https://uk-crime-observatory.laurence-avent.workers.dev/#nations) across seven source panels with source-specific definitions and exportable series. [Coverage and quality checks](docs/NATIONS.md)
- [Test the evidence](https://uk-crime-observatory.laurence-avent.workers.dev/#research) with publication delays, isolated cases, five annual evaluation periods and correlated alerts. [Design and results](docs/RESEARCH6.md)
- Open **Explain this view** on the [map](https://uk-crime-observatory.laurence-avent.workers.dev/#map) and outcomes explorer. All chart figures come from the selected data. Questions stay in the browser.

At launch 49 entries on 40 pages across 15 forces were eligible. They expire without review. The 53-entry evaluation fixture is separate. The search cannot establish that crimes are linked. Read the publishing force’s current page before using a reference. Monthly records can share a location label and cannot establish exact dates, suspects or links. The original 2027 follow-up is still pending.

[Version 0.5.0](https://github.com/postrv/uk-crime-observatory/releases/tag/v0.5.0) adds [interactive experiments](https://uk-crime-observatory.laurence-avent.workers.dev/#experiments) on monthly review, search radius, trend detection, source revisions and analyst workload. [Study designs and limitations](docs/EXPERIMENTS.md) · [Results JSON](site/downloads/experiments.json) · [Metrics CSV](site/downloads/experiment_metrics.csv)

At the same monthly limit on report openings, a multiscale search found more simulated series in the first month but fewer by month three. Across 3,106 complete district–offence years, delaying some reporting alone triggered new trend alerts in 6.25% of comparisons. These results describe simulations on public backgrounds. They cannot establish real links or causes.

[Version 0.4.0](https://github.com/postrv/uk-crime-observatory/releases/tag/v0.4.0) adds a [case-review evaluation workspace](https://uk-crime-observatory.laurence-avent.workers.dev/#evaluation), three forward-looking district studies, a blinded offline pilot and source reconciliation downloads.

## Earlier benchmark and registered follow-up

The [seasonal benchmark](docs/SEASONAL_BENCHMARK.md) uses 51,875 reports, ten areas, nine categories and 2,080 simulated trials. It compares the same review budget across five ranking rules. In the six new areas, recurrence recovered 1,100 of 1,440 injected series with three distinct reviews. Counting reports found 1,096. The paired difference of +0.28 percentage points has a 95% area resampling interval from −1.11 to +2.22. Seasonal ranking recovered 1,053. There is no clear improvement over counting. The predominantly sparse rural series and high-volume city series behave differently. Public reports have no verified linkage labels.

The [prospective register](data/prospective_events_v4.json) fixes three district comparisons for January–December 2027. The [scoring plan](docs/PROSPECTIVE_EVENTS.md) includes neighbouring areas, negative controls, earlier dates, reporting gates, a pre-trend check and correction for multiple testing. Results are pending. An authorised analyst can run the [blinded pilot](docs/BLIND_PILOT.md) offline. No operational partner trial has taken place.

## Start with a question

- **How often do police charge or summons someone?** Select a group, force and period on the map. Inspect the numerator, denominator, other outcomes and quarterly counts. Change the measure to compare pending cases or cases closed without identifying a suspect. The share charged is a police outcome. Conviction requires court data.
- **Which specific offences are included?** Search for a Home Office code or title. The [code index](site/data/code_index.json) separates 144 codes carrying counts from 32 expired codes. In the year to June 2026, 129 had positive territorial counts. Map rates are withheld below 20 offences. Models apply to groups.
- **What happens when the comparison changes?** Compare forces under the same offence mix, using similar forces and after assigning pending investigations in opposite directions. Five of 4,415 eligible comparisons passed the June 2026 exploratory screen. Read the [worked example](docs/STATISTICAL_METHODOLOGY.md) before drawing conclusions.
- **What was reported near a place?** Local search uses approximate Police.uk coordinates, broader categories and the latest available statuses. Entering a postcode contacts Postcodes.io. Selecting a point contacts Police.uk. The local map requests OpenStreetMap tiles. Saved examples have fixed dates. Missing months are excluded. Check coverage before interpreting a zero.
- **What can the data leave unanswered?** Ten campaigns provide 375 draft routes. Follow the [FOI playbook](docs/CITIZEN_FOI_PLAYBOOK.md) to check existing disclosures and coordinate requests. A reservation lasts up to 72 hours. The service files no requests. Hosted checks of WhatDoTheyKnow can be blocked.

## Local pattern review, causal lab & retrospective validation

Choose a category in **Local search** and select **Review patterns**. The [analyst guide](docs/PATTERN_REVIEW.md) explains repeat reports, the optional 24- or 36-month history and comparisons around an independently dated event. The review brief and monthly CSV omit the centre and individual records. Full dossiers include search details.

Open **Interventions** for 48 exploratory comparisons across nine public [register entries](docs/INTERVENTION_REGISTER.md). The tenth entry is an [offline custody protocol](docs/CUSTODY_PROTOCOL_OFFLINE.md). The register and retrospective analyses were first published together. See the [policy comparisons](figures/fig7_synthetic_control_interventions.png).

The earlier [four-city simulation](docs/RETROSPECTIVE_VALIDATION.md) added synthetic series to backgrounds drawn from 37,311 Police.uk reports across four cities. It excluded the busiest 15% of locations when choosing anchors. That choice can favour recurrence ranking over the busy-location baseline. The [workload model](docs/INVESTIGATIVE_VALUE.md) uses assumed review times. The [benchmark](figures/fig8_validation_and_investigative_value.png) does not measure confirmed links or actual police time saved.

For authorised analysts, the [standalone offline kit](https://github.com/postrv/uk-crime-observatory/releases/latest/download/observatory-analyst-kit.zip) bundles [aggregate feature review](docs/REVIEW_FEATURES.md), [synthetic-control area comparisons](docs/COMPARE_AREAS.md), partner-series validation (`stats/validate_partner_series.py`) and prospective review-ledger accounting (`stats/review_ledger.py`). Preserve identifiers and operational material within approved systems.

## Scope

The reviewed [Home Office release](https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables) of 22 October 2026 covers recorded offences through June 2026. Across 43 territorial forces in England and Wales the total excluding fraud is 5,152,584. British Transport Police contributes a separate 94,066. Scotland and Northern Ireland are separate series. The 28 groups overlap. The serious-offence basket is a custom selection. The workbooks do not establish trial venue or a total of all indictable offences.

The [downloads](site/downloads/manifest.json) (`schema_version: 3`, 54 verified SHA-256 artifacts, every static asset strictly `< 24 MiB`) include the eight v0.9.0 multi-agency justice CSV/ZSTD-Parquet table pairs (force harm scorecards, whole-system quarterly panel, ONS CSS PFA, MoJ Crown Court, CPS Area quarterly, POCA 6-year asset recovery, 67-quarter FNO returns and HMPPS weekly prison capacity), plus all v0.1–v0.8 experiments, evaluation, historical 9–18 year panels and outcome tables. The March and June 2026 years overlap by nine months. The two years ending in June are disjoint. See the [outcome composition](figures/fig5_all_crime_outcome_anatomy.png), [force comparisons](figures/fig6_national_indictable_scorecard_heatmap.png), [causal interventions](figures/fig7_synthetic_control_interventions.png), [retrospective validation](figures/fig8_validation_and_investigative_value.png), [harm vs. volume](figures/fig9_harm_vs_volume_clearance.png), [justice bottlenecks](figures/fig10_whole_system_justice_bottlenecks.png) and [source catalogue](data/sources_catalog.json).

## Running the site

Use Python 3.12 and Node 24. The static preview supports the statistical explorer. The current appeals index and source status require the Worker and D1. Use local Wrangler for the API. See the [build guide](pipeline/README.md) and [architecture and budget](docs/ARCHITECTURE_AND_BUDGET.md).

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s pipeline -p 'test_*.py'
.venv/bin/python foi/wdtk_engine.py self-test
.venv/bin/python pipeline/release.py --model
node --test site/test/*.test.mjs infra/worker/test/*.mjs
.venv/bin/python pipeline/build_analyst_kit.py
.venv/bin/python audit_observatory.py
.venv/bin/python -m http.server 8787 --bind 127.0.0.1 -d site
```

The audit inspects the analyst kit, so build the kit first.

The optional browser checks use Playwright and locally installed Google Chrome. They intercept outbound requests and replay a successful and a missing feed. Run them in a second shell with the preview running.

```sh
npm install --prefix .cache/browser --no-save playwright@1.62.1
export NODE_PATH="$PWD/.cache/browser/node_modules" OBS_URL=http://127.0.0.1:8787/
node pipeline/browser-check.cjs
node pipeline/experiments-browser.cjs
node pipeline/browser_discovery8.cjs --fixture
```

These checks need the local Worker described below. Replace the port if Wrangler chose another.

```sh
for suite in browser_v10 browser_v9 browser_release browser_finder8 browser_sources browser_discovery8
do
  node "pipeline/$suite.cjs" http://127.0.0.1:8787/ || break
done
```

For the full local service, give the simulator its own disposable secret. Use separate configuration and credentials for deployment.

```sh
umask 077
test -e infra/.dev.vars || .venv/bin/python -c 'import secrets; print("CLAIM_HMAC_SALT=" + secrets.token_hex(48))' > infra/.dev.vars
wrangler d1 execute uk-crime-observatory-db --local --config infra/wrangler.toml --file infra/d1_schema.sql
for schema in infra/intake.sql infra/appeals.sql
do
  wrangler d1 execute uk-crime-observatory-db --local --config infra/wrangler.toml --file "$schema"
done
seed=$(.venv/bin/python pipeline/appeal_review.py --bootstrap)
wrangler d1 execute uk-crime-observatory-db --local --config infra/wrangler.toml --file "$seed"
wrangler dev --local --config infra/wrangler.toml --test-scheduled
```

## API and publication

| Path | Content |
| --- | --- |
| /v1/outcomes?area=dorset&offence=home_burglary | Original pilot definitions |
| /v1/outcomes?scope=all_crime&offence=shoplifting&area=cheshire | Recorded cohort, three denominators and source lineage |
| /v1/outcomes/diff | Reserved for comparisons between two releases. Returns 404 while one release exists |
| /v1/codes?q=stalking | Workbook descriptions and force counts. Use ?code=46 for an exact match |
| /v1/taxonomy · /v1/boundaries · /v1/forces | Group definitions, map and geography |
| /v1/appeals | Current reviewed appeals, source URLs, review expiry and catalogue version |
| /v1/appeal-sources | National registry, last checks, queue counts and review coverage |
| /v1/matching | Frozen search replay, synthetic controls and audit plan |
| /v1/matching/v8 · /v1/discovery | Frozen extraction and ranking tests, and the December 2026 survey of public appeal feeds |
| /v1/nations | UK series register with scopes and versioned data hashes |
| /v1/research | Publication lag, ambiguity, forecast evaluation and alert sensitivity |
| /v1/experiments | Eight aggregate studies with a release identifier and content digest |
| /v1/evaluation | Five-method benchmark, results by setting, offence, series and area, paired uncertainty |
| /v1/prospective | Registered studies, historical replays, decision rules and sensitivity checks |
| /v1/coverage-audit | Missing and partially reported months, feed disagreements and district discrepancies |
| /v1/health · /v1/gaps | Service checks and reviewed Police.uk matrix |
| /v1/foi/campaigns · /v1/foi/claims | Campaigns and reservation status |
| /v1/accountability · /v1/predictions · /v1/predictions?version=v2 | Research questions and forecasts |
| /v1/interventions · /v1/historical · /v1/validation | Verified UK intervention register, 9–18 yr historical series & retrospective validation summary |
| /v1/justice · /v1/severity · /v1/dossier | Whole-system justice econometrics, ONS harm-weighted clearance & 46 Force 360° dossiers |
| /v1/corridors · /v1/openapi.json | 391 approximate places, schematic road labels and an OpenAPI 3.1.0 description of 31 paths |

Most routes return 400 for unknown or repeated query parameters. `GET` routes also answer `HEAD` and support `ETag` revalidation. `/v1/outcomes` accepts a Police.uk identifier such as `area=west-midlands`.

The [deployment verifier](docs/VERIFY_DEPLOYMENT.md) checks released bytes, public API provenance and cache revalidation. The [offline replay commands](pipeline/README.md) also run on pushes and pull requests that change their inputs.

Cloudflare checks source health every six hours and checks appeal expiry and intake every five minutes. GitHub Actions checks source availability daily. A new official release requires review before replacing the statistics. The checked-in Wrangler config has a placeholder database ID. No hosted data, bills or application code are updated by a local preview.

Preserve the [original register](data/prospective_predictions.json) and [national register](data/prospective_predictions_v2.json). Both retain their original model inputs and wording. The archived national model is [frozen](results/all_crime_observatory_results.json). The [revised model](results/all_crime_revised.json) powers current comparisons. A hash chain verifies ordering and integrity. It cannot establish publication time. Pilot prediction 05 has conflicting calendar labels and remains on hold.

## Corrections and licence

Report reproducible errors via [GitHub](https://github.com/postrv/uk-crime-observatory/issues) with period, metric, source and expected result. Do not upload case files or correspondence. This project grew from the [Carns research project](https://github.com/postrv/carns-burglary-osint-analysis).

The [place data](data/uk_town_centroids.json) include coordinates rounded from [GeoNames](https://www.geonames.org/export/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and contain OS data © Crown copyright and database right 2026. See the source list in the file for details.

Original code uses the [MIT licence](LICENSE). Original text, letters and figures use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Other sources retain their respective terms.
