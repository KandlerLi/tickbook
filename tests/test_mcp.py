import json
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tickbook.app import Settings, create_app

ALICE = {"Remote-User": "alice"}
BOB = {"Remote-User": "bob"}
FULL = {"perm_month": "write", "perm_defaults": "write", "perm_accounts": "write"}


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(db_path=str(tmp_path / "t.db")))
    # The context manager runs the lifespan, which the MCP session manager needs.
    with TestClient(app, follow_redirects=False) as c:
        c.db_path = str(tmp_path / "t.db")
        yield c


def create_token(client, perms=None, headers=ALICE, name="Claude", expiry="30", custom=""):
    r = client.post("/settings/tokens", headers=headers,
                    data={"name": name, "expiry": expiry, "expiry_custom": custom, **(perms or {})})
    assert r.status_code == 200
    return re.search(r'id="new-secret"[^>]*value="(tbk_[^"]+)"', r.text).group(1)


def token_id(client, headers=ALICE):
    return int(re.search(r'action="/settings/tokens/(\d+)"', client.get("/settings", headers=headers).text).group(1))


def rpc(client, secret, method, params=None):
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                       headers={"Authorization": f"Bearer {secret}",
                                "Accept": "application/json, text/event-stream"})


def tools(client, secret):
    return {t["name"] for t in rpc(client, secret, "tools/list").json()["result"]["tools"]}


def call(client, secret, name, /, **arguments):
    result = rpc(client, secret, "tools/call", {"name": name, "arguments": arguments}).json()["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        raise AssertionError(text)
    return json.loads(text)


def call_error(client, secret, name, /, **arguments):
    result = rpc(client, secret, "tools/call", {"name": name, "arguments": arguments}).json()["result"]
    assert result["isError"]
    return result["content"][0]["text"]


def test_secret_is_shown_once_and_only_its_hash_is_stored(client):
    secret = create_token(client)
    page = client.get("/settings", headers=ALICE).text
    assert secret not in page
    assert f"tbk_{secret[4:8]}…" in page
    with sqlite3.connect(client.db_path) as db:
        stored = db.execute("SELECT secret_hash, secret_hint FROM api_tokens").fetchone()
    assert secret not in stored and stored[1] == secret[4:8]


def test_default_permissions_are_read_only(client):
    secret = create_token(client, {"perm_month": "read", "perm_defaults": "read", "perm_accounts": "read"})
    assert tools(client, secret) == {"get_month", "get_month_flows", "list_categories", "list_defaults",
                                     "list_accounts", "get_net_worth_history"}


def test_tools_follow_the_permission_levels(client):
    secret = create_token(client, {"perm_month": "book", "perm_defaults": "none", "perm_accounts": "none"})
    assert tools(client, secret) == {"get_month", "get_month_flows", "list_categories", "tick_entry", "untick_entry"}
    assert "Unknown tool or not permitted" in call_error(client, secret, "add_default", name="x")


def test_no_permissions_means_no_tools(client):
    secret = create_token(client, {"perm_month": "none", "perm_defaults": "none", "perm_accounts": "none"})
    assert tools(client, secret) == set()


def test_editing_permissions_keeps_the_secret(client):
    secret = create_token(client, {"perm_month": "read"})
    tid = token_id(client)
    r = client.post(f"/settings/tokens/{tid}", headers=ALICE, data={"name": "Renamed", **FULL})
    assert r.status_code == 303
    assert "add_default" in tools(client, secret)
    assert "Renamed" in client.get("/settings", headers=ALICE).text


def test_regenerate_replaces_the_secret_and_keeps_the_rest(client):
    old = create_token(client, {"perm_month": "book"})
    r = client.post(f"/settings/tokens/{token_id(client)}/regenerate", headers=ALICE, data={"expiry": "7"})
    new = re.search(r'id="new-secret"[^>]*value="(tbk_[^"]+)"', r.text).group(1)
    assert new != old
    assert rpc(client, old, "tools/list").status_code == 401
    assert "tick_entry" in tools(client, new)


def test_revoked_and_expired_tokens_are_refused(client):
    secret = create_token(client)
    client.post(f"/settings/tokens/{token_id(client)}/delete", headers=ALICE)
    assert rpc(client, secret, "tools/list").status_code == 401

    expiring = create_token(client, name="Old", expiry="custom", custom="2999-01-01")
    assert rpc(client, expiring, "tools/list").status_code == 200
    with sqlite3.connect(client.db_path) as db:
        db.execute("UPDATE api_tokens SET expires_at = '2000-01-01'")
    assert rpc(client, expiring, "tools/list").status_code == 401
    assert "expired" in client.get("/settings", headers=ALICE).text


def test_past_custom_expiry_is_rejected(client):
    r = client.post("/settings/tokens", headers=ALICE, data={"name": "x", "expiry": "custom",
                                                             "expiry_custom": "2000-01-01"})
    assert r.status_code == 303 and "error=expiry" in r.headers["location"]


def test_mcp_ignores_the_proxy_header_and_the_ui_ignores_tokens(client):
    secret = create_token(client)
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                    headers={**ALICE, "Accept": "application/json, text/event-stream"})
    assert r.status_code == 401
    assert 'Bearer realm="tickbook"' in r.headers["www-authenticate"]
    assert client.get("/settings", headers={"Authorization": f"Bearer {secret}"}).status_code == 401


