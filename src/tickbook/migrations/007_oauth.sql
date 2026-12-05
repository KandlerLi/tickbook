CREATE TABLE oauth_clients (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    redirect_uris TEXT NOT NULL,
    created_at    INTEGER NOT NULL
);

CREATE TABLE oauth_codes (
    code_hash      TEXT PRIMARY KEY,
    client_id      TEXT NOT NULL REFERENCES oauth_clients(id) ON DELETE CASCADE,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    redirect_uri   TEXT NOT NULL,
    code_challenge TEXT NOT NULL,
    permissions    TEXT NOT NULL,
    expires_at     INTEGER NOT NULL
);

-- An OAuth grant is an api_tokens row with client_id set: its secret is the current access token.
ALTER TABLE api_tokens ADD COLUMN client_id TEXT REFERENCES oauth_clients(id) ON DELETE CASCADE;
ALTER TABLE api_tokens ADD COLUMN access_expires_at INTEGER;
ALTER TABLE api_tokens ADD COLUMN refresh_hash TEXT;
ALTER TABLE api_tokens ADD COLUMN previous_refresh_hash TEXT;

CREATE UNIQUE INDEX api_tokens_refresh ON api_tokens (refresh_hash);
CREATE INDEX api_tokens_previous_refresh ON api_tokens (previous_refresh_hash);
