CREATE TABLE users (
    id         INTEGER PRIMARY KEY,
    username   TEXT NOT NULL UNIQUE,
    locale     TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE categories (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name    TEXT NOT NULL,
    sort    INTEGER NOT NULL DEFAULT 0,
    UNIQUE (user_id, name)
);

CREATE TABLE defaults (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('income', 'expense', 'saving')),
    category_id     INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    amount          INTEGER NOT NULL CHECK (amount >= 0),
    valid_from      TEXT NOT NULL,
    valid_until     TEXT,
    interval_months INTEGER NOT NULL DEFAULT 1 CHECK (interval_months > 0),
    day             INTEGER CHECK (day BETWEEN 1 AND 31),
    sort            INTEGER NOT NULL DEFAULT 0,
    CHECK (valid_until IS NULL OR valid_until >= valid_from)
);

CREATE TABLE month_entries (
    id            INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month         TEXT NOT NULL,
    default_id    INTEGER REFERENCES defaults(id) ON DELETE CASCADE,
    name          TEXT,
    kind          TEXT CHECK (kind IN ('income', 'expense', 'saving')),
    category_id   INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    amount        INTEGER CHECK (amount >= 0),
    removed       INTEGER NOT NULL DEFAULT 0,
    booked        INTEGER NOT NULL DEFAULT 0,
    booked_amount INTEGER CHECK (booked_amount >= 0),
    booked_on     TEXT,
    note          TEXT,
    UNIQUE (user_id, month, default_id),
    CHECK (default_id IS NOT NULL OR (name IS NOT NULL AND kind IS NOT NULL AND amount IS NOT NULL))
);

CREATE TABLE months (
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month         TEXT NOT NULL,
    start_balance INTEGER,
    PRIMARY KEY (user_id, month)
);

CREATE TABLE accounts (
    id       INTEGER PRIMARY KEY,
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name     TEXT NOT NULL,
    kind     TEXT NOT NULL DEFAULT 'checking',
    archived INTEGER NOT NULL DEFAULT 0,
    sort     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE account_balances (
    id         INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    amount     INTEGER NOT NULL
);

CREATE INDEX month_entries_user_month ON month_entries (user_id, month);
CREATE INDEX defaults_user ON defaults (user_id);
