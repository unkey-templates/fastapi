#!/usr/bin/env bash
# Installs the locked environment, proves Railpack's FastAPI start command when
# the CLI is on PATH, then starts that command with PORT=8080 and checks
# /, /healthz, /docs, and /openapi.json. /healthz needs Postgres.
set -euo pipefail

cd "$(dirname "$0")/.."

START_COMMAND='uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}'
PORT="${PORT:-8080}"
export PORT

uv sync --frozen

if command -v railpack >/dev/null 2>&1; then
  info_file="$(mktemp)"
  railpack info --format json . >"$info_file"
  INFO_FILE="$info_file" START_COMMAND="$START_COMMAND" .venv/bin/python - <<'PY'
import json
import os
from pathlib import Path

expected = os.environ["START_COMMAND"]
payload = json.loads(Path(os.environ["INFO_FILE"]).read_text())


def find_start(value: object) -> str | None:
    if isinstance(value, dict):
        for key in ("startCommand", "startCmd", "start_command"):
            found = value.get(key)
            if isinstance(found, str) and found.strip():
                return found
        for child in value.values():
            found = find_start(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_start(child)
            if found:
                return found
    return None


actual = find_start(payload)
if actual != expected:
    raise SystemExit(
        f"Railpack start command was {actual!r}, expected {expected!r}"
    )
print(f"Railpack start command: {actual}")
PY
  rm -f "$info_file"
else
  echo "railpack is not installed; starting the documented FastAPI command without a plan check"
fi

export DATABASE_URL="${DATABASE_URL:-postgresql://bookmarks:bookmarks@127.0.0.1:5432/bookmarks}"
export DATABASE_UNPOOLED_URL="${DATABASE_UNPOOLED_URL:-$DATABASE_URL}"
export JWT_SECRET="${JWT_SECRET:-local-smoke-secret-that-is-at-least-32-characters}"

.venv/bin/uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" &
pid=$!
trap 'kill "$pid" >/dev/null 2>&1 || true; wait "$pid" >/dev/null 2>&1 || true' EXIT

for path in / /healthz /docs /openapi.json; do
  ok=""
  for _ in $(seq 1 30); do
    code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}${path}" || true)"
    if [ "$code" = "200" ]; then
      ok=1
      break
    fi
    sleep 0.2
  done
  if [ -z "$ok" ]; then
    echo "FAIL ${path} (last status: ${code:-none})"
    exit 1
  fi
  echo "OK   ${path} 200"
done
