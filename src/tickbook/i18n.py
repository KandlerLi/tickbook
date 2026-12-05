import json
from functools import cache
from importlib import resources

LOCALES = {"en": "English", "de": "Deutsch", "zh": "中文"}
MONTH_NAMES = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember"],
    "zh": [f"{i}月" for i in range(1, 13)],
}
# German abbreviations as recommended by Duden.
MONTH_ABBR = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "de": ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.",
           "Nov.", "Dez."],
    "zh": [f"{i}月" for i in range(1, 13)],
}
# long/short follow the locale; iso is ISO 8601, dot is DIN 5008's numeric form.
MONTH_FORMATS = ("long", "short", "iso", "dot", "slash")
DEFAULT_MONTH_FORMAT = "long"


@cache
def catalog(locale: str) -> dict[str, str]:
    return json.loads(resources.files("tickbook.locales").joinpath(f"{locale}.json").read_text())


def translate(locale: str, key: str, **kwargs) -> str:
    text = catalog(locale).get(key) or catalog("en").get(key, key)
    return text.format(**kwargs) if kwargs else text


def negotiate(user_locale: str | None, accept_language: str | None, fallback: str) -> str:
    if user_locale in LOCALES:
        return user_locale
    for part in (accept_language or "").split(","):
        tag = part.split(";")[0].strip().lower()[:2]
        if tag in LOCALES:
            return tag
    return fallback if fallback in LOCALES else "en"


def month_label(locale: str, month: str, fmt: str = DEFAULT_MONTH_FORMAT) -> str:
    year, mon = month.split("-")
    i = int(mon) - 1
    if fmt == "iso":
        return f"{year}-{mon}"
    if fmt == "dot":
        return f"{mon}.{year}"
    if fmt == "slash":
        return f"{mon}/{year}"
    if locale == "zh":
        return f"{year}年{MONTH_NAMES['zh'][i]}"
    names = MONTH_ABBR if fmt == "short" else MONTH_NAMES
    return f"{names[locale][i]} {year}"


def date_label(locale: str, iso: str, fmt: str = DEFAULT_MONTH_FORMAT) -> str:
    """A full date in the style of the user's month format."""
    year, mon, day = iso.split("-")
    i, d = int(mon) - 1, int(day)
    if fmt == "iso":
        return iso
    if fmt == "dot":
        return f"{day}.{mon}.{year}"
    if fmt == "slash":
        return f"{day}/{mon}/{year}"
    if locale == "zh":
        return f"{year}年{int(mon)}月{d}日"
    names = MONTH_ABBR if fmt == "short" else MONTH_NAMES
    if locale == "de":
        return f"{d}. {names['de'][i]} {year}"
    return f"{d} {names['en'][i]} {year}"
