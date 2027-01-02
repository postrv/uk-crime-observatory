# Running the observatory below £100 per month

## Launch configuration

The launch adds no recurring subscriptions. It uses a workers.dev address and existing accounts. The expected incremental infrastructure spend is **£0 per month while traffic fits the included allowances**. This excludes work by maintainers, the cost of any existing account plans, legal review and integration with partner systems. It is a planning estimate. No account-wide monetary limit was set. The budget check validates the arithmetic of scenarios and cannot read the bill.

| Component | Live design | When unavailable |
|---|---|---|
| Browser | Static HTML, JavaScript and versioned JSON bundles, loaded as each workspace opens. The explorer filters and recalculates in the browser. | Download the reviewed CSV or Parquet release from the repository. |
| Cloudflare Worker | Dynamic API under /v1/. Source health checks run every six hours. A five-minute job expires appeal reviews and checks any of the three enabled feeds that are due, about every six hours each. `/data/appeals.json` is served by the Worker. Other asset requests go directly to the static service. | The reviewed explorer and request drafts remain static. Treat the shared reservation status as unknown. The finder offers only its example and monthly context. |
| Cloudflare D1 | Dedicated database for reservation coordination, rate limits, source status, the reviewed appeal register and the private intake queue | A failed write must never count as a successful reservation. No older appeal list is substituted. |
| GitHub Actions | Standard public Linux runners for offline builds, browser checks and daily, weekly and monthly public-source checks | Inspect the last successful snapshot date, retain it and show failure separately. |
| Data processing | Python and DuckDB. Reviewed releases live in Git. | The statistical vintage stays pinned until the next release passes review. |

No R2 bucket, VPS, commercial OCR or language model, marketing email service, subscription upgrade, paid domain, external database or evidence-upload service is provisioned. Their estimates in the budget explorer are scenarios only. The £19.84 and £76.84 examples are separate operating choices. Reprice the optional components, tax and exchange rates before making a purchase.

## Limits and operations

