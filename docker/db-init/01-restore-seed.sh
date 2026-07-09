#!/bin/bash
# Runs once when the Postgres data volume is first created.
set -euo pipefail
echo "Restoring kotobase seed snapshot into ${POSTGRES_DB}..."
pg_restore -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --no-owner --no-acl /seed/kotobase_seed.dump
echo "Seed snapshot restore complete."
