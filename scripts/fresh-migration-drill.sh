#!/usr/bin/env bash
# Alembic upgrade on an empty database (HLD §9 — catches 001/003 collisions).
set -euo pipefail

cd "$(dirname "$0")/.."
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"
host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
base_db="${KOTOBASE_DB_NAME:-kotobase}"
fresh_db="${base_db}_fresh_$$"

cleanup() {
  dropdb -h "$host" -U "$user" --if-exists "$fresh_db" 2>/dev/null || true
}
trap cleanup EXIT

dropdb -h "$host" -U "$user" --if-exists "$fresh_db" 2>/dev/null || true
createdb -h "$host" -U "$user" "$fresh_db"

echo "Running alembic upgrade head on empty database ${fresh_db}..."
KOTOBASE_DB_NAME="$fresh_db" alembic upgrade head

version="$(psql -h "$host" -U "$user" -d "$fresh_db" -tAc "SELECT version_num FROM alembic_version")"
version="${version// /}"
if [ "$version" != "003_examples_table" ]; then
  echo "FAIL: expected alembic head 003_examples_table, got ${version}" >&2
  exit 1
fi

examples_count="$(psql -h "$host" -U "$user" -d "$fresh_db" -tAc \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_name='examples'")"
if [ "${examples_count// /}" != "1" ]; then
  echo "FAIL: examples table missing or duplicated after fresh migration" >&2
  exit 1
fi

echo "OK: fresh migration drill passed (empty DB → head, examples table present once)."
