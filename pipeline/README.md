# Data releases and feed checks

Run these commands from the repository root with Python 3.12, Node 24 and a fresh virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s pipeline -p 'test_*.py'
.venv/bin/python foi/wdtk_engine.py self-test
.venv/bin/python pipeline/release.py --model
node --test site/test/*.test.mjs infra/worker/test/*.mjs
.venv/bin/python pipeline/build_analyst_kit.py
.venv/bin/python audit_observatory.py
```

The release command verifies the published prediction chain against the exact bytes of its input files. It rebuilds the website bundles, copies the API inputs and exports 15 CSV and Parquet pairs, two district Parquet tables and four evaluation downloads in `site/downloads`. The manifest records each path, source, byte count, number of records and digest. Adding `--model` runs the statistical model in a temporary directory, checks the pilot and all 1,204 national scorecards against published counts and shrunken rates and leaves the original files intact. Omit it for a faster local release.

## Replaying the statistical evidence

Use the pinned Python dependencies from the repository root and Node 24. The full replay jobs run on push, pull request and manual verification. The daily health check uses the lightweight audit instead.

```sh
.venv/bin/python pipeline/replay_models.py interventions
.venv/bin/python pipeline/replay_models.py validation
.venv/bin/python stats/seasonal_benchmark.py --check
.venv/bin/python stats/prospective_events.py --check
.venv/bin/python pipeline/publish_evaluation.py
git diff --exit-code -- site/data site/downloads
```

The earlier analyses run in temporary directories. The replay ignores generation times and elapsed runtime. It requires identical decisions, ranks, counts and exported diagnostic p-values. Fit components allow an absolute difference of 0.01 in native units across numerical libraries and exported effect fields allow 0.005. The chart-only interpolated in-space placebo bands have a separate tolerance of 0.05 reports per day at any point and 0.005 on average per line. Linux and macOS differed by 0.0133 on one 90th-percentile point. Null positions must match. The bands do not enter the decision. Other floating fields allow at most 1e-9. The v0.4 snapshots use the model-specific check commands. A decision change fails the release check.

The [validation extension](../data/historical/validation_extension.json) was extracted from the [October 2026 archive](https://data.police.uk/data/archive/2026-10.zip). Use `python pipeline/build_validation_extension.py /path/to/2026-10.zip --check` to replay the extraction locally. The extractor verifies the 1.73 GB ZIP against the pinned SHA-256 and checks every included provider-month against the archived count. Ordinary builds use the compact frozen extract.

## Scheduled check

```sh
.venv/bin/python pipeline/refresh.py
```

This read-only check writes two files to `build/public-data`. The workflow advances an independent [public data history](https://github.com/postrv/uk-crime-observatory/tree/public-data) after validation on pushes to main, daily at 06:23 UTC and on manual runs with publishing enabled. Pull requests have read-only permissions. The workflow uses the repository's built-in token and does not need Cloudflare credentials. Deploying reviewed site changes is a separate operation.

- [latest.json](https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/latest.json) reports the check time, Police.uk availability, the newest Home Office outcome table and aggregate activity across five public WhatDoTheyKnow Atom feeds. The feeds can overlap, include unrelated requests and show only a moving window. Counts cannot be summed over time or used to measure campaign impact.
- [police_uk_matrix.json](https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/police_uk_matrix.json) is a rolling 24-month matrix. Read each provider's status string left to right in the order of the months. A means no listed gap, C indicates a caveat, M indicates missing and B indicates a later backfill. The Police.uk changelog is a proxy for availability. These checks do not establish complete recording of every crime.
- A failed source is marked unavailable separately. Rate limits stop the affected check. A partial feed count includes only successful feeds. Keep the check time visible and treat older counts as dated observations. Check Actions for delayed, disabled or failed workflows.
- Only aggregated fields are published. There is no automated FOI submission, attachment retrieval or transfer of raw feed material.

## Reviewing a new release

The [Home Office index](https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables) is compared with the reviewed quarter and workbook links. A new quarter or changed URL sets `home_office.review_required` and emits a workflow warning. This is an index check, so a file replaced at an identical URL can escape detection. Verify file digests when preparing each release.

Before updating the published data, archive the current inputs, predictions and release manifest under an immutable release tag. Review the new offence codes, reporting periods, force notes and quality flags. Reproduce the official totals first. Score open predictions independently, preserve their original chain and append judgements with the source and date. Update period-specific definitions, expected counts and digest checks together in a reviewed change. Never regenerate the original register with later information. Treat the supplementary macro ingestion script as a dated research utility. Its output goes to `build/` for review.

## Monthly, spatial and temporal experiments

Run `python3 -B pipeline/check_experiments.py` to replay all eight frozen experiments offline. The regular release build includes `pipeline/publish_experiments.py`. See [methods](../docs/EXPERIMENTS.md) and [snapshot collection](../docs/VINTAGES.md).
