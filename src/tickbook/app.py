import base64
import contextlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from importlib import metadata, resources
from typing import Annotated
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.routing import Route

from . import db, mcp_server, networth, oauth, sankey, store, theme, tokens
from .domain import (
    CURRENCIES, DEFAULT_CURRENCY, INTERVALS, KINDS, NUMBER_FORMATS, add_months, current_month, days_overdue,
    format_amount, format_amount_input, format_money, format_percent, is_month, parse_amount, summarize,
)
from .i18n import DEFAULT_MONTH_FORMAT, LOCALES, MONTH_FORMATS, date_label, month_label, negotiate, translate



@dataclass(frozen=True)
class Settings:
    db_path: str = "/data/tickbook.db"
    auth_header: str = "Remote-User"
    dev_user: str | None = None
    default_locale: str = "en"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_path=os.environ.get("TICKBOOK_DB_PATH", cls.db_path),
            auth_header=os.environ.get("TICKBOOK_AUTH_HEADER", cls.auth_header),
            dev_user=os.environ.get("TICKBOOK_DEV_USER") or None,
            default_locale=os.environ.get("TICKBOOK_DEFAULT_LOCALE", cls.default_locale),
        )


@dataclass
class Ctx:
    conn: sqlite3.Connection
    user: sqlite3.Row
    locale: str
    extra: dict = field(default_factory=dict)

    @property
    def uid(self) -> int:
        return self.user["id"]

    @property
    def month_format(self) -> str:
        fmt = self.user["month_format"]
        return fmt if fmt in MONTH_FORMATS else DEFAULT_MONTH_FORMAT

    @property
    def comma(self) -> bool:
        """Whether amounts use a decimal comma: the user's number format, else their language's."""
        fmt = self.user["number_format"]
        return fmt == "comma" if fmt in NUMBER_FORMATS else self.locale == "de"

    @property
    def currency(self) -> str:
        code = self.user["currency"]
        return code if code in CURRENCIES else DEFAULT_CURRENCY

    def t(self, key: str, **kw) -> str:
        return translate(self.locale, key, **kw)


CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "form-action {form_action}; frame-ancestors 'none'; base-uri 'none'"
)
# Machine endpoints: they authenticate by token or not at all, never by the proxy's cookie.
NO_CROSS_SITE_CHECK = ("/mcp", "/oauth/register", "/oauth/token")
NO_STORE = {"Cache-Control": "no-store"}
AUTHORIZE_FIELDS = ("client_id", "redirect_uri", "response_type", "code_challenge", "code_challenge_method",
                    "state", "resource", "scope")

