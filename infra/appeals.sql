-- Apply after intake.sql. One replaceable, reviewed document per source URL hash.
-- A withdrawn source is a tombstone. Re-running seed SQL must never bring it back.
CREATE TABLE IF NOT EXISTS appeals_public (
  source_key TEXT PRIMARY KEY CHECK(length(source_key)=64),
  slug TEXT NOT NULL,
  revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0),
  checked TEXT NOT NULL,
  expires TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('active','withdrawn','expired','hold')),
  document TEXT,
  updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK((state='active' AND document IS NOT NULL AND json_valid(document)
     AND json_array_length(document) BETWEEN 1 AND 100
     AND date(checked) IS NOT NULL AND date(expires) IS NOT NULL
     AND checked<=expires AND expires<=date(checked,'+29 days'))
    OR (state!='active' AND document IS NULL))
);
CREATE INDEX IF NOT EXISTS appeals_active ON appeals_public(state,expires);
CREATE TABLE IF NOT EXISTS appeals_history (
  source_key TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL,
  changed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(source_key,revision)
);
CREATE TRIGGER IF NOT EXISTS appeal_added AFTER INSERT ON appeals_public BEGIN
  INSERT INTO appeals_history(source_key,revision,state) VALUES(NEW.source_key,NEW.revision,NEW.state);
  UPDATE intake_candidates SET decision='accepted' WHERE key=NEW.source_key AND NEW.state='active';
END;
CREATE TRIGGER IF NOT EXISTS appeal_updated AFTER UPDATE ON appeals_public BEGIN
  INSERT INTO appeals_history(source_key,revision,state) VALUES(NEW.source_key,NEW.revision,NEW.state);
  UPDATE intake_candidates SET decision=CASE WHEN NEW.state='active' THEN 'accepted' ELSE 'dismissed' END
    WHERE key=NEW.source_key AND NEW.state IN ('active','withdrawn');
END;
-- A possible correction never grants approval. Suppress until a fresh human decision.
CREATE TRIGGER IF NOT EXISTS appeal_alert_insert AFTER INSERT ON intake_candidates
WHEN NEW.kind='withdrawal' AND NEW.decision='pending' BEGIN
  UPDATE appeals_public SET state='hold',document=NULL,revision=revision+1,updated=CURRENT_TIMESTAMP
  WHERE source_key=NEW.key AND state='active';
END;
CREATE TRIGGER IF NOT EXISTS appeal_alert_change AFTER UPDATE ON intake_candidates
WHEN NEW.decision='pending' AND (NEW.kind='withdrawal' OR NEW.fingerprint<>OLD.fingerprint) BEGIN
  UPDATE appeals_public SET state='hold',document=NULL,revision=revision+1,updated=CURRENT_TIMESTAMP
  WHERE source_key=NEW.key AND state='active';
END;
-- Prevent stale edits and duplicate entry IDs even if two editors act together.
CREATE TABLE IF NOT EXISTS appeal_ids (
  id TEXT PRIMARY KEY,
  source_key TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS appeal_by_source ON appeal_ids(source_key);
CREATE TRIGGER IF NOT EXISTS appeal_assign_ids AFTER INSERT ON appeals_public
WHEN NEW.state='active' BEGIN
  INSERT INTO appeal_ids SELECT json_extract(value,'$.id'),NEW.source_key FROM json_each(NEW.document);
END;
CREATE TRIGGER IF NOT EXISTS appeal_reassign_ids AFTER UPDATE ON appeals_public BEGIN
  DELETE FROM appeal_ids WHERE source_key=NEW.source_key;
  INSERT INTO appeal_ids SELECT json_extract(value,'$.id'),NEW.source_key FROM json_each(NEW.document);
END;
