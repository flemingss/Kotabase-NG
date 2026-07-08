#!/usr/bin/env bash
# Wait until Postgres accepts connections (used after container start / rebuild).
set -euo pipefail

host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
db="${KOTOBASE_DB_NAME:-kotobase}"
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"

echo "Waiting for Postgres at ${host}/${db}..."
for _ in $(seq 1 60); do
  if pg_isready -h "$host" -U "$user" -d "$db" >/dev/null 2>&1; then
    echo "Postgres is ready."
    exit 0
  fi
  sleep 1
done

echo "Postgres did not become ready in time." >&2
exit 1
