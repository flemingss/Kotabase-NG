#!/usr/bin/env bash
# Start the Kotabase web UI for local development (Dev Container or bare-metal).
set -euo pipefail

cd "$(dirname "$0")/.."

bash scripts/db-wait.sh
bash scripts/db-ensure-seed.sh

echo "Starting Kotabase web UI at http://localhost:8000"
exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
