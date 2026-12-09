"""SQLite access, always scoped to one user."""

import json
import sqlite3
import time
from datetime import date

from . import tokens
from .domain import (
    CURRENCIES, DEFAULT_CURRENCY, INTERVALS, KINDS, Default, Entry, Override, add_months, entries_for_month,
    is_month, parse_amount, summarize,
)


def get_or_create_user(conn: sqlite3.Connection, username: str) -> sqlite3.Row:
    conn.execute("INSERT OR IGNORE INTO users (username) VALUES (?)", (username,))
    return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def set_locale(conn, user_id: int, locale: str) -> None:
    conn.execute("UPDATE users SET locale = ? WHERE id = ?", (locale, user_id))


def set_month_format(conn, user_id: int, fmt: str | None) -> None:
    conn.execute("UPDATE users SET month_format = ? WHERE id = ?", (fmt, user_id))


def set_number_format(conn, user_id: int, fmt: str | None) -> None:
    conn.execute("UPDATE users SET number_format = ? WHERE id = ?", (fmt, user_id))


def set_currency(conn, user_id: int, code: str | None) -> None:
    conn.execute("UPDATE users SET currency = ? WHERE id = ?", (code, user_id))


def set_tax_allowance(conn, user_id: int, amount: int | None) -> None:
    conn.execute("UPDATE users SET tax_allowance = ? WHERE id = ?", (amount, user_id))


def currency(conn, user_id: int) -> str:
    code = conn.execute("SELECT currency FROM users WHERE id = ?", (user_id,)).fetchone()[0]
    return code if code in CURRENCIES else DEFAULT_CURRENCY


# Categories

def categories(conn, user_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM categories WHERE user_id = ? ORDER BY sort, name COLLATE NOCASE",
        (user_id,),
    ).fetchall()


def add_category(conn, user_id: int, name: str) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO categories (user_id, name) VALUES (?, ?)", (user_id, name)
    )
    return conn.execute(
        "SELECT id FROM categories WHERE user_id = ? AND name = ?", (user_id, name)
    ).fetchone()[0]


def update_category(conn, user_id: int, category_id: int, name: str, color: str | None) -> None:
    conn.execute(
        "UPDATE categories SET name = ?, color = ? WHERE id = ? AND user_id = ?",
        (name, color, category_id, user_id),
    )


def set_appearance(conn, user_id: int, theme: str | None, accent: str | None) -> None:
    conn.execute("UPDATE users SET theme = ?, accent = ? WHERE id = ?", (theme, accent, user_id))


def delete_category(conn, user_id: int, category_id: int) -> None:
    conn.execute("DELETE FROM categories WHERE id = ? AND user_id = ?", (category_id, user_id))


def own_category(conn, user_id: int, category_id: int | None) -> int | None:
    """The id if it belongs to the user, else None, so forms can't point at others' rows."""
    if category_id is None:
        return None
    row = conn.execute(
        "SELECT id FROM categories WHERE id = ? AND user_id = ?", (category_id, user_id)
    ).fetchone()
    return row[0] if row else None


# Defaults

_DEFAULT_FIELDS = ("name", "kind", "category_id", "amount", "valid_from", "valid_until",
                   "interval_months", "day", "sort")


def defaults(conn, user_id: int) -> list[Default]:
    rows = conn.execute(
        f"SELECT id, {', '.join(_DEFAULT_FIELDS)} FROM defaults WHERE user_id = ?", (user_id,)
    ).fetchall()
    return [Default(**dict(r)) for r in rows]


def get_default(conn, user_id: int, default_id: int) -> Default | None:
    return next((d for d in defaults(conn, user_id) if d.id == default_id), None)


