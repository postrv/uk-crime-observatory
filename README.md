# UK Crime & Justice Open Observatory

[Open the observatory](https://uk-crime-observatory.laurence-avent.workers.dev) · [Data and privacy](https://uk-crime-observatory.laurence-avent.workers.dev/about/) · [Service health](https://uk-crime-observatory.laurence-avent.workers.dev/v1/health) · [Builds](https://github.com/postrv/uk-crime-observatory/actions)

An independent civic project for comparing police outcomes, checking gaps in official publications and asking better questions about evidence. It started with the [Carns open research project](https://github.com/postrv/carns-burglary-osint-analysis). Nothing here identifies suspects or accepts crime reports. Use [official channels](https://www.police.uk/pu/contact-us/what-and-how-to-report/how-to-report/) for evidence.

## Explore a finding

Dorset recorded 598 burglaries of unconnected residential buildings in the year ending June 2026. The October release shows 552 investigations completed without a suspect, five charges or summonses and 17 pending. At the same mix of offence codes and quarters, the other 41 forces in the comparison panel had a no-suspect rate of 86.7%, compared with Dorset's 92.3%. A local audit could check discovery delays and evidence availability. These data cannot explain the cause.

[See the API result](https://uk-crime-observatory.laurence-avent.workers.dev/v1/outcomes?area=dorset&offence=outbuilding) · [Get the CSV](site/downloads/outcomes.csv) · [Read the methods](docs/STATISTICAL_METHODOLOGY.md)

## What is live

- **Outcomes.** Two overlapping annual periods, 43 territorial forces in England and Wales and seven offence selections. The public comparison holds back unreliable input where flagged. England and Wales, Scotland and Northern Ireland have separate definitions. The [source catalogue](data/sources_catalog.json) covers all four nations.
- **Data quality.** The reviewed October 2026 Police.uk snapshot is preserved. The [latest source checks](https://github.com/postrv/uk-crime-observatory/tree/public-data) have their own history. A missing upload is an unknown.
- **Freedom of information.** Six campaigns and 193 draft routes. [Check existing answers](docs/CITIZEN_FOI_PLAYBOOK.md) first. Optional 72-hour reservations coordinate drafts across devices. Keep the original title for public link verification. Only the requester's browser can initiate the handoff. The service sends no requests.
- **Research register.** Six questions and [ten dated forecasts](data/prospective_predictions.json). Their SHA-256 chain protects the recorded order. The public Git history establishes publication independently of local timestamps. A release window can include interim checks. Prediction 05 has conflicting calendar labels. Withhold scoring until an independent clarification has been logged. If the stated success and falsification thresholds leave a gap, record an inconclusive result.
- **Running costs.** Compare an existing-account deployment with two optional scenarios. The [budget](docs/ARCHITECTURE_AND_BUDGET.md) excludes labour, existing plans and external partnerships. No additional paid products are needed at launch.

## Reproduce and run locally

Use Python 3.12 and Node 24. The [build guide](pipeline/README.md) covers all checks and source refreshes. To regenerate the reviewed release and serve a static preview, run these commands from the root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python pipeline/release.py --model
node --test infra/worker/test/*.mjs
.venv/bin/python audit_observatory.py
.venv/bin/python -m http.server 8787 --bind 127.0.0.1 -d site
```

The static preview can display reviewed data without an API. Use Wrangler for full local testing. Give local simulation its own disposable secret and database. Never copy production secrets into the repository.

```sh
umask 077
test -e infra/.dev.vars || .venv/bin/python -c 'import secrets; print("CLAIM_HMAC_SALT=" + secrets.token_hex(48))' > infra/.dev.vars
wrangler d1 execute uk-crime-observatory-db --local --config infra/wrangler.toml --file infra/d1_schema.sql
wrangler dev --local --config infra/wrangler.toml --test-scheduled
```

## Public API

| Path | Meaning |
| --- | --- |
| /v1/outcomes?area=dorset&offence=home_burglary&basis=recorded&year_end=2026-06 | Counts, rates, definition and source digest. Other bases are assigned and closures. |
| /v1/health | Latest scheduled checks, including unavailable sources |
| /v1/gaps | Reviewed gap matrix with a separate update summary |
| /v1/foi/campaigns | Available campaigns |
| /v1/foi/claims | Current public reservation status. Use the web interface to manage a draft. |
| /v1/accountability | Findings, alternative explanations and proposed checks |
| /v1/predictions | Original forecast register and linked source digests |
| /downloads/manifest.json | Seven tables, each in CSV and Parquet |

## Deployment and maintenance

The main branch contains reviewed source code and a pinned release. A scheduled GitHub Actions workflow checks sources at 06:23 UTC and publishes aggregate metadata to a separate public-data branch. The Cloudflare scheduled handler checks service health at 02:31, 08:31, 14:31 and 20:31 UTC and rotates through public feeds. It also expires old slots. Neither schedule depends on a developer laptop. New official statistical releases need review and the application does not deploy unreviewed code automatically.

The checked-in Wrangler configuration has a placeholder database ID. For a separate deployment, use your own Worker name, D1 database and GitHub feed URL. Copy infra/wrangler.toml to infra/wrangler.local.toml and set the D1 ID there. The latter file is ignored. Use Wrangler 4.176.2 or a compatible version. Review account and target before any remote command.

```sh
wrangler deploy --dry-run --config infra/wrangler.local.toml
wrangler d1 execute uk-crime-observatory-db --remote --config infra/wrangler.local.toml --file infra/d1_schema.sql
wrangler deploy --config infra/wrangler.local.toml
```

For the first release, supply a freshly generated CLAIM_HMAC_SALT of at least 32 random bytes via Wrangler's secret facility. The reservation service fails closed until this is set. Keep the same value on subsequent releases. No R2, custom domain or additional VPS is required.

## Licence and feedback

Original code uses the [MIT licence](LICENSE). Original documentation, draft letters and charts are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Source organisations do not endorse these calculations. Third-party sources retain their own terms. For source details see the [data guide](docs/UK_DATA_SOURCING_GUIDE.md).

Report reproducible issues or corrections via [GitHub](https://github.com/postrv/uk-crime-observatory/issues). Include the metric, reporting period, public source and expected result. Do not upload correspondence, personal data, credentials or case evidence. The [partnership brief](docs/CRUSH_CRIME_PARTNERSHIP_BRIEF.md) is an independent proposal.
