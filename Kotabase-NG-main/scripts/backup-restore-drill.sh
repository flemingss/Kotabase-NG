#!/usr/bin/env bash
# pg_dump / pg_restore round trip inside container (HLD §9 check 2).
set -euo pipefail

cd "$(dirname "$0")/.."
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"
host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
db="${KOTOBASE_DB_NAME:-kotobase}"
dump="/tmp/kotobase-drill-$$.dump"
restore_db="${db}_drill_restore"

cleanup() {
  dropdb -h "$host" -U "$user" --if-exists "$restore_db" 2>/dev/null || true
  rm -f "$dump"
}
trap cleanup EXIT

count_in_db() {
  local target_db="$1"
  psql -h "$host" -U "$user" -d "$target_db" -tAc "SELECT COUNT(*) FROM nodes"
}

before="$(count_in_db "$db")"
echo "Dumping ${db} (${before} nodes)..."
pg_dump -Fc -h "$host" -U "$user" "$db" > "$dump"

echo "Restoring to scratch database ${restore_db}..."
dropdb -h "$host" -U "$user" --if-exists "$restore_db" 2>/dev/null || true
createdb -h "$host" -U "$user" "$restore_db"
pg_restore -h "$host" -U "$user" -d "$restore_db" --no-owner --no-acl "$dump"

after="$(count_in_db "$restore_db")"
echo "Restored node count: ${after}"

if [ "${before// /}" != "${after// /}" ]; then
  echo "FAIL: node count mismatch after pg_restore round trip" >&2
  exit 1
fi

echo "OK: backup/restore drill passed."
