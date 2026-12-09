# Changelog

All notable changes to tickbook. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and tickbook uses
[Semantic Versioning](https://semver.org/): a major version changes when an
update needs you to act (a removed setting, a migration you can't go back
from), a minor version adds features, a patch version fixes bugs.

## [Unreleased]

## [1.11.1] - 2026-12-09

### Changed

- Entering a balance picks =, + or − in a compact switch right in front of
  the amount, instead of three large options.

### Fixed

- After an update the browser loads the new stylesheet and script instead of
  keeping the old ones, which left the new *Interest* tab empty and the
  balance options misdrawn.

## [1.11.0] - 2026-12-09

### Added

- Entering an account balance can add to or subtract from the balance on that
  day instead of replacing it.
- Accounts have an *Interest* tab for the interest paid per year, and the
  accounts page sums up this year's interest.
- Optional tax-free allowance (e.g. a German Freistellungsauftrag): set your
  yearly allowance in the settings, assign parts of it to accounts, and see
  how much is left and how much interest went above it.
- MCP: `list_accounts` returns interest per year and the tax-free allowance;
  `set_interest` sets an account's interest for a year.

### Fixed

- The "Archived" checkbox in an account's edit tab sits next to its label
  again instead of stretching across the dialog.

## [1.10.0] - 2026-12-06

### Added

- Amount fields group thousands as you type (1.170,50 or 1,170.50, following
  the number format), and filled-in amounts show the grouping too.

### Changed

- A top bar carries the logo and your name and initial. The menu that opens
  there holds the settings, moved from the sidebar and the bottom tab bar,
  and "About tickbook" with the version, moved from the settings page.
- The settings are grouped into fewer cards: language and region (language,
  currency, number and month format), appearance, categories, API tokens.
- tickbook is now licensed under the PolyForm Noncommercial License 1.0.0
  instead of AGPL-3.0: free for any noncommercial use, commercial use needs
  a separate license. Releases up to 1.9.0 remain available under AGPL-3.0.

## [1.9.0] - 2026-12-06

### Added

- A currency setting: euro, US dollar, pound, Swiss franc, yuan, Swedish,
  Norwegian and Danish krone, złoty or Czech koruna. Only the symbol
  changes; amounts are never converted. get_month names the currency.
- Amount fields show the currency symbol.

### Changed

- With the 1,234.56 number format the symbol now goes before the amount
  (€1,170.50); with 1.234,56 it stays after it (1.170,50 €).

## [1.8.0] - 2026-12-06

### Added

- A number format setting: 1.234,56 or 1,234.56, by default the language's.

### Fixed

- Amount fields were always filled with a decimal point ("81.40"), even in
  German. They now follow the number format ("81,40"); either separator
  still works when typing.

## [1.7.2] - 2026-12-06

### Fixed

- On a phone, opening a dialog no longer brings up the keyboard: the first
  field is focused only with a mouse or trackpad.
- On an iPhone, focusing a field no longer zooms in, which also made dialogs
  look wider than the screen. Fields use at least 16px text, and the page
  doesn't zoom by pinching or double-tapping, like an app.

## [1.7.1] - 2026-12-06

### Fixed

- Behind a login proxy, an iPhone still showed a letter instead of the
  tickbook icon on the home screen: iOS loads the icon without the login
  cookie and got the login page. The icon is now part of the page itself.

## [1.7.0] - 2026-12-06

### Added

- tickbook can go on a phone's home screen as an app: it shows the tickbook
  icon instead of a letter, opens without the browser bar, and always starts
  at the current month instead of the month it was added from. On an iPhone,
  remove an icon added before this version and add it again.

## [1.6.0] - 2026-12-06

### Added

- Deleting a one-off entry offers to undo it, like removing any other
  entry. A deleted one-off is kept as removed and hidden from the month
  view, so undo brings it back with its amount, note and booking.

## [1.5.0] - 2026-12-06

### Added

- An open entry whose day has passed shows as overdue ("due 2 days ago"),
  and the end-of-month card counts them ("4 open · 2 overdue"). A day past
  the end of a short month counts as its last day. Entries without a day
  are never overdue.
- The MCP tool `get_month` returns `days_overdue` for each entry.

## [1.4.0] - 2026-12-06

### Changed

- The month's summary cards read in order: start balance, balance now, end
  of month, free. The start balance card shows a pencil, so it is clear it
  can be edited.
- The "Free" card explains itself: income − expenses.

## [1.3.0] - 2026-12-05

### Added

- After ticking, unticking or removing an entry, a toast offers to undo it
  for a few seconds. Undoing an untick brings back the actual amount and
  booking date the entry had.

### Fixed

- The totals on the defaults page counted a yearly or half-yearly default
  as if it were due every month. Without a month filter they now show an
  average month of the defaults valid now (a yearly one counts a twelfth),
  marked "per month". With a month filter they still show exactly what
  that month gets.

## [1.2.0] - 2026-12-05

### Added

- claude.ai, Claude Desktop and the Claude apps can connect as a custom
  connector: tickbook is now an OAuth 2.1 authorization server for its MCP
  endpoint (client registration, authorization code with PKCE, refresh
  tokens that rotate on every use). Connecting shows a consent page behind
  your proxy's login, where you choose the app's permissions.
- A connected app appears in the API tokens list with its name, and is
  edited or revoked like a token. It renews its access itself and stays
  connected until you revoke it, or for 90 days after its last renewal.

### Changed

- The MCP endpoint's 401 now points at its OAuth metadata
  (`resource_metadata`), which OAuth clients follow.
- Self-hosting: the paths that bypass the proxy's login are now `/mcp`,
  `/oauth/register`, `/oauth/token` and `/.well-known/oauth-*`
  (see docs/self-hosting.md). `/oauth/authorize` stays behind it.

## [1.1.1] - 2026-12-05

### Fixed

- A newly created or regenerated API token now appears right in the API
  tokens section, scrolled into view and selected. It used to appear at the
  top of the page, out of sight after creating it further down.

## [1.1.0] - 2026-12-05

### Added

- An MCP server at `/mcp`, so AI assistants such as Claude Code can read
  the book and, if allowed, tick entries off or change the plan. 19 tools
  cover months, defaults and accounts; there are no delete tools.
- API tokens on the settings page with permissions per area (months: read,
  tick off, or read and write; defaults and accounts: read, or read and
  write) and an expiry. Name and permissions can be changed later; a token
  can be regenerated or revoked, and shows when it was last used. Only a
  hash of each token is stored.

### Self-hosting

- To use MCP, let `/mcp` bypass your proxy's login (see the self-hosting
  guide). It accepts only API tokens and ignores the username header.

