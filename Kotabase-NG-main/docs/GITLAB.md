# GitLab integration (without Cursor MCP)

Cursor's GitLab MCP plugin is optional. This repo uses a **Personal Access Token**
and shell scripts so agents and developers can query CI and push code reliably.

## One-time setup

### 1. Create a token

GitLab → **User Settings → Access Tokens** (or Project Access Token):

| Scope | Why |
|-------|-----|
| `read_api` | Pipeline / MR status (`gitlab-ci-status.sh`) |
| `read_repository` | Optional — read via API |
| `write_repository` | Only if you want the agent to `git push` |

Copy the token (`glpat-...`).

### 2. Provide the token to the Dev Container

**Option A — `.env` file (simplest)**

```sh
cp .env.example .env
# Edit .env:
GITLAB_TOKEN=glpat-your-token-here
GITLAB_PROJECT=apexflare/Kotabase-NG
```

Rebuild or restart the dev container so Compose loads `.env` into the `dev` service.

**Option B — host environment (no token file in repo)**

Export on your Mac/host before **Reopen in Container**:

```sh
export GITLAB_TOKEN=glpat-...
```

`devcontainer.json` passes `localEnv:GITLAB_TOKEN` into the container.

**Option C — Cursor user secret**

Add `GITLAB_TOKEN` to Cursor environment / secrets if your setup injects it into the container shell.

### 3. Git push/fetch (optional)

```sh
bash scripts/gitlab-git-auth.sh   # configures origin to use GITLAB_TOKEN
git push -u origin feat/your-branch
```

This rewrites `origin` to `https://oauth2:TOKEN@gitlab.com/...` locally only (not committed).

## Daily commands

```sh
# Pipeline status for current branch
bash scripts/gitlab-ci-status.sh

# Specific branch
bash scripts/gitlab-ci-status.sh feat/m1-m6-complete

# Include open MR info
bash scripts/gitlab-ci-status.sh --mr

# Raw API (debug)
source scripts/gitlab-env.sh
curl -sS --header "PRIVATE-TOKEN: $GITLAB_TOKEN" \
  "https://gitlab.com/api/v4/projects/apexflare%2FKotabase-NG/pipelines?per_page=3" | python3 -m json.tool
```

## CI rule reminder

From `.gitlab-ci.yml`:

- **lint** + **test** run on **merge requests** or pushes to **`main`**
- **build** runs on **`main`** or version tags only

A branch push without an open MR may show a pipeline with **no jobs**. Open an MR to trigger lint/test.

## For AI agents

When asked about GitLab CI or MR status:

1. Run `bash scripts/gitlab-ci-status.sh [ref] [--mr]`
2. Do **not** rely on GitLab MCP unless the user confirms it is authenticated
3. Never print or commit `GITLAB_TOKEN`

## Verification

After setting `GITLAB_TOKEN` in `.env` (or host env):

```sh
source scripts/gitlab-env.sh
test -n "$GITLAB_TOKEN" && echo "token loaded"

# MR + latest pipeline (exit 0 = all jobs green, 1 = failed jobs)
bash scripts/gitlab-ci-status.sh feat/your-branch --mr
```

Expected output includes project, ref, optional MR link, and per-job status lines.

For `git push` / `git fetch` without prompts:

```sh
bash scripts/gitlab-git-auth.sh   # rewrites origin locally; not committed
git fetch origin
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `GITLAB_TOKEN is not set` | Copy `.env.example` → `.env`, add token, restart container |
| `python3: can't open file '...https://gitlab.com'` | Update `scripts/gitlab-ci-status.sh` (use `python3 -` before heredoc args) |
| Pipeline has no jobs | Open an MR — lint/test only run on MR events or `main` |
| CI `test` fails on `pg_restore` / `transaction_timeout` | CI must use PostgreSQL 16 client — `scripts/install-pg-client-16.sh` on `python:3.12-slim-bookworm` |
| `install-pg-client-16` apt conflict on `libpq5` | Pin CI image to `python:3.12-slim-bookworm` (not rolling `slim` / Trixie) |
