#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

docker compose exec -T \
  -e REGTECH_FRONTEND_URL=http://front_end:3000 \
  -e REGTECH_BACKEND_URL=http://127.0.0.1:8001 \
  nGQL pytest /app/tests/smoke -q
