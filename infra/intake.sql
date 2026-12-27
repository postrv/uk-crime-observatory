-- v0.7.0. Independent of the published appeal register.
-- No article text, personal details or visitor queries are stored here.
CREATE TABLE IF NOT EXISTS intake_hosts (
  host TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  busy_until INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS intake_sources (
  slug TEXT PRIMARY KEY,
  state TEXT NOT NULL CHECK(state IN ('ok','unchanged','blocked','unavailable','review','gap')),
  last_attempt TEXT NOT NULL,
  last_success TEXT,
  next_due INTEGER NOT NULL,
  failures INTEGER NOT NULL DEFAULT 0,
  items INTEGER,
  overlap TEXT,
  gap_since TEXT,
  etag TEXT,
  modified TEXT
);
CREATE TABLE IF NOT EXISTS intake_candidates (
  key TEXT PRIMARY KEY CHECK(length(key)=64),
  slug TEXT NOT NULL,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  published TEXT,
  kind TEXT NOT NULL CHECK(kind IN ('property','sample','withdrawal')),
  decision TEXT NOT NULL DEFAULT 'pending' CHECK(decision IN ('pending','accepted','dismissed')),
  fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64)
);
CREATE INDEX IF NOT EXISTS intake_by_decision ON intake_candidates(decision,slug,first_seen);
CREATE INDEX IF NOT EXISTS intake_by_age ON intake_candidates(last_seen);
-- Aggregate audit trail. A missing row cannot be interpreted as a quiet day.
CREATE TABLE IF NOT EXISTS intake_runs (
  slug TEXT NOT NULL,
  checked TEXT NOT NULL,
  state TEXT NOT NULL,
  items INTEGER,
  shortlist INTEGER,
  sample INTEGER,
  PRIMARY KEY(slug,checked)
);
CREATE INDEX IF NOT EXISTS intake_by_run ON intake_runs(checked);
