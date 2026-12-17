#!/usr/bin/env bash
# Builds the Docker image, runs it the way Unkey does (PORT=8080), and checks / and /healthz return 200.
# Usage: ./scripts/smoke.sh [image-tag]
set -euo pipefail

IMAGE="${1:-template-smoke:local}"
HOST_PORT="${HOST_PORT:-18080}"

docker build -t "$IMAGE" .
CID="$(docker run -d -e PORT=8080 -p "${HOST_PORT}:8080" "$IMAGE")"
trap 'docker rm -f "$CID" >/dev/null 2>&1 || true' EXIT

for path in / /healthz; do
  ok=""
  for _ in $(seq 1 30); do
    code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${HOST_PORT}${path}" || true)"
    if [ "$code" = "200" ]; then ok=1; break; fi
    sleep 1
  done
  if [ -z "$ok" ]; then
    echo "FAIL ${path} (last status: ${code:-none})"
    docker logs "$CID" || true
    exit 1
  fi
  echo "OK   ${path} 200"
done
