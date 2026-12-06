from datetime import date

import pytest

from tickbook.domain import (
    Default, Entry, Override, add_months, days_overdue, entries_for_month, format_amount, format_amount_input,
    format_date_input, parse_amount, parse_date, summarize,
)


def d(id, name="X", kind="expense", amount=1000, valid_from="2026-01", valid_until=None, interval=1):
    return Default(id=id, name=name, kind=kind, category_id=None, amount=amount,
                   valid_from=valid_from, valid_until=valid_until, interval_months=interval)


def test_add_months_crosses_years():
    assert add_months("2026-12", 1) == "2027-01"
    assert add_months("2026-01", -1) == "2025-12"


@pytest.mark.parametrize("month,expected", [
    ("2025-12", False), ("2026-01", True), ("2026-06", True), ("2026-07", False),
])
def test_validity_range(month, expected):
    assert d(1, valid_from="2026-01", valid_until="2026-06").occurs_in(month) is expected


def test_open_ended_default_never_stops():
    assert d(1, valid_from="2026-01").occurs_in("2040-05")


@pytest.mark.parametrize("month,expected", [
    ("2026-02", True), ("2026-03", False), ("2026-05", True), ("2027-02", True),
])
def test_quarterly_interval_counts_from_valid_from(month, expected):
    assert d(1, valid_from="2026-02", interval=3).occurs_in(month) is expected


def test_one_off_default():
    one = d(1, valid_from="2027-08", valid_until="2027-08")
    assert one.occurs_in("2027-08") and not one.occurs_in("2027-09")


def test_override_changes_and_books_a_default():
    entries = entries_for_month(
        [d(1, "Gas", amount=14300)],
        [Override(id=9, default_id=1, amount=18800, booked=True, booked_amount=19000)],
        "2026-11",
    )
    (gas,) = entries
    assert (gas.amount, gas.booked, gas.effective_amount) == (18800, True, 19000)


def test_extra_entries_and_ordering():
    entries = entries_for_month(
        [d(1, "Rent", amount=117000), d(2, "Partner", kind="income", amount=20800)],
        [Override(id=5, default_id=None, name="Gas back-payment", kind="expense", amount=16931)],
        "2026-11",
    )
    assert [e.name for e in entries] == ["Partner", "Rent", "Gas back-payment"]
    assert entries[2].key == "e5"


def test_summary_balance_now_and_end():
    entries = entries_for_month(
        [
            d(1, "Salary", kind="income", amount=357792),
            d(2, "Rent", amount=117000),
            d(3, "ETF", amount=25000),
            d(4, "Gas", amount=18800),
        ],
        [
            Override(id=1, default_id=1, booked=True, booked_amount=357792),
            Override(id=2, default_id=2, booked=True, booked_amount=117000),
            Override(id=3, default_id=4, removed=True),
        ],
        "2026-12",
    )
    s = summarize(entries, start_balance=62696)
    assert s.balance_now == 62696 + 357792 - 117000
    assert s.balance_end == s.balance_now - 25000
    assert s.free == 357792 - 117000 - 25000
    assert s.open_count == 1


@pytest.mark.parametrize("month, day, booked, today, expected", [
    ("2026-12", 1, False, date(2026, 12, 3), 2),
    ("2026-12", 3, False, date(2026, 12, 3), 0),   # due today is not overdue yet
    ("2026-12", 28, False, date(2026, 12, 3), 0),
    ("2026-12", 1, True, date(2026, 12, 3), 0),
    ("2026-12", None, False, date(2027, 1, 15), 0),
    ("2026-11", 31, False, date(2026, 12, 2), 2),  # the 31st in November is the 30th
    ("2026-11", 30, False, date(2027, 1, 1), 32),  # a past month stays overdue
])
def test_days_overdue(month, day, booked, today, expected):
    e = Entry(key="d1", default_id=1, name="Rent", kind="expense", category_id=None,
              amount=1000, booked=booked, day=day)
    assert days_overdue(e, month, today) == expected


@pytest.mark.parametrize("text,cents", [
    ("23", 2300), ("23,5", 2350), ("23.58", 2358), ("1.170", 117000), ("1.170,50", 117050),
    ("1,170.50", 117050), ("1170", 117000), ("-208", -20800), ("12,99 €", 1299), (",5", 50),
])
def test_parse_amount(text, cents):
    assert parse_amount(text) == cents


@pytest.mark.parametrize("text", ["", "abc", "1,234,5", "12.345.67x", "1.2.3,456"])
def test_parse_amount_rejects(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_format_amount():
    assert format_amount(117050) == "1.170,50"
    assert format_amount(-2358, comma=False) == "−23.58"
    assert format_amount_input(117050, comma=True) == "1170,50"
    assert format_amount_input(117050) == "1170.50" and format_amount_input(None) == ""


def test_month_order_goes_first_then_defaults_order():
    entries = entries_for_month(
        [d(1, "Rent", amount=1), d(2, "Gas", amount=1), d(3, "Phone", amount=1)],
        [Override(id=7, default_id=3, sort=0), Override(id=8, default_id=1, sort=1),
         Override(id=9, default_id=None, name="Gift", kind="expense", amount=5)],
        "2026-11",
    )
    assert [e.name for e in entries] == ["Phone", "Rent", "Gas", "Gift"]


def test_format_percent():
    from tickbook.domain import format_percent
    assert format_percent(117000, 378592) == "30,9 %"
    assert format_percent(1, 3, comma=False, spaced=False) == "33.3%"
    assert format_percent(1, 3, comma=True, spaced=False) == "33,3%"
    assert format_percent(5, 0, comma=False, spaced=False) == "0.0%"


@pytest.mark.parametrize("text, iso", [
    ("2026-12-06", "2026-12-06"), ("6.12.2026", "2026-12-06"), ("06.12.26", "2026-12-06"),
    ("06/12/2026", "2026-12-06"), (" 1/2/2027 ", "2027-02-01"),
])
def test_parse_date_reads_iso_or_day_first(text, iso):
    assert parse_date(text) == iso


@pytest.mark.parametrize("text", ["", "31.02.2026", "12-06-2026", "6.12", "2026/12/06"])
def test_parse_date_rejects(text):
    with pytest.raises(ValueError):
        parse_date(text)


def test_format_date_input():
    assert format_date_input("2026-12-06", "dot") == "06.12.2026"
    assert format_date_input("2026-12-06", "slash") == "06/12/2026"
    assert format_date_input("2026-12-06", "iso") == "2026-12-06"
