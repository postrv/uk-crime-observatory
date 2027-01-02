# Observatory Offline Police Analyst Kit (v0.10.0)

Open **experiments.html** in a browser to inspect the v0.5 aggregate experiments without a server or network connection. The underlying results are in `data/experiments.json` and `data/experiment_metrics.csv`. The study descriptions are in `docs/EXPERIMENTS.md`. Source links refer to the full repository.

This self-contained offline toolkit runs strictly on local aggregate files using **Python 3.10+/3.12 standard library and Node 20+/24+ standard library only**, with **zero external dependencies and zero network calls**. Extract the ZIP before running commands.

> **Legal & Data-Protection Notice (DPA 2018 / UK GDPR Art. 10):**
> Keep operational data, offender custody timelines, linked case tables and analytical outputs strictly inside approved police environments — never inside this folder, public websites, GitHub, or synced cloud drives.

## Blinded review pilot

Read the [pilot protocol](docs/BLIND_PILOT.md) first. The following commands use invented cases only. Run from the extracted directory with a fresh RUN folder name. An inconclusive outcome due to too few independent blocks is intentional.

```sh
python3 -B stats/blind_pilot.py allocate docs/pilot_frame.csv RUN --budget 2 --audit 2 --seed 271828 --primary recurrence --minimum 1
python3 -B stats/blind_pilot.py score RUN/private/allocation.json docs/pilot_returns.csv
```

## 1. Protocols & aggregate examples

1. Read the [local pattern-review protocol](docs/PATTERN_REVIEW.md), the [Birmingham recurrence example](examples/birmingham-patterns.md), and the [Leeds timing example](examples/leeds-timing.md) ([monthly CSV](examples/leeds-timing.csv) — **April 2026 is a demonstration cut-off only; no intervention is asserted**).
2. Read the offline analytical guides:
   - [Multi-agency Justice Observatory & ONS Harm methodology](docs/JUSTICE_OBSERVATORY.md)
   - [Offline case-feature comparison](docs/REVIEW_FEATURES.md)
   - [Independent reference-area & synthetic-control comparison](docs/COMPARE_AREAS.md)
   - [Verified UK Intervention Register](docs/INTERVENTION_REGISTER.md)
   - [Retrospective validation protocol](docs/RETROSPECTIVE_VALIDATION.md)
   - [Operational investigative value & decision-curve net benefit](docs/INVESTIGATIVE_VALUE.md)
   - [Offline continuous-custody evaluation protocol (Art. 10 boundary)](docs/CUSTODY_PROTOCOL_OFFLINE.md)

All CSV inputs bundled under `docs/example_*.csv` and `examples/*.csv` (except the public Leeds Police.uk extract) are **fictional synthetic datasets** for verifying installation and workflow behaviour.

## 2. Try all six offline CLI tools & zero-network JS engines

Run from the extracted kit root (zero network access required):

```sh
# 1. Force 360-degree Accountability Brief, ONS Harm vs Volume, Corridors & Justice Bottlenecks (v0.9.0)
python3 stats/justice_brief_cli.py --list
python3 stats/justice_brief_cli.py --force dorset --corridors
python3 stats/justice_brief_cli.py --bottlenecks

# 2. Offline aggregate feature comparison (simultaneous Bonferroni Clopper-Pearson bounds)
python3 stats/review_features.py docs/example_features.csv --held-out LOCK_DAMAGE WINDOW_ENTRY NIGHT_00_06

# 3. Offline matched-area Mantel-Haenszel contrast (deliberately discordant synthetic references)
node stats/compare_areas.cjs --month 2026-04 --checked-areas examples/study.csv examples/reference-a.csv examples/reference-b.csv

# 4. Offline Convex-Hull Synthetic Control + In-Space/In-Time Placebos + LODO envelope (>=3 donors)
node stats/compare_areas.cjs --month 2026-04 --checked-areas --synthetic-control \
  examples/scm-study.csv examples/scm-donor-a.csv examples/scm-donor-b.csv examples/scm-donor-c.csv

# 5. Authorised partner retrospective validation (whole-series holdout vs busy-location & random baselines)
python3 stats/validate_partner_series.py docs/example_partner_series.csv
python3 stats/validate_partner_series.py docs/example_partner_series.csv --holdout-split cross-force --holdout-forces beta_force

# 6. Operational review ledger (Horvitz-Thompson missed-series bounds & Vickers-Elkin decision-curve net benefit)
python3 stats/review_ledger.py docs/example_review_ledger.csv
```

Append `--json` to any of the six commands above for machine-readable output.

Zero-dependency Node modules bundled for local scripting (no network calls):
- `site/corridor.js` + `site/data/uk_town_centroids.json` — coarse 2dp UK town Haversine distances & arterial corridor span.
- `site/recover/recovery_engine.js` — 7 UK forensic property profiles, safe marketplace query builder & plain-text evidence sheet generator.

## 3. Run the bundled self-test suite offline

Verify every JavaScript and Python statistical calculation locally from the extracted folder:

```sh
node --test site/test/*.test.mjs
python3 -m unittest discover -s pipeline -p 'test_*.py'
```

## 4. Scope and attribution

This package contains offline analysis tools, statistical engine source code, verification tests, methodological protocols and aggregate examples. The interactive national map, Force 360° Dossiers and Justice & Harm workspace are part of the main UK Crime & Justice Open Observatory application. Do not infer individual case links, causal attribution or demographic differences from aggregate public summaries.

Original code is licensed under the [MIT licence](LICENSE). Original documentation is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains public sector information from [Police.uk](https://data.police.uk/), ONS, MoJ, CPS, HMPPS and the Home Office licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

The place data in `site/data/uk_town_centroids.json` include Northern Ireland coordinates from [GeoNames](https://www.geonames.org/export/), rounded to 0.01° and licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains National Statistics data © Crown copyright and database right 2022. Contains OS data © Crown copyright and database right 2026.
