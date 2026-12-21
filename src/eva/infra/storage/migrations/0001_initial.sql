-- Eva schema v1 (E0). See docs/ARCHITECTURE.md §8.3. Personal text is stored only in *_enc
-- columns (AES-256-GCM, row-bound AAD). activity_log holds allow-listed metadata only.

CREATE TABLE settings (
  key         TEXT PRIMARY KEY,
  value_json  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
) STRICT;

CREATE TABLE devices (
  id          TEXT PRIMARY KEY,
  kind        TEXT NOT NULL CHECK (kind IN ('desktop', 'android')),
  name_enc    BLOB NOT NULL,
  public_key  BLOB,
  paired_at   TEXT NOT NULL,
  revoked_at  TEXT
) STRICT;

CREATE TABLE action_requests (
  id               TEXT PRIMARY KEY,
  session_id       TEXT NOT NULL,
  origin           TEXT NOT NULL,
  device_id        TEXT NOT NULL REFERENCES devices(id),
  action_type      TEXT NOT NULL,
  action_version   INTEGER NOT NULL,
  params_enc       BLOB NOT NULL,
  preview_enc      BLOB NOT NULL,
  resource_version TEXT,
  destination      TEXT NOT NULL,
  disclosure_json  TEXT NOT NULL,
  cost_minor       INTEGER,
  cost_currency    TEXT,
  content_digest   BLOB NOT NULL,
  state            TEXT NOT NULL,
  state_version    INTEGER NOT NULL DEFAULT 0,
  created_at       TEXT NOT NULL,
  expires_at       TEXT NOT NULL,
  closed_at        TEXT,
  outcome_code     TEXT,
  error_code       TEXT,
  receipt_id       TEXT
) STRICT;
CREATE INDEX ix_requests_state ON action_requests(state, expires_at);

CREATE TABLE approvals (
  request_id   TEXT PRIMARY KEY REFERENCES action_requests(id),
  decision     TEXT NOT NULL CHECK (decision IN ('approve', 'deny')),
  method       TEXT NOT NULL CHECK (method IN ('local_demo', 'windows_hello', 'android_keystore')),
  device_id    TEXT NOT NULL REFERENCES devices(id),
  evidence     BLOB,
  digest_seen  BLOB NOT NULL,
  decided_at   TEXT NOT NULL,
  consumed_at  TEXT
) STRICT;

CREATE TABLE reminders (
  id                TEXT PRIMARY KEY,
  source_request_id TEXT NOT NULL UNIQUE REFERENCES action_requests(id),
  title_enc         BLOB NOT NULL,
  due_at_utc        TEXT NOT NULL,
  zone              TEXT NOT NULL,
  state             TEXT NOT NULL CHECK (state IN ('scheduled', 'delivered', 'missed', 'canceled')),
  created_at        TEXT NOT NULL,
  canceled_at       TEXT
) STRICT;
CREATE INDEX ix_reminders_due ON reminders(state, due_at_utc);

CREATE TABLE reminder_occurrences (
  id             TEXT PRIMARY KEY,
  reminder_id    TEXT NOT NULL REFERENCES reminders(id),
  scheduled_for  TEXT NOT NULL,
  delivered_at   TEXT NOT NULL,
  lateness       TEXT NOT NULL CHECK (lateness IN ('on_time', 'late', 'missed')),
  dismissed_at   TEXT,
  UNIQUE (reminder_id, scheduled_for)
) STRICT;

CREATE TABLE activity_log (
  seq          INTEGER PRIMARY KEY AUTOINCREMENT,
  ts           TEXT NOT NULL,
  device_id    TEXT NOT NULL,
  category     TEXT NOT NULL,
  action_type  TEXT,
  decision     TEXT,
  outcome      TEXT,
  receipt_id   TEXT,
  error_code   TEXT,
  prev_mac     BLOB NOT NULL,
  row_mac      BLOB NOT NULL
) STRICT;

-- Deletion from activity_log is allowed only while the purge routine holds this guard row.
CREATE TABLE audit_purge_guard (active INTEGER NOT NULL) STRICT;

CREATE TRIGGER activity_log_no_update BEFORE UPDATE ON activity_log
BEGIN
  SELECT RAISE(ABORT, 'activity_log is append-only');
END;

CREATE TRIGGER activity_log_no_delete BEFORE DELETE ON activity_log
WHEN NOT EXISTS (SELECT 1 FROM audit_purge_guard)
BEGIN
  SELECT RAISE(ABORT, 'activity_log is append-only');
END;
