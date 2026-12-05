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


def month_label(locale: str, month: str) -> str:
    year, mon = month.split("-")
    name = MONTH_NAMES[locale][int(mon) - 1]
    return f"{year}年{name}" if locale == "zh" else f"{name} {year}"
