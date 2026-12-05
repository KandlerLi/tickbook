import base64
import hashlib
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from tickbook import oauth
from tickbook.app import Settings, create_app

ALICE = {"Remote-User": "alice"}
REDIRECT = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "v" * 43 + "-verifier"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
BASE = "http://testserver"


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(db_path=str(tmp_path / "t.db")))
    with TestClient(app, follow_redirects=False) as c:
        c.db_path = str(tmp_path / "t.db")
        yield c


def register(client, **metadata):
    r = client.post("/oauth/register", json={"client_name": "Claude", "redirect_uris": [REDIRECT]} | metadata)
    assert r.status_code == 201, r.text
    return r.json()["client_id"]


def auth_params(client_id, **extra):
    return {"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "state": "xyz",
            "code_challenge": CHALLENGE, "code_challenge_method": "S256", "resource": f"{BASE}/mcp"} | extra


def approve(client, client_id, perms=None, decision="approve"):
    form = auth_params(client_id) | {"decision": decision} | (perms or {"perm_month": "read"})
    r = client.post("/oauth/authorize", headers=ALICE, data=form)
    assert r.status_code == 303, r.text
    location = r.headers["location"]
    assert location.startswith(REDIRECT + "?")
    return {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}


def tokens_for(client, client_id, perms=None):
    code = approve(client, client_id, perms)["code"]
    r = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": code, "client_id": client_id,
                                          "redirect_uri": REDIRECT, "code_verifier": VERIFIER})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    return r.json()


def refresh(client, client_id, refresh_token):
    return client.post("/oauth/token", data={"grant_type": "refresh_token", "refresh_token": refresh_token,
                                             "client_id": client_id})


def list_tools(client, access_token):
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                       headers={"Authorization": f"Bearer {access_token}",
                                "Accept": "application/json, text/event-stream"})


def test_metadata_points_clients_at_the_authorization_server(client):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert f'resource_metadata="{BASE}/.well-known/oauth-protected-resource"' in r.headers["www-authenticate"]
    for path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
        resource = client.get(path).json()
        assert resource["resource"] == f"{BASE}/mcp" and resource["authorization_servers"] == [BASE]
    server = client.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == BASE
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["registration_endpoint"] == f"{BASE}/oauth/register"
    forwarded = client.get("/.well-known/oauth-authorization-server", headers={"X-Forwarded-Proto": "https"})
    assert forwarded.json()["token_endpoint"] == "https://testserver/oauth/token"


def test_registration_accepts_https_and_loopback_only(client):
    r = client.post("/oauth/register", json={"redirect_uris": ["http://localhost:3118/callback", REDIRECT],
                                             "token_endpoint_auth_method": "client_secret_basic"})
    assert r.status_code == 201
    assert r.json()["client_name"] == "MCP client" and r.json()["token_endpoint_auth_method"] == "none"
    assert "client_secret" not in r.json()
    for uri in ("http://example.com/cb", "https://example.com/cb#x", "https://a;b.example/cb",
                "https://user@example.com/cb", "javascript:alert(1)", "https://example.com:x/cb"):
        r = client.post("/oauth/register", json={"redirect_uris": [uri]})
        assert r.status_code == 400 and r.json()["error"] == "invalid_redirect_uri", uri
    assert client.post("/oauth/register", content=b"nope").status_code == 400
    assert client.post("/oauth/register", json={"redirect_uris": []}).status_code == 400


