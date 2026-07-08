#!/usr/bin/env bash
# Load GitLab credentials from .env (never commit .env).
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$repo_root/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$repo_root/.env"
  set +a
fi

export GITLAB_TOKEN="${GITLAB_TOKEN:-${GLAB_TOKEN:-}}"
export GITLAB_PROJECT="${GITLAB_PROJECT:-apexflare/Kotabase-NG}"
export GITLAB_HOST="${GITLAB_HOST:-https://gitlab.com}"
