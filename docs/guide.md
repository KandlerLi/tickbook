# Using tickbook

This guide takes you from an empty book to a routine that needs a few
minutes a week. Screenshots are in the [README](../README.md#-screenshots).

## 💡 The idea in one paragraph

You describe what *should* happen with your money each month: salary in,
rent out, insurance out, a savings plan out. Those are your **defaults**.
tickbook fills every month from them. Whenever your bank account shows one
of those entries, you **tick it off**. tickbook then knows what your
balance should be right now and at the end of the month, so a quick look at
your bank app tells you whether everything is on track.

## 1️⃣ Set up categories

Open **Settings** from the menu under your name, top right, and add a few
categories, such as *Housing*, *Groceries*, *Mobility*, *Insurance*,
*Subscriptions*, *Savings*, *Leisure*. They group your expenses in the
diagram. Tap a category to give it a colour of your own. Five to ten
categories are plenty; you can add more any time.

While you're there, pick your language, the currency (only its symbol is
shown, nothing is converted), the number format (1.234,56 or 1,234.56, by
default the language's; with a decimal comma the symbol goes after the
amount, otherwise before it), the month format, light or dark mode
and an accent colour. Date fields use your browser's date picker, so their
format follows the language your browser or phone runs in.

## 2️⃣ Add your defaults

Open **Defaults** and use **+** to add everything that repeats:

- **Name, type and amount**: *Salary*, income, 3,450.00.
- **Category**, for expenses.
- **Valid from**: the first month it applies. **Valid until**: leave empty
  if it has no end.
- **Interval**: monthly, quarterly, half-yearly or yearly. A yearly default
  appears every twelve months counted from its *valid from* month: car tax
  valid from March shows up every March.
- **Day**: optional, the day of the month it usually arrives. Once that day
  has passed and the entry is still open, the month view marks it as
  overdue ("due 2 days ago"), so you know to check your bank account.

A few tips:

- 🛒 **Variable spending** such as groceries or fuel: add one default with
  the amount you budget for it per month.
- 🐷 **Savings** (a savings plan, money set aside): add them as expenses with
  a *Savings* category. They leave your checking account, which is what
  tickbook tracks.
- 📅 **Something expected once**, like a tax refund in July: a default with
  the same month as *valid from* and *valid until*.

Drag the handle ⠿ on the left of an entry to put your defaults in the order
you like; with a keyboard, focus the handle and use the arrow keys. Every
month uses this order unless you reorder that month yourself.

## 3️⃣ Start your first month

Open **Month**. It's already filled from your defaults.

Tap the **Start balance** card and enter what your checking account holds
at the start of the month (or right now, if you start mid-month and tick
off what has already happened). From then on, each month starts with the
previous month's expected end balance automatically.

## 4️⃣ The routine: tick things off

Whenever you look at your bank account, open tickbook and tick off what
has arrived or left:

- ✅ **Tick** the box next to an entry once it's booked.
- ✏️ **Different amount?** The electricity bill was 81.40 instead of 74.00:
  tick it, then tap the entry and enter the **actual amount**. The month
  shows both.
- ➖ **Not happening this month?** Tap the entry and choose **Remove for this
  month**. You can restore it later.
- ➕ **Something unplanned?** Use **+** on the month page to add an entry for
  this month only. It's marked *one-off*.
- 🔀 **Reorder** entries for this month by dragging, without touching your
  defaults.
- ↩️ **Tapped the wrong one?** After ticking, unticking or removing an
  entry, the message at the bottom offers **Undo** for a few seconds.

Changes you make in a month stay in that month. Your defaults are never
touched by them.

## 5️⃣ Read the cards

| Card | Meaning |
| --- | --- |
| **Start balance** | carried over from last month, or *set by hand* (tap the card to change it). |
| **Balance now** | start balance plus everything ticked off. Compare it with your bank account: if they match, you're on track. |
| **End of month** | balance now plus everything still open, with planned amounts. "7 open" says how many entries haven't been ticked yet. |
| **Free** | the month's income minus its expenses: what's left to spend or save. Ticked entries count with their actual amounts, open ones with planned. |

If *Balance now* and your bank don't match, something happened that isn't
in tickbook yet: a forgotten one-off, or an amount that differed. When the
plan has drifted too far, set the start balance by hand again.

## 6️⃣ When things change

