# tickbook design

tickbook is a self-hosted household budget book built around one habit:
plan the month's expected income and expenses, then tick each entry off
when it actually shows up on the bank account. At any point it tells you
what the account balance *should* be, and what it will be at the end of
the month.

## Goals

- A **month view** filled automatically from recurring **defaults**, then
  editable per month (change, remove or add entries).
- **Ticking off** an entry when it is booked, with the actual amount if it
  differs from the planned one.
- The **expected balance** now and at month end.
- A **Sankey diagram** per month, from planned or actual amounts.
- An **accounts overview**: balances per account over time, and total net
  worth.
- Multiple users, each with their own data, behind a reverse proxy that
  does the authentication.
- UI in German, English and Chinese.
- One container, one SQLite file, no outbound network access.

## Non-goals (for now)

- Bank connections (FinTS, PSD2, CSV import). Everything is entered by hand.
- Budgets for variable spending (groceries etc.); the remainder after all
  planned entries is shown as one "free" amount.
- Own login. Authentication is the reverse proxy's job.
- Importing spreadsheets.

## Concepts

### Amounts and kinds

Amounts are stored as integer cents, always positive. The sign comes from
the entry's **kind**:

| kind | effect on the checking account |
|---|---|
| `income` | + |
| `expense` | − |

Every entry has a **category** (e.g. Housing, Media, Savings). Categories
are per user and group the Sankey diagram.

### Defaults

A default is a recurring planned entry:

| field | meaning |
|---|---|
| name, kind, category, amount | what is planned |
| `valid_from` | first month (`YYYY-MM`) it applies to |
| `valid_until` | last month it applies to; empty means open-ended |
| `interval_months` | 1 = monthly, 3 = quarterly, 6 = half-yearly, 12 = yearly |
| `day` | optional day of month, informational |
| `sort` | position, set by dragging on the defaults page |

A default occurs in month `m` when `valid_from <= m <= valid_until` and
`months_between(valid_from, m) % interval_months == 0`. A one-off planned
entry (a refund expected in a given month, an annual bonus) is a default
with `valid_from == valid_until`.

**Changing a default from a month on** ("gas goes up to 188 € from
November") ends the old default in the previous month and creates a new
one starting in that month. Past months keep the old value; this is what
the validity range is for. Editing a default in place rewrites history and
is offered only as an explicit "correct" action.

### Months

A month is **not** a copy of the defaults. Its entries are computed every
time from the defaults valid in that month, with the user's per-month
changes applied on top. Only those changes are stored, as **month
entries**:

- an override of a default's occurrence (other name/amount/category, or
  removed for this month only),
- an extra entry that has no default,
- the booking state of either: `booked`, `booked_amount`, `booked_on`,
- a position (`sort`) once entries are dragged into another order in this
  month.

Entries are listed by kind, then in the defaults' order; a month whose
entries were dragged uses its own order instead, and anything added after
that (a new default, an extra entry) goes to the end.

Because of that, a change to the defaults automatically shows up in every
month in its validity range, including months already opened, while
anything edited by hand in a month stays as it is.

### Balance

Each month has a **start balance**: the previous month's expected end
balance, unless the user overrides it with the real balance (needed for the
first month, and useful whenever the plan drifted from reality).

- **Expected balance now** = start + booked income − booked expenses,
  using the booked (actual) amount.
- **Expected end balance** = expected balance now + open income − open
  expenses, using the planned amount.
- **Free** = income − expenses for the whole month; the Sankey's
  remainder node.

### Accounts

A list of accounts per user (checking, overnight savings, brokerage,
pension depot, …), each with dated **balance snapshots** entered by hand.
The overview shows the latest balance per account, the total, and the total
over time. Savings entries in the month view do not post to accounts
automatically (possible later through an optional target account on the
default).

## Data model

All tables carry `user_id`. Months are `TEXT` `YYYY-MM`, money is `INTEGER`
cents.