## [1.0.1] - 2026-12-05

### Fixed

- Negative amounts (a loan's balance, a negative net worth or month-end
  balance) use the same minus sign as the rest of the app.

## [1.0.0] - 2026-12-05

The first release.

### Added

- Defaults: recurring planned income and expenses with a validity range and
  a monthly, quarterly, half-yearly or yearly interval. Change one from a
  given month on, end it, or correct it in every month.
- Month view, filled from the defaults valid in that month: tick entries off
  when they are booked, with the actual amount if it differs; change, remove
  or add entries for one month only.
- Balance now, at the end of the month and what is left over, with a start
  balance carried over from the previous month or set by hand.
- Totals per kind next to the Income and Expenses headings.
- Drag-and-drop ordering (mouse, touch or keyboard) for defaults and for a
  single month.
- A Sankey diagram per month from planned or actual amounts, with each
  node's share in percent.
- Accounts: dated balances per account, net worth and its history as a
  chart, archived accounts.
- Categories with their own colours; light, dark and system theme, an
  accent colour, and a choice of month formats.
- English, German and Chinese.
- Multiple users behind an authenticating reverse proxy, one SQLite file,
  no outbound network access.
- The version is shown on the settings page.

[Unreleased]: https://github.com/KandlerLi/tickbook/compare/v1.11.1...HEAD
[1.11.1]: https://github.com/KandlerLi/tickbook/compare/v1.11.0...v1.11.1
[1.11.0]: https://github.com/KandlerLi/tickbook/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/KandlerLi/tickbook/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/KandlerLi/tickbook/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/KandlerLi/tickbook/compare/v1.7.2...v1.8.0
[1.7.2]: https://github.com/KandlerLi/tickbook/compare/v1.7.1...v1.7.2
[1.7.1]: https://github.com/KandlerLi/tickbook/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/KandlerLi/tickbook/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/KandlerLi/tickbook/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/KandlerLi/tickbook/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/KandlerLi/tickbook/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/KandlerLi/tickbook/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/KandlerLi/tickbook/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/KandlerLi/tickbook/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/KandlerLi/tickbook/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/KandlerLi/tickbook/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/KandlerLi/tickbook/releases/tag/v1.0.0
