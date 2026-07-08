#!/usr/bin/env bash
# Refresh sql/kotobase_seed.dump from the running dev database.
# Requires pg_dump client version >= Postgres server (16 in docker-compose).
set -euo pipefail

cd "$(dirname "$0")/.."
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"
host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
db="${KOTOBASE_DB_NAME:-kotobase}"
out="sql/kotobase_seed.dump"

if command -v docker >/dev/null 2>&1 && docker compose ps db --status running >/dev/null 2>&1; then
  echo "Dumping via db container (pg_dump 16)..."
  docker compose exec -T db pg_dump -Fc -U "$user" "$db" > "$out"
elif pg_dump --version 2>/dev/null | grep -qE 'pg_dump \(PostgreSQL\) 1[6-9]'; then
  echo "Dumping via local pg_dump..."
  pg_dump -Fc -h "$host" -U "$user" "$db" > "$out"
else
  echo "ERROR: need PostgreSQL 16+ pg_dump (dev image ships postgresql-client-16)." >&2
  echo "Rebuild the Dev Container, or from the host run:" >&2
  echo "  docker compose exec -T db pg_dump -Fc -U postgres kotobase > sql/kotobase_seed.dump" >&2
  exit 1
fi

echo "Wrote $(du -h "$out" | cut -f1) snapshot to $out"
