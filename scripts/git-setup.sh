#!/usr/bin/env bash
# Configure git credentials inside the dev container via GitHub CLI.
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v gh >/dev/null 2>&1; then
  echo "Git: gh not installed — rebuild the dev container after pulling."
  exit 0
fi

if ! gh auth status >/dev/null 2>&1; then
  cat <<'EOF'
Git: gh is installed but not authenticated.

Run once inside the dev container:
  gh auth login
  bash scripts/git-setup.sh

EOF
  exit 0
fi

gh auth setup-git
echo "Git: using GitHub CLI credential helper (gh auth setup-git)."
