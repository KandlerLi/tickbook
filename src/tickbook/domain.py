"""Pure month logic: which entries a month has and what the balance should be."""

import calendar
import re
from dataclasses import dataclass, replace
from datetime import date

KINDS = ("income", "expense")
# 1.234,56 and 1,234.56; a user without a choice gets their language's.
NUMBER_FORMATS = ("comma", "point")
# Shown next to amounts only: tickbook never converts between them.
CURRENCIES = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF", "CNY": "¥", "SEK": "kr", "NOK": "kr",
              "DKK": "kr", "PLN": "zł", "CZK": "Kč"}
DEFAULT_CURRENCY = "EUR"
NBSP = "\u00a0"
INTERVALS = (1, 3, 6, 12)
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def is_month(value: str) -> bool:
    return bool(_MONTH_RE.match(value))


def month_index(month: str) -> int:
    year, mon = month.split("-")
    return int(year) * 12 + int(mon) - 1


def month_from_index(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def add_months(month: str, delta: int) -> str:
    return month_from_index(month_index(month) + delta)


def current_month(today: date | None = None) -> str:
    today = today or date.today()
    return f"{today.year:04d}-{today.month:02d}"


@dataclass(frozen=True)
class Default:
    id: int
    name: str
    kind: str
    category_id: int | None
    amount: int
    valid_from: str
    valid_until: str | None
    interval_months: int = 1
    day: int | None = None
    sort: int = 0

    def occurs_in(self, month: str) -> bool:
        if month < self.valid_from or (self.valid_until and month > self.valid_until):
            return False
        return (month_index(month) - month_index(self.valid_from)) % self.interval_months == 0


@dataclass(frozen=True)
class Override:
    """A stored month_entries row: a change to a default's occurrence, or an extra entry."""

    id: int
    default_id: int | None
    name: str | None = None
    kind: str | None = None
    category_id: int | None = None
    amount: int | None = None
    removed: bool = False
    booked: bool = False
    booked_amount: int | None = None
    booked_on: str | None = None
    note: str | None = None
    sort: int | None = None


@dataclass(frozen=True)
class Entry:
    key: str
    default_id: int | None
    name: str
    kind: str
    category_id: int | None
    amount: int
    booked: bool = False
    booked_amount: int | None = None
    booked_on: str | None = None
    note: str | None = None
    removed: bool = False
    day: int | None = None
    sort: int = 0
    # Position set by dragging in this month; ahead of the defaults' order when set.
    month_sort: int | None = None

    @property
    def effective_amount(self) -> int:
        """The booked amount once ticked off, else the planned one."""
        if self.booked and self.booked_amount is not None:
            return self.booked_amount
        return self.amount

    @property
    def sign(self) -> int:
        return 1 if self.kind == "income" else -1


def days_overdue(entry: Entry, month: str, today: date) -> int:
    """Days an open entry is past its due day; a day beyond the month's end means its last day."""
    if entry.day is None or entry.booked or entry.removed:
        return 0
    year, mon = map(int, month.split("-"))
    due = date(year, mon, min(entry.day, calendar.monthrange(year, mon)[1]))
    return max((today - due).days, 0)


def entries_for_month(
    defaults: list[Default], overrides: list[Override], month: str
) -> list[Entry]:
    """All entries of a month, removed ones included (flagged), sorted for display."""
    by_default = {o.default_id: o for o in overrides if o.default_id is not None}
    entries = []
    for d in defaults:
        if not d.occurs_in(month):
            continue
        entry = Entry(
            key=f"d{d.id}",
            default_id=d.id,
            name=d.name,
            kind=d.kind,
            category_id=d.category_id,
            amount=d.amount,
            day=d.day,
            sort=d.sort,
        )
        o = by_default.get(d.id)
        if o:
            entry = _apply(entry, o)
        entries.append(entry)
    for o in overrides:
        if o.default_id is None:
            entries.append(
                _apply(
                    Entry(key=f"e{o.id}", default_id=None, name="", kind="expense",
                          category_id=None, amount=0, sort=10_000),
                    o,
                )
            )
    kind_order = {k: i for i, k in enumerate(KINDS)}
    entries.sort(key=lambda e: (kind_order[e.kind], e.month_sort is None, e.month_sort or 0,
                                e.sort, e.name.lower()))
    return entries


def _apply(entry: Entry, o: Override) -> Entry:
    return replace(
        entry,
        name=o.name if o.name is not None else entry.name,
        kind=o.kind if o.kind is not None else entry.kind,
        category_id=o.category_id if o.category_id is not None else entry.category_id,
        amount=o.amount if o.amount is not None else entry.amount,
        removed=o.removed,
        booked=o.booked,
        booked_amount=o.booked_amount,
        booked_on=o.booked_on,
        note=o.note,
        month_sort=o.sort,
    )


@dataclass(frozen=True)
class Summary:
    start_balance: int
    income: int
    expense: int
    balance_now: int
    balance_end: int
    open_count: int

    @property
    def free(self) -> int:
        return self.income - self.expense


def summarize(entries: list[Entry], start_balance: int) -> Summary:
    active = [e for e in entries if not e.removed]
    totals = {k: sum(e.effective_amount for e in active if e.kind == k) for k in KINDS}
    booked = sum(e.sign * e.effective_amount for e in active if e.booked)
    open_ = sum(e.sign * e.amount for e in active if not e.booked)
    return Summary(
        start_balance=start_balance,
        income=totals["income"],
        expense=totals["expense"],
        balance_now=start_balance + booked,
        balance_end=start_balance + booked + open_,
        open_count=sum(1 for e in active if not e.booked),
    )


def parse_amount(text: str) -> int:
    """'1.170,50', '1170.5', '1,170.50' or '23' to cents; raises ValueError."""
    s = text.strip().replace(" ", "").replace("'", "")
    for symbol in sorted({*CURRENCIES, *CURRENCIES.values()}, key=len, reverse=True):
        s = s.replace(symbol, "")
    if not s:
        raise ValueError("empty amount")
    negative = s.startswith("-")
    s = s.lstrip("+-")
    pos = max(s.rfind("."), s.rfind(","))
    whole, frac = s, ""
    if pos != -1:
        sep = s[pos]
        both = "." in s and "," in s
        # A single separator followed by exactly three digits is a thousands separator.
        if both or (s.count(sep) == 1 and len(s) - pos - 1 != 3):
            whole, frac = s[:pos], s[pos + 1:]
    groups = re.split(r"[.,]", whole)
    if any(len(g) != 3 for g in groups[1:]):
        raise ValueError(f"invalid amount: {text!r}")
    whole = "".join(groups)
    if not (whole or frac) or not (whole.isdigit() or whole == "") or not (
        frac.isdigit() or frac == ""
    ) or len(frac) > 2:
        raise ValueError(f"invalid amount: {text!r}")
    cents = int(whole or "0") * 100 + int((frac + "00")[:2])
    return -cents if negative else cents


def format_percent(part: int, whole: int, comma: bool = True, spaced: bool = True) -> str:
    """part's share of whole, one decimal; spaced puts a space before the sign, as German does."""
    value = f"{part / whole * 100:.1f}" if whole else "0.0"
    if comma:
        value = value.replace(".", ",")
    return f"{value} %" if spaced else f"{value}%"


def format_amount(cents: int, comma: bool = True) -> str:
    sign = "−" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    grouped = f"{whole:,}"
    if comma:
        return f"{sign}{grouped.replace(',', '.')},{frac:02d}"
    return f"{sign}{grouped}.{frac:02d}"


def format_money(cents: int, comma: bool = True, currency: str = DEFAULT_CURRENCY, whole: bool = False) -> str:
    """An amount with its currency: after it with a decimal comma (1.170,50 €), before it otherwise (€1,170.50)."""
    symbol = CURRENCIES.get(currency, CURRENCIES[DEFAULT_CURRENCY])
    text = format_amount(abs(cents), comma)
    if whole:
        text = text[:-3]
    sign = "−" if cents < 0 else ""
    if comma:
        return f"{sign}{text}{NBSP}{symbol}"
    return f"{sign}{symbol}{NBSP if symbol[-1].isalpha() else ''}{text}"


def format_amount_input(cents: int | None, comma: bool = False) -> str:
    """An amount as a form field takes it back, without grouping: "81,40" or "81.40"."""
    if cents is None:
        return ""
    text = f"{cents / 100:.2f}"
    return text.replace(".", ",") if comma else text
