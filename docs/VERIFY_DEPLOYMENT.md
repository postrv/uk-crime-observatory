# Verify a deployed release

Use a clean Git checkout of the revision you deployed. The verifier reads the tracked `site/` file list with `git ls-files` and hashes the corresponding working-tree bytes. Run it on Python 3.10 or newer. No packages, deployment credentials or cloud account access are needed.

```sh
python3 -B pipeline/verify_deployment.py \
  --url https://uk-crime-observatory.laurence-avent.workers.dev/
```

For a running local Worker with its D1 schema available, use a single pass.

```sh
python3 -B pipeline/verify_deployment.py --url http://localhost:8794/ --attempts 1
```

## What a pass means

- The local `/downloads/manifest.json` declares Observatory version `0.10.0`. Its 54 unique download paths, byte lengths and SHA-256 digests agree with the checkout. The deployed manifest and every download match those same bytes.
- The checkout must contain every page (`/`, `/about/`, `/dossier/`, `/recover/`, `/find/`, `/sources/`, `/evidence/`, `/accommodation/` and `/404`) and every dataset listed below.
- All other tracked public assets except the frozen offline appeal fixture match in length and SHA-256, including pages, scripts, styles, vendored assets and data files. Directory indexes are fetched at their directory, such as `/` and `/about/`. Other HTML files are fetched without the extension, so `404.html` is checked at `/404`. Hidden files, tests, Python source and bytecode, dependency directories and Worker routing or header configuration are excluded.
- Each endpoint below returns JSON equal to its local dataset plus a `lineage` object. Its `object_key` names the matching asset, `release` equals `v0.10.0` and `sha256_digest` matches the asset's bytes. The verifier replays each GET with `If-None-Match` and requires HTTP 304, the same ETag and an empty body.

| Endpoint | Public dataset |
| --- | --- |
| `/v1/corridors` | `/data/uk_town_centroids.json` |
| `/v1/matching/v8` | `/data/evaluation8.json` |
| `/v1/discovery` | `/data/discovery8.json` |
| `/v1/matching` | `/data/evaluation7.json` |
| `/v1/nations` | `/data/nations.json` |
| `/v1/research` | `/data/research6.json` |
| `/v1/experiments` | `/data/experiments.json` |
| `/v1/evaluation` | `/data/seasonal_benchmark.json` |
| `/v1/prospective` | `/data/prospective_events_v4.json` |
| `/v1/coverage-audit` | `/data/coverage_audit.json` |

Four further endpoints reshape their data or omit lineage. Each must also answer a conditional GET with HTTP 304.

| Endpoint | Public dataset | Check |
| --- | --- | --- |
| `/v1/justice` | `/data/justice_bundle.json` | Full bundle with lineage. `?section=harm` returns the severity section. |
| `/v1/severity` | `/data/justice_bundle.json` | All 43 scorecards, with the release and digest in `lineage`. |
| `/v1/dossier` | `/data/dossiers_bundle.json` | The 46-force directory with lineage. Five sample dossiers match their records, and each live appeal count agrees with `/v1/appeal-sources`. |
| `/v1/openapi.json` | `/data/openapi.json` | Identical specification with `info.version` `0.10.0`, 31 paths and the `application/openapi+json` media type. |

Both justice bundles keep `observatory_version` `v0.9.0`, the release in which the model was fitted. Their `lineage.release` follows the deployed version.

`/v1/health` responds as the Observatory service with the Home Office release date from the manifest. The JSON report includes service status, probe time, state counts and source statuses. A blocked upstream feed, a degraded status or a new instance awaiting its first probe is visible and can coexist with a matching deployment. Review the `health` section separately.

The current `/v1/appeals` and compatibility route `/data/appeals.json` must return the same active D1 projection. The verifier checks the digest, date eligibility, schema, 304 response and agreement with all 48 rows at `/v1/appeal-sources`. The scheduled `--appeals-only` run emits aggregate renewal and source warnings. An empty reviewed register can be valid.

## CI and troubleshooting

Run this command, or the manual [production workflow](../.github/workflows/verify_production.yml), **after deployment** against the intended origin, with a checkout of that same revision. It sends only GETs to the supplied origin, follows no redirects and performs no writes. Use the regular public paths so stale responses remain detectable.

The first attempt starts immediately. The default eight attempts wait 2, 4, 8, 16, 30, 30 and 30 seconds between passes. Each request has a 15-second socket timeout. The verifier checks the manifest and API before transferring the bulk assets with up to six concurrent requests. Every retry starts a complete pass against the original local snapshot. No successes from separate attempts are combined.

| Exit | Interpretation |
| --- | --- |
| `0` | A complete pass succeeded. Standard output contains the JSON report. |
| `1` | Remote checks did not converge. Standard error identifies the failing path and attempt. Check the deployed revision and cached responses. |
| `2` | Invalid arguments or incomplete local release. Check the revision, tracked assets and manifest before retrying. |

The result describes responses from the runner's network location at check time. Browser interactions, scheduled jobs and the underlying statistical methods need independent checks. For a future release, update `VERSION` in [the verifier](../pipeline/verify_deployment.py) with the other entries in the [version checklist](../pipeline/README.md#changing-the-release-version). Change `DOWNLOAD_COUNT`, `ENDPOINTS`, `JUSTICE_ASSETS` or the expected number of OpenAPI paths only when the contents change. Change `JUSTICE_MODEL` only when the justice model is refitted under a new version.
