# Turnover — pre live-use clock hardening

Last hardening pass before starting HLD §9 check 3 (two weeks of daily use).
Bounded scope: bugs and inconsistencies found by tracing real scripts, not
new features.

## Status (2026-07-09)

| Item | Status |
|------|--------|
| Freeze `001_initial_schema.py` (no live `schema.sql` read) | ✅ Fixed — static M0–M5 snapshot |
| `scripts/fresh-migration-drill.sh` (empty DB → `alembic upgrade head`) | ✅ Added to CI + `deploy-drill.sh` |
| `app-entrypoint.sh` runs full M8 ingest via `ingest-post-seed.sh` | ✅ Already wired |
| `seed/fetch_data.sh` fetches `accents.txt` | ✅ Already wired |
| `backup-restore-drill.sh` on current schema | ✅ Re-verified |
| Review UI CSS (production + feedback states) | ✅ Polished |
| `mcp_server/claude_desktop_config.example.txt` in repo | ✅ Present |
| `test_grading.py` (all three outcome paths) | ✅ Including reading-only hard case |
| `test_grammar_gates.py` | ✅ Present |
| `test_collocation_gates.py` | ✅ Added |
| `test_web.py` mode split (recognition vs production) | ✅ Extended |

## Rule: Alembic `001` is frozen

`alembic/versions/001_initial_schema.py` embeds a **static** snapshot of the
schema as of M0–M5. Never edit it again. `sql/schema.sql` reflects current
state; every schema change is a **new** migration file (`004_…`, etc.).

Reading `schema.sql` live from `001` caused a real bug: M8 added `examples`
to `schema.sql`, so `001` silently created `examples` on fresh databases,
colliding with `003_examples_table.py` (`DuplicateTable`).

## Normal startup vs raw migration path

In the default Docker / dev-container flow, `db-ensure-seed.sh` restores
`kotobase_seed.dump` (already stamped at head) before `alembic upgrade head`
runs — so the `001`/`003` collision was not reachable through `docker compose up`
or the standard CI job. It **was** reachable on a genuinely empty database
(legacy stamp recovery, or skipping seed restore). `fresh-migration-drill.sh`
guards that path.

## Deliberately deferred (not pre-clock blockers)

- Web UI cleanup for redundant MCP screens (`roleplay` / `advisor` / `immersion`)
- `run_advisor` prompt retirement in favor of MCP
- `meta.accepted_alternates` population (needs real false-negatives from daily use)
- Hand-curated content accuracy review (happens *during* the two-week clock)

## Clock-start gate

All of the following must be green:

```sh
bash scripts/deploy-drill.sh   # migration + fresh migration + backup/restore
pytest
```

Then: go live on Docker Desktop, daily reviews via `/review`, MCP for tutor work.

---

## Usability pass ✅ (2026-07-09)

See also the turnover notes in git history. Closes the "cold arrival" gap for
non-developers:

| Item | Status |
|------|--------|
| Fix kanjium `accents.txt` URL in `seed/fetch_data.sh` | ✅ Verified HTTP 200 |
| `GETTING_STARTED.md` (no-IDE path, MCP setup, jargon) | ✅ Repo root |
| `README.md` leads with Docker user path | ✅ Dev Container labeled for coders |
| Home page plain-language hints + MCP callout | ✅ `index.html` + CSS |
| `.env.example` documents `KOTOBASE_HTTP_PORT`, `ANTHROPIC_API_KEY` | ✅ With MCP billing note |

**Deferred:** in-app banner on `/roleplay` and `/advisor` (product decision;
home page + GETTING_STARTED already warn). **Manual gate:** genuine clean-room
run of `GETTING_STARTED.md` on a machine with only Docker Desktop.

---

## Frontier sequencing fix ✅ (2026-07-09)

Found via live GUI test: `ORDER BY n.type, n.label` put collocations before kanji
for brand-new users. Two iterations:

| Item | Status |
|------|--------|
| Orphan collocations gated on `gate_grammar_n4` | ✅ (first pass) |
| Strict type-priority kanji-first ordering | ✅ superseded |
| **Weighted interleave** — kanji leads ~3:1, vocab/grammar from card 3 | ✅ |
| Reading-length proxy + `NULLIF` for empty-string readings | ✅ |
| Verification queries 14–16 | ✅ |
| Seed dump (collocation prereqs) | ✅ unchanged — data already correct |

**Deferred:** vocab frequency ordering within tier (no `meta.freq` on vocab yet).
