<p align="center">
  <img src="src/tickbook/static/icon.svg" width="72" alt="">
</p>

<h1 align="center">tickbook</h1>

<p align="center">
  <b>Plan your month. Tick it off. Always know where your money stands.</b><br>
  A self-hosted household budget book for people who like their finances calm and clear.
</p>

<p align="center">
  <a href="https://github.com/KandlerLi/tickbook/releases"><img src="https://img.shields.io/github/v/release/KandlerLi/tickbook?label=release" alt="Latest release"></a>
  <a href="https://github.com/KandlerLi/tickbook/actions/workflows/ci.yml"><img src="https://github.com/KandlerLi/tickbook/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue" alt="License: PolyForm Noncommercial 1.0.0"></a>
</p>

<p align="center">
  <img src="docs/screenshots/month.png" width="800" alt="The month view: balance cards, then income and expenses, some ticked off and two marked overdue">
</p>

## ✨ Why tickbook?

Most budgeting apps want to categorise every coffee. tickbook is built
around one simple habit instead:

1. 📝 **Plan** the month's expected income and expenses once, as recurring
   defaults: salary, rent, insurance, subscriptions, savings plans.
2. ✅ **Tick off** each entry when it shows up on your bank account.
3. 💡 **Know** at a glance what your balance *should* be right now, what it
   will be at the end of the month, and how much is left over.

No bank connection, no import, no tracking. You stay in control, and it
takes a couple of minutes a week.

## 🎯 Features

- 🔁 **Defaults** for everything that repeats: monthly, quarterly,
  half-yearly or yearly, with a start and an optional end. Rent goes up in
  March? Change it *from March on*, and past months keep the old amount.
- 🗓️ **Month view** filled automatically from your defaults. Change, remove
  or add an entry for just this month, enter the actual amount when it
  differs, and drag entries into the order you like. Ticked or removed by
  mistake? Undo it. Entries past their due day are marked overdue.
- 💶 **Balance cards**: the start balance carried over from last month (or
  set by hand), balance now, end of month, and what's free.
- 🌊 **Sankey diagram** per month, from planned or actual amounts, showing
  where your money goes in your currency and percent.
- 🏦 **Accounts and net worth**: note your balances now and then, and watch
  your net worth grow in a chart. Loans count against it. Note the interest
  each account paid per year and, if you like, how much of your tax-free
  allowance is assigned to it and still left.
- 🤖 **Talk to your book**: connect claude.ai, the Claude apps, Claude
  Code (or any MCP client) and ask "what's still open this month?" or "rent
  and power arrived, power was 81.40". Fine-grained permissions decide what
  it may do.
- 🎨 **Make it yours**: light, dark or system theme, an accent colour,
  colours per category, your currency, and the number and month format you
  prefer.
- 🌍 **English, German and Chinese.**
- 📱 **Works on your phone** as well as on the desktop, and goes on the home
  screen as an app (Share → Add to Home Screen).
- 🔒 **Private by design**: one small container, one SQLite file, no
  outbound network access, no telemetry. Several people can each have their
  own book on one instance.

## 📸 Screenshots

| Where the money goes | Recurring defaults |
| --- | --- |
| ![Sankey diagram from income through categories to entries, with percentages](docs/screenshots/sankey.png) | ![Defaults page listing income and expenses with their validity](docs/screenshots/defaults.png) |
| **Accounts and net worth** | **Dark mode** |
| ![Net worth card and chart, then the list of accounts](docs/screenshots/accounts.png) | ![The month view in dark mode](docs/screenshots/month-dark.png) |

<p align="center">
  <img src="docs/screenshots/mobile.png" width="280" alt="The month view on a phone, in dark mode">
</p>

## 🚀 Try it in one minute

```sh
docker run --rm -p 8080:8080 -v tickbook-data:/data \
  -e TICKBOOK_DEV_USER=me ghcr.io/kandlerli/tickbook:1
```

Open <http://localhost:8080> and start with your first default.
`TICKBOOK_DEV_USER` signs everyone in as `me`: fine on your own machine,
never on a server.

## 🏠 Run it for real

tickbook has no login of its own. It sits behind a reverse proxy that signs
users in (Authelia, Authentik, oauth2-proxy, …) and passes the username in
a header. Every username gets its own book.

> [!WARNING]
> tickbook trusts that header completely. Make sure tickbook is reachable
> **only** through your proxy, and that the proxy sets the header on every
> request. Otherwise anyone can pretend to be any user.

The [self-hosting guide](docs/self-hosting.md) covers Docker Compose, proxy
setups, configuration, backups and updates.

## 📖 How to use it

New to tickbook? The [user guide](docs/guide.md) walks you through setting
up your defaults, your first month, and the weekly routine.

## 🏷️ Versions

tickbook follows [Semantic Versioning](https://semver.org/). Pick the image
tag that matches how you like to update:

| Tag | You get |
| --- | --- |
| `1` | new features and fixes, never a breaking change (recommended) |
| `1.0` | fixes only |
| `1.0.0` | exactly this release |
| `latest` | the newest release, including future major versions |

What changed in each release: [CHANGELOG.md](CHANGELOG.md).

## 🛠️ Development

```sh
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/pytest
TICKBOOK_DB_PATH=dev.db TICKBOOK_DEV_USER=me .venv/bin/uvicorn tickbook.app:create_app --factory --reload
```

FastAPI, Jinja2, HTMX and SQLite, with no JavaScript build step. Translations
live in `src/tickbook/locales/<lang>.json`; a missing key falls back to
English. The design and data model: [docs/design.md](docs/design.md).

**Releasing:** set the version in `pyproject.toml`, move the
`[Unreleased]` notes in `CHANGELOG.md` under the new version, merge, then
push a tag `v<version>` on `main`. CI checks that tag and version match,
publishes the image tags and creates the GitHub release from the changelog.

## 📄 License

[PolyForm Noncommercial 1.0.0](LICENSE). You may use, change and share
tickbook for any noncommercial purpose: for your own household, as a hobby,
or at a charity, school or public institution. Commercial use, such as
offering tickbook as a paid service, needs a separate license: open an
issue to ask.

Releases up to 1.9.0 were published under [AGPL-3.0](https://github.com/KandlerLi/tickbook/blob/v1.9.0/LICENSE)
and remain available under it.
