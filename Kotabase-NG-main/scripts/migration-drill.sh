#!/usr/bin/env bash
# Alembic migration drill — upgrade must not change node count (HLD §9 check 1).
set -euo pipefail

cd "$(dirname "$0")/.."
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"
host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
db="${KOTOBASE_DB_NAME:-kotobase}"

count_nodes() {
  psql -h "$host" -U "$user" -d "$db" -tAc "SELECT COUNT(*) FROM nodes"
}

before="$(count_nodes)"
echo "Nodes before migration: ${before}"

# Stamp baseline if restoring from seed snapshot without alembic_version
has_alembic="$(psql -h "$host" -U "$user" -d "$db" -tAc \
  "SELECT to_regclass('public.alembic_version') IS NOT NULL")"
if [ "$has_alembic" != "t" ] && [ "${before// /}" -gt 0 ]; then
  echo "Stamping 001_initial_schema..."
  alembic stamp 001_initial_schema
fi

alembic upgrade head

after="$(count_nodes)"
echo "Nodes after migration:  ${after}"

if [ "${before// /}" != "${after// /}" ]; then
  echo "FAIL: node count changed during migration drill" >&2
  exit 1
fi

echo "OK: migration drill passed (node count preserved)."
