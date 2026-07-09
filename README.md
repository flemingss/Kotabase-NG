# Kotobase

A self-hosted Japanese learning system built on a **knowledge graph** — kana
through business-ready register — grounded against real curricula (MEXT
kyōiku/jōyō kanji via KANJIDIC2, JLPT as a cross-reference tier, Bunka-chō's
keigo classification, BJT for business register).

**Just want to use it? Start here: [`GETTING_STARTED.md`](GETTING_STARTED.md)**
— no IDE, no code editor, one Docker command.

**Working on the code?** Keep reading below.

## Documentation map

- [`GETTING_STARTED.md`](GETTING_STARTED.md) — **using the app day to day (start here if you're not developing on it)**
- [`docs/HLD.md`](docs/HLD.md) — architecture, data model, build order
- [`docs/DEVCONTAINER.md`](docs/DEVCONTAINER.md) — development environment setup
- [`docs/DEPLOY.md`](docs/DEPLOY.md) — production deployment, backup/migration drills
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md) — domain terms mapped to standard software vocabulary
- [`docs/FINDINGS.md`](docs/FINDINGS.md) — current implementation status and seeded data counts
- [`NEXT_STEPS.md`](NEXT_STEPS.md) — milestone tasks and acceptance criteria
- [`docs/TURNOVER.md`](docs/TURNOVER.md) — most recent hardening pass, for whoever picks it up next
- [`AGENTS.md`](AGENTS.md) — agent/engineering playbook and verification loops

## Just running it (no IDE)

```sh
docker compose -f docker-compose.prod.yml up --build -d
# open http://localhost:8000
```

See [`GETTING_STARTED.md`](GETTING_STARTED.md) for what to do once it's up,
including connecting Claude Desktop as a tutor via MCP.

## Development setup (Dev Container)

For working on the code itself. Postgres and Python run in Docker, driven
through an IDE's Dev Containers integration — this is not required just to
use the app (see above).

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
GETTING_STARTED.md             using the app — no IDE required
.devcontainer/                 Dev Container + dev image Dockerfile
docker-compose.yml             Postgres (db) + dev shell services
docker-compose.prod.yml        production app + db — the no-IDE path
docker/db-init/                first-boot seed restore for db volume
scripts/                       db-wait, db-ensure-seed, ingest-post-seed, dev-web, deploy drills
mcp_server/                    MCP tools for tutoring/role-play via Claude/ChatGPT
docs/HLD.md                    architecture reference
docs/DEVCONTAINER.md           container development guide
docs/DEPLOY.md                 production deployment guide
sql/schema.sql                 Postgres schema
sql/kotobase_seed.dump         restorable seed snapshot
sql/verification_queries.sql   SQL acceptance tests for graph mechanics
seed/fetch_data.sh             re-fetch source curriculum data
seed/ingest*.py                idempotent graph build scripts
core/                          domain API (sole database access layer)
Dockerfile                     production app image
```

## Current milestone

**M8 complete** — grammar, collocations, pitch accent, typed-production
review grading, on top of the M1–M7 baseline (business/BJT layer, MCP
interface). See [`docs/FINDINGS.md`](docs/FINDINGS.md) for the full status.

Currently in **real-usage validation** (HLD §9 check 3): daily use for two
weeks without a schema wipe, via the no-IDE Docker path above.

## Bare-metal fallback

Only if Docker is unavailable — see [`docs/DEVCONTAINER.md`](docs/DEVCONTAINER.md#bare-metal-fallback).
