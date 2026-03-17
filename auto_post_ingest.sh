#!/bin/zsh
set -euo pipefail

ROOT='/Users/khaled_saleh_kl1/MyStuff/All_Programming_Files/HTU/Reg-Tech/Code'
LOG="$ROOT/logs/post_ingest.log"

mkdir -p "$ROOT/logs"

echo "[$(date)] watcher started" >> "$LOG"

while pgrep -f 'run_first_100.py --limit 10000 --resume' >/dev/null; do
  sleep 30
done

echo "[$(date)] extraction finished" >> "$LOG"

cd "$ROOT"
docker compose up -d postgres nebula-metad nebula-storaged nebula-graphd nGQL front_end >> "$LOG" 2>&1

for i in {1..90}; do
  if curl -sf http://127.0.0.1:8001/health >/dev/null; then
    break
  fi
  sleep 5
done

source '/Users/khaled_saleh_kl1/MyStuff/All_Programming_Files/HTU/Reg-Tech/.venv/bin/activate'
cd "$ROOT/nGQL"
python scripts/reset_nebula_space.py >> "$LOG" 2>&1
python ingest_structured_data.py --structured-dir ../extracting_data/data/structured --max-documents 0 --embedding-batch-size 8 --embedding-min-interval-seconds 4.0 >> "$LOG" 2>&1

echo "[$(date)] embedding ingestion done" >> "$LOG"
