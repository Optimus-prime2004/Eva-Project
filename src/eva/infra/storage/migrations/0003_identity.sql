-- Eva schema v3 (E1a). Owner verification: the Windows Hello credential (a public key, never a
-- secret), and a "none" method for denials, which need no proof and so claim none.

CREATE TABLE auth_credentials (
  id          TEXT PRIMARY KEY,
  kind        TEXT NOT NULL CHECK (kind IN ('windows_hello')),
  name        TEXT NOT NULL UNIQUE,
  public_key  BLOB NOT NULL,
  created_at  TEXT NOT NULL,
  revoked_at  TEXT,
  mac         BLOB NOT NULL
) STRICT;

-- SQLite cannot change a CHECK in place, so the table is rebuilt with every row as it was.
CREATE TABLE approvals_v3 (
  request_id   TEXT PRIMARY KEY REFERENCES action_requests(id),
  decision     TEXT NOT NULL CHECK (decision IN ('approve', 'deny')),
  method       TEXT NOT NULL
               CHECK (method IN ('local_demo', 'windows_hello', 'android_keystore', 'none')),
  device_id    TEXT NOT NULL REFERENCES devices(id),
  evidence     BLOB,
  digest_seen  BLOB NOT NULL,
  decided_at   TEXT NOT NULL,
  consumed_at  TEXT
) STRICT;
INSERT INTO approvals_v3 SELECT * FROM approvals;
DROP TABLE approvals;
ALTER TABLE approvals_v3 RENAME TO approvals;

-- What an entry says can never change. Its seals may, only while the guard row is held: that is
-- how the history moves to a new data key.
DROP TRIGGER activity_log_no_update;
CREATE TRIGGER activity_log_no_update
BEFORE UPDATE OF seq, ts, device_id, category, action_type, decision, outcome, receipt_id,
  error_code ON activity_log
BEGIN
  SELECT RAISE(ABORT, 'activity_log is append-only');
END;
CREATE TRIGGER activity_log_no_reseal BEFORE UPDATE OF prev_mac, row_mac ON activity_log
WHEN NOT EXISTS (SELECT 1 FROM audit_purge_guard)
BEGIN
  SELECT RAISE(ABORT, 'activity_log is append-only');
END;
