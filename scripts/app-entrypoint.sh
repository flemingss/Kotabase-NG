#!/usr/bin/env bash
# Production app entrypoint: migrate, ensure seed, serve web UI.
set -euo pipefail

cd "$(dirname "$0")/.."
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"

echo "Waiting for Postgres..."
bash scripts/db-wait.sh

host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
db="${KOTOBASE_DB_NAME:-kotobase}"

has_alembic="$(psql -h "$host" -U "$user" -d "$db" -tAc \
  "SELECT to_regclass('public.alembic_version') IS NOT NULL" 2>/dev/null || echo f)"
node_count="$(psql -h "$host" -U "$user" -d "$db" -tAc "SELECT COUNT(*) FROM nodes" 2>/dev/null || echo 0)"
node_count="${node_count// /}"

if [ "$has_alembic" != "t" ] && [ "${node_count:-0}" -gt 0 ]; then
  echo "Existing graph detected without Alembic stamp — stamping baseline revision 001..."
  alembic stamp 001_initial_schema
fi

echo "Running Alembic migrations..."
alembic upgrade head

echo "Ensuring seed data..."
bash scripts/db-ensure-seed.sh
bash scripts/ingest-post-seed.sh

port="${PORT:-8000}"
echo "Starting Kotabase on :${port}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "$port"
