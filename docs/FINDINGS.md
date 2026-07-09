# M0 baseline findings

**Source:** migrated from GitLab (`apexflare/Kotabase-NG`) to GitHub (`flemingss/Kotabase-NG`), 2026-07-09
**Updated:** 2026-07-09 — M8 grammar/collocations/pitch accent/typed production added.
**Status:** M1–M8 complete; entering real-usage validation (HLD §9 check 3).

## What this project is

**Kotabase** is a self-hosted Japanese learning system for a **single learner**.
It models the acquisition journey (kana through business register) as a
**knowledge graph** in Postgres, with per-learner **progress state** layered on
top. **Learning clients** (SRS, immersion, role-play, LLM tutor) are thin
clients that call the **domain API** (`core/`); they never access the database
directly. Most LLM-facing clients are reached through `mcp_server/` (see HLD §13).
FSRS due-review with typed production grading stays in the web UI on purpose.

See [`HLD.md`](HLD.md) and [`GLOSSARY.md`](GLOSSARY.md).

## Seeded graph data

The Postgres custom-format seed snapshot (`sql/kotobase_seed.dump`) contains the
full graph (~594 KB):

| Entity | Count | Notes |
|--------|------:|-------|
| Kanji nodes | 2,383 | Kyōiku/jōyō + JLPT cross-reference tags |
| Vocab nodes | 8,029 | JLPT N1–N5 + counters/numbers/email conventions (M8) |
| Keigo nodes | 21 | Bunka-chō classification; hand-curated (M7) |
| BJT nodes | 35 | 6 CAN-DO tiers; hand-curated (M7) |
| Grammar nodes | 66 | 40 JLPT points + 5 written-register + 21 keigo (M8) |
| Collocation nodes | 30 | Hand-curated; `component`-gated on vocab (M8) |
| Gate nodes | 16 | Kyōiku/jōyō + business + BJT + grammar tier gates |
| Prerequisite edges | 13,205 | component + sequence gates |
| Example sentences | 75 | `examples` table — grammar/collocation cloze (M8) |
| Nodes with pitch accent | 6,625 | kanjium metadata only (M8) |

Refresh `sql/kotobase_seed.dump` after graph changes (`bash scripts/pg-dump-seed.sh`).

## Implementation status

| Component | Location | Status |
|-----------|----------|--------|
| Schema | `sql/schema.sql` | Complete — includes `examples` (M8) |
| Seed snapshot | `sql/kotobase_seed.dump` | Restorable baseline with M7+M8 layers |
| Verification queries | `sql/verification_queries.sql` | 13 checks (M0–M8) |
| Data ingest | `seed/ingest.py` | Idempotent; `data/` from `fetch_data.sh` |
| Business/BJT ingest | `seed/ingest_business.py` | M7 |
| Grammar ingest | `seed/ingest_grammar.py` | M8 |
| Collocations ingest | `seed/ingest_collocations.py` | M8 |
| Supplementary ingest | `seed/ingest_supplementary.py` | M8 |
| Pitch accent enrichment | `seed/enrich_pitch_accent.py` | M8 — requires `data/accents.txt` |
| Post-seed orchestration | `scripts/ingest-post-seed.sh` | M7+M8 idempotent layer |
| `grade_production` | `core/grading.py` | M8 typed-answer grading |
| MCP server | `mcp_server/server.py` | 13 tools (M7) |
| Web UI | `app/` | Due review (typed production) + frontier browser |
| pytest | `tests/` | 48 tests including M8 grading + grammar gates |

## Quick verification

```sh
python3 -c "from core import get_frontier; print(get_frontier(limit=10))"
PGPASSWORD=postgres psql -h db -U postgres -d kotobase -f sql/verification_queries.sql
```
