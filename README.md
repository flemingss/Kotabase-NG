# Kotobase

A self-hosted Japanese learning system built on a **knowledge graph** — kana
through business-ready register — grounded against real curricula (MEXT
kyōiku/jōyō kanji via KANJIDIC2, JLPT as a cross-reference tier, Bunka-chō's
keigo classification). Per-learner **progress state** sits on top; **learning
clients** (SRS, immersion, role-play, LLM tutor) call the **domain API** as
thin clients.

**Start here: [`docs/HLD.md`](docs/HLD.md)** — architecture, data model, build order.

- [`docs/DEVCONTAINER.md`](docs/DEVCONTAINER.md) — **development setup (start here to code)**
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md) — domain terms mapped to standard software vocabulary
- [`docs/FINDINGS.md`](docs/FINDINGS.md) — M0 baseline status and seeded data counts
- [`NEXT_STEPS.md`](NEXT_STEPS.md) — milestone tasks and acceptance criteria
- [`AGENTS.md`](AGENTS.md) — agent/engineering playbook and verification loops

## Development setup (Dev Container)

Postgres and Python run in Docker — not on host bare metal.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Open this repo in Cursor / VS Code.
3. **Dev Containers: Reopen in Container** (see [`.devcontainer/`](.devcontainer/)).
4. Wait for post-create setup (seed restore + `pip install -e .`).

Verify:

```sh
python3 -c "from core import get_frontier; print(get_frontier(limit=5))"
psql -h db -U postgres -d kotobase -f sql/verification_queries.sql
```

**Live web testing:** inside the container, run `bash scripts/dev-web.sh` then open [http://localhost:8000](http://localhost:8000). Or use **Run Task → Kotabase: Start Web UI**.

Full guide: [`docs/DEVCONTAINER.md`](docs/DEVCONTAINER.md) — adapting the image as milestones add deps.

## Repo layout

```
.devcontainer/                 Dev Container + dev image Dockerfile
docker-compose.yml             Postgres (db) + dev shell services
docker/db-init/                First-boot seed restore for db volume
scripts/                       db-wait, db-ensure-seed, dev-setup, dev-web
docs/HLD.md                    architecture reference
docs/DEVCONTAINER.md           container development guide
sql/schema.sql                 Postgres schema
sql/kotobase_seed.dump         restorable seed snapshot
sql/verification_queries.sql   SQL acceptance tests for graph mechanics
seed/fetch_data.sh             re-fetch source curriculum data
seed/ingest.py                 idempotent graph build from fetched data
core/                          domain API (sole database access layer)
.dockerignore                 Docker build exclusions
Dockerfile                    production app image (M6)
docker-compose.prod.yml       production app + db (M6)
docs/DEPLOY.md                production deployment guide
```

## Current milestone

**M6 complete** — production Docker image, Alembic migrations, deployment drills.  
See [`docs/DEPLOY.md`](docs/DEPLOY.md) for production compose and Apex Flare outline.

Daily use checklist (HLD §9 check 3): run reviews via web UI for two weeks without a schema wipe.

## Bare-metal fallback

Only if Docker is unavailable — see [`docs/DEVCONTAINER.md`](docs/DEVCONTAINER.md#bare-metal-fallback).
