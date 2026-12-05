"""A minimal OAuth 2.1 authorization server for /mcp (docs/design.md, "OAuth").

Public clients only: authorization code with PKCE (S256), refresh tokens that rotate on every use.
A grant is an api_tokens row with client_id set, so it is listed, edited and revoked like any token.
"""
import base64
import hashlib
import json
import re
import secrets
import time
from datetime import date, timedelta
from urllib.parse import urlencode, urlsplit

from . import tokens

ACCESS_SECONDS = 3600
CODE_SECONDS = 600
# A grant ends after this many days without a refresh; every refresh extends it.
GRANT_DAYS = 90
# Registered clients that never got a grant are forgotten after this long.
UNUSED_CLIENT_SECONDS = 30 * 86400
# Registration is open, so the table needs a ceiling; a household has a handful of clients.
MAX_CLIENTS = 1000
REFRESH_PREFIX = "tbr_"
CODE_PREFIX = "tbc_"
MAX_REDIRECT_URIS = 10
MAX_NAME = 100
MAX_URI = 2000
PKCE = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
# Host and port only: the origin goes into the consent page's Content-Security-Policy.
NETLOC = re.compile(r"^[A-Za-z0-9.\-]+(:\d+)?$|^\[[0-9A-Fa-f:]+\](:\d+)?$")


class OAuthError(Exception):
    def __init__(self, error: str, description: str = "", status: int = 400):
        super().__init__(description or error)
        self.error, self.description, self.status = error, description, status

    def body(self) -> dict:
        return {"error": self.error} | ({"error_description": self.description} if self.description else {})


def protected_resource(base: str) -> dict:
    return {
        "resource": f"{base}/mcp",
        "authorization_servers": [base],
        "bearer_methods_supported": ["header"],
        "resource_name": "tickbook",
    }


def authorization_server(base: str) -> dict:
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
    }


def valid_redirect_uri(uri) -> bool:
    """https anywhere, http only on the loopback interface; no fragment."""
    if not isinstance(uri, str) or len(uri) > MAX_URI:
        return False
    try:
        parts = urlsplit(uri)
        parts.port  # raises ValueError on a malformed port
    except ValueError:
        return False
    if parts.fragment or not parts.hostname or not NETLOC.match(parts.netloc):
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOOPBACK)


def origin(uri: str) -> str:
    parts = urlsplit(uri)
    return f"{parts.scheme}://{parts.netloc}"


def register_client(conn, metadata, now: int | None = None) -> dict:
    """RFC 7591 registration. Open by design: a client gets nothing until a user approves it."""
    now = now or int(time.time())
    if not isinstance(metadata, dict):
        raise OAuthError("invalid_client_metadata", "expected a JSON object")
    uris = metadata.get("redirect_uris")
    if not isinstance(uris, list) or not 1 <= len(uris) <= MAX_REDIRECT_URIS:
        raise OAuthError("invalid_redirect_uri", f"redirect_uris needs 1 to {MAX_REDIRECT_URIS} entries")
    if not all(valid_redirect_uri(u) for u in uris):
        raise OAuthError("invalid_redirect_uri", "redirect URIs must use https, or http on localhost")
    for grant in metadata.get("grant_types") or []:
        if grant not in ("authorization_code", "refresh_token"):
            raise OAuthError("invalid_client_metadata", f"unsupported grant type: {grant}")
    name = metadata.get("client_name")
    name = name.strip()[:MAX_NAME] if isinstance(name, str) and name.strip() else "MCP client"
    conn.execute("DELETE FROM oauth_clients WHERE created_at < ? AND id NOT IN "
                 "(SELECT client_id FROM api_tokens WHERE client_id IS NOT NULL)", (now - UNUSED_CLIENT_SECONDS,))
    if conn.execute("SELECT count(*) FROM oauth_clients").fetchone()[0] >= MAX_CLIENTS:
        raise OAuthError("temporarily_unavailable", "too many registered clients", status=503)
    client_id = secrets.token_urlsafe(16)
    conn.execute("INSERT INTO oauth_clients (id, name, redirect_uris, created_at) VALUES (?, ?, ?, ?)",
                 (client_id, name, json.dumps(uris), now))
    return {
        "client_id": client_id,
        "client_id_issued_at": now,
        "client_name": name,
        "redirect_uris": uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        # Public client: tickbook issues no client secret, whatever the client asked for.
        "token_endpoint_auth_method": "none",
    }


def client(conn, client_id: str):
    return conn.execute("SELECT * FROM oauth_clients WHERE id = ?", (client_id,)).fetchone()