Consult [Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/), [Workers limits](https://developers.cloudflare.com/workers/platform/limits/), [D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/) and [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions). The free Worker allowance is 100,000 dynamic requests per day with 10 ms CPU per invocation. Static asset requests are free. D1 Free includes 5 million rows read and 100,000 written per day. These are shared account allowances. Free service can refuse work when exhausted. Paid accounts can incur usage charges. Cost on a paid account depends on actual use.

1. Check the account's Workers and D1 usage and outstanding charges regularly. Compare dynamic requests with page visits. Investigate unexpected traffic, database scans, or repeated job failures.
2. Keep freezes and route changes scoped to this project. If usage becomes unaffordable, disable the shared API and its scheduled jobs, leaving the downloadable static release online. Never disable another project's services.
3. Review any paid integration separately. Estimate tax, exchange rates, total usage, egress and failure modes before enabling it. A per-request CPU setting cannot cap total monthly spend.
4. Back up reviewable inputs via public source control. Keep D1 snapshots private. Rolling a Worker back does not undo database changes. Test migrations locally and retain the previous compatible Worker version.

## Map and local analysis

The national map uses bundled ONS boundaries, local JavaScript and static data. The browser filters groups, individual codes, force areas and reporting windows. The app includes three model windows and the downloads include four annual windows plus nine quarters. The Worker serves the taxonomy, codes, forces, boundaries and outcome API from reviewed assets.

Local search contacts Police.uk, Postcodes.io and OpenStreetMap directly. These providers have their own limits. Keep OpenStreetMap attribution and origin referral, respect caching and avoid preloading or mass tile retrieval. Review the [tile policy](https://operations.osmfoundation.org/policies/tiles/) when traffic grows. A local service outage should leave the national explorer usable. The reviewed example data remain available when the live crime feed fails.

## Historical panels, causal evaluation and validation

The v0.3.0 additions add **£0 per month** in incremental running cost and require zero D1 writes or additional Worker subrequests:

- **Static-asset endpoints:** `GET /v1/interventions`, `GET /v1/historical` and `GET /v1/validation` read precomputed JSON summaries from Cloudflare Workers Static Assets with ETag caching. The site displays synthetic control and staggered event study fits computed in advance by `stats/causal_intervention_engine.py`. The JavaScript implementation in `site/synthetic_control.js` is used offline by `stats/compare_areas.cjs`. The browser calculates investigative-value curves (`site/investigative_value.js`) and the simpler local event comparisons (`site/event_study.js`).
- **Per-file 25 MiB static limit:** National historical panels (`pfa_quarterly_2012_2026`, `knife_quarterly_2009_2026`, `police_uk_monthly_2017_2026`, `intervention_scorecards`) publish as both CSV and ZSTD Parquet in `site/downloads/`. The two largest district panels (`csp_quarterly_2015_2026` at 25.1 MB and `police_uk_district_monthly_2017_2026` at 29.6 MB as CSV) publish only as lossless ZSTD Parquet, under 1 MB each. `pipeline/release.py` verifies every file under `site/` stays strictly below 24 MiB.
- **Offline Art. 10 custody boundary:** Individual offender custody-interval analysis (`INT-OFFLINE-CUSTODY`) remains strictly excluded from public storage and runs only inside the offline Police Analyst Toolkit at £0 public cloud cost.

## Evaluation, UK trends and public appeals in v0.4–v0.8

- **Precomputed studies.** The evaluation, experiment, research and matching results are static JSON served through read-only endpoints. The seven [UK trend panels](NATIONS.md) total about 5.7 MB and load one at a time.
- **Monthly context.** The [finder](PUBLIC_REPORTS.md) downloads one compressed file per force. The 43 files total about 7.6 MB.
- **Live appeals.** Only the [reviewed register](REVIEW7.md) in D1 reaches visitors. [Intake](INTAKE7.md) stores link hashes and review state in a private queue. A person approves every publication.
- **Further checks.** GitHub Actions refreshes public aggregate counts and checks appeal coverage daily, then checks [source metadata](DISCOVERY8.md) weekly and [archive vintages](VINTAGES.md) monthly. A manual workflow [verifies a deployment](VERIFY_DEPLOYMENT.md).

## Justice statistics, force dossiers and OpenAPI in v0.9.0

The site adds six groups of justice statistics, 46 dossiers, 391 approximate places, 16 new downloads and five read endpoints. The filtered dossier endpoint reads the active D1 register. Register failures return an unavailable count and the site omits the affected appeals. The recovery kit prepares searches in the browser. The architecture introduces no scheduled tasks or database writes. Estimated incremental spend is £0 per month within existing allowances. The estimate depends on traffic and account-wide usage.

## Loading and caching in v0.10.0

- Workspaces in the explorer, including local search, load their own code and data when first opened.
- The explorer and dossiers revalidate static data by ETag, so unchanged files are not downloaded again. They always request live API data afresh. The finder still bypasses the browser cache.
- Quick search reads `search_index.json` and a force dossier reads `dossier_context.json`. Each holds only the fields that view needs.
- The Worker keeps parsed static datasets and their responses in memory for the life of each isolate, within fixed size limits. Only responses that depend solely on static data and the URL are cached.
- Unknown addresses show a 404 page.
- The [accommodation study](ACCOMMODATION_STUDY.md) is one static page reading a 23 KB file of pooled results.
- Continuous integration skips validation on the daily run and repeats statistical replays and browser checks only when relevant files change.

This release adds no scheduled jobs or D1 writes. Estimated incremental spend remains £0 per month within existing allowances.

## Publication boundary

Aggregate data, source links, code and public definitions may be published. The live application accepts reservation actions rather than personal evidence. Keep any returned files in a separate review environment and publish only checked, disclosure-controlled aggregates. Revalidate each source's terms before reuse. Never publish raw correspondence, local operator settings or billing identifiers.
