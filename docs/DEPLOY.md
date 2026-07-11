# Kotabase deployment (M6)

Production stack: **app** (FastAPI) + **db** (Postgres 16).  
Dev Container workflow is unchanged — see [`DEVCONTAINER.md`](DEVCONTAINER.md).

## Quick start (production compose)

```sh
# From repo root
docker compose -f docker-compose.prod.yml up --build -d

# Open http://localhost:8000
```

Environment (copy `.env.example` → `.env`):

| Variable | Default | Notes |
|----------|---------|-------|
| `KOTOBASE_DB_PASSWORD` | `postgres` | Change in production |
| `KOTOBASE_SESSION_SECRET` | — | Required for web sessions |
| `KOTOBASE_HTTP_PORT` | `8000` | Host port mapping |
| `ANTHROPIC_API_KEY` | — | Optional; role-play + advisor |

## Startup sequence

The `app` entrypoint (`scripts/app-entrypoint.sh`):

1. Wait for Postgres (`scripts/db-wait.sh`)
2. Stamp Alembic `001` if graph exists from seed restore but no `alembic_version`
3. `alembic upgrade head`
4. `scripts/db-ensure-seed.sh` if graph empty
5. `uvicorn app.main:app` on port 8000

## HLD §9 deployment checks

| Check | Command | Automated |
|-------|---------|-----------|
| 1. Migration drill (no data loss) | `bash scripts/migration-drill.sh` | Yes |
| 2. pg_dump / pg_restore round trip | `bash scripts/backup-restore-drill.sh` | Yes |
| 3. Two weeks daily use without schema wipe | — | Manual |

Run checks 1–2 together:

```sh
bash scripts/deploy-drill.sh
```

## Alembic

```sh
alembic current          # show revision
alembic upgrade head     # apply pending migrations
alembic history          # list revisions
```

Revisions:

- `001_initial_schema` — baseline from `sql/schema.sql`
- `002_encounters_ts_index` — drill migration (index on `encounters.ts`)

## Apex Flare (outline)

1. Build and push image: `docker build -t kotobase:latest .`
2. Deploy `docker-compose.prod.yml` or equivalent orchestration with persistent volume for `kotobase_pg_data`
3. Set secrets via environment (never commit `.env`)
4. Run `bash scripts/deploy-drill.sh` on the target namespace before promoting to always-on
5. GitHub Actions **Deploy** workflow is **manual** (`workflow_dispatch`) on `main` / version tags

## Backup

### Learner progress (local-file DR)

In the web UI: **Backup** (`/backup`) — download `kotobase-progress-*.json` or
restore with confirm `replace`. Covers `learner_state`, `reviews`, `encounters`,
`goal`, and `advisor_proposals`. Does **not** replay approved graph mutations;
restore onto the current seeded graph after a volume wipe + seed.

CLI (same format):

```sh
python3 scripts/export-progress.py -o ~/kotobase-progress.json
python3 scripts/import-progress.py ~/kotobase-progress.json --confirm-replace
```

Domain API: `core.export_progress()` / `core.import_progress(data, replace=True)`.
Import skips rows whose `node_id` is absent from the current graph (seed/ingest
drift) and reports `skipped_node_ids` — it does not fail the whole restore.

### Full database (ops)

```sh
bash scripts/pg-dump-seed.sh
# Or:
pg_dump -Fc -h db -U postgres kotobase > backup.dump
```

Restore to a scratch DB:

```sh
createdb kotobase_restore
pg_restore -d kotobase_restore --no-owner --no-acl backup.dump
```
