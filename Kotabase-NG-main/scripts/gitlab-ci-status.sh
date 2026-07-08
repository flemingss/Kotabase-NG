#!/usr/bin/env bash
# GitLab CI status via REST API — no MCP required.
# Requires GITLAB_TOKEN in .env or host env (read_api scope).
#
# Usage:
#   bash scripts/gitlab-ci-status.sh                    # current branch
#   bash scripts/gitlab-ci-status.sh feat/m1-m6-complete
#   bash scripts/gitlab-ci-status.sh --mr               # open MR for current branch
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/gitlab-env.sh

REF=""
SHOW_MR=false
for arg in "$@"; do
  case "$arg" in
    --mr) SHOW_MR=true ;;
    -h|--help)
      echo "Usage: $0 [ref] [--mr]"
      exit 0
      ;;
    *) REF="$arg" ;;
  esac
done

if [ -z "$REF" ]; then
  REF="$(git branch --show-current 2>/dev/null || echo main)"
fi

if [ -z "$GITLAB_TOKEN" ]; then
  cat >&2 <<'EOF'
GITLAB_TOKEN is not set.

Workaround (no Cursor MCP):
  1. GitLab → Settings → Access Tokens → create token (read_api, read_repository)
  2. Add to .env:  GITLAB_TOKEN=glpat-...
     Or export on host before reopening container.
  3. Dev Container passes host GITLAB_TOKEN via devcontainer.json localEnv.
  4. Re-run: bash scripts/gitlab-ci-status.sh

See docs/GITLAB.md
EOF
  exit 1
fi

python3 - "$GITLAB_HOST" "$GITLAB_PROJECT" "$GITLAB_TOKEN" "$REF" "$SHOW_MR" <<'PY'
import json, sys, urllib.parse, urllib.request

host, project, token, ref, show_mr = sys.argv[1:6]
show_mr = show_mr == "true"
project_enc = urllib.parse.quote(project, safe="")

def api(path):
    url = f"{host}/api/v4{path}"
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)

print(f"Project: {project}")
print(f"Ref:     {ref}")
print()

if show_mr:
    mrs = api(f"/projects/{project_enc}/merge_requests?source_branch={urllib.parse.quote(ref, safe='')}&state=opened")
    if not mrs:
        print("No open MR for this branch.")
    else:
        for mr in mrs[:3]:
            print(f"MR !{mr['iid']}: {mr['title']}")
            print(f"  {mr['web_url']}")
            print(f"  state={mr['state']} merge_status={mr.get('merge_status')}")
    print()

pipes = api(f"/projects/{project_enc}/pipelines?ref={urllib.parse.quote(ref, safe='')}&per_page=5")
if not pipes:
    print("No pipelines found for this ref.")
    print("Note: lint/test only run on MR events or main — open an MR if jobs are missing.")
    sys.exit(0)

pipe = pipes[0]
pid = pipe["id"]
print(f"Latest pipeline #{pid}: {pipe['status']} ({pipe['web_url']})")
print(f"  sha={pipe['sha'][:8]}  created={pipe['created_at']}")
print()

jobs = api(f"/projects/{project_enc}/pipelines/{pid}/jobs?per_page=50")
if not jobs:
    print("  (no jobs in pipeline — check CI rules / MR trigger)")
else:
    width = max(len(j["name"]) for j in jobs)
    for j in sorted(jobs, key=lambda x: x.get("stage", "")):
        icon = {"success": "✓", "failed": "✗", "running": "…", "pending": "○", "canceled": "-", "skipped": "⊘"}.get(j["status"], "?")
        print(f"  {icon} {j['stage']:<8} {j['name']:<{width}}  {j['status']}")
        if j["status"] == "failed" and j.get("web_url"):
            print(f"      {j['web_url']}")

failed = [j for j in jobs if j["status"] == "failed"]
sys.exit(1 if failed else 0)
PY