def check_request(conn, params: dict, resource: str):
    """Validate an authorization request; returns the client row.

    Raises OAuthError with status 400 when the redirect URI can't be trusted (show the error,
    never redirect), and with status 302 when the error goes back to the client's redirect URI.
    """
    row = client(conn, str(params.get("client_id", "")))
    if row is None:
        raise OAuthError("invalid_client", "unknown client")
    if params.get("redirect_uri") not in json.loads(row["redirect_uris"]):
        raise OAuthError("invalid_request", "redirect_uri is not registered for this client")
    if params.get("response_type") != "code":
        raise OAuthError("unsupported_response_type", status=302)
    if params.get("code_challenge_method") != "S256" or not PKCE.match(str(params.get("code_challenge", ""))):
        raise OAuthError("invalid_request", "PKCE with S256 is required", status=302)
    if params.get("resource") and str(params["resource"]).rstrip("/") != resource:
        raise OAuthError("invalid_target", "unknown resource", status=302)
    return row


def redirect_url(redirect_uri: str, issuer: str, state: str | None, **params) -> str:
    query = {k: v for k, v in params.items() if v} | ({"state": state} if state else {}) | {"iss": issuer}
    return redirect_uri + ("&" if "?" in redirect_uri else "?") + urlencode(query)


def create_code(conn, client_id: str, user_id: int, redirect_uri: str, code_challenge: str,
                permissions: dict, now: int | None = None) -> str:
    now = now or int(time.time())
    code = CODE_PREFIX + secrets.token_urlsafe(32)
    conn.execute("DELETE FROM oauth_codes WHERE expires_at < ?", (now,))
    conn.execute(
        "INSERT INTO oauth_codes (code_hash, client_id, user_id, redirect_uri, code_challenge, permissions, "
        "expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (tokens.hash_secret(code), client_id, user_id, redirect_uri, code_challenge, json.dumps(permissions),
         now + CODE_SECONDS),
    )
    return code


def _issue(conn, token_id: int, now: int, old_refresh_hash: str | None) -> dict:
    access, access_hash, hint = tokens.new_secret()
    refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
    conn.execute(
        "UPDATE api_tokens SET secret_hash = ?, secret_hint = ?, access_expires_at = ?, refresh_hash = ?, "
        "previous_refresh_hash = ?, expires_at = ? WHERE id = ?",
        (access_hash, hint, now + ACCESS_SECONDS, tokens.hash_secret(refresh), old_refresh_hash,
         (date.fromtimestamp(now) + timedelta(days=GRANT_DAYS)).isoformat(), token_id),
    )
    return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_SECONDS, "refresh_token": refresh}


def exchange_code(conn, form: dict, now: int | None = None) -> dict:
    now = now or int(time.time())
    code = str(form.get("code", ""))
    # Single use: the code is gone once anyone presents it, right or wrong.
    row = conn.execute("DELETE FROM oauth_codes WHERE code_hash = ? RETURNING *",
                       (tokens.hash_secret(code),)).fetchone()
    if row is None or row["expires_at"] < now:
        raise OAuthError("invalid_grant", "unknown or expired code")
    if form.get("client_id") != row["client_id"] or form.get("redirect_uri") != row["redirect_uri"]:
        raise OAuthError("invalid_grant", "client or redirect_uri does not match the code")
    verifier = str(form.get("code_verifier", ""))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    if not PKCE.match(verifier) or not secrets.compare_digest(challenge, row["code_challenge"]):
        raise OAuthError("invalid_grant", "code_verifier does not match")
    name = client(conn, row["client_id"])["name"]
    # Placeholder secret until _issue sets the first access token in the same transaction.
    token_id = conn.execute(
        "INSERT INTO api_tokens (user_id, name, secret_hash, secret_hint, permissions, client_name, client_id) "
        "VALUES (?, ?, ?, '', ?, ?, ?)",
        (row["user_id"], name, secrets.token_hex(32), row["permissions"], name, row["client_id"]),
    ).lastrowid
    return _issue(conn, token_id, now, None)


def refresh(conn, form: dict, now: int | None = None) -> dict:
    now = now or int(time.time())
    digest = tokens.hash_secret(str(form.get("refresh_token", "")))
    row = conn.execute("SELECT id, client_id, expires_at FROM api_tokens WHERE refresh_hash = ?",
                       (digest,)).fetchone()
    if row is None:
        # A refresh token that was already rotated away may have been stolen: end the grant.
        conn.execute("DELETE FROM api_tokens WHERE previous_refresh_hash = ?", (digest,))
        raise OAuthError("invalid_grant", "unknown refresh token")
    if form.get("client_id") != row["client_id"]:
        raise OAuthError("invalid_grant", "refresh token belongs to another client")
    if row["expires_at"] and row["expires_at"] < date.fromtimestamp(now).isoformat():
        raise OAuthError("invalid_grant", "grant expired")
    return _issue(conn, row["id"], now, digest)
