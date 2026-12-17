# Agent instructions

This repository is the Unkey FastAPI template. The full guide for agents is the "For coding agents" section of [README.md](./README.md). The short version:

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
