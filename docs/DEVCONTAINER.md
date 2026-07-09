# Dev Container guide

**Default development environment:** Dev Container (`.devcontainer/`) + Docker Compose.
Postgres and Python tooling run in containers; the repo is bind-mounted at `/workspace`.

See also: [`README.md`](../README.md), [`AGENTS.md`](../AGENTS.md).

## Open the workspace in the container

### Cursor / VS Code

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or a compatible engine).
2. Open the `Kotabase-NG` folder.
3. Command Palette → **Dev Containers: Reopen in Container** (or accept the prompt).
4. First build takes a few minutes: Postgres volume init, seed restore, `pip install -e .`.
5. Confirm setup: the post-create script prints unlockable nodes from `get_frontier()`.

Your terminal, Python, and `psql` commands run **inside** the `dev` service.
Postgres runs in the `db` service — not on host bare metal.

## Stack layout

```
┌─────────────────────────────────────────┐
│  dev container (Python 3.12)            │
│  /workspace  ← bind-mounted repo        │
│  KOTOBASE_DB_HOST=db                    │
└─────────────────┬───────────────────────┘
                  │ Docker network
┌─────────────────▼───────────────────────┐
│  db container (Postgres 16)             │
│  volume: kotobase_pg_data               │
│  first boot: pg_restore seed snapshot   │
└─────────────────────────────────────────┘
```

| File | Purpose |
|------|---------|
| `.devcontainer/devcontainer.json` | IDE integration, extensions, lifecycle hooks |
| `.devcontainer/Dockerfile` | Dev image — add system deps here as needed |
| `docker-compose.yml` | `db` + `dev` services |
| `docker/db-init/01-restore-seed.sh` | First-time volume seed restore |
| `scripts/dev-setup.sh` | postCreate: pip install, ensure seed, smoke test |
| `scripts/dev-web.sh` | Start FastAPI web UI with reload on port 8000 |
| `scripts/db-wait.sh` | Wait for Postgres readiness |
| `scripts/db-ensure-seed.sh` | Restore seed if graph is empty |
| `scripts/git-setup.sh` | Configure `gh auth setup-git` on container start |
| `.env.example` | Optional overrides (copy to `.env`) |

## Day-to-day commands

Run inside the dev container terminal.

### Web UI (primary workflow for live testing)

```sh
bash scripts/dev-web.sh
# → http://localhost:8000
```

Or in Cursor / VS Code: **Terminal → Run Task → Kotabase: Start Web UI** (default build task).

Pages to exercise:

| URL | Feature |
|-----|---------|
| `/` | Dashboard — due count, frontier summary |
| `/review` | SRS review cards (HTMX) |
| `/frontier` | Browse unlockable nodes by tier |
| `/immersion` | Paste Japanese text, log encounters |
| `/roleplay` | Grounded chat (needs `ANTHROPIC_API_KEY` in `.env`) |
| `/advisor` | LLM graph proposals (needs `ANTHROPIC_API_KEY`) |

Port `8000` is forwarded to the host via `devcontainer.json` and published in `docker-compose.yml`.

### Domain API and CLI

```sh
# Domain API smoke test
python3 -c "from core import get_frontier; print(get_frontier(limit=5))"

# SRS review session (M2)
python3 scripts/srs_review.py --new -n 5

# Immersion CLI (M4)
python3 scripts/immersion_ingest.py "今日は寿司を食べました。"

# Role-play CLI (M4) — requires ANTHROPIC_API_KEY
python3 scripts/roleplay_session.py
```

### Verification and data

```sh
# Verification queries
psql -h db -U postgres -d kotobase -f sql/verification_queries.sql

# Re-fetch curriculum source data (writes to data/)
seed/fetch_data.sh

# Idempotent graph ingest (requires data/)
python3 seed/ingest.py

# Refresh seed snapshot after graph changes
bash scripts/pg-dump-seed.sh
```

### Production deploy (M6)

See [`docs/DEPLOY.md`](../docs/DEPLOY.md).

```sh
docker compose -f docker-compose.prod.yml up --build
bash scripts/deploy-drill.sh   # migration + backup drills
```

## Adapting the container as requirements grow

Update the **same files** — do not fork a second compose stack.

| Milestone need | Where to change |
|----------------|-----------------|
| New pip dependency | `pyproject.toml` → rebuild container or `pip install` in postCreate |
| System package (e.g. SudachiPy dict) | `.devcontainer/Dockerfile` `apt-get` / `RUN` steps |
| Web UI (FastAPI) | `bash scripts/dev-web.sh` or Run Task → **Kotabase: Start Web UI** |
| Extra port (HTTP) | `devcontainer.json` `forwardPorts` + `docker-compose.yml` `ports` on `dev` |
| CI parity | Mirror Postgres service + env vars in `.github/workflows/ci.yml` |
| Production deploy (M6) | Separate multi-stage `Dockerfile`; keep dev image simple |

**Principle:** dev container stays boring and fast; production hardening is M6.

## Database reset

Wipe the Postgres volume and re-seed from snapshot:

```sh
# From host (repo root), with Compose available:
docker compose down -v
# Reopen in container — init script restores kotobase_seed.dump
```

Or without wiping the volume:

```sh
bash scripts/db-ensure-seed.sh   # only if nodes table is empty
```

## Environment variables

| Variable | Default (dev container) | Notes |
|----------|-------------------------|-------|
| `KOTOBASE_DB_HOST` | `db` | Compose service name |
| `KOTOBASE_DB_NAME` | `kotobase` | |
| `KOTOBASE_DB_USER` | `postgres` | |
| `KOTOBASE_DB_PASSWORD` | `postgres` | Dev only — never use in production |
| `KOTOBASE_SESSION_SECRET` | `dev-only-change-me` | Web UI session signing |
| `KOTOBASE_HTTP_PORT` | `8000` | Host port for dev web UI |
| `ANTHROPIC_API_KEY` | — | Optional; role-play + advisor |

Copy `.env.example` → `.env` to override. Used by `core/db.py` and `seed/ingest.py`.

## Git push from the container

The dev container does **not** inherit your Mac's GitHub login. GitHub CLI (`gh`)
is installed via the devcontainer feature; `scripts/git-setup.sh` runs on container
start and calls `gh auth setup-git` when you are already logged in.

**One-time setup** (inside the dev container, after rebuild):

```sh
gh auth login
bash scripts/git-setup.sh
git push origin main
```

Rebuild the container after pulling changes to `.devcontainer/devcontainer.json`
that add the `github-cli` feature.

## Bare-metal fallback

Only if Docker is unavailable:

```sh
createdb kotobase
pg_restore -d kotobase sql/kotobase_seed.dump
export KOTOBASE_DB_HOST=localhost
pip install -e .
```

Container-first is the supported path; bare-metal is documented for recovery only.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Post-create fails on DB | `docker compose logs db`; ensure volume isn't mid-init |
| `connection refused` to db | Run `bash scripts/db-wait.sh`; check `db` service is up |
| Empty `get_frontier` | `bash scripts/db-ensure-seed.sh` |
| Stale Python deps | Rebuild container: **Dev Containers: Rebuild Container** |
| Port 5432 conflict on host | Remove `forwardPorts` from devcontainer.json or stop host Postgres |
| Port 8000 in use | Set `KOTOBASE_HTTP_PORT` in `.env` and rebuild container |
| Web UI 404 or won't load | Confirm `bash scripts/dev-web.sh` is running; check forwarded port 8000 |
| `git push` asks for password | Run `gh auth login` then `bash scripts/git-setup.sh` |
