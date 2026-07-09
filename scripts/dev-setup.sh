#!/usr/bin/env bash
# Dev Container post-create: install package, ensure DB, smoke-test domain API.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "Installing kotobase-ng (editable)..."
if pip install -e ".[dev]" 2>/dev/null; then
  echo "Installed with dev dependencies."
else
  pip install -e .
fi

bash scripts/db-wait.sh
bash scripts/db-ensure-seed.sh
bash scripts/ingest-post-seed.sh
bash scripts/git-setup.sh

echo "Smoke test: get_frontier..."
python3 -c "from core import get_frontier; rows = get_frontier(limit=5); print(f'OK — {len(rows)} unlockable nodes'); print(rows)"
