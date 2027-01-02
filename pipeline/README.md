# Data releases and feed checks

Run these commands from the repository root with Python 3.12, Node 24 and a fresh virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s pipeline -p 'test_*.py'
.venv/bin/python foi/wdtk_engine.py self-test
.venv/bin/python pipeline/release.py --model
.venv/bin/python pipeline/test_release_integrity.py --replay-justice
node --test site/test/*.test.mjs infra/worker/test/*.mjs
.venv/bin/python pipeline/build_analyst_kit.py
.venv/bin/python audit_observatory.py
```

The release command verifies both forecast chains against the exact bytes of their input files and checks the source tables. It rebuilds the website bundles and the OpenAPI description, copies the API inputs and exports 54 downloads to `site/downloads`: 23 CSV and Parquet pairs, two district Parquet tables, four evaluation and coverage files, and the experiments JSON and CSV. The manifest records each path, source, byte count, number of records and digest.

Adding `--model` reruns the statistical models in a temporary directory and leaves the original files intact. It checks the 301 pilot scorecards and all 1,204 national scorecards against published counts and shrunken rates. It also compares the justice scorecards, dossiers, quarterly panel, seven quarterly contrasts and five verdicts. `--replay-justice` then compares every remaining justice output, allowing one step in the last published digit for differences between numerical libraries. Omit both for a faster local release.

### Generated bundles

`site/build_site_data.py` writes the explorer bundles, including the source catalogue in `health_bundle.json`. `pipeline/release.py` adds the force directory, historical and validation summaries, the justice and dossier bundles, and two compact files:

| File | Contents | Limit |
| --- | --- | --- |
| `site/data/search_index.json` | Names and identifiers of forces, offence groups, FOI campaigns, interventions and current offence codes for quick search | 64 KiB |
| `site/data/dossier_context.json` | The charge estimates, long-run trend and FOI campaign details that a single force dossier shows | 160 KiB |

Other files in `site/data` come from their own builders, such as `nations_v6.py`, `public_context.py`, `stats/research6.py` and `stats/accommodation.py`. Commit every generated file. After a build, `python pipeline/test_release_integrity.py --check-drift` lists changed or untracked files under `site/data` and `site/downloads`. It ignores Parquet encoding, which can differ between platforms, but still compares each Parquet entry's path, source and row count.

## What CI runs

The [main workflow](../.github/workflows/refresh_and_verify.yml) runs these checks:

- **Pushes, pull requests and manual runs, first.** Release integrity tests, the FOI self-test and the frozen snapshots: `public_context.py`, `appeals.py --check`, `appeals_benchmark.cjs --check`, `evaluation7.cjs --check`, `discovery8.py --check`, `evaluate_finder8.cjs --check`, `nations_v6.py --check` and the three `pipeline/test_*.cjs` suites.
- **The same runs, build.** `release.py --model`, `--replay-justice`, `python -B -m stats.accommodation --check`, the drift check, `build_analyst_kit.py` and `audit_observatory.py`. The audit runs the Python tests, the data verifiers, `build_openapi.py --check`, JavaScript syntax checks and all site and Worker tests. If a step fails, the suites run again to show their full output.
- **When relevant files change.** `pipeline/ci_scope.py` compares the commit with the last successful push run, or the pull request base. The replay jobs below run when their inputs or outputs changed. The browser job runs when the site or a browser suite changed. It runs `browser-check.cjs` at two widths, `browser_discovery8.cjs --fixture` and the study check in `browser_v10.cjs`, using the Playwright version pinned in the [README](../README.md) and the runner's Chrome. Manual runs, workflow edits and very large changes run both.
- **Daily and manual runs.** A check of live appeal coverage. The daily run skips validation because each commit was validated when pushed.

The other browser suites need a running Worker: `browser_release.cjs`, `browser_finder8.cjs`, `browser_sources.cjs`, `browser_v9.cjs` and the rest of `browser_v10.cjs`. `experiments-browser.cjs` also works with a static preview or the extracted kit.

## Changing the release version

Set the same version in each of these places:

- `RELEASE` in `pipeline/release.py`, which also sets the manifest version and its links
- `VERSION` in `pipeline/verify_deployment.py`
- `SITE_RELEASE` in `infra/worker/src/active.js`, with a leading `v`
- `VERSION` in `pipeline/build_openapi.py`
- `RELEASE` in `site/app.js`, with a leading `v`
- `VERSION` in `site/recover/recovery_engine.js` and its test, when the recovery kit changes
- The visible version in `site/index.html`, `site/about/index.html`, `site/dossier/index.html` and `site/sources/index.html`
- `RELEASE` in `audit_observatory.py` and the expected versions in `infra/worker/test/api.mjs`
- The title of `docs/analyst_kit/START_HERE.md`, the values in `docs/VERIFY_DEPLOYMENT.md` and a new section in `README.md`

Then run `pipeline/release.py` and commit the regenerated manifest and `site/data/openapi.json`. Attach `observatory-analyst-kit.zip` to the GitHub release, because the site links to the latest one. Leave the versions recorded inside fitted models and frozen evaluations unchanged.

## Replaying the statistical evidence

Use the pinned Python dependencies from the repository root and Node 24. The replay jobs run on manual runs and on pushes and pull requests that touch `stats/`, `data/`, `results/`, the pipeline scripts or the published data.

```sh
.venv/bin/python pipeline/replay_models.py interventions
.venv/bin/python pipeline/replay_models.py validation
.venv/bin/python stats/seasonal_benchmark.py --check
.venv/bin/python stats/prospective_events.py --check
.venv/bin/python pipeline/publish_evaluation.py
.venv/bin/python -B -m stats.research6 --check
.venv/bin/python pipeline/check_experiments.py
.venv/bin/python pipeline/publish_experiments.py
git diff --exit-code -- site/data site/downloads
```

The earlier analyses run in temporary directories. The replay ignores generation times and elapsed runtime. It requires identical decisions, ranks, counts and exported diagnostic p-values. Fit components allow an absolute difference of 0.01 in native units across numerical libraries and exported effect fields allow 0.005. The chart-only interpolated in-space placebo bands have a separate tolerance of 0.05 reports per day at any point and 0.005 on average per line. Linux and macOS differed by 0.0133 on one 90th-percentile point. Null positions must match. The bands do not enter the decision. Other floating fields allow at most 1e-9. The v0.4 snapshots use the model-specific check commands. A decision change fails the release check.

The [validation extension](../data/historical/validation_extension.json) was extracted from the [October 2026 archive](https://data.police.uk/data/archive/2026-10.zip). Use `python pipeline/build_validation_extension.py /path/to/2026-10.zip --check` to replay the extraction locally. The extractor verifies the 1.73 GB ZIP against the pinned SHA-256 and checks every included provider-month against the archived count. Ordinary builds use the compact frozen extract.

## Scheduled check

```sh
.venv/bin/python pipeline/refresh.py
```

This read-only check writes two files to `build/public-data`. The workflow advances an independent [public data history](https://github.com/postrv/uk-crime-observatory/tree/public-data) after validation on pushes to main and on manual runs with publishing enabled, and directly each day at 06:23 UTC. Pull requests have read-only permissions. The workflow uses the repository's built-in token and does not need Cloudflare credentials. Deploying reviewed site changes is a separate operation.

- [latest.json](https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/latest.json) reports the check time, Police.uk availability, the newest Home Office outcome table and aggregate activity across five public WhatDoTheyKnow Atom feeds. The feeds can overlap, include unrelated requests and show only a moving window. Counts cannot be summed over time or used to measure campaign impact.
- [police_uk_matrix.json](https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/police_uk_matrix.json) is a rolling 24-month matrix. Read each provider's status string left to right in the order of the months. A means no listed gap, C indicates a caveat, M indicates missing and B indicates a later backfill. The Police.uk changelog is a proxy for availability. These checks do not establish complete recording of every crime.
- A failed source is marked unavailable separately. Rate limits stop the affected check. A partial feed count includes only successful feeds. Keep the check time visible and treat older counts as dated observations. Check Actions for delayed, disabled or failed workflows.
- Only aggregated fields are published. There is no automated FOI submission, attachment retrieval or transfer of raw feed material.

## Reviewing a new release

The [Home Office index](https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables) is compared with the reviewed quarter and workbook links. A new quarter or changed URL sets `home_office.review_required` and emits a workflow warning. This is an index check, so a file replaced at an identical URL can escape detection. Verify file digests when preparing each release.

Before updating the published data, archive the current inputs, predictions and release manifest under an immutable release tag. Review the new offence codes, reporting periods, force notes and quality flags. Reproduce the official totals first. Score open predictions independently, preserve their original chain and append judgements with the source and date. Update period-specific definitions, expected counts and digest checks together in a reviewed change. Never regenerate the original registers with later information. Both generators refuse to overwrite an existing register. Treat the supplementary macro ingestion script as a dated research utility. Its output goes to `build/` for review.

Other inputs have their own builders. `pipeline/ingest_justice_observatory.py` replays the 64 pinned justice inputs and accepts `--offline` when they are already in `data/cache/justice/`. `pipeline/build_uk_town_centroids.py` rewrites `data/uk_town_centroids.json` and the road lines in `site/corridor.js`. `pipeline/build_historical_panels.py` and `pipeline/ingest_police_uk_history.py` write panels that later studies pin by digest, so do not rerun them in place. `pipeline/build_accommodation.py` downloads the inputs for the [accommodation study](../docs/ACCOMMODATION_STUDY.md), and `python -m stats.accommodation` writes its pooled results. Record any new source in the [source catalogue](../data/sources_catalog.json) and update its summary counts.

## Monthly, spatial and temporal experiments

Run `python3 -B pipeline/check_experiments.py` to run the `stats/replay` tests and replay all eight frozen experiments offline. The regular release build includes `pipeline/publish_experiments.py`. See [methods](../docs/EXPERIMENTS.md) and [snapshot collection](../docs/VINTAGES.md).