def test_mcp_is_exempt_from_the_cross_site_check(client):
    secret = create_token(client)
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                    headers={"Authorization": f"Bearer {secret}", "Sec-Fetch-Site": "cross-site",
                             "Accept": "application/json, text/event-stream"})
    assert r.status_code == 200


def test_tokens_belong_to_their_user(client):
    alice = create_token(client, FULL)
    call(client, alice, "add_default", name="Rent", kind="expense", amount="900", valid_from="2026-01")
    bob = create_token(client, FULL, headers=BOB, name="Bob's")
    assert call(client, bob, "list_defaults") == []
    bob_id = token_id(client, BOB)
    assert client.post(f"/settings/tokens/{bob_id}", headers=ALICE, data={"name": "x"}).status_code == 404
    client.post(f"/settings/tokens/{bob_id}/delete", headers=ALICE)
    assert rpc(client, bob, "tools/list").status_code == 200


def test_month_booking_flow(client):
    secret = create_token(client, FULL)
    client.post("/settings/categories", headers=ALICE, data={"name": "Housing"})
    call(client, secret, "add_default", name="Salary", kind="income", amount="3000", valid_from="2026-01",
         day=1)
    call(client, secret, "add_default", name="Power", kind="expense", amount="74", valid_from="2026-01",
         category="housing")
    month = call(client, secret, "get_month", month="2026-03")
    assert month["currency"] == "EUR"
    power = next(e for e in month["entries"] if e["name"] == "Power")
    assert power["category"] == "Housing" and power["planned"] == "74.00" and not power["booked"]
    assert power["days_overdue"] == 0
    assert next(e for e in month["entries"] if e["name"] == "Salary")["days_overdue"] > 0

    ticked = call(client, secret, "tick_entry", month="2026-03", entry=power["entry"], actual_amount="81.40")
    assert ticked["booked"] and ticked["actual"] == "81.40"
    month = call(client, secret, "get_month", month="2026-03")
    assert month["balance_now"] == "-81.40" and month["balance_end_of_month"] == "2918.60"

    untick = call(client, secret, "untick_entry", month="2026-03", entry=power["entry"])
    assert not untick["booked"] and untick["actual"] is None


def test_month_write_tools(client):
    secret = create_token(client, FULL)
    extra = call(client, secret, "add_entry", month="2026-03", name="Gift", kind="expense", amount=25.5)
    assert extra["one_off"] and extra["planned"] == "25.50"
    assert call(client, secret, "update_entry", month="2026-03", entry=extra["entry"], note="for Ann")["note"] == "for Ann"
    assert call(client, secret, "remove_entry", month="2026-03", entry=extra["entry"])["removed"]
    assert not call(client, secret, "restore_entry", month="2026-03", entry=extra["entry"])["removed"]
    start = call(client, secret, "set_start_balance", month="2026-03", amount="-12.00")
    assert start == {"month": "2026-03", "start_balance": "-12.00", "start_balance_set_by_hand": True}
    assert call(client, secret, "set_start_balance", month="2026-03", amount=None)["start_balance_set_by_hand"] is False


