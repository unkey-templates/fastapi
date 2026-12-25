# Bookmarks & Collections API

![The demo page: a bookmark library beside the JSON response behind it](docs/screenshot.png)

**Live demo:** [https://fastapi-web-workspace-templates.unkey.app](https://fastapi-web-workspace-templates.unkey.app) ([interactive docs](https://fastapi-web-workspace-templates.unkey.app/docs))

A REST API for saving links. Each user has collections, bookmarks, tags, and notes. Bookmarks store a URL, title, description, notes, collection, tags, and a favorite flag. Lists use cursor pagination and can be filtered. The service is FastAPI on Uvicorn, with Pydantic v2 and async SQLAlchemy 2 against Postgres.

Fork it when you want a typed Python API with real auth, migrations you run yourself, and an OpenAPI document Unkey's gateway can validate.

- `GET /` is a demo page: browse, search, and filter a sample library, and read the API response behind each click
- `GET /demo/collections`, `/demo/bookmarks`, and `/demo/bookmarks/{id}` serve that library without a token, and only read
- `GET /healthz` returns 200 and reports whether Postgres answers `SELECT 1` (`database` is `ok` or `unreachable`)
- OpenAPI 3.1 at `/openapi.json`, Swagger UI at `/docs`, ReDoc at `/redoc`
- JWT auth at `/v1/auth/register`, `/v1/auth/login`, and `/v1/auth/me` (`pyjwt` and `pwdlib` with Argon2)
- CRUD for `/v1/collections`, `/v1/bookmarks`, `/v1/tags`, and notes on a bookmark
- Cursor pagination (`cursor`, `limit`, `next_cursor`, `has_more`) plus `collection_id`, `tag`, `is_favorite`, and `q` on bookmarks
- RFC 9457 `application/problem+json` errors, with `X-Request-Id` on every response
- JSON logs for method, path, status, and duration

## Deploy to Unkey

You need an Unkey workspace with a Compute plan. Unkey builds with [Railpack](https://railpack.com/languages/python/) because the repo has `pyproject.toml`, `uv.lock`, `.python-version`, and a root `main.py`. There is no Dockerfile. Railpack installs the locked dependencies and starts:

```bash
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

`main.py` re-exports `app` from `app.main`. Unkey sets `PORT` to 8080, so the process listens on `0.0.0.0:8080`.

The process exits on boot if `DATABASE_URL` or `JWT_SECRET` is missing, so do these steps in order. The first deployment fails until the database is connected, and the last step deploys again.

1. [Fork this repository](https://github.com/unkey-templates/fastapi/fork). In the [Unkey dashboard](https://app.unkey.com), open **Projects** > **Create project**, pick **GitHub repository**, and pick your fork. Keep the build on Automatic, add `JWT_SECRET` under **Environment variables** with **Sensitive** on, and choose **Deploy**.
2. In **App settings** > **Environments**, set **Health check path** to `/healthz` on production and preview. In **App settings** > **Advanced**, set the OpenAPI spec path to `/openapi.json`.
3. Connect PlanetScale Postgres (below), choosing **Connect**.
4. Run the migrations (below).
5. On the app's **Deployments** page, choose **Create deployment** for production.

When the deployment reaches `ready`, the deployment page shows the `unkey.app` domain. Every push to `main` ships to production, and every other branch gets a preview deployment. Unkey fetches `/openapi.json` from a ready deployment and uses it for gateway validation and the spec diff.

`JWT_SECRET` must be at least 32 characters. Generate one with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Postgres

On the project's **Databases** page, create or connect a PlanetScale Postgres database, then connect it to the app with a branch for production and one for preview. Under **Advanced options**, set **Read-write URL** to `DATABASE_URL` and **Unpooled URL** to `DATABASE_UNPOOLED_URL`. Production has no live deployment yet, so the button says **Connect**, and the next production deployment gets the database.

The app talks to Postgres through `DATABASE_URL` with asyncpg and `statement_cache_size=0`, which is what PgBouncer on PlanetScale's pooled port needs. Alembic reads `DATABASE_UNPOOLED_URL` and falls back to `DATABASE_URL`.

### Run the migrations

The app does not migrate on startup. Deployment credentials cannot create or change tables, and Unkey does not store a migration credential. Create a credential in PlanetScale that is allowed to change the schema, then run the migration from your machine. Alembic and the seed load the same settings as the app, so set `DATABASE_URL` and `JWT_SECRET` too, or they fall back to your local `.env`:

```bash
export DATABASE_URL='postgresql://USER:PASSWORD@HOST:6432/DATABASE?sslmode=verify-full'
export DATABASE_UNPOOLED_URL='postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=verify-full'
export JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
uv run alembic upgrade head
```

Use the connection strings from your own PlanetScale credential, not the deployment credential Unkey injects. The demo page works as soon as the app is up, using sample data built into the app. To serve it from Postgres instead, seed the database:

```bash
uv run python -m app.seed
```

The seed adds the showcase library, plus a `demo@example.com` user whose password is in this README. Anyone can sign in as that user, but their changes never appear on the demo page. Run the migrations against the preview branch too.

### Deploy from the terminal

Steps 1 and 2 with [Unkey CLI](https://www.unkey.com/docs/platform/cli/install) 2.1.1:

```bash
npm install -g unkey@2.1.1
unkey login

# Once per workspace: prints a URL to install the Unkey GitHub App on your account or org.
unkey github install

unkey projects create --name="Bookmarks" --slug=bookmarks

unkey apps create --project=bookmarks --name=web --slug=web \
  --git='{"repository":"<owner>/<repo>","defaultBranch":"main"}'

for env in production preview; do
  unkey environments settings update --project=bookmarks --app=web --environment=$env \
    --healthcheck='{"method":"GET","path":"/healthz"}' \
    --openapi-spec-path=/openapi.json
  unkey environments variables set --project=bookmarks --app=web --environment=$env \
    --variables="[{\"key\":\"JWT_SECRET\",\"value\":\"$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')\"}]"
done
```

Connecting a database is not in the CLI, so connect PlanetScale in the dashboard and run the migrations. Then deploy:

```bash
unkey deployments create --project=bookmarks --app=web --environment=production
```

## Run it locally

Needs Python 3.14, [uv](https://docs.astral.sh/uv/), and Docker. `.python-version` pins `3.14.11`.

```bash
docker compose up -d
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn main:app --host 0.0.0.0 --port 8080
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080) for the demo page. That is the start command Railpack detects, with `PORT` set to 8080 as on Unkey. The seed user is `demo@example.com` / `BookmarkDemo123!`.

```bash
curl -s http://127.0.0.1:8080/healthz
```

```text
{"status":"ok","database":"ok"}
```

```bash
curl -s http://127.0.0.1:8080/v1/auth/login \
  -H 'content-type: application/json' \
  -d '{"email":"demo@example.com","password":"BookmarkDemo123!"}'
```

Interactive docs: [http://127.0.0.1:8080/docs](http://127.0.0.1:8080/docs).

The same checks CI runs:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run alembic upgrade head
uv run alembic check
uv run pytest
./scripts/smoke.sh
```

`pytest` and `./scripts/smoke.sh` need Postgres. `./scripts/smoke.sh` starts `uvicorn main:app` on port 8080 and requires `/`, `/healthz`, `/docs`, and `/openapi.json` to return 200. When `railpack` is on `PATH`, it also checks that `railpack info` reports the same start command.

## Environment variables

| Variable | What it does | Default |
| --- | --- | --- |
| `DATABASE_URL` | Pooled Postgres URL for the running app. `postgresql://` and `postgresql+asyncpg://` both work. | required |
| `DATABASE_UNPOOLED_URL` | Direct Postgres URL for Alembic. Falls back to `DATABASE_URL`. | unset |
| `JWT_SECRET` | HMAC secret for access tokens. At least 32 characters. | required |
| `JWT_ACCESS_TOKEN_MINUTES` | Access token lifetime in minutes. | `60` |
| `PORT` | Port the process binds. Unkey sets it to 8080. | `8000` |
| `LOG_LEVEL` | `debug`, `info`, `warning`, `error`, or `critical`. | `info` |

Add variables per environment on the app's **Environment variables** page, or with `unkey environments variables set`. Mark `JWT_SECRET` as sensitive. The PlanetScale connection sets `DATABASE_URL` and `DATABASE_UNPOOLED_URL` itself.

## Project structure

```text
.
├── main.py                 # root entry Railpack loads as main:app
├── app/
│   ├── main.py             # FastAPI app, / and /healthz
│   ├── config.py           # environment settings
│   ├── constants.py        # title, version, issuer, problem docs URL
│   ├── database.py         # async engine, URL normalization, statement cache off
│   ├── deps.py             # request session and current user
│   ├── logging.py          # JSON logs and X-Request-Id
│   ├── models.py           # users, collections, bookmarks, tags, notes
│   ├── schemas.py          # Pydantic v2 request and response models
│   ├── security.py         # Argon2 passwords and JWT
│   ├── errors.py           # RFC 9457 handlers
│   ├── pagination.py       # opaque cursors
│   ├── sample_data.py      # the showcase library
│   ├── seed.py             # writes the showcase library and a demo user
│   ├── web/                # demo page: HTML, CSS, JS, and fonts
│   └── api/                # /v1 and /demo routers
├── alembic/                # committed migrations
├── tests/                  # pytest + httpx2.AsyncClient against Postgres
├── docs/screenshot.png     # demo page
├── docker-compose.yml      # local Postgres only
├── scripts/smoke.sh
├── pyproject.toml
├── uv.lock
├── .python-version         # 3.14.11
└── .github/workflows/ci.yml
```

## How it works

Railpack treats the project as Python because `pyproject.toml` exists, installs locked dependencies with uv because `uv.lock` exists, and selects the interpreter from `.python-version`. `fastapi` and `uvicorn` are production dependencies and `main.py` is in the root, so the start command is `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`.

Passwords are hashed with `pwdlib` and Argon2. Access tokens are signed with `pyjwt` (HS256). The app does not implement its own hash or signature.

Each request gets one SQLAlchemy session. Endpoints that write commit before they return, so a unique or foreign key violation becomes a `409` problem response. Committing in the dependency teardown instead would run after the response had started, and the handler could no longer replace it.

List endpoints order by `created_at` and `id` descending. `cursor` is an opaque token for the last row of the page. `limit` defaults to 20 and caps at 100. `has_more` is true when another page exists, and `next_cursor` is set only then.

The demo page reads `/demo`, which has the same response shapes, filters, and cursors as `/v1`. It serves one showcase account and never the rows of registered users. That account's address is on the reserved `.invalid` domain, which registration and login reject, so nobody can sign in and change it. If it has fewer than 8 bookmarks, or Postgres is unreachable, the built-in samples fill in, and `X-Demo-Source` says `postgres`, `postgres+sample`, or `sample`. If you add an Unkey gateway policy that requires an API key, scope it to `/v1` so the demo stays open.

Errors are `application/problem+json` with `type`, `title`, `status`, `detail`, `instance`, `request_id`, and `errors`. The types are documented in [docs/problems.md](docs/problems.md). Every response includes `X-Request-Id`. If the caller sends a safe `X-Request-Id`, that value is kept. Each request writes one JSON log line with `method`, `path`, `status`, and `duration_ms`.

## For coding agents

Start with [unkey.com/agents](https://unkey.com/agents) for how to connect to Unkey over MCP or the CLI. Everything below runs without an Unkey credential unless it says otherwise.

**Set up and check the code.** Postgres must be reachable. Run from the repository root. Every command must exit 0.

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run alembic upgrade head && uv run alembic check && uv run pytest
```

**Check the process the way Unkey runs it.** `./scripts/smoke.sh` runs `uv sync --frozen`, starts `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}` with `PORT=8080`, and prints `OK` for `/`, `/healthz`, `/docs`, and `/openapi.json`. When `railpack` is on `PATH` it also requires `railpack info` to report that same start command.

```bash
./scripts/smoke.sh
```

**Deploy.** Needs Unkey CLI 2.1.1 and a CLI session from `unkey login`. The login is OAuth in the browser, so a human has to approve it: run `unkey login --no-browser`, hand them the printed URL, and wait for `Signed in.`. Then confirm the workspace before you deploy:

```bash
unkey whoami
unkey workspace list    # if you have more than one, pick it with: unkey workspace switch <workspace-id>
```

The process exits on boot without `DATABASE_URL` and `JWT_SECRET`, so create the app, set the health check, OpenAPI path and `JWT_SECRET`, and do not deploy yet:

```bash
unkey github install

unkey projects create --name="Bookmarks" --slug=bookmarks

unkey apps create --project=bookmarks --name=web --slug=web \
  --git='{"repository":"<owner>/<repo>","defaultBranch":"main"}'

for env in production preview; do
  unkey environments settings update --project=bookmarks --app=web --environment=$env \
    --healthcheck='{"method":"GET","path":"/healthz"}' \
    --openapi-spec-path=/openapi.json
  unkey environments variables set --project=bookmarks --app=web --environment=$env \
    --variables="[{\"key\":\"JWT_SECRET\",\"value\":\"$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')\"}]"
done
```

Connecting PlanetScale is not in the CLI. Ask the operator to connect the database in the dashboard with variable names `DATABASE_URL` and `DATABASE_UNPOOLED_URL`, and to run `uv run alembic upgrade head` with their own PlanetScale credential in `DATABASE_UNPOOLED_URL`, plus `DATABASE_URL` and `JWT_SECRET` set, because Alembic loads the app's settings. Do not migrate from inside the app and do not add a startup migration. Then deploy:

```bash
unkey deployments create --project=bookmarks --app=web --environment=production
```

`deployments create` returns a deployment ID straight away. Poll it until `status` is `ready` (or `failed`, `cancelled`, `stopped`, `superseded`, `skipped`):

```bash
unkey deployments get --deployment-id=<deployment-id> --json
```

**Verify.** Success means both of these exit 0. The deployment page and `deployments get` list the domains.

```bash
unkey healthcheck https://<your-domain>.unkey.app/
unkey healthcheck https://<your-domain>.unkey.app/healthz
```

**Rules for changes.** Keep `GET /healthz` returning 200 JSON while the process can serve, with `database` reporting `ok` or `unreachable`. Never fail it on a database outage: Unkey restarts instances that fail the check, and a restart does not fix the database. Keep `/demo` limited to `GET` and to the showcase account, so it never shows a registered user's rows, and keep every write under `/v1` behind authentication. Keep deployment details such as the region, deployment ID, and port out of public responses. Commit in the endpoint, not in the session dependency, so integrity errors still become `application/problem+json`. Changing a model means a new migration plus `uv run alembic check`; never edit a migration that has already been applied. Keep root `main.py` exporting the FastAPI `app` object, and keep `fastapi` and `uvicorn` in production dependencies, so Railpack keeps detecting `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`. Keep `.python-version` pinned. Do not add a Dockerfile. Do not run Alembic on startup. Keep `statement_cache_size=0` on the asyncpg connection. Run the check commands above before you open a pull request.

## Learn more

- [Unkey compute docs](https://www.unkey.com/docs/compute)
- [Automatic builds](https://www.unkey.com/docs/compute/build/overview)
- [PlanetScale on Unkey](https://www.unkey.com/docs/compute/integrations/planetscale/overview)
- [PlanetScale migrations](https://www.unkey.com/docs/compute/integrations/planetscale/migrations)
- [Health checks](https://www.unkey.com/docs/compute/configure/health-checks)
- [Runtime settings](https://www.unkey.com/docs/compute/configure/runtime-settings)
- [Unkey CLI](https://www.unkey.com/docs/compute/cli/environments/update-settings)
- [Railpack Python](https://railpack.com/languages/python/)
- [Unkey for agents](https://unkey.com/agents)

## License

MIT
