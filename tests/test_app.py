import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from tickbook.app import Settings, create_app

ALICE = {"Remote-User": "alice"}


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(db_path=str(tmp_path / "t.db")))
    return TestClient(app, follow_redirects=False)


def post(client, url, data=None, headers=ALICE):
    r = client.post(url, data=data or {}, headers=headers)
    assert r.status_code == 303, r.text
    return r


def page(client, url, headers=ALICE):
    r = client.get(url, headers={**headers, "Accept-Language": "en"})
    assert r.status_code == 200, r.text
    return r.text


def add_default(client, **kw):
    data = {"name": "Rent", "amount": "1170", "kind": "expense", "valid_from": "2026-01",
            "valid_until": "", "interval_months": "1", "day": "", "category_id": ""} | kw
    post(client, "/defaults", data)


def test_requires_auth_header(client):
    assert client.get("/m/2026-12").status_code == 401


def test_healthz_needs_no_auth(client):
    assert client.get("/healthz").text == "ok"



def test_home_screen_opens_the_start_page_with_a_png_icon(client):
    html = page(client, "/m/2026-12")
    assert '<link rel="apple-touch-icon" href="data:image/png;base64,iVBOR' in html
    manifest = client.get("/static/manifest.webmanifest", headers=ALICE)
    assert manifest.headers["content-type"] == "application/manifest+json"
    assert manifest.json()["start_url"] == "/"
    for path in ["/static/apple-touch-icon.png"] + [i["src"] for i in manifest.json()["icons"]]:
        r = client.get(path, headers=ALICE)
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")

def test_static_assets_carry_the_version(client):
    # A browser keeps an unversioned app.css across an update, so new markup meets old styles.
    html = page(client, "/accounts")
    assert re.search(r'href="/static/app\.css\?v=[\w.]+"', html)
    assert re.search(r'src="/static/app\.js\?v=[\w.]+"', html)


def test_month_filled_from_defaults(client):
    add_default(client)
    add_default(client, name="Jiayi", amount="208", kind="income")
    html = page(client, "/m/2026-12")
    assert "Rent" in html and "Jiayi" in html
    assert "1,170.00" in html


def test_tick_and_balance(client):
    add_default(client)
    post(client, "/m/2026-12/start", {"start_balance": "2000"})
    post(client, "/m/2026-12/e/d1/toggle")
    html = page(client, "/m/2026-12")
    assert 'aria-pressed="true"' in html
    assert "830.00" in html  # 2000 - 1170


def test_start_balance_carries_over(client):
    add_default(client, name="Salary", amount="3000", kind="income")
    add_default(client, name="Rent", amount="1000")
    post(client, "/m/2026-11/start", {"start_balance": "500"})
    html = page(client, "/m/2026-12")
    # November ends at 500 + 3000 - 1000, which is December's start.
    assert re.search(r"Start balance<svg.*?</span>\s*<span class=\"value\">€2,500.00", html)



def test_open_entry_past_its_day_is_overdue(client):
    add_default(client, name="Rent", day="5")
    add_default(client, name="Gym", amount="30")
    html = page(client, "/m/2026-01")
    assert re.search(r"Rent <span class=\"overdue\">due \d+ days ago", html)
    assert html.count('class="overdue"') == 1 and "1 overdue" in html
    post(client, "/m/2026-01/e/d1/toggle")
    assert "overdue" not in page(client, "/m/2026-01")


def test_change_from_month_keeps_past(client):
    add_default(client, name="Gas", amount="143")
    post(client, "/defaults/1/change", {"from_month": "2026-11", "name": "Gas", "amount": "188",
                                        "kind": "expense", "category_id": "",
                                        "interval_months": "1", "day": ""})
    assert "143.00" in page(client, "/m/2026-10")
    assert "188.00" in page(client, "/m/2026-11")


def test_extra_entry_and_remove(client):
    post(client, "/m/2026-11/entries", {"name": "Gas back-payment", "amount": "169,31", "kind": "expense"})
    assert "169.31" in page(client, "/m/2026-11")
    assert "Gas back-payment" not in page(client, "/m/2026-12")
    r = post(client, "/m/2026-11/e/e1/remove")
    assert r.headers["location"] == "/m/2026-11?undo=deleted&key=e1"
    assert "Gas back-payment" not in page(client, "/m/2026-11")
    html = page(client, "/m/2026-11?undo=deleted&key=e1")
    assert "Gas back-payment deleted" in html
    assert 'action="/m/2026-11/e/e1/restore"' in html.split("undo-toast")[1]
    post(client, "/m/2026-11/e/e1/restore")
    assert "169.31" in page(client, "/m/2026-11")


