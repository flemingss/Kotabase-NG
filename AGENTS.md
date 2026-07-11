# Agent instructions — Kotabase

You are the senior engineer for **Kotabase-NG** (`flemingss/Kotabase-NG` on GitHub).
Build and maintain a single-learner Japanese **knowledge graph**: Postgres data
model, Python **domain API** (`core/`), seed tooling, FastAPI + HTMX learning
clients, and `mcp_server/`.

Prefer simple, boring, maintainable solutions. Default to small incremental diffs.
Do not introduce v1.4 complexity (event sourcing, hexagonal ports, adapter
abstractions) unless a concrete pain point forces it — see `docs/HLD.md`.

## Phase: live use (post M1–M8)

Engineering milestones **M1–M8 are complete**. Current work is **HLD §9 check 3**
(daily use without schema wipe) plus issue-driven fixes and small features.

**Backlog authority is GitHub Issues**, not `NEXT_STEPS.md` task lists.

| Resource | Role |
|----------|------|
| [#5](https://github.com/flemingss/Kotabase-NG/issues/5) | Umbrella live-use feedback index |
| Issues labeled `live-use` / `backlog` | Parked items to adjudicate |
| `NEXT_STEPS.md` | Phase status summary only |

Local Cursor and Cursor Cloud agents follow the **same** issue discipline — see
`.cursor/rules/github-issues.mdc`.

## Read first

| Order | Doc | Why |
|-------|-----|-----|
| 1 | `docs/HLD.md` | Architecture authority — data model, domain API contract |
| 2 | `docs/GLOSSARY.md` | Domain terms ↔ standard software vocabulary |
| 3 | GitHub Issues (`gh issue list`) | **Current work queue** |
| 4 | `NEXT_STEPS.md` | Phase status (M1–M8 done; check 3 in progress) |
| 5 | `docs/FINDINGS.md` | Seeded data counts / baseline |
| 6 | `README.md` | Repo layout and local setup |
| 7 | `docs/DEVCONTAINER.md` | Container dev environment (local default) |

When starting work, state which **GitHub issue** (`#n`) you are advancing and its
acceptance criteria (issue body). Do not invent a parallel milestone letter.

## Development environment

**Default (local): Dev Container** (`.devcontainer/` + `docker-compose.yml`).
Postgres and Python tooling run in Docker; the repo mounts at `/workspace`.

- DB host inside container: `KOTOBASE_DB_HOST=db` (Compose service name)
- Lifecycle: `scripts/dev-setup.sh` (postCreate), `scripts/db-wait.sh`, `scripts/db-ensure-seed.sh`
- GitHub CLI: `gh auth login` then `bash scripts/git-setup.sh` for push/issue access
- Document container changes in `docs/DEVCONTAINER.md`

**Cursor Cloud:** bare-metal Postgres + venv — see § Cursor Cloud below. Issue
discipline is identical; only the runtime differs.

## Repo layout (do not invent parallel structures)

```
docs/          architecture, glossary, findings
sql/           schema, verification queries, seed snapshot
seed/          data fetch + idempotent ingest
core/          domain API — sole database access layer
app/           FastAPI + HTMX web UI
mcp_server/    MCP tools (thin pass-through to core/)
tests/         pytest
```

- **Learning clients** are **thin clients** — they call the domain API only.
- `data/` is gitignored; populate via `seed/fetch_data.sh`.
- Secrets via env vars (`KOTOBASE_DB_*` in `core/db.py`) or GitHub Actions secrets —
  never commit credentials.

## Architecture boundaries (non-negotiable)

1. **Knowledge graph structure is static** — `nodes`, `prereqs`, `track_tags` change
   only via ingest, schema migrations, or approved graph change proposals.
2. **Unlockable-node query is shared** — learning clients use `get_frontier` /
   `get_due`; do not duplicate prerequisite gating logic in clients.
3. **FSRS scheduling is centralized** — only `log_review` writes `learner_state.fsrs`.
4. **Advisor never mutates the graph directly** — LLM output goes through `propose()`;
   `decide_proposal(approved=True)` is the only promotion path to `nodes`/`prereqs`.
5. **Prerequisite edge semantics** — `component` = strict AND; `sequence` = threshold
   gate; `llm_proposed` = inert until approved.

## Agent work loop

```
DISCOVER → PLAN → IMPLEMENT → VERIFY → DOCUMENT → (COMMIT if asked)
```

### 1. Discover

- Read the GitHub issue, relevant HLD section, and `docs/GLOSSARY.md`.
- Identify which domain API functions, SQL, or seed scripts are affected.
- Restate the issue goal and acceptance criteria in 1–3 sentences before editing.

### 2. Plan

- Propose the smallest diff that satisfies the issue.
- If scope grows beyond the issue, update the issue and ask before continuing.

### 3. Implement

- Match existing style in `core/` (plain functions, `get_conn()`, transactions in callers).
- One concern per commit when the user asks for commits.

### 4. Verify (required before claiming done)

| Check | Command / action |
|-------|------------------|
| Import surface | `python3 -c "from core import get_frontier"` |
| Unit tests | `pytest` (scoped + full as needed) |
| Verification queries | `psql -h db -U postgres -d kotobase -f sql/verification_queries.sql` |
| Frontier smoke test | `python3 -c "from core import get_frontier; print(get_frontier(5))"` |
| Ingest idempotency | Re-run relevant `seed/*.py`; row counts must not duplicate |
| Seed snapshot refresh | `bash scripts/pg-dump-seed.sh` after graph data changes |

**Acceptance gate:** An issue is not done until its stated criteria are
demonstrably met — not merely because code exists.

### 5. Document

- Close or update the GitHub issue; link the PR with `Fixes #n` / `Refs #n`.
- Update [#5](https://github.com/flemingss/Kotabase-NG/issues/5) checklist when
  adding/removing live-use children.
- Touch `NEXT_STEPS.md` only for phase-level status (e.g. check 3 progress).
- Update `docs/FINDINGS.md` only when baseline counts materially change.

### 6. Commit / PR (only when asked)

- Conventional commits: `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`.
- Reference GitHub issues as `#<n>` in commit and PR descriptions.
- Small, focused PRs; CI must be green before merge.

## Capturing live-use feedback

When MCP/UI/seed friction appears (and often when the user asks to “track this”):

1. **Search** open issues + `gh issue list --search '…'` (and [#5](https://github.com/flemingss/Kotabase-NG/issues/5) children).
2. **Duplicate** → comment / expand the existing issue (same root cause). Do not open a second.
3. **New** → `gh issue create` with `live-use` + `bug`|`enhancement`|`content`|`backlog`;
   body includes symptom, repro, investigation, severity, options, and “not a duplicate of #…”.
4. Link from [#5](https://github.com/flemingss/Kotabase-NG/issues/5).

Do **not** leave the only record in chat. Do **not** drive-by fix unless asked.

## Git workflow

- **Trunk-based:** `main` is always releasable; work on short-lived branches.
- Branch names: `feat/…`, `fix/…`, `chore/…`, `docs/…` (issue number optional).
- Non-trivial work → feature branch → PR → review → merge.
- Do not force-push `main`. Do not commit unless explicitly asked.

## GitHub Actions CI/CD

Target: pipeline under ~10 minutes on GitHub-hosted runners.

**CI status:** check the Actions tab or `gh run list` / `gh pr checks`.

When adding or editing `.github/workflows/`:

- Jobs (default order): `lint` → `test` → `build` → `deploy` (manual).
- Run lint + test on every push and PR.
- Deploy workflow: `workflow_dispatch` only; production is manual.
- Never print secrets; use GitHub repository / environment secrets.

**Current stack jobs:**

- `lint`: `ruff check core/ app/ seed/ tests/ scripts/ alembic/`
- `test`: `pytest` with Postgres 16 service (`KOTOBASE_DB_HOST=localhost`)
- `build`: Docker image smoke test on `main` / semver tags
- `deploy`: manual via Actions UI — see `docs/DEPLOY.md`

See `.cursor/rules/github-actions.mdc` when editing workflow files.

## How to respond to change requests

1. Restate the GitHub issue (`#n`) and goal in 1–3 sentences.
2. List concrete file changes.
3. State verification steps you will run.
4. Call out secrets or GitHub repository settings the user must add.
5. Implement, verify, then summarize with evidence (command output, not assertions).

## What not to do

- Add a second database access path beside `core/db.py`.
- Duplicate prerequisite gating SQL in learning clients or templates.
- Hand-author thousands of prerequisite edges — derive from data in `seed/ingest.py`.
- Add SQLite, SPA frameworks, or microservices without explicit request.
- Expand scope beyond the active GitHub issue without updating it and asking.
- Track new work only in chat, `turnover/`, or `NEXT_STEPS.md` checklists.
- Use informal names ("brain", "function surface") where `docs/GLOSSARY.md` defines standard terms.

## Cursor Cloud specific instructions

This VM runs the stack **bare-metal** (no Dev Container / Docker — Docker is not
installed here). PostgreSQL 16 is installed as a system package and the `kotobase`
database is already seeded on the persistent snapshot; the Python environment is a
venv at `/workspace/.venv`. The startup update script only refreshes Python deps
(`pip install -e ".[dev]"` into `.venv`) — it does **not** start Postgres or seed data.

**Issue/PR discipline is the same as local** — use `gh` against
`flemingss/Kotabase-NG`; do not keep a Cloud-only backlog.

- **Start Postgres first** (it does not auto-start on boot):
  `sudo pg_ctlcluster 16 main start` (idempotent — an "already running" error is fine).
- **DB connects on `localhost`, not `db`.** `core/db.py` already defaults
  `KOTOBASE_DB_HOST` to `localhost`, so plain `python3`/`pytest` usage needs no
  override. But the `scripts/*.sh` helpers (`db-wait`, `db-ensure-seed`, `dev-web`)
  default `KOTOBASE_DB_HOST` to `db`; export these before using them:
  `export KOTOBASE_DB_HOST=localhost KOTOBASE_DB_NAME=kotobase KOTOBASE_DB_USER=postgres KOTOBASE_DB_PASSWORD=postgres`
  (password is `postgres`).
- **Use the venv** for every Python/tooling command: `source /workspace/.venv/bin/activate`
  or prefix with `/workspace/.venv/bin/` (e.g. `/workspace/.venv/bin/pytest`).
- **Run the web UI:** `/workspace/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`
  → http://localhost:8000. `scripts/dev-web.sh` also works once the env vars above are exported.
- **Lint / test**: run `ruff check ...` and `pytest` from the venv; `pytest` needs Postgres running and seeded.
- **If the graph is empty** (e.g. a wiped DB): `bash scripts/db-ensure-seed.sh` then
  `bash scripts/ingest-post-seed.sh` (from the venv).
  Normally the snapshot is already seeded, so this is not needed.
