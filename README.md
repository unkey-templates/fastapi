# FastAPI on Unkey

A FastAPI app on Uvicorn that runs as a long-lived server on Unkey.

This is a small FastAPI app with full type hints, served by Uvicorn. Unkey runs it in a container behind a gateway on an `unkey.app` domain, keeps it warm between requests, and ships a new version on every push to GitHub. FastAPI serves its OpenAPI schema at `/openapi.json`, which you can point Unkey's gateway at for request validation. Use it as the base for a Python API, an ML inference service, or a backend for your frontend.

- `GET /` returns a response rendered by the server
- `GET /healthz` returns `{"status":"ok"}` with a 200, for Unkey's health check
- Listens on `0.0.0.0` and the port in `PORT`. Unkey sets `PORT` to 8080 by default
- Unkey detects Python and builds the image automatically with Railpack
- CI on every push: lint, typecheck, tests, a Railpack build, and a smoke test of `/` and `/healthz`

## Deploy to Unkey

You need an Unkey workspace with a Compute plan.

[Fork this repository](https://github.com/unkey-templates/fastapi/fork). In the [Unkey dashboard](https://app.unkey.com), create a project and connect this repository to an app. Unkey detects Python from `pyproject.toml` and `uv.lock` and builds automatically. Set the production and preview health checks to `GET /healthz`, then deploy.

Prefer the terminal? The same thing with [Unkey CLI](https://www.unkey.com/docs/platform/cli/install) 2.1.1:

```bash
npm install -g unkey@2.1.1
unkey login

# Once per workspace: prints a URL to install the Unkey GitHub App on your account or org.
unkey github install

unkey apps create --project <project> --name web --slug web \
  --git='{"repository":"<owner>/<repo>","defaultBranch":"main"}'

unkey environments settings update --project <project> --app web --environment production \
  --healthcheck='{"method":"GET","path":"/healthz"}'
unkey environments settings update --project <project> --app web --environment preview \
  --healthcheck='{"method":"GET","path":"/healthz"}'

unkey deployments create --project <project> --app web --environment production
```

That's it. When the deployment reaches `ready`, the deployment page shows your `unkey.app` domain. Every push to `main` ships to production, and every other branch gets a preview deployment.

## Run it locally

Needs Python 3.14 and [uv](https://docs.astral.sh/uv/). `.python-version` pins `3.14.10`, which is the interpreter Railpack installs.

```bash
uv sync
PORT=8080 .venv/bin/uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

That is the start command Railpack detects. Then, in another terminal:

```bash
curl -s http://127.0.0.1:8080/healthz
```

```text
{"status":"ok"}
```

```bash
curl -s http://127.0.0.1:8080/
```

```text
{"message":"FastAPI on Unkey","region":"local","deployment_id":null,"time":"2026-12-17T03:55:13.120707Z"}
```

Run the same checks CI runs:

```bash
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv run mypy                  # strict type check
uv run pytest                # tests with FastAPI's TestClient
./scripts/smoke.sh           # PORT=8080, then GET / and GET /healthz
```

## Environment variables

| Variable | What it does | Default |
| --- | --- | --- |
| `PORT` | Port the server listens on. Unkey sets it. | `8080` on Unkey. The detected start command uses `8000` when `PORT` is unset |
| `UNKEY_REGION` | Region the instance runs in. Set by Unkey, shown on `/`. | `local` |
| `UNKEY_DEPLOYMENT_ID` | ID of the running deployment. Set by Unkey. | unset |

Add your own variables per environment in the dashboard under **App settings** > **Environments**, or with `unkey environments variables`. Mark secrets as sensitive so they're write-only.

## Project structure

```text
.
├── main.py          # root entry Railpack loads as main:app
├── app/
│   ├── config.py    # load_settings(): PORT, UNKEY_REGION, UNKEY_DEPLOYMENT_ID, validated
│   └── main.py      # create_app(): /, /healthz, /items
├── tests/           # pytest
├── scripts/smoke.sh # starts the Railpack command and checks / and /healthz
├── pyproject.toml   # pinned dependencies, ruff, mypy and pytest config
├── uv.lock
├── .python-version  # 3.14.10, read by Railpack
└── .github/workflows/ci.yml
```

## How it works

Unkey builds this repository with [Railpack](https://railpack.com/languages/python/). Railpack treats the project as Python because `pyproject.toml` exists, installs locked production dependencies with uv because `uv.lock` exists, and selects the interpreter from `.python-version`.

The start command is the FastAPI rule on that page. Railpack checks the repository root for `main.py`, then `app.py`, `start.py`, `bot.py`, `hello.py`, and `server.py`. This repo has `main.py`, and `fastapi` plus `uvicorn` are production dependencies, so the start command is:

```bash
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

`main.py` re-exports the `app` object from `app.main`. Unkey sets `PORT` to 8080, so the process listens on `0.0.0.0:8080`.

## For coding agents

Start with [unkey.com/agents](https://unkey.com/agents) for how to connect to Unkey over MCP or the CLI. Everything below runs without an Unkey credential unless it says otherwise.

**Set up and check the code.** Run from the repository root. Every command must exit 0.

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

**Check the process the way Unkey runs it.** `./scripts/smoke.sh` runs `uv sync --frozen`, starts `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}` with `PORT=8080`, and prints `OK   / 200` and `OK   /healthz 200`. When `railpack` is on PATH it also requires `railpack info` to report that same start command.

```bash
./scripts/smoke.sh
```

**Deploy.** Needs Unkey CLI 2.1.1 and a CLI session from `unkey login`. The login is OAuth in the browser, so a human has to approve it: run `unkey login --no-browser`, hand them the printed URL, and wait for `Signed in.`. Then confirm the workspace before you deploy:

```bash
unkey whoami
unkey workspace list    # if you have more than one, pick it with: unkey workspace switch <workspace-id>
```

Then:

```bash
# Once per workspace: prints a URL to install the Unkey GitHub App on your account or org.
unkey github install

unkey apps create --project <project> --name web --slug web \
  --git='{"repository":"<owner>/<repo>","defaultBranch":"main"}'

unkey environments settings update --project <project> --app web --environment production \
  --healthcheck='{"method":"GET","path":"/healthz"}'
unkey environments settings update --project <project> --app web --environment preview \
  --healthcheck='{"method":"GET","path":"/healthz"}'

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

**Rules for changes.** Keep `GET /healthz` cheap and returning 200. Keep root `main.py` exporting the FastAPI `app` object, and keep `fastapi` and `uvicorn` in production dependencies, so Railpack keeps detecting `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`. Keep `.python-version` pinned. Run the check commands above before you open a pull request.

## Learn more

- [Unkey compute docs](https://www.unkey.com/docs/compute)
- [Health checks](https://www.unkey.com/docs/compute/configure/health-checks)
- [Environment variables](https://www.unkey.com/docs/compute/configure/environment-variables)
- [Railpack Python](https://railpack.com/languages/python/)
- [Unkey for agents](https://unkey.com/agents)

## License

MIT
