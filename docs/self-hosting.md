# Self-hosting tickbook

tickbook is one container with one SQLite file. It has no login of its own:
a reverse proxy signs users in and tells tickbook who they are in an HTTP
header. Each username gets its own book; the first request from a new
username creates it.

## 🔐 The one rule

tickbook believes the username header on every request. So:

- tickbook must be reachable **only** through your proxy. Don't publish its
  port; put it on a network that only the proxy can reach.
- The proxy must **set** the header on every request from the signed-in
  user, replacing anything the browser sent.

Check both once it runs (see [Check your setup](#-check-your-setup)).

## 🐳 Docker Compose with Traefik and Authelia

This example assumes Traefik and Authelia already run on the same Docker
network (`proxy`) and Authelia is set up as a Traefik middleware named
`authelia`, as in
[Authelia's Traefik guide](https://www.authelia.com/integration/proxies/traefik/).
Authelia passes the username as `Remote-User`, tickbook's default.

```yaml
services:
  tickbook:
    image: ghcr.io/kandlerli/tickbook:1
    restart: unless-stopped
    volumes:
      - tickbook-data:/data
    environment:
      TICKBOOK_DEFAULT_LOCALE: en
    networks: [proxy]
    # No "ports:" on purpose: only Traefik reaches tickbook.
    labels:
      - traefik.enable=true
      - traefik.http.routers.tickbook.rule=Host(`tickbook.example.com`)
      - traefik.http.routers.tickbook.entrypoints=websecure
      - traefik.http.routers.tickbook.tls=true
      - traefik.http.routers.tickbook.middlewares=authelia@docker
      - traefik.http.services.tickbook.loadbalancer.server.port=8080

volumes:
  tickbook-data:

networks:
  proxy:
    external: true
```

The `authelia` middleware must forward `Remote-User` from Authelia's
response (`authResponseHeaders=Remote-User,...`); Traefik then replaces
whatever the browser sent.

### The MCP endpoint

AI clients reach tickbook's MCP server at `/mcp` with an API token or an
OAuth access token, and claude.ai and the Claude apps get theirs from
tickbook's OAuth endpoints. Those paths must bypass the proxy's login:

- `/mcp` accepts only tokens and ignores the username header entirely.
- `/oauth/register` and `/oauth/token` hand out nothing without a code
  that a signed-in user approved, and `/.well-known/oauth-*` is public
  metadata.

`/oauth/authorize`, the consent page, stays behind the proxy's login like
the rest of the app. Add a second router; Traefik prefers the longer rule:

```yaml
      - traefik.http.routers.tickbook-mcp.rule=Host(`tickbook.example.com`) && (Path(`/mcp`) || Path(`/oauth/register`) || Path(`/oauth/token`) || PathPrefix(`/.well-known/oauth-`))
      - traefik.http.routers.tickbook-mcp.entrypoints=websecure
      - traefik.http.routers.tickbook-mcp.tls=true
      - traefik.http.routers.tickbook-mcp.service=tickbook
```

tickbook builds the addresses in its OAuth metadata from the request's
`Host` and `X-Forwarded-Proto` headers, which Traefik sets. Leave this
router out if you don't use MCP: everything else keeps working.

## 🔀 Other proxies

Any proxy that authenticates users and sets a header works. Point
`TICKBOOK_AUTH_HEADER` at the header your proxy uses:

| Proxy | Header | `TICKBOOK_AUTH_HEADER` |
| --- | --- | --- |
| Authelia (forward auth) | `Remote-User` | leave the default |
| Authentik (proxy provider) | `X-authentik-username` | `X-authentik-username` |
| oauth2-proxy (reverse proxy mode) | `X-Forwarded-User` | `X-Forwarded-User` |
| oauth2-proxy (`--set-xauthrequest`, behind nginx or Traefik) | `X-Auth-Request-User` | `X-Auth-Request-User` |

Whatever you use, the [check below](#-check-your-setup) tells you whether
the header can be faked.

## ☸️ Kubernetes

The same applies: a Deployment with one replica (SQLite has one writer), a
PersistentVolumeClaim mounted at `/data`, and an Ingress or route behind
your authenticating proxy. Recommended extras:

- A NetworkPolicy that admits traffic only from the ingress controller.
- `runAsUser: 10020`, `runAsNonRoot: true`, no privilege escalation, all
  capabilities dropped; the image is built for that.
- Liveness and readiness probes on `GET /healthz` (port 8080).

## ⚙️ Configuration

| Variable | Default | What it does |
| --- | --- | --- |
| `TICKBOOK_DB_PATH` | `/data/tickbook.db` | the SQLite database file |
| `TICKBOOK_AUTH_HEADER` | `Remote-User` | header carrying the username |
| `TICKBOOK_DEFAULT_LOCALE` | `en` | language when the browser asks for none of `en`, `de`, `zh` |
| `TICKBOOK_DEV_USER` | unset | signs everyone in as this user, ignoring the header. Only for trying it out locally |

Each user can change their language, theme, colours and month format on
the settings page.

## ✅ Check your setup

From another machine, tickbook's own port must not answer:

```sh
curl --max-time 5 http://your-server:8080/healthz   # must fail
```

Through the proxy, a faked header must not get you in. Without signing in,
this must end on your login page (a redirect or 401), never on tickbook:

```sh
curl -s -o /dev/null -w '%{http_code}\n' -H 'Remote-User: someone' https://tickbook.example.com/
```

If you added the MCP router, `/mcp` answers 401 without a token, the OAuth
metadata is public, and the consent page still asks for the proxy's login:

```sh
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://tickbook.example.com/mcp   # 401
curl -s https://tickbook.example.com/.well-known/oauth-authorization-server   # JSON with https:// addresses
curl -s -o /dev/null -w '%{http_code}\n' https://tickbook.example.com/oauth/authorize   # your proxy's redirect, e.g. 302
```

Then sign in in the browser and open *Settings*: it says who you are signed
in as, and which tickbook version runs.

## 💾 Backups

All data is in the database file in `/data`. Copying the file while
tickbook runs can give you a broken copy; use SQLite's online backup
instead. The image has Python, so no extra tools are needed:

```sh
docker compose exec tickbook python -c \
  "import sqlite3; sqlite3.connect('/data/tickbook.db').backup(sqlite3.connect('/data/backup.db'))"
docker compose cp tickbook:/data/backup.db ./tickbook-$(date +%F).db
```

Run that from cron (or a Kubernetes CronJob) and keep a few copies. To
restore, stop tickbook, put the backup in place as `tickbook.db` (removing
any `tickbook.db-wal` and `tickbook.db-shm` next to it), and start it again.

## ⬆️ Updates

```sh
docker compose pull && docker compose up -d
```

tickbook updates its database on startup. Read the
[changelog](../CHANGELOG.md) before a new **major** version, and take a
backup first: a database updated by a newer version can't go back to an
older one.
