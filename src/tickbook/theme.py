"""Per-user stylesheet: accent colour and category colours.

Served as a stylesheet because the Content-Security-Policy forbids inline styles.
"""

import hashlib
import re

THEMES = ("system", "light", "dark")
# (light, dark, gradient partner light, gradient partner dark)
ACCENTS = {
    "green": ("#1f8a5b", "#3ccf8e", "#1a7fa8", "#4cb8e0"),
    "blue": ("#2563c9", "#6ea8ff", "#6a4fd0", "#a48cff"),
    "violet": ("#7046c8", "#b197fc", "#c2418a", "#f08cc2"),
    "pink": ("#c2347a", "#f783b8", "#d9622b", "#ffa26b"),
    "orange": ("#c25a12", "#ffa94d", "#c2347a", "#f783b8"),
    "teal": ("#0f7f86", "#3bc9db", "#2f8a3e", "#69db7c"),
}
DEFAULT_ACCENT = "green"
CATEGORY_PALETTE = ["#e8590c", "#1c7ed6", "#2f9e44", "#ae3ec9", "#f59f00", "#0ca678",
                    "#d6336c", "#4263eb", "#74b816", "#868e96"]
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def is_hex(value: str | None) -> bool:
    return bool(value and _HEX.match(value))


def category_color(category_id: int, color: str | None) -> str:
    return color if is_hex(color) else CATEGORY_PALETTE[category_id % len(CATEGORY_PALETTE)]


def _on(color: str) -> str:
    """Black or white, whichever reads better on `color` (WCAG relative luminance)."""
    def channel(c: int) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    lum = 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    return "#0c1a14" if lum > 0.35 else "#ffffff"


def user_css(accent: str | None, categories) -> str:
    if is_hex(accent):
        light = dark = accent
        partner_light = partner_dark = f"color-mix(in oklch, {accent} 65%, #1a7fa8)"
    else:
        light, dark, partner_light, partner_dark = ACCENTS.get(accent or "", ACCENTS[DEFAULT_ACCENT])
    lines = [
        ":root {",
        f"  --accent: light-dark({light}, {dark});",
        f"  --accent-2: light-dark({partner_light}, {partner_dark});",
        f"  --on-accent: light-dark({_on(light)}, {_on(dark)});",
        "}",
    ]
    lines += [f".sw-{name} {{ --sw: light-dark({v[0]}, {v[1]}); }}" for name, v in ACCENTS.items()]
    lines += [f".swp-{i} {{ --sw: {color}; }}" for i, color in enumerate(CATEGORY_PALETTE)]
    lines += [f".c-{c['id']} {{ --cat: {category_color(c['id'], c['color'])}; }}" for c in categories]
    return "\n".join(lines) + "\n"


def css_version(css: str) -> str:
    return hashlib.sha256(css.encode()).hexdigest()[:10]
