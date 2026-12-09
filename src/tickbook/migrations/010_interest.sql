ALTER TABLE users ADD COLUMN tax_allowance INTEGER;
ALTER TABLE accounts ADD COLUMN tax_allowance INTEGER;

CREATE TABLE account_interest (
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    year       INTEGER NOT NULL,
    amount     INTEGER NOT NULL,
    PRIMARY KEY (account_id, year)
);
