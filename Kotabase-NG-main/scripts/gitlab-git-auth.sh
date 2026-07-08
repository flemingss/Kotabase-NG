#!/usr/bin/env bash
# Configure git HTTPS auth using GITLAB_TOKEN (for push/fetch without prompts).
# Safe to re-run. Does not print the token.
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/gitlab-env.sh

if [ -z "$GITLAB_TOKEN" ]; then
  echo "GITLAB_TOKEN not set — see docs/GITLAB.md" >&2
  exit 1
fi

remote="$(git remote get-url origin 2>/dev/null || true)"
if [ -z "$remote" ]; then
  echo "No origin remote configured." >&2
  exit 1
fi

# Strip embedded credentials so re-runs are idempotent
if [[ "$remote" =~ ^https://[^@]+@(.+)$ ]]; then
  remote="https://${BASH_REMATCH[1]}"
fi

# Normalize to https://gitlab.com/apexflare/Kotabase-NG.git
if [[ "$remote" =~ git@gitlab\.com:(.+)\.git ]]; then
  path="${BASH_REMATCH[1]}"
  url="https://gitlab.com/${path}.git"
elif [[ "$remote" =~ https://gitlab\.com/(.+)(\.git)?$ ]]; then
  path="${BASH_REMATCH[1]%.git}"
  url="https://gitlab.com/${path}.git"
else
  echo "Unsupported origin URL (expected gitlab.com HTTPS or SSH)." >&2
  exit 1
fi

# oauth2 is GitLab's recommended username for PAT over HTTPS
git remote set-url origin "https://oauth2:${GITLAB_TOKEN}@${url#https://}"
echo "Git origin configured for token auth (oauth2@gitlab.com/...)."
echo "To undo: git remote set-url origin $url"
