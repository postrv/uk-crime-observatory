# Current appeal register and review decisions

[Source coverage](https://uk-crime-observatory.laurence-avent.workers.dev/sources/) · [Discovery](INTAKE7.md) · [How comparison works](MATCHING7.md) · [Tests and sampling](EVALUATION7.md)

## Which files are public?

The Worker reads approved records from D1. The [active API](https://uk-crime-observatory.laurence-avent.workers.dev/v1/appeals) and its compatibility path `/data/appeals.json` return the same no-store projection. UTC dates are inclusive. The response omits stale, future, held and withdrawn documents, even before physical cleanup. Its revision digest changes on every active revision. Visitors recheck the entire projection before exporting. Earlier downloads, earlier releases and third-party caches cannot be recalled.

The 53-entry file in source control is a pinned historical evaluation input. It is excluded from static assets and the new data archive. Do not edit it or put live review records, contacts, screenshots or raw feeds in Git. The release imported 49 still-current manually reviewed records from 40 pages. It did not renew the reviews. Four entries from two publishers are held out of the import for additional rights review. See [Avon and Somerset](https://www.avonandsomerset.police.uk/help/terms-and-conditions) and [Gloucestershire](https://www.gloucestershire.police.uk/hyg/terms-conditions/).

## Operate the register

Apply `infra/intake.sql` then `infra/appeals.sql` once to the existing Observatory D1 database. Both schemas can be reapplied. Use the [local setup](../README.md) to rehearse. The optional initial `--bootstrap` command requires the exact frozen digest, skips expired sources and never overwrites existing decisions. No public HTTP method can add, correct or remove a record. Administrative access to the correct database is required.

1. Review pending candidates using the [local resolver](INTAKE7.md). Dismiss updates, sentences and articles outside scope. Put possible corrections on hold before checking them. Never treat a missing entry in a rotating feed as proof of withdrawal.
2. For a source considered for publication, check permitted uses independently. Read the original, confirm dates and the reference exactly, and prepare a JSON array containing every reviewed incident for **one page**. Use the fields and rules in [the validator](../pipeline/appeals.py). Use a fresh ID for each new event. An update may keep its ID. Never carry group-level facts onto an individual event without explicit evidence. Separate translations or corrections may share a typed reference. Retain neither personal data nor an exact address. Use a short original factual summary. Withhold ambiguous assignments and unpublished references.
3. Check the entire bulletin and related versions. An approval replaces all entries for that page in one database statement. Existing pages require their current revision. New pages require revision zero. The human reviewer must confirm the source, reuse, privacy, offence, locality, exact reference type and date range. Never extend a review on the strength of a transport check. Use today's UTC review date and an inclusive duration of at most 30 days.
4. Use a restricted working directory. Run one decision at a time. Check affected rows, revision and the resulting API. A stale revision affects zero rows. Refresh before trying again. Keep the generated SQL out of CI and delete it after review.

```sh
umask 077
# Choose one operation. Examples target the local simulator.
statement=$(python pipeline/appeal_review.py --approve "$REVIEWED_JSON" --revision "$REVISION" --confirmed)
# statement=$(python pipeline/appeal_review.py --hold "$KEY")
# statement=$(python pipeline/appeal_review.py --withdraw "$KEY" "$TRANSLATION_KEY")
# statement=$(python pipeline/appeal_review.py --dismiss "$KEY")
wrangler d1 execute uk-crime-observatory-db --local -c infra/wrangler.toml --file "$statement"
```

For a production decision use the approved deployment configuration and `--remote` in place of `--local`. The key is the lowercase SHA-256 hex of the official canonical HTTPS URL, preserving a trailing slash. Use one withdrawal covering all affected source keys. Possible changes from enabled feeds hold the corresponding source for review. An operator must resolve any additional pages or shared references. Withdrawn and expired documents are erased from the table. The audit trail retains a key, revision, timestamp and decision state.

```sql
SELECT slug,source_key,revision,checked,expires,state
FROM appeals_public WHERE state IN ('active','hold')
ORDER BY state='hold' DESC, expires;
```

## Optional offline extraction

Only an authorised editor can supply a short, permitted, redacted excerpt. No visitor account is used. The portable rules find vocabulary terms, ISO date cues and references with evidence offsets in the original JavaScript string. These are proposed facts. Verify every assignment. Missing fields remain missing. The output cannot be published directly.

```sh
node pipeline/assist7.cjs --demo
mkdir -p build/appeals
swiftc -parse-as-library pipeline/assist7.swift -o build/appeals/assist7
node pipeline/assist7.cjs --demo --model
node pipeline/assist7.cjs --approved-redacted-stdin --model < "$REDACTED_EXCERPT"
```

The optional [Apple Foundation Models](https://developer.apple.com/documentation/foundationmodels/generating-swift-data-structures-with-guided-generation) helper needs a compatible Mac, Swift SDK and the system model available locally. It can discard proposed property or method terms through a structured list of indices. It cannot introduce facts, set dates, supply a reference or approve anything. The wrapper rejects out-of-range IDs. Omit `--model` for rules only. No inference is run by Cloudflare or the public page. No model accuracy is claimed from the synthetic demonstration.

## Reliability checks

The five-minute Worker schedule handles expiry and checks which feeds are due. The separate health schedule remains unchanged. The daily GitHub workflow checks public totals, flags impending expiries and highlights source failures. Review queue age, method-specific exclusions, D1 usage and the time spent per accepted source before expanding. Use [the four-week sampling plan](EVALUATION7.md) to measure discovery independently. No public-appeal score estimates common offending or the effect on a police investigation.