def add_default(conn, user_id: int, **fields) -> int:
    if "sort" not in fields:
        fields["sort"] = conn.execute(
            "SELECT COALESCE(MAX(sort), 0) + 1 FROM defaults WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    cols = [f for f in _DEFAULT_FIELDS if f in fields]
    cur = conn.execute(
        f"INSERT INTO defaults (user_id, {', '.join(cols)}) VALUES (?, {', '.join('?' * len(cols))})",
        (user_id, *(fields[c] for c in cols)),
    )
    return cur.lastrowid


def update_default(conn, user_id: int, default_id: int, **fields) -> None:
    cols = [f for f in _DEFAULT_FIELDS if f in fields]
    conn.execute(
        f"UPDATE defaults SET {', '.join(f'{c} = ?' for c in cols)} WHERE id = ? AND user_id = ?",
        (*(fields[c] for c in cols), default_id, user_id),
    )


def reorder_defaults(conn, user_id: int, ids: list[int]) -> None:
    """Put `ids` in this order, in the places they held among all the user's defaults.

    The page may show only some defaults (filtered, grouped by kind); the others keep their places.
    """
    rows = conn.execute(
        "SELECT id FROM defaults WHERE user_id = ? ORDER BY sort, id", (user_id,)
    ).fetchall()
    order = [r[0] for r in rows]
    moved = [i for i in dict.fromkeys(ids) if i in order]
    slots = [pos for pos, i in enumerate(order) if i in set(moved)]
    for pos, default_id in zip(slots, moved):
        order[pos] = default_id
    conn.execute("BEGIN")
    try:
        conn.executemany(
            "UPDATE defaults SET sort = ? WHERE id = ? AND user_id = ?",
            [(n, default_id, user_id) for n, default_id in enumerate(order, 1)],
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def delete_default(conn, user_id: int, default_id: int) -> None:
    conn.execute("DELETE FROM defaults WHERE id = ? AND user_id = ?", (default_id, user_id))


def default_fields(conn, user_id: int, form: dict) -> dict:
    """Validated default fields from a form; raises ValueError with an error key."""
    fields = {}
    if "name" in form:
        if not form["name"].strip():
            raise ValueError("name")
        fields["name"] = form["name"].strip()
    if "kind" in form:
        if form["kind"] not in KINDS:
            raise ValueError("amount")
        fields["kind"] = form["kind"]
    if "amount" in form:
        try:
            fields["amount"] = parse_amount(form["amount"])
        except ValueError:
            raise ValueError("amount") from None
        if fields["amount"] < 0:
            raise ValueError("amount")
    if "category_id" in form:
        cid = form["category_id"]
        fields["category_id"] = own_category(conn, user_id, int(cid)) if cid.isdigit() else None
    for key in ("valid_from", "valid_until"):
        if key in form:
            value = form[key].strip() or None
            if value is not None and not is_month(value):
                raise ValueError("month")
            fields[key] = value
    if "valid_from" in fields and fields["valid_from"] is None:
        raise ValueError("month")
    if fields.get("valid_until") and fields.get("valid_from") and fields["valid_until"] < fields["valid_from"]:
        raise ValueError("month")
    if "interval_months" in form:
        fields["interval_months"] = int(form["interval_months"]) if form["interval_months"] in map(str, INTERVALS) else 1
    if "day" in form:
        day = form["day"].strip()
        fields["day"] = int(day) if day.isdigit() and 1 <= int(day) <= 31 else None
    return fields


def change_default_from(conn, user_id: int, default_id: int, month: str, **fields) -> int:
    """End the default before `month` and continue it from `month` with new values.

    Past months keep the old values; this is what validity ranges are for.
    """
    old = get_default(conn, user_id, default_id)
    if old is None:
        raise LookupError(default_id)
    if month <= old.valid_from:
        update_default(conn, user_id, default_id, **fields)
        return default_id
    values = {f: getattr(old, f) for f in _DEFAULT_FIELDS} | fields
    values["valid_from"] = month
    conn.execute("BEGIN")
    try:
        new_id = add_default(conn, user_id, **values)
        update_default(conn, user_id, default_id, valid_until=add_months(month, -1))
        # Month changes made from `month` on belong to the continuation.
        conn.execute(
            "UPDATE month_entries SET default_id = ? WHERE user_id = ? AND default_id = ? AND month >= ?",
            (new_id, user_id, default_id, month),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return new_id


# Months

def overrides(conn, user_id: int, month: str) -> list[Override]:
    rows = conn.execute(
        "SELECT id, default_id, name, kind, category_id, amount, removed, booked, booked_amount, "
        "booked_on, note, sort FROM month_entries WHERE user_id = ? AND month = ?",
        (user_id, month),
    ).fetchall()
    return [
        Override(**{**dict(r), "removed": bool(r["removed"]), "booked": bool(r["booked"])})
        for r in rows
    ]


def month_entries(conn, user_id: int, month: str) -> list[Entry]:
    return entries_for_month(defaults(conn, user_id), overrides(conn, user_id, month), month)


def start_balance_override(conn, user_id: int, month: str) -> int | None:
    row = conn.execute(
        "SELECT start_balance FROM months WHERE user_id = ? AND month = ?", (user_id, month)
    ).fetchone()
    return row[0] if row else None


def set_start_balance(conn, user_id: int, month: str, cents: int | None) -> None:
    conn.execute(
        "INSERT INTO months (user_id, month, start_balance) VALUES (?, ?, ?) "
        "ON CONFLICT (user_id, month) DO UPDATE SET start_balance = excluded.start_balance",
        (user_id, month, cents),
    )


def start_balance(conn, user_id: int, month: str) -> tuple[int, bool]:
    """(start balance, whether it was set by hand).

    Walks forward from the latest month at or before `month` with a balance set
    by hand; without one the chain starts at 0.
    """
    row = conn.execute(
        "SELECT month, start_balance FROM months WHERE user_id = ? AND month <= ? "
        "AND start_balance IS NOT NULL ORDER BY month DESC LIMIT 1",
        (user_id, month),
    ).fetchone()
    if row is None:
        return 0, False
    anchor, balance = row
    all_defaults = defaults(conn, user_id)
    m = anchor
    while m < month:
        entries = entries_for_month(all_defaults, overrides(conn, user_id, m), m)
        balance = summarize(entries, balance).balance_end
        m = add_months(m, 1)
    return balance, anchor == month


def _override_id(conn, user_id: int, month: str, key: str) -> int | None:
    """month_entries id for an entry key, creating the row for a default's first change."""
    kind, raw = key[0], key[1:]
    if not raw.isdigit():
        return None
    ref = int(raw)
    if kind == "e":
        row = conn.execute(
            "SELECT id FROM month_entries WHERE id = ? AND user_id = ? AND month = ?",
            (ref, user_id, month),
        ).fetchone()
        return row[0] if row else None
    if kind == "d":
        d = get_default(conn, user_id, ref)
        if d is None or not d.occurs_in(month):
            return None
        conn.execute(
            "INSERT OR IGNORE INTO month_entries (user_id, month, default_id) VALUES (?, ?, ?)",
            (user_id, month, ref),
        )
        return conn.execute(
            "SELECT id FROM month_entries WHERE user_id = ? AND month = ? AND default_id = ?",
            (user_id, month, ref),
        ).fetchone()[0]
    return None


_ENTRY_FIELDS = ("name", "kind", "category_id", "amount", "removed", "booked",
                 "booked_amount", "booked_on", "note")


def update_entry(conn, user_id: int, month: str, key: str, **fields) -> bool:
    entry_id = _override_id(conn, user_id, month, key)
    if entry_id is None:
        return False
    cols = [f for f in _ENTRY_FIELDS if f in fields]
    if cols:
        conn.execute(
            f"UPDATE month_entries SET {', '.join(f'{c} = ?' for c in cols)} WHERE id = ?",
            (*(fields[c] for c in cols), entry_id),
        )
    return True


def reorder_month(conn, user_id: int, month: str, keys: list[str]) -> None:
    """Order this month's entries as `keys`; other months keep the defaults' order."""
    conn.execute("BEGIN")
    try:
        for pos, key in enumerate(dict.fromkeys(keys)):
            entry_id = _override_id(conn, user_id, month, key)
            if entry_id is not None:
                conn.execute("UPDATE month_entries SET sort = ? WHERE id = ?", (pos, entry_id))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def add_entry(conn, user_id: int, month: str, name: str, kind: str, amount: int,
              category_id: int | None = None) -> int:
    return conn.execute(
        "INSERT INTO month_entries (user_id, month, name, kind, amount, category_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, month, name, kind, amount, category_id),
    ).lastrowid


# Accounts

ACCOUNT_KINDS = ("checking", "savings", "depot", "pension", "cash", "loan", "other")


def accounts(conn, user_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM accounts WHERE user_id = ? ORDER BY archived, sort, name COLLATE NOCASE",
        (user_id,),
    ).fetchall()


def own_account(conn, user_id: int, account_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM accounts WHERE id = ? AND user_id = ?", (account_id, user_id)
    ).fetchone() is not None


def add_account(conn, user_id: int, name: str, kind: str) -> int:
    return conn.execute(
        "INSERT INTO accounts (user_id, name, kind) VALUES (?, ?, ?)", (user_id, name, kind)
    ).lastrowid


def update_account(conn, user_id: int, account_id: int, **fields) -> None:
    cols = [f for f in ("name", "kind", "archived", "tax_allowance") if f in fields]
    conn.execute(
        f"UPDATE accounts SET {', '.join(f'{c} = ?' for c in cols)} WHERE id = ? AND user_id = ?",
        (*(fields[c] for c in cols), account_id, user_id),
    )


def delete_account(conn, user_id: int, account_id: int) -> None:
    conn.execute("DELETE FROM accounts WHERE id = ? AND user_id = ?", (account_id, user_id))


def balances(conn, user_id: int) -> dict[int, list[tuple[str, int, int]]]:
    """account id -> [(date, amount, snapshot id)] sorted by date."""
    rows = conn.execute(
        "SELECT b.id, b.account_id, b.date, b.amount FROM account_balances b "
        "JOIN accounts a ON a.id = b.account_id WHERE a.user_id = ? ORDER BY b.date, b.id",
        (user_id,),
    ).fetchall()
    out: dict[int, list[tuple[str, int, int]]] = {}
    for r in rows:
        out.setdefault(r["account_id"], []).append((r["date"], r["amount"], r["id"]))
    return out


def set_balance(conn, user_id: int, account_id: int, day: str, amount: int) -> bool:
    """One snapshot per account and day: a second entry for the same day replaces it."""
    if not own_account(conn, user_id, account_id):
        return False
    conn.execute("DELETE FROM account_balances WHERE account_id = ? AND date = ?", (account_id, day))
    conn.execute(
        "INSERT INTO account_balances (account_id, date, amount) VALUES (?, ?, ?)",
        (account_id, day, amount),
    )
    return True


def balance_on(conn, account_id: int, day: str) -> int:
    """The latest snapshot on or before `day`, 0 before the first one."""
    row = conn.execute(
        "SELECT amount FROM account_balances WHERE account_id = ? AND date <= ? ORDER BY date DESC, id DESC LIMIT 1",
        (account_id, day),
    ).fetchone()
    return row["amount"] if row else 0


def delete_balance(conn, user_id: int, balance_id: int) -> None:
    conn.execute(
        "DELETE FROM account_balances WHERE id = ? AND account_id IN "
        "(SELECT id FROM accounts WHERE user_id = ?)",
        (balance_id, user_id),
    )


def interest(conn, user_id: int) -> dict[int, dict[int, int]]:
    """account id -> {year: interest paid that year}."""
    rows = conn.execute(
        "SELECT i.account_id, i.year, i.amount FROM account_interest i "
        "JOIN accounts a ON a.id = i.account_id WHERE a.user_id = ? ORDER BY i.year",
        (user_id,),
    ).fetchall()
    out: dict[int, dict[int, int]] = {}
    for r in rows:
        out.setdefault(r["account_id"], {})[r["year"]] = r["amount"]
    return out


def set_interest(conn, user_id: int, account_id: int, year: int, amount: int | None) -> bool:
    """The year's interest total for an account; None removes it."""
    if not own_account(conn, user_id, account_id):
        return False
    conn.execute("DELETE FROM account_interest WHERE account_id = ? AND year = ?", (account_id, year))
    if amount is not None:
        conn.execute("INSERT INTO account_interest (account_id, year, amount) VALUES (?, ?, ?)",
                     (account_id, year, amount))
    return True


def allowance_summary(accounts, interest: dict[int, dict[int, int]], year: int) -> dict[str, int]:
    """A year's interest against the allowance assigned to each account."""
    paid = {a["id"]: interest.get(a["id"], {}).get(year, 0) for a in accounts}
    return {
        "interest": sum(paid.values()),
        "assigned": sum(a["tax_allowance"] or 0 for a in accounts),
        "left": sum(max(0, (a["tax_allowance"] or 0) - paid[a["id"]]) for a in accounts),
        "over": sum(max(0, paid[a["id"]] - (a["tax_allowance"] or 0)) for a in accounts),
    }


# API tokens

def api_tokens(conn, user_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM api_tokens WHERE user_id = ? ORDER BY name COLLATE NOCASE, id", (user_id,)
    ).fetchall()


def create_token(conn, user_id: int, name: str, permissions: dict, expires_at: str | None,
                 client_name: str | None = None) -> str:
    """Store a new token and return its secret, which is never stored itself."""
    secret, digest, hint = tokens.new_secret()
    conn.execute(
        "INSERT INTO api_tokens (user_id, name, secret_hash, secret_hint, permissions, client_name, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, name, digest, hint, json.dumps(permissions), client_name, expires_at),
    )
    return secret


def update_token(conn, user_id: int, token_id: int, name: str, permissions: dict) -> bool:
    return conn.execute(
        "UPDATE api_tokens SET name = ?, permissions = ? WHERE id = ? AND user_id = ?",
        (name, json.dumps(permissions), token_id, user_id),
    ).rowcount == 1


def regenerate_token(conn, user_id: int, token_id: int, expires_at: str | None) -> str | None:
    """A new secret and expiry for the same name and permissions; the old secret stops working."""
    secret, digest, hint = tokens.new_secret()
    changed = conn.execute(
        "UPDATE api_tokens SET secret_hash = ?, secret_hint = ?, expires_at = ? "
        "WHERE id = ? AND user_id = ? AND client_id IS NULL",
        (digest, hint, expires_at, token_id, user_id),
    ).rowcount
    return secret if changed else None


def delete_token(conn, user_id: int, token_id: int) -> None:
    conn.execute("DELETE FROM api_tokens WHERE id = ? AND user_id = ?", (token_id, user_id))


def authenticate_token(conn, secret: str, today: str | None = None,
                       now: int | None = None) -> tuple[int, dict] | None:
    """(user id, permissions) for a valid, unexpired secret; records the day it was used."""
    if not secret.startswith(tokens.PREFIX):
        return None
    today = today or date.today().isoformat()
    row = conn.execute(
        "SELECT id, user_id, permissions, expires_at, access_expires_at, last_used_on FROM api_tokens "
        "WHERE secret_hash = ?",
        (tokens.hash_secret(secret),),
    ).fetchone()
    if row is None or (row["expires_at"] and row["expires_at"] < today):
        return None
    # An OAuth access token lives an hour; its grant's refresh token issues the next one.
    if row["access_expires_at"] is not None and row["access_expires_at"] <= (now or int(time.time())):
        return None
    if row["last_used_on"] != today:
        conn.execute("UPDATE api_tokens SET last_used_on = ? WHERE id = ?", (today, row["id"]))
    return row["user_id"], json.loads(row["permissions"])
