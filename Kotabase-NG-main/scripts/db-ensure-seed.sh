#!/usr/bin/env bash
# Restore seed snapshot if the knowledge graph is empty (e.g. volume reset without init).
set -euo pipefail

host="${KOTOBASE_DB_HOST:-db}"
user="${KOTOBASE_DB_USER:-postgres}"
db="${KOTOBASE_DB_NAME:-kotobase}"
export PGPASSWORD="${KOTOBASE_DB_PASSWORD:-postgres}"

count="$(psql -h "$host" -U "$user" -d "$db" -tAc "SELECT COUNT(*) FROM nodes" 2>/dev/null || echo 0)"
count="${count// /}"

if [ "${count:-0}" -gt 0 ]; then
  echo "Knowledge graph already seeded (${count} nodes)."
  exit 0
fi

echo "Empty database — restoring sql/kotobase_seed.dump..."
pg_restore -h "$host" -U "$user" -d "$db" --no-owner --no-acl sql/kotobase_seed.dump
echo "Seed snapshot restore complete."
