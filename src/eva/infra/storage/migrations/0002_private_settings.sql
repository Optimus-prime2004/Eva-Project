-- Eva schema v2 (E0.1). Personal preferences (the optional display name) are stored encrypted,
-- one row per key, with row-bound AAD like every other personal field.

CREATE TABLE private_settings (
  key         TEXT PRIMARY KEY,
  value_enc   BLOB NOT NULL,
  updated_at  TEXT NOT NULL
) STRICT;
