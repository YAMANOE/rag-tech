#!/usr/bin/env bash
set -euo pipefail

DATASET="${1:-sample}"
MAX_DOCUMENTS="${2:-0}"

cd "$(dirname "$0")/.."

docker compose exec -T nGQL python scripts/bootstrap_local_data.py --dataset "$DATASET" --max-documents "$MAX_DOCUMENTS"
