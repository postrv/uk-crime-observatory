-- UK Crime & Justice Open Observatory — Cloudflare D1 (SQLite) Schema
-- Plane: OPEN PUBLIC AGGREGATE DATA ONLY
-- Store only public aggregate data, verified request links and pseudonymous slot records.
-- Rate limiting stores an hourly HMAC of the connecting IP. Expiry is checked on use;
-- cleanup runs at the next scheduled probe. No raw address or requester name is persisted.
--
-- Validate locally:
--   python3 -c "import sqlite3; c=sqlite3.connect(':memory:'); c.executescript(open('d1_schema.sql').read()); print('OK')"
-- Deploy to Cloudflare D1:
--   wrangler d1 execute uk-crime-observatory-db --remote --file=./d1_schema.sql

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- 1. data_vintages: Immutable release ledger with SHA-256 provenance & lineage
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS data_vintages (
    vintage_id          TEXT PRIMARY KEY,
    source_id           TEXT NOT NULL,
    dataset_name        TEXT NOT NULL,
    jurisdiction        TEXT NOT NULL CHECK (jurisdiction IN (
                            'england_wales', 'scotland', 'northern_ireland', 'uk_wide', 'gb'
                        )),
    comparability_tag   TEXT NOT NULL DEFAULT 'exact' CHECK (comparability_tag IN (
                            'exact', 'partial', 'incompatible'
                        )),
    period_start        TEXT,
    period_end          TEXT,
    release_date        TEXT NOT NULL,
    source_url          TEXT NOT NULL,
    licence             TEXT NOT NULL DEFAULT 'OGL-v3.0',
    geography_version   TEXT NOT NULL DEFAULT 'PFA-2026',
    transform_version   TEXT NOT NULL,
    sha256_digest       TEXT NOT NULL CHECK (length(sha256_digest) = 64),
    r2_object_key       TEXT NOT NULL,
    row_count           INTEGER CHECK (row_count IS NULL OR row_count >= 0),
    completeness_state  TEXT NOT NULL DEFAULT 'ok' CHECK (completeness_state IN (
                            'ok', 'missing', 'blocked', 'empty', 'stale', 'schema_changed', 'withdrawn'
                        )),
    qa_flags_json       TEXT NOT NULL DEFAULT '[]',
    supersedes_vintage_id TEXT REFERENCES data_vintages(vintage_id),
    withdrawn_at        TEXT,
    withdrawal_reason   TEXT,
    ingested_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_data_vintages_source_release
    ON data_vintages (source_id, release_date DESC);

CREATE INDEX IF NOT EXISTS idx_data_vintages_sha256
    ON data_vintages (sha256_digest);

-- ---------------------------------------------------------------------------
-- 2. source_health: Explicit failure-mode state machine for upstream feeds
--    Treats missing, blocked, empty, stale, schema_changed, withdrawn distinctly.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS source_health (
    check_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id            TEXT NOT NULL,
    source_name          TEXT NOT NULL,
    module               TEXT NOT NULL CHECK (module IN (
                             'crime_observatory', 'recovery_intelligence', 'justice_observatory',
                             'economic_crime', 'immigration_enforcement', 'policy_lab', 'foi_flywheel'
                         )),
    jurisdiction         TEXT NOT NULL CHECK (jurisdiction IN (
                             'england_wales', 'scotland', 'northern_ireland', 'uk_wide', 'gb'
                         )),
    state                TEXT NOT NULL CHECK (state IN (
                             'ok', 'missing', 'blocked', 'empty', 'stale', 'schema_changed', 'withdrawn'
                         )),
    http_status          INTEGER,
    latency_ms           INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
    latest_period        TEXT,
    expected_period      TEXT,
    lag_days             INTEGER,
    missing_force_count  INTEGER NOT NULL DEFAULT 0 CHECK (missing_force_count >= 0),
    schema_fingerprint   TEXT,
    detail_json          TEXT NOT NULL DEFAULT '{}',
    checked_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_source_health_source_time
    ON source_health (source_id, checked_at DESC);

CREATE INDEX IF NOT EXISTS idx_source_health_state
    ON source_health (state, checked_at DESC);

-- ---------------------------------------------------------------------------
-- 3. foi_campaigns: Coordinated UK FOIA 2000 / FOISA 2002 campaign registry
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS foi_campaigns (
    campaign_id          TEXT PRIMARY KEY,
    title                TEXT NOT NULL,
    module               TEXT NOT NULL,
    machine_tag          TEXT NOT NULL UNIQUE,
    statute_scope        TEXT NOT NULL CHECK (statute_scope IN (
                             'FOIA_2000', 'FOISA_2002', 'FOIA_2000_AND_FOISA_2002'
                         )),
    cycle_key            TEXT NOT NULL DEFAULT '2026-2027',
    target_authority_count INTEGER NOT NULL DEFAULT 0 CHECK (target_authority_count >= 0),
    section12_safeguards TEXT NOT NULL,
    expected_schema_json TEXT NOT NULL DEFAULT '{}',
    active               INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- ---------------------------------------------------------------------------
-- 4. foi_claims: Campaign coordination with one-time tokens
--    Partial unique index guarantees atomically that
--    at most ONE active lock/submission exists per (campaign, authority, cycle).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS foi_claims (
    claim_id             TEXT PRIMARY KEY,
    campaign_id          TEXT NOT NULL REFERENCES foi_campaigns(campaign_id),
    authority_slug       TEXT NOT NULL,
    authority_name       TEXT NOT NULL,
    jurisdiction         TEXT NOT NULL CHECK (jurisdiction IN (
                             'england_wales', 'scotland', 'northern_ireland', 'uk_central'
                         )),
    statute              TEXT NOT NULL CHECK (statute IN ('FOIA_2000', 'FOISA_2002')),
    cycle_key            TEXT NOT NULL DEFAULT '2026-2027',
    claim_token_hash     TEXT NOT NULL CHECK (length(claim_token_hash) = 64),
    status               TEXT NOT NULL DEFAULT 'locked' CHECK (status IN (
                             'locked', 'submitted', 'responded', 'expired', 'released'
                         )),
    wdtk_request_url     TEXT CHECK (
                             wdtk_request_url IS NULL OR
                             wdtk_request_url LIKE 'https://www.whatdotheyknow.com/request/%'
                         ),
    wdtk_request_id      TEXT,
    locked_at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expires_at           TEXT NOT NULL,
    submitted_at         TEXT,
    updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Atomic deduplication guard: prevents two citizens claiming the same
-- authority for the same campaign within a 12-month cycle.
CREATE UNIQUE INDEX IF NOT EXISTS idx_foi_claims_active_slot
    ON foi_claims (campaign_id, authority_slug, cycle_key)
    WHERE status IN ('locked', 'submitted', 'responded');

CREATE INDEX IF NOT EXISTS idx_foi_claims_campaign_status
    ON foi_claims (campaign_id, status, cycle_key);

CREATE INDEX IF NOT EXISTS idx_foi_claims_expires
    ON foi_claims (status, expires_at);

-- Pseudonymous rate-limit counters (purged during six-hourly maintenance)
CREATE TABLE IF NOT EXISTS claim_rate_limits (
    bucket_hash          TEXT NOT NULL,
    window_hour          TEXT NOT NULL,
    request_count        INTEGER NOT NULL DEFAULT 1 CHECK (request_count >= 1),
    expires_at           TEXT NOT NULL,
    PRIMARY KEY (bucket_hash, window_hour)
);

CREATE INDEX IF NOT EXISTS idx_claim_rate_limits_expires
    ON claim_rate_limits (expires_at);

-- ---------------------------------------------------------------------------
-- 5. foi_responses: Ingested public WhatDoTheyKnow disclosures & attachments
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS foi_responses (
    response_id          TEXT PRIMARY KEY,
    campaign_id          TEXT REFERENCES foi_campaigns(campaign_id),
    authority_slug       TEXT NOT NULL,
    authority_name       TEXT,
    wdtk_request_id      TEXT NOT NULL,
    wdtk_url             TEXT NOT NULL CHECK (
                             wdtk_url LIKE 'https://www.whatdotheyknow.com/%'
                         ),
    request_title        TEXT NOT NULL,
    wdtk_status          TEXT NOT NULL CHECK (wdtk_status IN (
                             'awaiting_response', 'successful', 'partially_successful',
                             'refused', 'overdue', 'internal_review', 'ico_complaint', 'withdrawn'
                         )),
    refusal_exemption    TEXT,
    attachment_url       TEXT NOT NULL DEFAULT '',
    attachment_format    TEXT CHECK (attachment_format IS NULL OR attachment_format IN (
                             'csv', 'xlsx', 'ods', 'pdf', 'json', 'html', 'other'
                         )),
    attachment_sha256    TEXT CHECK (attachment_sha256 IS NULL OR length(attachment_sha256) = 64),
    r2_raw_key           TEXT,
    parse_status         TEXT NOT NULL DEFAULT 'pending' CHECK (parse_status IN (
                             'pending', 'parsed_deterministic', 'quarantined_pdf',
                             'human_verified', 'rejected', 'withdrawn'
                         )),
    parsed_vintage_id    TEXT REFERENCES data_vintages(vintage_id),
    received_at          TEXT,
    ingested_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (wdtk_request_id, attachment_url)
);

CREATE INDEX IF NOT EXISTS idx_foi_responses_campaign_auth
    ON foi_responses (campaign_id, authority_slug, wdtk_status);

CREATE INDEX IF NOT EXISTS idx_foi_responses_parse
    ON foi_responses (parse_status, updated_at DESC);

-- ---------------------------------------------------------------------------
-- 6. accountability_register: Public findings, right of reply, retest ledger
--    Implements Astra §8 accountability charter (incl. null results & disputes).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS accountability_register (
    entry_id                 TEXT PRIMARY KEY,
    module                   TEXT NOT NULL,
    jurisdiction             TEXT NOT NULL CHECK (jurisdiction IN (
                                 'england_wales', 'scotland', 'northern_ireland', 'uk_wide'
                             )),
    authority_slug           TEXT NOT NULL,
    authority_name           TEXT NOT NULL,
    question_text            TEXT NOT NULL,
    metric_definition        TEXT NOT NULL,
    denominator_spec         TEXT NOT NULL,
    release_vintage_id       TEXT REFERENCES data_vintages(vintage_id),
    observed_summary_json    TEXT NOT NULL DEFAULT '{}',
    alternative_explanations TEXT NOT NULL,
    agency_reply_text        TEXT,
    agency_reply_url         TEXT,
    agency_reply_at          TEXT,
    action_owner             TEXT,
    due_date                 TEXT,
    retest_vintage_id        TEXT REFERENCES data_vintages(vintage_id),
    retest_outcome           TEXT,
    status                   TEXT NOT NULL DEFAULT 'open' CHECK (status IN (
                                 'open', 'awaiting_reply', 'in_progress', 'resolved',
                                 'disputed', 'null_result', 'corrected', 'withdrawn'
                             )),
    created_at               TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at               TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_accountability_status
    ON accountability_register (status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_accountability_authority
    ON accountability_register (authority_slug, module);

-- ---------------------------------------------------------------------------
-- 7. prospective_predictions: SHA-256 hash-chained pre-registered predictions
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS prospective_predictions (
    prediction_id        TEXT PRIMARY KEY,
    register_root_sha256 TEXT NOT NULL CHECK (length(register_root_sha256) = 64),
    entry_sha256         TEXT NOT NULL UNIQUE CHECK (length(entry_sha256) = 64),
    prev_entry_sha256    TEXT CHECK (prev_entry_sha256 IS NULL OR length(prev_entry_sha256) = 64),
    module               TEXT NOT NULL,
    target_release       TEXT NOT NULL,
    target_geography     TEXT NOT NULL,
    metric_name          TEXT NOT NULL,
    predicted_point      REAL,
    predicted_low_95     REAL,
    predicted_high_95    REAL,
    falsification_rule   TEXT NOT NULL,
    registered_at        TEXT NOT NULL,
    evaluated_at         TEXT,
    observed_value       REAL,
    evaluation_status    TEXT NOT NULL DEFAULT 'pending' CHECK (evaluation_status IN (
                             'pending', 'confirmed', 'falsified', 'suppressed_break', 'withdrawn'
                         )),
    evaluation_notes     TEXT
);

CREATE INDEX IF NOT EXISTS idx_predictions_status_release
    ON prospective_predictions (evaluation_status, target_release);

-- ---------------------------------------------------------------------------
-- 8. marketplace_source_health: Permitted public appeal RSS & approved APIs
--    Explicitly distinguishes 'blocked' from 'empty' so blocked access is
--    NEVER misinterpreted as an empty stolen-property market (Astra §3 & §4).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS marketplace_source_health (
    check_id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id                   TEXT NOT NULL,
    source_name                 TEXT NOT NULL,
    source_type                 TEXT NOT NULL CHECK (source_type IN (
                                    'police_rss', 'marketplace_api', 'property_register', 'auction_feed'
                                )),
    licence_status              TEXT NOT NULL CHECK (licence_status IN (
                                    'permitted_open', 'api_key_approved', 'restricted_link_only', 'suspended'
                                )),
    state                       TEXT NOT NULL CHECK (state IN (
                                    'ok', 'missing', 'blocked', 'empty', 'stale', 'schema_changed', 'withdrawn'
                                )),
    http_status                 INTEGER,
    items_checked               INTEGER NOT NULL DEFAULT 0 CHECK (items_checked >= 0),
    publication_to_seen_p95_sec INTEGER CHECK (
                                    publication_to_seen_p95_sec IS NULL OR publication_to_seen_p95_sec >= 0
                                ),
    notes                       TEXT,
    checked_at                  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_marketplace_health_source_time
    ON marketplace_source_health (source_id, checked_at DESC);

-- ---------------------------------------------------------------------------
-- Convenience read views for fast single-query Worker API reads
-- ---------------------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_latest_source_health AS
SELECT sh.*
FROM source_health sh
INNER JOIN (
    SELECT source_id, MAX(check_id) AS max_check_id
    FROM source_health
    GROUP BY source_id
) latest ON sh.check_id = latest.max_check_id;

CREATE VIEW IF NOT EXISTS v_latest_marketplace_health AS
SELECT mh.*
FROM marketplace_source_health mh
INNER JOIN (
    SELECT source_id, MAX(check_id) AS max_check_id
    FROM marketplace_source_health
    GROUP BY source_id
) latest ON mh.check_id = latest.max_check_id;
