#!/usr/bin/env bash
# Runs src/offline/live.test.ts against a server of its own: a scratch database on the dev
# PostgreSQL (127.0.0.1:5433, `docker compose --profile dev up -d dev-db`), the server on a spare
# port with DEV_SIGN_IN and the demo group, and both thrown away afterwards.
#
#   cd frontend && scripts/live-sync.sh
#
# PYTHON and PGHOST_URL may be set (CI does); the defaults suit a local clone.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-../backend/.venv/bin/python}"
PG="${PGHOST_URL:-postgresql://lekhasakhi@127.0.0.1:5433}"
DB="lekhasakhi_live_$$"
PORT="${PORT:-8019}"

psql() { "$PYTHON" - "$@" <<'PY'
import sys, psycopg
url, sql = sys.argv[1], sys.argv[2]
with psycopg.connect(url + "/lekhasakhi", autocommit=True) as conn:
    conn.execute(sql)
PY
}

psql "$PG" "CREATE DATABASE $DB"
cleanup() {
  [[ -n "${SERVER_PID:-}" ]] && kill "$SERVER_PID" 2>/dev/null && wait "$SERVER_PID" 2>/dev/null || true
  psql "$PG" "DROP DATABASE IF EXISTS $DB WITH (FORCE)" || true
}
trap cleanup EXIT

[[ "$PYTHON" == */* ]] && PYTHON="$(cd "$(dirname "$PYTHON")" && pwd)/$(basename "$PYTHON")"
(cd ../backend && DATABASE_URL="${PG/postgresql:/postgresql+psycopg:}/$DB" DEV_SIGN_IN=true SEED_ON_START=true \
  PROPOSAL_EXPIRY_SECONDS=0 exec "$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --log-level warning) &
SERVER_PID=$!

for _ in $(seq 1 60); do
  curl --silent --fail "http://127.0.0.1:$PORT/api/health" >/dev/null && break
  sleep 1
done

SYNC_SERVER_URL="http://127.0.0.1:$PORT" ./node_modules/.bin/vitest run src/offline/live.test.ts --maxWorkers=1