def test_amounts_are_parsed_strictly(client):
    secret = create_token(client, FULL)
    assert "Invalid amount" in call_error(client, secret, "add_entry", month="2026-03", name="x", kind="expense",
                                          amount="1.000")
    assert "Invalid amount" in call_error(client, secret, "add_entry", month="2026-03", name="x", kind="expense",
                                          amount="-5")
    assert "Unknown category" in call_error(client, secret, "add_entry", month="2026-03", name="x", kind="expense",
                                            amount="5", category="Nope")
    assert "No entry" in call_error(client, secret, "tick_entry", month="2026-03", entry="d999")


def test_defaults_tools(client):
    secret = create_token(client, FULL)
    rent = call(client, secret, "add_default", name="Rent", kind="expense", amount="900", valid_from="2026-01")
    newer = call(client, secret, "change_default_from", default_id=rent["default_id"], from_month="2026-06",
                 amount="950")
    assert newer["valid_from"] == "2026-06" and newer["amount"] == "950.00"
    assert [d["amount"] for d in call(client, secret, "list_defaults", valid_in="2026-03")] == ["900.00"]
    ended = call(client, secret, "end_default", default_id=newer["default_id"], last_month="2026-12")
    assert ended["valid_until"] == "2026-12"
    fixed = call(client, secret, "correct_default", default_id=newer["default_id"], name="Flat rent")
    assert fixed["name"] == "Flat rent"
    assert "must not be before" in call_error(client, secret, "correct_default", default_id=newer["default_id"],
                                      valid_from="2027-05")


def test_accounts_tools(client):
    secret = create_token(client, FULL)
    loan = call(client, secret, "add_account", name="Car loan", kind="loan", balance="-5000", date="2026-01-01")
    assert loan["balance"] == "-5000.00"
    giro = call(client, secret, "add_account", name="Checking")
    call(client, secret, "set_balance", account_id=giro["account_id"], amount="7000.50", date="2026-02-01")
    overview = call(client, secret, "list_accounts")
    assert overview["net_worth"] == "2000.50"
    history = call(client, secret, "get_net_worth_history", range="all")
    assert history[-1] == {"date": "2026-02-01", "net_worth": "2000.50"}
    assert "kind is one of" in call_error(client, secret, "add_account", name="x", kind="bitcoin")


def test_interest_tool(client):
    secret = create_token(client, FULL)
    giro = call(client, secret, "add_account", name="Savings", kind="savings")
    result = call(client, secret, "set_interest", account_id=giro["account_id"], year=2026, amount="12.30")
    assert result["interest_by_year"] == {"2026": "12.30"} and result["tax_allowance"] is None
    removed = call(client, secret, "set_interest", account_id=giro["account_id"], year=2026, amount=None)
    assert removed["interest_by_year"] == {}
    assert "No account" in call_error(client, secret, "set_interest", account_id=99, year=2026, amount="1")


def test_last_use_is_recorded(client):
    secret = create_token(client)
    assert "never used" in client.get("/settings", headers=ALICE).text
    tools(client, secret)
    assert "last used" in client.get("/settings", headers=ALICE).text


def test_token_section_is_in_the_page_body(client):
    page = client.get("/settings", headers=ALICE).text
    assert re.search(r"<title>(.*?)</title>", page, re.S).group(1).strip() == "Settings · tickbook"
    assert page.index('id="tokens"') > page.index("<body")


def test_new_token_is_shown_inside_the_token_section(client):
    r = client.post("/settings/tokens", headers=ALICE, data={"name": "x", "expiry": "7"})
    section = r.text[r.text.index('id="tokens"'):]
    assert 'id="new-token"' in section
    assert 'action="/settings/tokens#new-token"' in r.text
