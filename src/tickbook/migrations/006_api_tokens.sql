CREATE TABLE api_tokens (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    secret_hash  TEXT NOT NULL UNIQUE,
    secret_hint  TEXT NOT NULL,
    permissions  TEXT NOT NULL,
    client_name  TEXT,
    created_at   TEXT NOT NULL DEFAULT (date('now')),
    expires_at   TEXT,
    last_used_on TEXT
);

CREATE INDEX api_tokens_user ON api_tokens (user_id);
