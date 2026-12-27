# Data releases and feed checks

Run these commands from the repository root with Python 3.12, Node 24 and a fresh virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s pipeline -p 'test_*.py'
.venv/bin/python foi/wdtk_engine.py self-test
.venv/bin/python pipeline/release.py --model
node --test infra/worker/test/*.mjs
.venv/bin/python audit_observatory.py
```

The release command verifies the published prediction chain against the exact bytes of its input files. It rebuilds the website bundles, copies the API inputs and exports seven CSV and Parquet pairs in `site/downloads`. The manifest records each path, source, byte count, number of records and digest. Adding `--model` runs the statistical model in a temporary directory, checks all 301 scorecards against published counts and shrunken rates and leaves the original files intact. Omit it for a faster local release.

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
