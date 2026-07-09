# M0 baseline findings

**Source:** migrated from GitLab (`apexflare/Kotabase-NG`) to GitHub (`flemingss/Kotabase-NG`), 2026-07-09
**Updated:** 2026-07-09 — business/BJT layer + MCP server added on top of the M1–M6 baseline.
**Status:** M1–M7 complete; entering real-usage validation (HLD §9 check 3).

## What this project is

**Kotabase** is a self-hosted Japanese learning system for a **single learner**.
It models the acquisition journey (kana through business register) as a
**knowledge graph** in Postgres, with per-learner **progress state** layered on
top. **Learning clients** (SRS, immersion, role-play, LLM tutor) are thin
clients that call the **domain API** (`core/`); they never access the database
directly. Most LLM-facing clients are reached through `mcp_server/` (an
already-paid-for Claude/ChatGPT subscription) rather than bespoke app screens —
see HLD §13. FSRS due-review stays in the web UI on purpose.

The design rescopes an earlier v1.4 architecture that never shipped. Event
sourcing, hexagonal ports, adapter abstractions, and formal governance gates
were removed in favor of a domain API, Alembic migrations, and single-learner
scope.

See [`HLD.md`](HLD.md) and [`GLOSSARY.md`](GLOSSARY.md).

## Seeded graph data

The Postgres custom-format seed snapshot (`sql/kotobase_seed.dump`) contains the
full graph (~582 KB):

| Entity | Count | Notes |
|--------|------:|-------|
| Kanji nodes | 2,383 | Kyōiku/jōyō grades + JLPT cross-reference curriculum tags |
| Vocab nodes | 7,972 | JLPT N1–N5 word lists |
| Keigo nodes | 21 | Bunka-chō five-category classification; 17 with `component` edges to base verbs — hand-curated (HLD §3.4) |
| BJT nodes | 35 | 6 CAN-DO tiers (J5→J1+) — hand-curated against BJT's real tier structure |
| Gate nodes | 12 | 6 kyōiku/jōyō grade gates (M1) + `gate_business_entry` + 5 BJT-tier gates |
| Prerequisite edges | 13,126 | 11,157 `component` (vocab→kanji) + ~1,900 kyōiku `sequence` (M1) + 56 business-layer `sequence`/`component` |

Refresh `sql/kotobase_seed.dump` after graph changes (`bash scripts/pg-dump-seed.sh`).

All nodes start with `learner_state.status = 'unknown'`.

## Implementation status

| Component | Location | Status |
|-----------|----------|--------|
| Schema | `sql/schema.sql` | Complete |
| Seed snapshot | `sql/kotobase_seed.dump` | Restorable baseline, includes business layer |
| Verification queries | `sql/verification_queries.sql` | 9 checks: M0 graph (1–3), M1 gates (4), M2 FSRS (5), M4 encounters (6), M5 advisor (7), M6 Alembic (8), business-layer gating (9) |
| Data ingest | `seed/ingest.py` | Idempotent; needs `data/` from `fetch_data.sh` |
| Business/BJT ingest | `seed/ingest_business.py` | Idempotent; hand-curated, run after `ingest.py` |
| `get_node`, `get_frontier` | `core/graph.py` | Working — component AND + sequence threshold gates (M1), reused as-is for business layer |
| `log_review`, `log_encounter` | `core/reviews.py` | Working — FSRS via `core/fsrs.py` (M2) |
| FSRS scheduling | `core/fsrs.py` | Working (M2) |
| `get_due` | `core/graph.py` | Working (M2) |
| `get_goal` / `set_goal` | `core/goal.py` | Working (M2) |
| SRS CLI | `scripts/srs_review.py` | Minimal review session (M2) |
| Immersion | `core/resolve.py`, `scripts/immersion_ingest.py` | Tokenize + log_encounter (M4); also via MCP `resolve_immersion` |
| Role-play | `core/roleplay.py`, `scripts/roleplay_session.py` | Grounded chat (M4); superseded in practice by MCP (HLD §13) |
| `propose`, `list_proposals`, `decide_proposal` | `core/advisor.py` | Working (M5); also via MCP |
| `run_advisor` | `core/advisor.py` | On-demand LLM proposals (M5) |
| Synthetic gate nodes | `seed/ingest.py`, `seed/ingest_business.py` | Done (M1 + M7 business gates) |
| Web UI (FastAPI + HTMX) | `app/` | Due review + frontier browser (M3) — due-review loop stays app-native (HLD §13) |
| **MCP server** | `mcp_server/server.py` | 13 tools, thin pass-through to `core/` |
| GitHub Actions CI | `.github/workflows/ci.yml` | Lint + test + Docker build on `main`/tags |
| Deploy workflow | `.github/workflows/deploy.yml` | Manual deploy via `workflow_dispatch` |
| Production deploy | `Dockerfile`, `docker-compose.prod.yml` | App + Postgres (M6) |
| Alembic | `alembic/` | Schema migrations |
| pytest | `tests/` | M1–M7 coverage including business gates + MCP tools |

## Key design decisions

**Multi-source tagging.** One kanji node can carry both `kyoiku:grade_2` and
`jlpt:N4` curriculum tags — canonical entity model, no duplicate nodes across
curricula.

**Prerequisite edge semantics.** `get_frontier` treats `component` edges as
strict AND and `sequence` gate edges as threshold-based (80% of
`source_tier` kanji known/mastered). `llm_proposed` edges are inert until a
graph change proposal is approved.

**Advisor boundary.** The LLM advisor writes to `advisor_proposals` only.
Approval is the only promotion path into `nodes`/`prereqs`.

**Centralized FSRS.** Only `log_review` writes `learner_state.fsrs`. Learning
clients never compute scheduling.

## Known gap (M1) — closed

Kanji grade sequencing is implemented via synthetic gate nodes and `sequence`
prereqs. Vocab gating via `component` edges continues to work.

## Cosmetic / non-blocking

- **Starlette `httpx` deprecation** in web tests — upstream; does not affect behavior.
- **HLD §9 check 3** — two weeks of daily reviews without a schema wipe; track during real usage.

## Quick verification

Inside the Dev Container (see [`DEVCONTAINER.md`](DEVCONTAINER.md)):

```sh
python3 -c "from core import get_frontier; print(get_frontier(limit=10))"
psql -h db -U postgres -d kotobase -f sql/verification_queries.sql
```

If `get_frontier` returns real kanji and keigo nodes, the knowledge graph is live.
