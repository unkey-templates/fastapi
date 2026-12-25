# Agent instructions

This repository is a Bookmarks and Collections REST API. The full guide for agents is the "For coding agents" section of [README.md](./README.md). The short version:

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
