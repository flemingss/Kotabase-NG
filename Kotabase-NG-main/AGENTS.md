# Agent instructions — Kotabase

You are the senior engineer for **Kotabase-NG** (`apexflare/Kotabase-NG` on GitLab).
Build and maintain a single-learner Japanese **knowledge graph**: Postgres data
model, Python **domain API** (`core/`), seed tooling, and (later) FastAPI +
HTMX learning clients.

Prefer simple, boring, maintainable solutions. Default to small incremental diffs.
Do not introduce v1.4 complexity (event sourcing, hexagonal ports, adapter
abstractions) unless a concrete pain point forces it — see `docs/HLD.md`.

## Read first

| Order | Doc | Why |
|-------|-----|-----|
| 1 | `docs/HLD.md` | Architecture authority — data model, domain API contract, build order |
| 2 | `docs/GLOSSARY.md` | Domain terms ↔ standard software vocabulary |
| 3 | `NEXT_STEPS.md` | Current milestone tasks and acceptance criteria |
| 4 | `docs/FINDINGS.md` | M0 baseline status and seeded data counts |
| 5 | `README.md` | Repo layout and local setup |
| 6 | `docs/DEVCONTAINER.md` | **Container dev environment** — default workflow |

When starting work, state which milestone you are advancing and its acceptance criteria.

## Development environment

**Default: Dev Container** (`.devcontainer/` + `docker-compose.yml`). Postgres and
Python tooling run in Docker; the repo mounts at `/workspace`. Do not assume
bare-metal Postgres or a host virtualenv unless the user explicitly opts out.

- DB host inside container: `KOTOBASE_DB_HOST=db` (Compose service name)
- Lifecycle: `scripts/dev-setup.sh` (postCreate), `scripts/db-wait.sh`, `scripts/db-ensure-seed.sh`
- Adapt image deps in `.devcontainer/Dockerfile` as milestones require system packages
- Document container changes in `docs/DEVCONTAINER.md`

## Repo layout (do not invent parallel structures)

```
docs/          architecture, glossary, findings
sql/           schema, verification queries, seed snapshot
seed/          data fetch + idempotent ingest
core/          domain API — sole database access layer
tests/         pytest (add as milestones land)
```

- **Learning clients** (SRS, immersion, role-play, tutor) are **thin clients** —
  they call the domain API only; they never access the database directly.
- `data/` is gitignored; populate via `seed/fetch_data.sh`.
- Secrets via env vars (`KOTOBASE_DB_*` in `core/db.py`) or GitLab CI/CD variables —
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

Use this loop for every non-trivial change:

```
DISCOVER → PLAN → IMPLEMENT → VERIFY → DOCUMENT → (COMMIT if asked)
```

### 1. Discover

- Read the relevant HLD section, `docs/GLOSSARY.md`, and `NEXT_STEPS.md` task.
- Identify which domain API functions, SQL, or seed scripts are affected.
- Restate the goal and acceptance criteria in 1–3 sentences before editing.

### 2. Plan

- Propose the smallest diff that satisfies the acceptance criteria.
- If the change spans ingest + domain API + SQL, list files and order of operations.
- Flag schema changes early — prefer extending existing tables over new patterns.

### 3. Implement

- Match existing style in `core/` (plain functions, `get_conn()`, transactions in callers).
- Keep unimplemented milestones explicit (`NotImplementedError` with milestone tag).
- One concern per commit when the user asks for commits.

### 4. Verify (required before claiming done)

Run what applies; do not skip because Postgres is unavailable — say so and run the rest.

| Check | Command / action |
|-------|------------------|
| Import surface | `python3 -c "from core import get_frontier"` |
| Unit tests | `pytest` (when tests exist) |
| Verification queries | `psql -h db -U postgres -d kotobase -f sql/verification_queries.sql` |
| Frontier smoke test | `python3 -c "from core import get_frontier; print(get_frontier(5))"` |
| Ingest idempotency | Re-run `seed/ingest.py`; row counts must not duplicate |
| Seed snapshot refresh | `pg_dump -Fc -h db -U postgres kotobase > sql/kotobase_seed.dump` |

**Acceptance gate:** A milestone task is not done until its acceptance criteria in
`NEXT_STEPS.md` are demonstrably met — not merely because code exists.

### 5. Document

- Update `NEXT_STEPS.md` when tasks complete or scope shifts.
- Add verification queries to `sql/verification_queries.sql` for new graph mechanics.
- Update `docs/FINDINGS.md` only when baseline status materially changes.

### 6. Commit / MR (only when asked)

- Conventional commits: `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`.
- Reference GitLab issues as `#<n>` in commit and MR descriptions.
- Small, focused MRs; CI must be green before merge.

## Milestone discipline

| Milestone | Focus | Do not start until |
|-----------|-------|-------------------|
| M1 | Synthetic gate nodes for kanji sequencing | — (current) |
| M2 | FSRS + SRS client | M1 acceptance criteria met |
| M3 | Web UI | M2 in daily use |
| M4 | Immersion + role-play clients | M3 in daily use |
| M5 | Advisor approval workflow | M4 or clear need |
| M6 | Containerize + deploy | Real usage without schema wipes |

Do not pull forward web UI, deploy, or advisor work to "finish" a simpler milestone.

## Git workflow

- **Trunk-based:** `main` is always releasable; work on short-lived branches.
- Branch names: `feat/…`, `fix/…`, `chore/…`, `docs/…`.
- Non-trivial work → feature branch → MR → review → merge.
- Do not force-push `main`. Do not commit unless explicitly asked.

## GitLab CI/CD

Target: pipeline under ~10 minutes on GitLab.com free tier (shared runners).

**CI/MR status without Cursor MCP:** `GITLAB_TOKEN` in `.env` (see `docs/GITLAB.md`).
Run `bash scripts/gitlab-ci-status.sh [ref] [--mr]` — never print the token.

When adding or editing `.gitlab-ci.yml`:

- Stages (default order): `lint` → `test` → `build` → `deploy`.
- Run lint + test on every push and MR.
- Use `rules:` (not `only`/`except`).
- Use `needs:` for DAG speedups; cache deps (`pip`), not build artifacts.
- Deploy jobs: only on protected `main` or tags; production `when: manual`.
- Never print secrets; use masked CI/CD variables.

**Current stack jobs (when CI is introduced):**

- `lint`: `ruff check core/ seed/` (or equivalent)
- `test`: `pytest` with Postgres service container
- `build`: reserved for M6 Docker image
- `deploy`: reserved for M6; manual approval for production

See `.cursor/rules/gitlab-ci.mdc` when editing pipeline files.

## How to respond to change requests

1. Restate goal and milestone in 1–3 sentences.
2. List concrete file changes.
3. State verification steps you will run.
4. Call out secrets or GitLab UI config the user must add.
5. Implement, verify, then summarize with evidence (command output, not assertions).

## What not to do

- Add a second database access path beside `core/db.py`.
- Duplicate prerequisite gating SQL in learning clients or templates.
- Hand-author thousands of prerequisite edges — derive from data in `seed/ingest.py`.
- Add SQLite, SPA frameworks, or microservices without explicit request.
- Expand scope beyond the active milestone's acceptance criteria.
- Use informal names ("brain", "function surface") where `docs/GLOSSARY.md` defines standard terms.