```text
users           id, username (from the proxy header, unique), locale, created_at
categories      id, user_id, name, sort
defaults        id, user_id, name, kind, category_id, amount,
                valid_from, valid_until NULL, interval_months, day NULL, sort
month_entries   id, user_id, month, default_id NULL,
                name NULL, kind NULL, category_id NULL, amount NULL,  -- NULL = take the default's
                removed BOOL, booked BOOL, booked_amount NULL, booked_on NULL, note NULL,
                sort NULL                                               -- NULL = the defaults' order
                UNIQUE (user_id, month, default_id)
months          user_id, month, start_balance NULL                      -- only stored when overridden
accounts        id, user_id, name, kind, archived BOOL, sort
account_balances id, account_id, date, amount
```

`month_entries` with `default_id NULL` are the extra entries; those must
have name, kind and amount set.

Schema versions are tracked with SQLite's `PRAGMA user_version` and plain
SQL migration files applied in order on startup.

## Views

- **Month** (`/m/2026-12`, default: current month): entries grouped income
  first, then expenses; a tick box per entry; inline edit of
  the actual amount; add an extra entry; totals; start balance (editable),
  expected balance now, expected end balance, free amount. Previous/next
  month navigation. Usable on a phone.
- **Defaults**: list with validity, filter "valid in month X", create,
  "change from month", end, correct.
- **Sankey** (`/m/2026-12/sankey`): income → total → categories → entries,
  remainder as "Free"; toggle planned/actual.
- **Accounts** (`/accounts`): net worth now and its change over the shown
  range (12 months or all), a net-worth chart, accounts with latest balance
  and a sparkline; a dialog per account to enter a balance (one per day),
  see and delete its history, rename, change the kind or archive it.
- **Settings**: language, categories.

## Architecture

- Python 3.13, FastAPI, Jinja2 templates, standard-library `sqlite3`.
- Plain HTML forms with POST-redirect-GET, so everything works without
  JavaScript; HTMX's `hx-boost` turns them into in-place updates.
- The Sankey is laid out on the server (`sankey.py`, a stacked layout per
  column, enough because the flows form a tree) and rendered as inline SVG,
  coloured by CSS classes so theme and category colours apply.
- HTMX is vendored and served by the app: no CDN, a strict
  Content-Security-Policy and no outbound traffic.
- i18n with one JSON catalog per language (`de`, `en`, `zh`), missing keys
  falling back to English; language from the user's setting, then
  `Accept-Language`, then `TICKBOOK_DEFAULT_LOCALE`.
- SQLite in WAL mode on a persistent volume; a single replica.

### Authentication

tickbook trusts a username header set by the reverse proxy
(`TICKBOOK_AUTH_HEADER`, default `Remote-User`, as set by Authelia's
forward-auth). A user is created on their first request.

This is only safe when the app is reachable **solely** through that proxy
and the proxy overwrites the header on every request. Deployments must
enforce both (network policy, proxy config). Without the header the app
answers 401, unless `TICKBOOK_DEV_USER` is set for local development.

State-changing requests whose `Sec-Fetch-Site` is `cross-site` or
`same-site` are refused, so another site (or another subdomain behind the
same proxy login) cannot submit forms on the user's behalf.

### Configuration

| variable | default | |
|---|---|---|
| `TICKBOOK_DB_PATH` | `/data/tickbook.db` | SQLite file |
| `TICKBOOK_AUTH_HEADER` | `Remote-User` | trusted username header |
| `TICKBOOK_DEV_USER` | unset | fixed user, local development only |
| `TICKBOOK_DEFAULT_LOCALE` | `en` | fallback language |

### Container

Non-root user, read-only root filesystem, writes only to `/data` (and
`/tmp`), listens on 8080, `/healthz` for probes. Image published to
`ghcr.io/kandlerli/tickbook`.

## Deployment (reference: KandlerLi/k3s-apps)

- Deployment with one replica, `Recreate` strategy, PVC for `/data`.
- Ingress through Traefik with Authelia forward-auth on the whole host; no
  unauthenticated paths.
- NetworkPolicy: ingress only from Traefik, no egress.
- Backup: a nightly CronJob takes an online SQLite snapshot (`sqlite3`
  backup API, `integrity_check`), gzips it to the backup disk and keeps 14
  days, the same pattern as Vikunja.

## Milestones

1. Skeleton: app, schema, auth header, container, CI (tests, image build).
2. Defaults and month view with ticking and balance.
3. Sankey per month.
4. Accounts and net worth.
5. Translations de/en/zh.
6. k3s deployment, backup, then retire the old Sankey export job.
