"""API token permissions and secrets (docs/design.md, "API tokens and MCP")."""
import hashlib
import secrets
from datetime import date, timedelta

from .domain import parse_date

# Per area, the access levels from lowest to highest; a level includes the ones before it.
AREAS: dict[str, tuple[str, ...]] = {
    "month": ("none", "read", "book", "write"),
    "defaults": ("none", "read", "write"),
    "accounts": ("none", "read", "write"),
}
READ_ONLY = {"month": "read", "defaults": "read", "accounts": "read"}

EXPIRY_DAYS = ("7", "30", "90", "365")
DEFAULT_EXPIRY = "90"
PREFIX = "tbk_"


def permissions_from(form: dict) -> dict[str, str]:
    """Permissions from form fields named perm_<area>; anything unknown becomes none."""
    return {area: form.get(f"perm_{area}") if form.get(f"perm_{area}") in levels else "none"
            for area, levels in AREAS.items()}


def allows(permissions: dict[str, str], area: str, level: str) -> bool:
    levels = AREAS[area]
    return levels.index(permissions.get(area, "none")) >= levels.index(level)


def can_read_any(permissions: dict[str, str]) -> bool:
    return any(allows(permissions, area, "read") for area in AREAS)


def expiry_from(choice: str, custom: str, today: date | None = None) -> str | None:
    """ISO date the token expires after, or None for no expiry; raises ValueError."""
    today = today or date.today()
    if choice == "none":
        return None
    if choice == "custom":
        day = date.fromisoformat(parse_date(custom))
        if day <= today:
            raise ValueError("expiry in the past")
        return day.isoformat()
    if choice not in EXPIRY_DAYS:
        raise ValueError("unknown expiry")
    return (today + timedelta(days=int(choice))).isoformat()


def new_secret() -> tuple[str, str, str]:
    """(secret, its hash, a short hint to recognise it in lists)."""
    secret = PREFIX + secrets.token_urlsafe(32)
    return secret, hash_secret(secret), secret[len(PREFIX):len(PREFIX) + 4]


def hash_secret(secret: str) -> str:
    # The secret is 256 random bits, so a fast hash is enough: there is nothing to brute-force.
    return hashlib.sha256(secret.encode()).hexdigest()