def test_registration_and_token_endpoints_skip_the_cross_site_check(client):
    r = client.post("/oauth/register", json={"redirect_uris": [REDIRECT]}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 201


def test_unused_clients_are_forgotten(client):
    old = register(client)
    used = register(client)
    tokens_for(client, used)
    with sqlite3.connect(client.db_path) as db:
        db.execute("UPDATE oauth_clients SET created_at = 0")
    register(client)
    with sqlite3.connect(client.db_path) as db:
        ids = {r[0] for r in db.execute("SELECT id FROM oauth_clients")}
    assert old not in ids and used in ids


def test_registration_has_a_ceiling(client, monkeypatch):
    monkeypatch.setattr(oauth, "MAX_CLIENTS", 2)
    register(client)
    register(client)
    r = client.post("/oauth/register", json={"redirect_uris": [REDIRECT]})
    assert r.status_code == 503 and r.json()["error"] == "temporarily_unavailable"


def test_consent_page_needs_the_proxy_login_and_shows_the_client(client):
    cid = register(client)
    assert client.get("/oauth/authorize", params=auth_params(cid)).status_code == 401
    r = client.get("/oauth/authorize", params=auth_params(cid), headers=ALICE)
    assert r.status_code == 200
    assert "Claude" in r.text and "claude.ai" in r.text
    assert "form-action 'self' https://claude.ai;" in r.headers["content-security-policy"]
    assert 'hx-boost="false"' in r.text
    assert re.search(r'name="perm_month">\s*<option value="none" >[^<]*</option><option value="read" selected',
                     r.text)


def test_untrusted_requests_show_an_error_instead_of_redirecting(client):
    cid = register(client)
    for params in (auth_params("unknown"), auth_params(cid, redirect_uri="https://evil.example/cb")):
        r = client.get("/oauth/authorize", params=params, headers=ALICE)
        assert r.status_code == 400 and "location" not in r.headers
        assert "form-action 'self';" in r.headers["content-security-policy"]


def test_client_errors_go_back_to_the_client(client):
    cid = register(client)
    for extra, error in (({"code_challenge_method": "plain"}, "invalid_request"),
                         ({"code_challenge": ""}, "invalid_request"),
                         ({"response_type": "token"}, "unsupported_response_type"),
                         ({"resource": "https://other.example/mcp"}, "invalid_target")):
        r = client.get("/oauth/authorize", params=auth_params(cid, **extra), headers=ALICE)
        query = parse_qs(urlsplit(r.headers["location"]).query)
        assert r.status_code == 303 and query["error"] == [error] and query["state"] == ["xyz"], extra
        assert query["iss"] == [BASE]


def test_deny_and_cross_site_approval(client):
    cid = register(client)
    assert approve(client, cid, decision="deny") == {"error": "access_denied", "state": "xyz", "iss": BASE}
    r = client.post("/oauth/authorize", data=auth_params(cid) | {"decision": "approve"},
                    headers=ALICE | {"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_code_flow_issues_a_grant_with_the_chosen_permissions(client):
    cid = register(client)
    query = approve(client, cid, {"perm_month": "book", "perm_defaults": "none", "perm_accounts": "none"})
    assert query["state"] == "xyz" and query["iss"] == BASE and query["code"].startswith("tbc_")
    form = {"grant_type": "authorization_code", "code": query["code"], "client_id": cid, "redirect_uri": REDIRECT}
    assert client.post("/oauth/token", data=form | {"code_verifier": "w" * 43}).json()["error"] == "invalid_grant"
    # The failed attempt used the code up.
    assert client.post("/oauth/token", data=form | {"code_verifier": VERIFIER}).json()["error"] == "invalid_grant"

    issued = tokens_for(client, cid, {"perm_month": "book"})
    assert issued["token_type"] == "Bearer" and issued["expires_in"] == 3600
    tools = {t["name"] for t in list_tools(client, issued["access_token"]).json()["result"]["tools"]}
    assert "tick_entry" in tools and "add_entry" not in tools

    page = client.get("/settings", headers=ALICE).text
    assert '<span class="tag">Claude</span>' in page and "Connected app" in page
    assert "/regenerate" not in page
    grant_id = int(re.search(r'action="/settings/tokens/(\d+)"', page).group(1))
    assert client.post(f"/settings/tokens/{grant_id}/regenerate", headers=ALICE,
                       data={"expiry": "7"}).status_code == 404


def test_code_must_match_client_and_redirect_and_expires(client):
    cid, other = register(client), register(client)
    code = approve(client, cid)["code"]
    r = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": code, "client_id": other,
                                          "redirect_uri": REDIRECT, "code_verifier": VERIFIER})
    assert r.json()["error"] == "invalid_grant"
    code = approve(client, cid)["code"]
    with sqlite3.connect(client.db_path) as db:
        db.execute("UPDATE oauth_codes SET expires_at = 0")
    r = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": code, "client_id": cid,
                                          "redirect_uri": REDIRECT, "code_verifier": VERIFIER})
    assert r.json()["error"] == "invalid_grant"
    assert client.post("/oauth/token", data={"grant_type": "password"}).json()["error"] == "unsupported_grant_type"


def test_refresh_rotates_and_reuse_ends_the_grant(client):
    cid = register(client)
    first = tokens_for(client, cid)
    second = refresh(client, cid, first["refresh_token"]).json()
    assert second["refresh_token"] != first["refresh_token"]
    assert list_tools(client, first["access_token"]).status_code == 401
    assert list_tools(client, second["access_token"]).status_code == 200
    assert refresh(client, register(client), second["refresh_token"]).json()["error"] == "invalid_grant"

    # Replaying the rotated-away refresh token revokes everything.
    assert refresh(client, cid, first["refresh_token"]).json()["error"] == "invalid_grant"
    assert list_tools(client, second["access_token"]).status_code == 401
    assert refresh(client, cid, second["refresh_token"]).status_code == 400


def test_access_tokens_expire_and_revoking_ends_the_grant(client):
    cid = register(client)
    issued = tokens_for(client, cid)
    with sqlite3.connect(client.db_path) as db:
        db.execute("UPDATE api_tokens SET access_expires_at = 1")
    assert list_tools(client, issued["access_token"]).status_code == 401
    renewed = refresh(client, cid, issued["refresh_token"]).json()
    assert list_tools(client, renewed["access_token"]).status_code == 200

    grant_id = int(re.search(r'action="/settings/tokens/(\d+)"', client.get("/settings", headers=ALICE).text).group(1))
    client.post(f"/settings/tokens/{grant_id}/delete", headers=ALICE)
    assert list_tools(client, renewed["access_token"]).status_code == 401
    assert refresh(client, cid, renewed["refresh_token"]).json()["error"] == "invalid_grant"


def test_grant_ends_after_90_days_without_refresh(client):
    cid = register(client)
    issued = tokens_for(client, cid)
    with sqlite3.connect(client.db_path) as db:
        db.execute("UPDATE api_tokens SET expires_at = '2000-01-01'")
    assert refresh(client, cid, issued["refresh_token"]).json()["error"] == "invalid_grant"


def test_redirect_url_keeps_existing_query():
    assert oauth.redirect_url("https://a.example/cb?x=1", BASE, "s", code="c") == \
        f"https://a.example/cb?x=1&code=c&state=s&iss={BASE.replace(':', '%3A').replace('/', '%2F')}"