SECURITY_HEADERS = {
    "Content-Security-Policy": CSP.format(form_action="'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    conn = db.connect(settings.db_path)
    db.migrate(conn)

    mcp_app, mcp_manager = mcp_server.create(conn)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async with mcp_manager.run():
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    # A Route, not a Mount: a Mount would redirect POST /mcp to /mcp/.
    app.router.routes.append(Route("/mcp", endpoint=mcp_app, methods=["GET", "POST", "DELETE"]))
    app.mount("/static", StaticFiles(directory=str(resources.files("tickbook") / "static")), name="static")
    templates = Jinja2Templates(directory=str(resources.files("tickbook") / "templates"))
    templates.env.globals["version"] = metadata.version("tickbook")
    # Inline: iOS fetches the home screen icon without the forward-auth cookie, so a URL gets the login redirect.
    icon = (resources.files("tickbook") / "static" / "apple-touch-icon.png").read_bytes()
    templates.env.globals["touch_icon"] = "data:image/png;base64," + base64.b64encode(icon).decode()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Authelia's cookie is SameSite=Lax already; this also refuses cross-site form posts.
        if request.method not in ("GET", "HEAD") and request.url.path not in NO_CROSS_SITE_CHECK and \
                request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
            return PlainTextResponse("cross-site request refused", status_code=403)
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    def ctx(request: Request) -> Ctx:
        username = request.headers.get(settings.auth_header) or settings.dev_user
        if not username:
            raise HTTPException(401, "not authenticated")
        user = store.get_or_create_user(conn, username)
        locale = negotiate(user["locale"], request.headers.get("accept-language"), settings.default_locale)
        return Ctx(conn, user, locale)

    C = Annotated[Ctx, Depends(ctx)]

    def render(request: Request, c: Ctx, template: str, **context) -> HTMLResponse:
        cats = store.categories(c.conn, c.uid)
        css = theme.user_css(c.user["accent"], cats)
        return templates.TemplateResponse(
            request,
            template,
            {
                "t": c.t,
                "fmt": lambda cents: format_amount(cents, c.comma),
                "money": lambda cents, whole=False: format_money(cents, c.comma, c.currency, whole),
                "currency": c.currency,
                "currency_symbol": CURRENCIES[c.currency],
                "currencies": CURRENCIES,
                "pct": lambda part, whole: format_percent(part, whole, c.comma, c.locale == "de"),
                "fmt_input": lambda cents: format_amount_input(cents, c.comma),
                "decimal_sep": "," if c.comma else ".",
                "number_format": c.user["number_format"] if c.user["number_format"] in NUMBER_FORMATS else "",
                "number_formats": NUMBER_FORMATS,
                "month_label": lambda m: month_label(c.locale, m, c.month_format),
                "date_label": lambda d: date_label(c.locale, d, c.month_format),
                "month_format": c.month_format,
                "month_formats": MONTH_FORMATS,
                "label_as": lambda m, f: month_label(c.locale, m, f),
                "user": c.user,
                "locale": c.locale,
                "locales": LOCALES,
                "kinds": KINDS,
                "intervals": INTERVALS,
                "categories": cats,
                "category_color": theme.category_color,
                "palette": theme.CATEGORY_PALETTE,
                "theme": c.user["theme"] if c.user["theme"] in theme.THEMES else "system",
                "themes": theme.THEMES,
                "accent": c.user["accent"] or theme.DEFAULT_ACCENT,
                "accents": theme.ACCENTS,
                "css_version": theme.css_version(css),
                "error": request.query_params.get("error"),
                "this_month": current_month(),
                **context,
            },
        )

    def back(url: str, error: str | None = None, **params: str) -> RedirectResponse:
        path, _, fragment = url.partition("#")
        query = urlencode(({"error": error} if error else {}) | params)
        return RedirectResponse(path + ("?" + query if query else "") + ("#" + fragment if fragment else ""),
                                status_code=303)

    def check_month(month: str) -> str:
        if not is_month(month):
            raise HTTPException(404)
        return month

    def amount_or_none(text: str | None) -> int | None:
        return parse_amount(text) if text and text.strip() else None

    @app.get("/healthz", include_in_schema=False)
    def healthz():
        conn.execute("SELECT 1")
        return PlainTextResponse("ok")

    @app.get("/")
    def index(c: C):
        return RedirectResponse(f"/m/{current_month()}", status_code=303)

    # Month view

    @app.get("/m/{month}", response_class=HTMLResponse)
    def month_view(request: Request, month: str, c: C):
        check_month(month)
        entries = store.month_entries(c.conn, c.uid, month)
        start, start_set = store.start_balance(c.conn, c.uid, month)
        # A deleted one-off is only marked removed, so its undo can restore it; the list hides it.
        groups = {k: [e for e in entries if e.kind == k and not (e.removed and e.default_id is None)]
                  for k in KINDS}
        overdue = {e.key: n for e in entries if (n := days_overdue(e, month, date.today()))}
        return render(
            request, c, "month.html",
            month=month,
            prev=add_months(month, -1),
            next=add_months(month, 1),
            groups=groups,
            sums={k: sum(e.effective_amount for e in groups[k] if not e.removed) for k in KINDS},
            summary=summarize(entries, start),
            start_set=start_set,
            overdue=overdue,
            undo=undo_offer(request, entries),
            category_names={r["id"]: r["name"] for r in store.categories(c.conn, c.uid)},
            today=date.today().isoformat(),
        )

    def undo_offer(request: Request, entries) -> dict | None:
        """What the toast after ticking or removing offers to undo, from the redirect's query."""
        q = request.query_params
        action, key = q.get("undo"), q.get("key")
        entry = next((e for e in entries if e.key == key), None)
        state = {"ticked": entry and entry.booked and not entry.removed,
                 "unticked": entry and not entry.booked and not entry.removed,
                 "removed": entry and entry.removed,
                 "deleted": entry and entry.removed}
        if not state.get(action):
            return None
        return {"action": action, "entry": entry, "amount": q.get("amount", ""), "on": q.get("on", "")}

    @app.get("/m/{month}/sankey", response_class=HTMLResponse)
    def sankey_view(request: Request, month: str, c: C, source: str = "planned"):
        check_month(month)
        actual = source == "actual"
        cats = store.categories(c.conn, c.uid)
        diagram = sankey.build(
            store.month_entries(c.conn, c.uid, month),
            {r["id"]: r["name"] for r in cats},
            {k: c.t(f"sankey.{k}") for k in ("total", "free", "deficit", "uncategorized")},
            actual,
        )
        return render(
            request, c, "sankey.html",
            month=month, prev=add_months(month, -1), next=add_months(month, 1),
            diagram=diagram, actual=actual,
        )

    @app.post("/m/{month}/start")
    def set_start(month: str, c: C, start_balance: Annotated[str, Form()] = "",
                  clear: Annotated[str, Form()] = ""):
        url = f"/m/{check_month(month)}"
        try:
            value = None if clear else amount_or_none(start_balance)
            store.set_start_balance(c.conn, c.uid, month, value)
        except ValueError:
            return back(url, "amount")
        return back(url)

    @app.post("/m/{month}/e/{key}/toggle")
    def toggle(month: str, key: str, c: C,
               booked_amount: Annotated[str, Form()] = "", booked_on: Annotated[str, Form()] = ""):
        """Tick or untick. Undoing an untick sends the amount and date it had, so they come back."""
        check_month(month)
        entry = next((e for e in store.month_entries(c.conn, c.uid, month) if e.key == key), None)
        if entry is None:
            raise HTTPException(404)
        if entry.booked:
            store.update_entry(c.conn, c.uid, month, key, booked=0, booked_amount=None, booked_on=None)
            undone = {"amount": "" if entry.booked_amount is None else f"{entry.booked_amount / 100:.2f}", "on": entry.booked_on or ""}
            return back(f"/m/{month}#{key}", undo="unticked", key=key, **undone)
        try:
            amount = amount_or_none(booked_amount)
            day = date.fromisoformat(booked_on).isoformat() if booked_on else None
        except ValueError:
            amount, day = None, None
        store.update_entry(c.conn, c.uid, month, key, booked=1,
                           booked_amount=entry.amount if amount is None else amount,
                           booked_on=day or date.today().isoformat())
        return back(f"/m/{month}#{key}", undo="ticked", key=key)

    @app.post("/m/{month}/e/{key}")
    def edit_entry(
        month: str, key: str, c: C,
        name: Annotated[str, Form()] = "",
        amount: Annotated[str, Form()] = "",
        booked_amount: Annotated[str, Form()] = "",
        category_id: Annotated[str, Form()] = "",
        note: Annotated[str, Form()] = "",
    ):
        url = f"/m/{check_month(month)}"
        try:
            fields = {
                "name": name.strip() or None,
                "amount": amount_or_none(amount),
                "category_id": store.own_category(c.conn, c.uid, int(category_id)) if category_id.isdigit() else None,
                "note": note.strip() or None,
            }
            if booked_amount.strip():
                fields["booked_amount"] = parse_amount(booked_amount)
        except ValueError:
            return back(url, "amount")
        if key.startswith("e") and (fields["name"] is None or fields["amount"] is None):
            return back(url, "name" if fields["name"] is None else "amount")
        if not store.update_entry(c.conn, c.uid, month, key, **fields):
            raise HTTPException(404)
        return back(f"{url}#{key}")

    @app.post("/m/{month}/e/{key}/remove")
    def remove_entry(month: str, key: str, c: C):
        check_month(month)
        if not store.update_entry(c.conn, c.uid, month, key, removed=1):
            raise HTTPException(404)
        if key.startswith("e"):
            return back(f"/m/{month}", undo="deleted", key=key)
        return back(f"/m/{month}#{key}", undo="removed", key=key)

    @app.post("/m/{month}/e/{key}/restore")
    def restore_entry(month: str, key: str, c: C):
        check_month(month)
        if not store.update_entry(c.conn, c.uid, month, key, removed=0):
            raise HTTPException(404)
        return back(f"/m/{month}#{key}")

    @app.post("/m/{month}/order")
    async def order_month(request: Request, month: str, c: C):
        keys = [str(k) for k in (await request.form()).getlist("key")]
        store.reorder_month(c.conn, c.uid, check_month(month), keys)
        return Response(status_code=204)

    @app.post("/m/{month}/entries")
    def add_entry(
        month: str, c: C,
        name: Annotated[str, Form()] = "",
        kind: Annotated[str, Form()] = "expense",
        amount: Annotated[str, Form()] = "",
        category_id: Annotated[str, Form()] = "",
    ):
        url = f"/m/{check_month(month)}"
        if not name.strip():
            return back(url, "name")
        try:
            cents = parse_amount(amount)
        except ValueError:
            return back(url, "amount")
        if kind not in KINDS or cents < 0:
            return back(url, "amount")
        cat = store.own_category(c.conn, c.uid, int(category_id)) if category_id.isdigit() else None
        store.add_entry(c.conn, c.uid, month, name.strip(), kind, cents, cat)
        return back(url)

    # Defaults

    def defaults_sums(items, month: str | None, this_month: str) -> dict[str, int]:
        """Filtered by month: what that month gets. Otherwise the average month of the
        defaults valid now, a yearly one counting a twelfth, so the sum compares to income."""
        if month:
            return {k: sum(d.amount for d in items if d.kind == k) for k in KINDS}
        now = [d for d in items if d.valid_from <= this_month and not (d.valid_until and d.valid_until < this_month)]
        return {k: round(sum(d.amount / d.interval_months for d in now if d.kind == k)) for k in KINDS}

    @app.get("/defaults", response_class=HTMLResponse)
    def defaults_view(request: Request, c: C, month: str = "", expired: str = ""):
        items = store.defaults(c.conn, c.uid)
        this_month = current_month()
        expired_count = sum(1 for d in items if d.valid_until and d.valid_until < this_month)
        if not expired and not is_month(month):
            items = [d for d in items if not (d.valid_until and d.valid_until < this_month)]
        if is_month(month):
            items = [d for d in items if d.occurs_in(month)]
        kind_order = {k: i for i, k in enumerate(KINDS)}
        items.sort(key=lambda d: (kind_order[d.kind], d.sort, d.name.lower(), d.valid_from))
        return render(
            request, c, "defaults.html",
            items=items,
            groups={k: [d for d in items if d.kind == k] for k in KINDS},
            sums=defaults_sums(items, month if is_month(month) else None, this_month),
            filter_month=month if is_month(month) else "",
            show_expired=bool(expired),
            expired_count=expired_count,
            category_names={r["id"]: r["name"] for r in store.categories(c.conn, c.uid)},
        )

    @app.post("/defaults")
    async def create_default(request: Request, c: C):
        form = dict(await request.form())
        try:
            fields = store.default_fields(c.conn, c.uid, form)
            for required in ("name", "kind", "amount", "valid_from"):
                if required not in fields:
                    raise ValueError("name" if required == "name" else "amount")
        except ValueError as err:
            return back("/defaults", str(err))
        store.add_default(c.conn, c.uid, **fields)
        return back("/defaults")

    @app.post("/defaults/order")
    async def order_defaults(request: Request, c: C):
        ids = [int(i) for i in (await request.form()).getlist("key") if str(i).isdigit()]
        store.reorder_defaults(c.conn, c.uid, ids)
        return Response(status_code=204)

    @app.post("/defaults/{default_id}/change")
    async def change_default(request: Request, default_id: int, c: C):
        form = dict(await request.form())
        month = form.pop("from_month", "")
        if not is_month(month):
            return back("/defaults", "month")
        try:
            fields = store.default_fields(c.conn, c.uid, form)
            store.change_default_from(c.conn, c.uid, default_id, month, **fields)
        except ValueError as err:
            return back("/defaults", str(err))
        except LookupError:
            raise HTTPException(404) from None
        return back("/defaults")

    @app.post("/defaults/{default_id}/end")
    def end_default(default_id: int, c: C, until: Annotated[str, Form()] = ""):
        d = store.get_default(c.conn, c.uid, default_id)
        if d is None:
            raise HTTPException(404)
        if until and (not is_month(until) or until < d.valid_from):
            return back("/defaults", "month")
        store.update_default(c.conn, c.uid, default_id, valid_until=until or None)
        return back("/defaults")

    @app.post("/defaults/{default_id}/correct")
    async def correct_default(request: Request, default_id: int, c: C):
        if store.get_default(c.conn, c.uid, default_id) is None:
            raise HTTPException(404)
        try:
            fields = store.default_fields(c.conn, c.uid, dict(await request.form()))
        except ValueError as err:
            return back("/defaults", str(err))
        store.update_default(c.conn, c.uid, default_id, **fields)
        return back("/defaults")

    @app.post("/defaults/{default_id}/delete")
    def remove_default(default_id: int, c: C):
        store.delete_default(c.conn, c.uid, default_id)
        return back("/defaults")

    # Accounts

    def iso_day(text: str) -> str:
        return date.fromisoformat(text.strip()).isoformat()

    @app.get("/accounts", response_class=HTMLResponse)
    def accounts_view(request: Request, c: C, range: str = "12m"):
        accts = store.accounts(c.conn, c.uid)
        snaps = store.balances(c.conn, c.uid)
        active = {a["id"]: [(d, v) for d, v, _ in snaps.get(a["id"], [])] for a in accts if not a["archived"]}
        since = None
        if range == "12m":
            since = (date.today().replace(day=1) - timedelta(days=365)).isoformat()
        series = networth.total_series(active, since)
        today = date.today().isoformat()
        interest = store.interest(c.conn, c.uid)
        return render(
            request, c, "accounts.html",
            accounts=accts,
            interest=interest,
            year=date.today().year,
            tax_allowance=c.user["tax_allowance"],
            allowance=store.allowance_summary(accts, interest, date.today().year),
            snapshots=snaps,
            latest={aid: s[-1] for aid, s in snaps.items()},
            sparklines={aid: networth.sparkline([(d, v) for d, v, _ in s]) for aid, s in snaps.items()},
            total=sum(networth.balance_at(s, today) for s in active.values()),
            change=(series[-1][1] - series[0][1]) if len(series) > 1 else None,
            change_since=series[0][0] if len(series) > 1 else None,
            chart=networth.chart(series),
            range=range if range in ("12m", "all") else "12m",
            account_kinds=store.ACCOUNT_KINDS,
            today=today,
        )

    @app.post("/accounts")
    def create_account(c: C, name: Annotated[str, Form()] = "", kind: Annotated[str, Form()] = "checking",
                       amount: Annotated[str, Form()] = "", day: Annotated[str, Form()] = ""):
        if not name.strip():
            return back("/accounts", "name")
        try:
            cents = amount_or_none(amount)
            snapshot_day = iso_day(day) if cents is not None else None
        except ValueError:
            return back("/accounts", "amount")
        aid = store.add_account(c.conn, c.uid, name.strip(), kind if kind in store.ACCOUNT_KINDS else "other")
        if cents is not None:
            store.set_balance(c.conn, c.uid, aid, snapshot_day, cents)
        return back("/accounts")

    @app.post("/accounts/{account_id}/balance")
    def add_balance(account_id: int, c: C, amount: Annotated[str, Form()] = "",
                    day: Annotated[str, Form()] = "", mode: Annotated[str, Form()] = "set"):
        try:
            cents, snapshot_day = parse_amount(amount), iso_day(day)
        except ValueError:
            return back("/accounts", "amount")
        if mode in ("add", "subtract"):
            base = store.balance_on(c.conn, account_id, snapshot_day)
            cents = base + cents if mode == "add" else base - cents
        if not store.set_balance(c.conn, c.uid, account_id, snapshot_day, cents):
            raise HTTPException(404)
        return back("/accounts")

    @app.post("/accounts/{account_id}/interest")
    def set_interest(account_id: int, c: C, year: Annotated[str, Form()] = "",
                     amount: Annotated[str, Form()] = ""):
        try:
            y, cents = int(year), amount_or_none(amount)
        except ValueError:
            return back("/accounts", "amount")
        if not 1900 <= y <= 9999:
            return back("/accounts", "year")
        if not store.set_interest(c.conn, c.uid, account_id, y, cents):
            raise HTTPException(404)
        return back("/accounts")

    @app.post("/accounts/balances/{balance_id}/delete")
    def delete_balance(balance_id: int, c: C):
        store.delete_balance(c.conn, c.uid, balance_id)
        return back("/accounts")

    @app.post("/accounts/{account_id}")
    def edit_account(account_id: int, c: C, name: Annotated[str, Form()] = "",
                     kind: Annotated[str, Form()] = "", archived: Annotated[str, Form()] = "",
                     tax_allowance: Annotated[str | None, Form()] = None):
        if not name.strip():
            return back("/accounts", "name")
        fields = {}
        if tax_allowance is not None:  # only sent while the allowance is switched on in the settings
            try:
                fields["tax_allowance"] = amount_or_none(tax_allowance)
            except ValueError:
                return back("/accounts", "amount")
        store.update_account(c.conn, c.uid, account_id, name=name.strip(),
                             kind=kind if kind in store.ACCOUNT_KINDS else "other", archived=1 if archived else 0,
                             **fields)
        return back("/accounts")

    @app.post("/accounts/{account_id}/delete")
    def remove_account(account_id: int, c: C):
        store.delete_account(c.conn, c.uid, account_id)
        return back("/accounts")

    # Settings

    def settings_page(request: Request, c: Ctx, **extra) -> HTMLResponse:
        rows = store.api_tokens(c.conn, c.uid)
        response = render(
            request, c, "settings.html",
            api_tokens=[dict(r) | {"permissions": json.loads(r["permissions"])} for r in rows],
            token_areas=tokens.AREAS,
            read_only=tokens.READ_ONLY,
            expiry_days=tokens.EXPIRY_DAYS,
            default_expiry=tokens.DEFAULT_EXPIRY,
            mcp_url=f"{mcp_server.base_url(request.scope)}/mcp",
            today=date.today().isoformat(),
            **extra,
        )
        if "new_secret" in extra:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/settings", response_class=HTMLResponse)
    def settings_view(request: Request, c: C):
        return settings_page(request, c)

    # API tokens: the secret is shown once, in the response to the request that made it.

    @app.post("/settings/tokens")
    async def create_token(request: Request, c: C):
        form = dict(await request.form())
        name = str(form.get("name", "")).strip()
        if not name:
            return back("/settings", "name")
        try:
            expires = tokens.expiry_from(str(form.get("expiry", "")), str(form.get("expiry_custom", "")))
        except ValueError:
            return back("/settings", "expiry")
        secret = store.create_token(c.conn, c.uid, name, tokens.permissions_from(form), expires)
        return settings_page(request, c, new_secret=secret, new_secret_name=name)

    @app.post("/settings/tokens/{token_id}")
    async def edit_token(request: Request, token_id: int, c: C):
        form = dict(await request.form())
        name = str(form.get("name", "")).strip()
        if not name:
            return back("/settings", "name")
        if not store.update_token(c.conn, c.uid, token_id, name, tokens.permissions_from(form)):
            raise HTTPException(404)
        return back("/settings#tokens")

    @app.post("/settings/tokens/{token_id}/regenerate")
    async def regenerate_token(request: Request, token_id: int, c: C):
        form = dict(await request.form())
        try:
            expires = tokens.expiry_from(str(form.get("expiry", "")), str(form.get("expiry_custom", "")))
        except ValueError:
            return back("/settings", "expiry")
        secret = store.regenerate_token(c.conn, c.uid, token_id, expires)
        if secret is None:
            raise HTTPException(404)
        name = next(r["name"] for r in store.api_tokens(c.conn, c.uid) if r["id"] == token_id)
        return settings_page(request, c, new_secret=secret, new_secret_name=name)

    @app.post("/settings/tokens/{token_id}/delete")
    def delete_token(token_id: int, c: C):
        store.delete_token(c.conn, c.uid, token_id)
        return back("/settings#tokens")

    # OAuth for claude.ai and the Claude apps: only /oauth/authorize sits behind the proxy's login.

    @app.get("/.well-known/oauth-protected-resource", include_in_schema=False)
    @app.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
    def resource_metadata(request: Request):
        return JSONResponse(oauth.protected_resource(mcp_server.base_url(request.scope)))

    @app.get("/.well-known/oauth-authorization-server", include_in_schema=False)
    def server_metadata(request: Request):
        return JSONResponse(oauth.authorization_server(mcp_server.base_url(request.scope)))

    @app.post("/oauth/register")
    async def oauth_register(request: Request):
        try:
            metadata_doc = await request.json()
        except ValueError:
            metadata_doc = None
        try:
            return JSONResponse(oauth.register_client(conn, metadata_doc), status_code=201, headers=NO_STORE)
        except oauth.OAuthError as err:
            return JSONResponse(err.body(), status_code=err.status)

    @app.post("/oauth/token")
    async def oauth_token(request: Request):
        form = {k: str(v) for k, v in (await request.form()).items()}
        try:
            if form.get("grant_type") == "authorization_code":
                result = oauth.exchange_code(conn, form)
            elif form.get("grant_type") == "refresh_token":
                result = oauth.refresh(conn, form)
            else:
                raise oauth.OAuthError("unsupported_grant_type")
        except oauth.OAuthError as err:
            return JSONResponse(err.body(), status_code=err.status, headers=NO_STORE)
        return JSONResponse(result, headers=NO_STORE)

    def authorize_request(request: Request, c: Ctx, params: dict):
        """(client, None) for a valid request, or (None, the response that ends it)."""
        base = mcp_server.base_url(request.scope)
        try:
            return oauth.check_request(conn, params, f"{base}/mcp"), None
        except oauth.OAuthError as err:
            if err.status == 302:
                return None, RedirectResponse(oauth.redirect_url(
                    params["redirect_uri"], base, params.get("state"), error=err.error,
                    error_description=err.description), status_code=303)
            response = render(request, c, "oauth.html", nav="settings", oauth_error=err.description)
            response.status_code = 400
            return None, response

    @app.get("/oauth/authorize", response_class=HTMLResponse)
    def oauth_authorize(request: Request, c: C):
        params = {k: request.query_params.get(k, "") for k in AUTHORIZE_FIELDS}
        client, response = authorize_request(request, c, params)
        if response:
            return response
        response = render(
            request, c, "oauth.html", nav="settings",
            client_name=client["name"], redirect_host=urlsplit(params["redirect_uri"]).hostname,
            params=params, token_areas=tokens.AREAS, read_only=tokens.READ_ONLY,
        )
        # Approving redirects to the client, which form-action would otherwise block.
        response.headers["Content-Security-Policy"] = CSP.format(
            form_action=f"'self' {oauth.origin(params['redirect_uri'])}")
        return response

    @app.post("/oauth/authorize")
    async def oauth_approve(request: Request, c: C):
        form = dict(await request.form())
        params = {k: str(form.get(k, "")) for k in AUTHORIZE_FIELDS}
        client, response = authorize_request(request, c, params)
        if response:
            return response
        base = mcp_server.base_url(request.scope)
        if form.get("decision") != "approve":
            return RedirectResponse(oauth.redirect_url(params["redirect_uri"], base, params["state"],
                                                       error="access_denied"), status_code=303)
        code = oauth.create_code(conn, client["id"], c.uid, params["redirect_uri"], params["code_challenge"],
                                 tokens.permissions_from(form))
        return RedirectResponse(oauth.redirect_url(params["redirect_uri"], base, params["state"], code=code),
                                status_code=303)

    @app.post("/settings/locale")
    def set_locale(c: C, locale: Annotated[str, Form()] = ""):
        store.set_locale(c.conn, c.uid, locale if locale in LOCALES else None)
        return back("/settings")

    @app.post("/settings/month-format")
    def set_month_format(c: C, month_format: Annotated[str, Form()] = ""):
        store.set_month_format(c.conn, c.uid, month_format if month_format in MONTH_FORMATS else None)
        return back("/settings")

    @app.post("/settings/number-format")
    def set_number_format(c: C, number_format: Annotated[str, Form()] = ""):
        store.set_number_format(c.conn, c.uid, number_format if number_format in NUMBER_FORMATS else None)
        return back("/settings")

    @app.post("/settings/currency")
    def set_currency(c: C, currency: Annotated[str, Form()] = ""):
        store.set_currency(c.conn, c.uid, currency if currency in CURRENCIES else None)
        return back("/settings")

    @app.post("/settings/tax-allowance")
    def set_tax_allowance(c: C, tax_allowance: Annotated[str, Form()] = ""):
        try:
            store.set_tax_allowance(c.conn, c.uid, amount_or_none(tax_allowance))
        except ValueError:
            return back("/settings", "amount")
        return back("/settings")

    @app.post("/settings/categories")
    def add_category(c: C, name: Annotated[str, Form()] = ""):
        if not name.strip():
            return back("/settings", "name")
        store.add_category(c.conn, c.uid, name.strip())
        return back("/settings")

    @app.get("/user.css", include_in_schema=False)
    def user_css(c: C):
        css = theme.user_css(c.user["accent"], store.categories(c.conn, c.uid))
        # Versioned URL from the page, so it can be cached for good.
        return Response(css, media_type="text/css", headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @app.post("/settings/appearance")
    def set_appearance(c: C, theme_choice: Annotated[str, Form(alias="theme")] = "",
                       accent: Annotated[str, Form()] = "", custom: Annotated[str, Form()] = ""):
        accent_value = custom if accent == "custom" and theme.is_hex(custom) else (
            accent if accent in theme.ACCENTS else None)
        store.set_appearance(c.conn, c.uid, theme_choice if theme_choice in theme.THEMES else None, accent_value)
        return back("/settings")

    @app.post("/settings/categories/{category_id}")
    def edit_category(category_id: int, c: C, name: Annotated[str, Form()] = "",
                      color: Annotated[str, Form()] = "", custom: Annotated[str, Form()] = ""):
        if not name.strip():
            return back("/settings", "name")
        if color == "custom":
            color = custom
        try:
            store.update_category(c.conn, c.uid, category_id, name.strip(), color if theme.is_hex(color) else None)
        except sqlite3.IntegrityError:
            return back("/settings", "duplicate")
        return back("/settings")

    @app.post("/settings/categories/{category_id}/delete")
    def delete_category(category_id: int, c: C):
        store.delete_category(c.conn, c.uid, category_id)
        return back("/settings")

    return app
