#!/usr/bin/env bash
# Run M6 deployment verification drills (HLD §9 checks 1–2).
set -euo pipefail

cd "$(dirname "$0")/.."

echo "=== Migration drill ==="
bash scripts/migration-drill.sh

echo ""
echo "=== Fresh migration drill (empty DB) ==="
bash scripts/fresh-migration-drill.sh

echo ""
echo "=== Backup/restore drill ==="
bash scripts/backup-restore-drill.sh

echo ""
echo "All deployment drills passed."
echo "Check 3 (two weeks daily use) is manual — track in production."