def test_users_are_isolated(client):
    add_default(client)
    bob = {"Remote-User": "bob"}
    assert "Rent" not in page(client, "/m/2026-12", headers=bob)
    assert client.post("/m/2026-12/e/d1/toggle", headers=bob).status_code == 404
    assert client.post("/defaults/1/delete", headers=bob).status_code == 303
    assert "Rent" in page(client, "/defaults")


def test_cross_site_post_refused(client):
    r = client.post("/defaults/1/delete", headers={**ALICE, "Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_invalid_amount_reports_error(client):
    r = post(client, "/m/2026-12/entries", {"name": "X", "amount": "abc"})
    assert r.headers["location"].endswith("error=amount")


def test_locale_setting(client):
    post(client, "/settings/locale", {"locale": "de"})
    assert "Einnahmen" in page(client, "/m/2026-12") or "Monat" in page(client, "/m/2026-12")
    post(client, "/settings/locale", {"locale": "zh"})
    assert "2026年12月" in page(client, "/m/2026-12")


def test_expired_defaults_hidden_by_default(client):
    add_default(client, name="Old gym", valid_from="2020-01", valid_until="2020-06")
    add_default(client, name="Rent")
    html = page(client, "/defaults")
    assert "Rent" in html and "Old gym" not in html
    assert "Old gym" in page(client, "/defaults?expired=1")
    assert "Old gym" in page(client, "/defaults?month=2020-03")


@pytest.mark.parametrize("fmt,label", [
    ("long", "December 2026"), ("short", "Dec 2026"), ("iso", "2026-12"),
    ("dot", "12.2026"), ("slash", "12/2026"),
])
def test_month_format(client, fmt, label):
    post(client, "/settings/month-format", {"month_format": fmt})
    assert f"<h1>{label}</h1>" in page(client, "/m/2026-12")


def test_edit_category_name_and_color(client):
    post(client, "/settings/categories", {"name": "Wohnen"})
    post(client, "/settings/categories/1", {"name": "Housing", "color": "#123abc"})
    assert "Housing" in page(client, "/settings")
    assert ".c-1 { --cat: #123abc; }" in page(client, "/user.css")
    post(client, "/settings/categories/1", {"name": "Housing", "color": "red;}body{x"})
    assert "#123abc" not in page(client, "/user.css")  # invalid colour falls back to the palette


def test_rename_category_to_existing_name(client):
    post(client, "/settings/categories", {"name": "A"})
    post(client, "/settings/categories", {"name": "B"})
    r = post(client, "/settings/categories/2", {"name": "A", "color": ""})
    assert r.headers["location"].endswith("error=duplicate")


def test_appearance(client):
    post(client, "/settings/appearance", {"theme": "dark", "accent": "violet"})
    html = page(client, "/settings")
    assert 'data-theme="dark"' in html
    assert "#b197fc" in page(client, "/user.css")
    post(client, "/settings/appearance", {"theme": "system", "accent": "custom", "custom": "#ff0000"})
    assert "data-theme" not in page(client, "/settings")
    assert "--accent: light-dark(#ff0000, #ff0000)" in page(client, "/user.css")


def test_category_custom_color(client):
    post(client, "/settings/categories", {"name": "Wohnen"})
    post(client, "/settings/categories/1", {"name": "Wohnen", "color": "custom", "custom": "#abcdef"})
    assert ".c-1 { --cat: #abcdef; }" in page(client, "/user.css")


def test_sankey_page(client):
    add_default(client, name="Salary", amount="3000", kind="income")
    add_default(client)
    html = page(client, "/m/2026-12/sankey")
    assert "<svg" in html and "Salary" in html and "Free" in html
    assert '<tspan class="pct">39.0%</tspan>' in html  # rent: 1170 of 3000
    assert "Nothing to show" in page(client, "/m/2026-12/sankey?source=actual")



def test_number_format_follows_the_language_unless_set(client):
    add_default(client, name="Rent", amount="1170.50")
    html = page(client, "/m/2026-12")
    assert "€1,170.50" in html and 'value="1,170.50"' in html
    post(client, "/settings/locale", {"locale": "de"})
    html = page(client, "/m/2026-12")
    assert "1.170,50\u00a0€" in html and 'value="1.170,50"' in html
    post(client, "/settings/number-format", {"number_format": "point"})
    assert "€1,170.50" in page(client, "/m/2026-12")
    post(client, "/settings/number-format", {"number_format": ""})
    assert "1.170,50\u00a0€" in page(client, "/m/2026-12")



def test_currency_shows_in_amounts_and_fields(client):
    add_default(client, name="Rent", amount="1170.50")
    post(client, "/settings/currency", {"currency": "CHF"})
    html = page(client, "/m/2026-12")
    assert "CHF\u00a01,170.50" in html and '<span class="unit" data-unit="CHF">' in html
    post(client, "/settings/currency", {"currency": "XYZ"})
    assert "€1,170.50" in page(client, "/m/2026-12")

def test_accounts_flow(client):
    post(client, "/accounts", {"name": "Giro", "kind": "checking", "amount": "1.500,00", "day": "2026-11-01"})
    post(client, "/accounts", {"name": "Depot", "kind": "depot", "amount": "", "day": ""})
    post(client, "/accounts/2/balance", {"amount": "20000", "day": "2026-11-15"})
    post(client, "/accounts/1/balance", {"amount": "1200", "day": "2026-12-01"})
    html = page(client, "/accounts?range=all")
    assert "21,200.00" in html  # 1200 + 20000
    assert "<svg class=\"chart\"" in html
    post(client, "/accounts/2", {"name": "Depot", "kind": "depot", "archived": "1"})
    assert "€1,200.00</span>" in page(client, "/accounts")


def test_same_day_balance_replaces(client):
    post(client, "/accounts", {"name": "Giro", "kind": "checking", "amount": "100", "day": "2026-12-01"})
    post(client, "/accounts/1/balance", {"amount": "250", "day": "2026-12-01"})
    html = page(client, "/accounts?range=all")
    assert html.count("class=\"date\"") == 1 and "250.00" in html


def test_balance_add_and_subtract_start_from_that_days_balance(client):
    post(client, "/accounts", {"name": "Giro", "kind": "checking", "amount": "100", "day": "2026-11-01"})
    post(client, "/accounts/1/balance", {"amount": "500", "day": "2026-12-01"})
    post(client, "/accounts/1/balance", {"amount": "25,50", "day": "2026-11-15", "mode": "add"})
    post(client, "/accounts/1/balance", {"amount": "40", "day": "2026-12-05", "mode": "subtract"})
    html = page(client, "/accounts?range=all")
    assert "€125.50" in html and "€460.00</span>" in html
def test_interest_against_the_tax_allowance(client):
    post(client, "/accounts", {"name": "Savings", "kind": "savings", "amount": "", "day": ""})
    post(client, "/accounts", {"name": "Depot", "kind": "depot", "amount": "", "day": ""})
    year = str(date.today().year)
    post(client, "/accounts/1/interest", {"year": year, "amount": "300"})
    post(client, "/accounts/2/interest", {"year": year, "amount": "150"})
    html = page(client, "/accounts")
    assert f"Interest {year}" in html and "€450.00" in html and "Allowance left" not in html

    post(client, "/settings/tax-allowance", {"tax_allowance": "1000"})
    post(client, "/accounts/1", {"name": "Savings", "kind": "savings", "tax_allowance": "800"})
    post(client, "/accounts/2", {"name": "Depot", "kind": "depot", "tax_allowance": "100"})
    post(client, "/accounts/2", {"name": "Depot", "kind": "depot"})  # form without the field keeps it
    html = page(client, "/accounts")
    assert "€900.00" in html and "of your €1,000.00 allowance" in html
    assert "€500.00" in html  # left: 800 - 300 on Savings
    assert "€50.00" in html  # above: 150 - 100 on Depot

    post(client, "/accounts/1/interest", {"year": year, "amount": ""})
    assert "€150.00" in page(client, "/accounts")
    assert client.post("/accounts/1/interest", data={"year": "12", "amount": "1"},
                       headers=ALICE).headers["location"] == "/accounts?error=year"


def test_accounts_are_isolated(client):
    post(client, "/accounts", {"name": "Giro", "kind": "checking", "amount": "100", "day": "2026-12-01"})
    bob = {"Remote-User": "bob"}
    assert "Giro" not in page(client, "/accounts", headers=bob)
    assert client.post("/accounts/1/balance", data={"amount": "1", "day": "2026-12-02"}, headers=bob).status_code == 404
    post(client, "/accounts/balances/1/delete", headers=bob)
    assert "100.00" in page(client, "/accounts?range=all")


def test_saving_kind_is_gone(client):
    add_default(client, name="ETF", amount="250", kind="saving")
    r = client.get("/defaults", headers=ALICE)
    assert "ETF" not in r.text  # rejected: only income and expense exist


def test_migration_turns_savings_into_expenses(tmp_path):
    from tickbook import db
    conn = db.connect(str(tmp_path / "m.db"))
    for f in ("001_initial.sql", "002_month_format.sql", "003_appearance.sql"):
        conn.executescript((__import__("importlib").resources.files("tickbook.migrations") / f).read_text())
    conn.execute("PRAGMA user_version = 3")
    conn.execute("INSERT INTO users (id, username) VALUES (1, 'a')")
    conn.execute("INSERT INTO defaults (user_id, name, kind, amount, valid_from) VALUES (1, 'ETF', 'saving', 25000, '2026-01')")
    db.migrate(conn)
    assert conn.execute("SELECT kind FROM defaults").fetchone()[0] == "expense"


def names(html, *wanted):
    """The wanted names in the order they appear on the page."""
    return sorted(wanted, key=html.index)


def order(client, url, keys):
    r = client.post(url, data={"key": keys}, headers=ALICE)
    assert r.status_code == 204, r.text


def test_new_defaults_append_in_order(client):
    add_default(client, name="Rent")
    add_default(client, name="Gas", day="1")
    add_default(client, name="Internet")
    assert names(page(client, "/m/2026-12"), "Rent", "Gas", "Internet") == ["Rent", "Gas", "Internet"]


def test_reorder_defaults_applies_to_every_month(client):
    for name in ("Rent", "Gas", "Internet"):
        add_default(client, name=name)
    order(client, "/defaults/order", ["3", "1", "2"])
    for url in ("/defaults", "/m/2026-02", "/m/2027-07"):
        assert names(page(client, url), "Rent", "Gas", "Internet") == ["Internet", "Rent", "Gas"]


def test_reorder_some_defaults_keeps_the_others_in_place(client):
    for name in ("A-rent", "B-gas", "C-old", "D-net"):
        add_default(client, name=name)
    order(client, "/defaults/order", ["4", "2", "1"])  # C-old not shown, e.g. expired
    assert names(page(client, "/m/2026-12"), "A-rent", "B-gas", "C-old", "D-net") == ["D-net", "B-gas", "C-old", "A-rent"]


def test_reorder_month_only_changes_that_month(client):
    for name in ("Rent", "Gas", "Internet"):
        add_default(client, name=name)
    post(client, "/m/2026-12/entries", {"name": "Gift", "amount": "50", "kind": "expense", "category_id": ""})
    order(client, "/m/2026-12/order", ["e1", "d3", "d1", "d2"])
    assert names(page(client, "/m/2026-12"), "Rent", "Gas", "Internet", "Gift") == ["Gift", "Internet", "Rent", "Gas"]
    assert names(page(client, "/m/2026-11"), "Rent", "Gas", "Internet") == ["Rent", "Gas", "Internet"]
    # Added after sorting: at the end of that month.
    add_default(client, name="Phone")
    assert names(page(client, "/m/2026-12"), "Gas", "Phone") == ["Gas", "Phone"]


def test_reorder_ignores_other_users_entries(client):
    add_default(client, name="Rent")
    bob = {"Remote-User": "bob"}
    r = client.post("/m/2026-12/order", data={"key": ["d1"]}, headers=bob)
    assert r.status_code == 204
    r = client.post("/defaults/order", data={"key": ["1"]}, headers=bob)
    assert r.status_code == 204
    assert "Rent" not in client.get("/m/2026-12", headers=bob).text


def test_migration_numbers_defaults_in_display_order(tmp_path):
    from importlib import resources

    from tickbook import db
    conn = db.connect(str(tmp_path / "m.db"))
    for f in ("001_initial.sql", "002_month_format.sql", "003_appearance.sql", "004_drop_saving_kind.sql"):
        conn.executescript((resources.files("tickbook.migrations") / f).read_text())
    conn.execute("PRAGMA user_version = 4")
    conn.execute("INSERT INTO users (id, username) VALUES (1, 'a')")
    for name, day in (("Zoo", 3), ("Bank", None), ("Alpha", None), ("Rent", 1)):
        conn.execute("INSERT INTO defaults (user_id, name, kind, amount, valid_from, day) "
                     "VALUES (1, ?, 'expense', 100, '2026-01', ?)", (name, day))
    db.migrate(conn)
    rows = conn.execute("SELECT name FROM defaults ORDER BY sort").fetchall()
    assert [r[0] for r in rows] == ["Rent", "Zoo", "Alpha", "Bank"]


def test_group_sums_in_month_and_defaults(client):
    add_default(client, name="Rent", amount="1170")
    add_default(client, name="Gas", amount="143")
    add_default(client, name="Salary", amount="3000", kind="income")
    post(client, "/m/2026-12/e/d2/toggle")
    post(client, "/m/2026-12/e/d2", {"name": "Gas", "amount": "143", "booked_amount": "150", "category_id": "", "note": ""})
    html = page(client, "/m/2026-12")
    assert "+€3,000.00</span></h2>" in html
    assert "−€1,320.00</span></h2>" in html  # ticked or not; the booked amount counts
    post(client, "/m/2026-12/e/d1/remove")
    assert "−€150.00</span></h2>" in page(client, "/m/2026-12")
    assert "−€1,313.00 <span class=\"per\">per month</span></span></h2>" in page(client, "/defaults")


def test_about_dialog_shows_the_version(client):
    from importlib.metadata import version
    assert f"tickbook {version('tickbook')}" in page(client, "/defaults")


def test_defaults_sum_is_an_average_month(client):
    add_default(client, amount="1000")
    add_default(client, name="Car tax", amount="1200", interval_months="12", valid_from="2026-03")
    add_default(client, name="Later", amount="500", valid_from="2099-01")
    html = page(client, "/defaults")
    assert "−€1,100.00 <span class=\"per\">per month</span>" in html
    assert "−€2,200.00" in page(client, "/defaults?month=2027-03")
    assert "−€1,000.00" in page(client, "/defaults?month=2027-04")


def test_tick_offers_undo(client):
    add_default(client)
    r = post(client, "/m/2026-12/e/d1/toggle")
    assert r.headers["location"] == "/m/2026-12?undo=ticked&key=d1#d1"
    html = page(client, "/m/2026-12?undo=ticked&key=d1")
    assert "Rent ticked off" in html and 'action="/m/2026-12/e/d1/toggle"' in html.split("undo-toast")[1]
    # A stale offer that no longer matches the entry's state is not shown.
    assert "undo-toast" not in page(client, "/m/2026-12?undo=unticked&key=d1")


def test_undoing_an_untick_restores_the_actual_amount(client):
    add_default(client)
    post(client, "/m/2026-12/e/d1/toggle")
    post(client, "/m/2026-12/e/d1", {"name": "Rent", "amount": "1170", "booked_amount": "1180.50",
                                     "category_id": "", "note": ""})
    r = post(client, "/m/2026-12/e/d1/toggle")
    assert "undo=unticked" in r.headers["location"] and "amount=1180.50" in r.headers["location"]
    post(client, "/m/2026-12/e/d1/toggle", {"booked_amount": "1180.50", "booked_on": "2026-12-03"})
    html = page(client, "/m/2026-12")
    assert 'aria-pressed="true"' in html and "1,180.50" in html


def test_remove_offers_restore(client):
    add_default(client)
    r = post(client, "/m/2026-12/e/d1/remove")
    assert "undo=removed&key=d1" in r.headers["location"]
    html = page(client, "/m/2026-12?undo=removed&key=d1")
    assert "Rent removed for this month" in html and 'action="/m/2026-12/e/d1/restore"' in html