Rent goes up, a subscription ends, you get a raise. On the **Defaults**
page, tap the entry:

- **Change from month**: the new amount applies from the month you choose;
  earlier months keep the old one. Use this for real changes.
- **End after month**: the default stops after that month (a cancelled
  subscription).
- **Correct**: changes the default in *every* month, past ones included.
  Use it only to fix a typo or a wrong amount.

The **Valid in** filter shows which defaults apply in a given month;
expired defaults are hidden until you ask for them.

## 7️⃣ See where the money goes

On the month page, switch from **List** to **Diagram**. The Sankey diagram
flows from your income through the total to your categories and the
entries in them, with each part in your currency and as a share of the total.

- **Planned** shows the whole month with planned amounts.
- **Actual** shows only what you've ticked off, with actual amounts.

What's left over appears as *Free*; if you plan to spend more than comes
in, it shows the *Shortfall* instead.

## 8️⃣ Track your net worth

**Accounts** is separate from the monthly plan. Add your accounts (checking,
savings, brokerage, pension, cash, loans) and now and then note their
balances, for example on the first of each month. tickbook shows the
latest balance of each, your total net worth, and how it changed over the
last 12 months or all time.

- Enter **loans** with a negative balance (−6,250.00), so they count against
  your net worth.
- A second balance for the same day replaces the first.
- Instead of a new balance (**=**) you can **+** add or **−** subtract an
  amount, for example a deposit: tickbook starts from the balance on that day.
- **Archive** an account you've closed: it no longer counts, but its history
  stays.
- **Interest**: in an account's *Interest* tab, note what it has paid this
  year so far and update the total when more comes in. The accounts page
  sums up this year's interest.
- **Tax-free allowance** (optional, e.g. a German *Freistellungsauftrag*):
  enter your yearly allowance under *Settings → Language & region*, then
  assign parts of it to accounts in their *Edit* tab. The accounts page shows
  how much is assigned, how much is still left and how much interest went
  above an account's allowance. Leave the setting empty and none of it shows.

## 🤖 Use tickbook with Claude (MCP)

tickbook has an MCP server, so an AI assistant can read your book and, if
you allow it, tick things off for you: "What's still open in December?",
"Rent and electricity arrived, electricity was 81.40", "How did my net
worth develop this year?".

### claude.ai and the Claude apps

1. In Claude, open **Settings → Connectors → Add custom connector**.
2. Enter your tickbook address followed by `/mcp`
   (`https://tickbook.example.com/mcp`) and leave the advanced settings
   empty.
3. Choose **Connect**. Claude opens tickbook: sign in if asked, pick the
   **permissions** (they start at read-only) and choose **Allow**.

The connector then works in claude.ai, Claude Desktop and the phone app.
It shows up in **Settings → API tokens** under the app's name, where you
can change its permissions or revoke it. It renews its access itself and
stays connected until you revoke it, or for 90 days after it was last used.

### Claude Code and other MCP clients with a token

1. Open **Settings → API tokens** and choose **New token**.
2. Give it a name and pick its **permissions** per area:
   - **Months**: *Read*, *Tick off* (book entries and enter actual amounts)
     or *Read and write* (also change, remove and add entries for a month,
     and set the start balance).
   - **Defaults** and **Accounts**: *Read* or *Read and write*.
3. Choose when it **expires**, then **Create token**. Copy the token right
   away: it's shown only once. The page also shows the ready-made command
   for Claude Code.

You can change a token's name and permissions any time, **regenerate** it
(a new secret with a new expiry, same permissions) or **revoke** it. The
list shows when each token was last used.

A few things to know:

- Tokens can never delete anything or change your settings. What an
  assistant removes from a month can be restored.
- Start with read-only. Names and notes of your entries reach the assistant,
  and text in them could steer it.
- Claude Code can also connect without a token: `claude mcp add --transport
  http tickbook https://tickbook.example.com/mcp`, then `/mcp` in Claude
  Code signs you in through the same consent page.

## ❓ Questions

**Does tickbook connect to my bank?** No. Everything is entered by hand, on
purpose: it keeps your bank credentials out of it and keeps you aware of
your money.

**Can several people use one instance?** Yes. Each username your proxy
signs in gets its own, separate book. A shared household book means
sharing one login.

**What if I forget to tick things off for a while?** Nothing breaks. Catch
up whenever you like, or set the start balance by hand and carry on.
