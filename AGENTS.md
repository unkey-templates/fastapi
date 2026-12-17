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

Connect PlanetScale Postgres with variable names `DATABASE_URL` and `DATABASE_UNPOOLED_URL`. Set `JWT_SECRET`. Run `uv run alembic upgrade head` with the human's own PlanetScale credential in `DATABASE_UNPOOLED_URL`. Do not migrate from inside the app and do not add a startup migration. Then:

```bash
unkey github install

unkey apps create --project <project> --name web --slug web \
  --git='{"repository":"<owner>/<repo>","defaultBranch":"main"}'

unkey environments settings update --project <project> --app web --environment production \
  --healthcheck='{"method":"GET","path":"/healthz"}' \
  --openapi-spec-path=/openapi.json
unkey environments settings update --project <project> --app web --environment preview \
  --healthcheck='{"method":"GET","path":"/healthz"}' \
  --openapi-spec-path=/openapi.json

unkey deployments create --project <project> --app web --environment production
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

**Rules for changes.** Keep `GET /healthz` returning 200 JSON when Postgres accepts `SELECT 1`. Commit in the endpoint, not in the session dependency, so integrity errors still become `application/problem+json`. Changing a model means a new migration plus `uv run alembic check`; never edit a migration that has already been applied. Keep root `main.py` exporting the FastAPI `app` object, and keep `fastapi` and `uvicorn` in production dependencies, so Railpack keeps detecting `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`. Keep `.python-version` pinned. Do not add a Dockerfile. Do not run Alembic on startup. Keep `statement_cache_size=0` on the asyncpg connection. Run the check commands above before you open a pull request.
