# FastAPI on Unkey

A FastAPI app on Uvicorn that runs as a long-lived server on Unkey.

This is a small FastAPI app with full type hints, served by Uvicorn. Unkey runs it in a container behind a gateway on an `unkey.app` domain, keeps it warm between requests, and ships a new version on every push to GitHub. FastAPI serves its OpenAPI schema at `/openapi.json`, which you can point Unkey's gateway at for request validation. Use it as the base for a Python API, an ML inference service, or a backend for your frontend.

- `GET /` returns a response rendered by the server
- `GET /healthz` returns `{"status":"ok"}` with a 200, for Unkey's health check
- Listens on `0.0.0.0` and the port in `PORT`. Unkey sets `PORT` to 8080 by default
- Dockerfile at the root, so the image you test locally is the image Unkey runs
- CI on every push: lint, typecheck, tests, Docker build, and a container smoke test

## Deploy to Unkey

You need an Unkey workspace with a Compute plan.

[Fork this repository](https://github.com/unkey-templates/fastapi/fork), then in the [Unkey dashboard](https://app.unkey.com) open **Projects** > **Create project** > **GitHub repository**, pick your fork, set **Dockerfile** to `Dockerfile`, and choose **Deploy**.

That's it. When the deployment reaches `ready`, the deployment page shows your `unkey.app` domain. Every push to `main` ships to production, and every other branch gets a preview deployment.

Prefer the terminal? The same thing with [Unkey CLI](https://www.unkey.com/docs/platform/cli/install) 2.1.1:

```bash
npm install -g unkey@2.1.1
unkey login

# Once per workspace: prints a URL to install the Unkey GitHub App on your account or org.
unkey github install

unkey projects create --name="FastAPI" --slug=fastapi
unkey apps create --project=fastapi --name=Web --slug=web \
  --git='{"repository":"<your-github-user>/fastapi","defaultBranch":"main"}'

for env in production preview; do
  unkey environments settings update --project=fastapi --app=web --environment=$env \
    --dockerfile=Dockerfile --healthcheck='{"method":"GET","path":"/healthz"}'
done

unkey deployments create --project=fastapi --app=web --environment=production
```

## Run it locally

Needs Python 3.14 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8080
```

Then, in another terminal:

```bash
curl -s http://localhost:8080/healthz
```

```text
{"status":"ok"}
```

```bash
curl -s http://localhost:8080/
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
```

## Environment variables

| Variable | What it does | Default |
| --- | --- | --- |
| `PORT` | Port the server listens on. Unkey sets it. | `8080` in the container |
| `UNKEY_REGION` | Region the instance runs in. Set by Unkey, shown on `/`. | `local` |
| `UNKEY_DEPLOYMENT_ID` | ID of the running deployment. Set by Unkey. | unset |

Add your own variables per environment in the dashboard under **App settings** > **Environments**, or with `unkey environments variables`. Mark secrets as sensitive so they're write-only.

## Project structure

```text
.
├── app/
│   ├── config.py    # load_settings(): PORT, UNKEY_REGION, UNKEY_DEPLOYMENT_ID, validated
│   └── main.py      # create_app(): /, /healthz, /items
├── tests/           # pytest
├── scripts/smoke.sh # builds the image, runs it, checks / and /healthz
├── Dockerfile       # uv sync --frozen, slim Python image, runs as a non-root user
├── pyproject.toml   # pinned dependencies, ruff, mypy and pytest config
├── uv.lock
└── .github/workflows/ci.yml
```

## How it works

The Dockerfile installs dependencies from `uv.lock` with `uv sync --frozen --no-dev`, copies the virtualenv into a slim Python 3.14 image, and starts Uvicorn with `exec`, so Uvicorn is PID 1 and gets `SIGTERM` directly. `--host 0.0.0.0` lets the gateway reach the container and `--proxy-headers` keeps `request.url` and the client IP correct behind it.

## For coding agents

Start with [unkey.com/agents](https://unkey.com/agents) for how to connect to Unkey over MCP or the CLI. Everything below runs without an Unkey credential unless it says otherwise.

**Set up and check the code.** Run from the repository root. Every command must exit 0.

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

**Check the container the way Unkey runs it.** Needs Docker. Prints `OK   / 200` and `OK   /healthz 200`, or exits non-zero with the container logs.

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

unkey projects create --name="FastAPI" --slug=fastapi
unkey apps create --project=fastapi --name=Web --slug=web \
  --git='{"repository":"<your-github-user>/fastapi","defaultBranch":"main"}'

for env in production preview; do
  unkey environments settings update --project=fastapi --app=web --environment=$env \
    --dockerfile=Dockerfile --healthcheck='{"method":"GET","path":"/healthz"}'
done

unkey deployments create --project=fastapi --app=web --environment=production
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

**Rules for changes.** Keep `GET /healthz` cheap and returning 200. Keep listening on `0.0.0.0` and `PORT`. Keep the Dockerfile at the repository root. Run the check commands above before you open a pull request.

## Learn more

- [Unkey compute docs](https://www.unkey.com/docs/compute)
- [Health checks](https://www.unkey.com/docs/compute/configure/health-checks)
- [Environment variables](https://www.unkey.com/docs/compute/configure/environment-variables)
- [Unkey for agents](https://unkey.com/agents)

## License

MIT
