# tickbook

A self-hosted household budget book built around one habit: plan the
month's expected income and expenses, then tick each entry off when it
shows up on your bank account. tickbook tells you what the balance should
be right now and at the end of the month.

- **Defaults**: recurring entries (rent, salary, subscriptions, savings
  plans) with a validity range (`from`/`until`, or open-ended) and an
  interval of 1, 3, 6 or 12 months. A one-off expected entry is a default
  valid for a single month. Drag them into the order you want.
- **Month view**: filled from the defaults valid in that month; change,
  remove, add or reorder entries for that month only; tick entries off,
  with the actual amount when it differs.
- **Balance**: a start balance carried over from the previous month (or set
  by hand), the expected balance now, at month end, and what's left over.
- **Diagram**: a Sankey per month (income → total → categories → entries,
  plus what's left or missing), from planned or actual amounts.
- **Accounts**: balances per account entered by date, your net worth and
  its history as a chart; loans count negative, archived accounts drop out.
- German, English and Chinese UI, light and dark mode; works on a phone.
- One container, one SQLite file, no outbound network access.

Design: [docs/design.md](docs/design.md).

## Running it

tickbook has no login of its own. It expects a reverse proxy that
authenticates users and passes the username in a header (Authelia,
Authentik, oauth2-proxy, …).

```sh
docker run -p 8080:8080 -v tickbook-data:/data \
  -e TICKBOOK_DEV_USER=me ghcr.io/kandlerli/tickbook:main
```

`TICKBOOK_DEV_USER` skips the header and is for trying it out locally only.

> **Security:** tickbook trusts the auth header blindly. Make sure the app
> is reachable **only** through your proxy (e.g. a network policy or a
> private network) and that the proxy overwrites the header on every
> request. Otherwise anyone can claim to be any user.

| Variable | Default | |
|---|---|---|
| `TICKBOOK_DB_PATH` | `/data/tickbook.db` | SQLite database file |
| `TICKBOOK_AUTH_HEADER` | `Remote-User` | header carrying the username |
| `TICKBOOK_DEV_USER` | unset | fixed user, local development only |
| `TICKBOOK_DEFAULT_LOCALE` | `en` | fallback language (`en`, `de`, `zh`) |

Back up the database with SQLite's online backup (`sqlite3 tickbook.db
".backup out.db"`), not by copying the file while the app runs.

## Development

```sh
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/pytest
TICKBOOK_DB_PATH=dev.db TICKBOOK_DEV_USER=me .venv/bin/uvicorn tickbook.app:create_app --factory --reload
```

Translations live in `src/tickbook/locales/<lang>.json`; a missing key
falls back to English.

## License

[AGPL-3.0](LICENSE)
