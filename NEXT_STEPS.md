# Next steps

Ordered by milestone. Do not start M(n+1) until M(n) is in daily use — see
[`docs/HLD.md`](docs/HLD.md) section 10. Terminology: [`docs/GLOSSARY.md`](docs/GLOSSARY.md).

## M1 — Synthetic gate nodes for kanji sequencing ✅

**Goal:** `get_frontier` applies prerequisite gating to kanji by grade, not
just vocab by component kanji.

**Done:**

1. `seed/ingest.py` generates 6 synthetic gate nodes (`gate_kyoiku_2` …
   `gate_kyoiku_6`, `gate_joyo_general`) with `meta.threshold` 0.8 and ~1,900
   `sequence` edges (grade-N kanji → `gate_kyoiku_(N-1)`; jōyō →
   `gate_joyo_general`).
2. `core/graph.py` `get_frontier` branches on `prereqs.reason` — `component`
   strict AND; `sequence` threshold on gate `source_tier`; non-gate sequence
   strict.
3. Verification query 4 in `sql/verification_queries.sql` — grade-3 blocked
   at baseline (`grade3_in_frontier = 0`).
4. `tests/test_frontier_gates.py` — pytest coverage for M1 acceptance.
5. `.github/workflows/ci.yml` — lint + test pipeline scaffold.
6. `sql/kotobase_seed.dump` refreshed (PostgreSQL 16 `pg_dump` via dev image).

**Acceptance criteria:** ✅ `get_frontier` excludes grade-3 kanji until ~80%
of grade-2 kanji are `known` or `mastered` (verified by pytest + SQL).

## M2 — FSRS scheduling + minimal SRS client ✅

**Goal:** Real spaced-repetition scheduling; a usable review session (CLI-first).

**Done:**

1. `core/fsrs.py` — wraps `py-fsrs`; maps outcomes → ratings; returns
   `{stability, difficulty, due_at, reps, lapses}`.
2. `core/reviews.py` `log_review` — calls FSRS scheduler; sole writer of
   `learner_state.fsrs`; returns updated state.
3. `core/graph.py` `get_due(limit)` — nodes with `fsrs.due_at <= now()`,
   ordered by overdue-ness.
4. `core/goal.py` `get_goal()` / `set_goal(profile)` — single-row goal table.
5. `scripts/srs_review.py` — CLI session: due queue → reveal → rate → show
   next due (`--new` pulls from frontier when nothing due).

**Acceptance criteria:** ✅ Review session updates `learner_state.fsrs` with
correct `due_at` (pytest `tests/test_fsrs.py` + verification query 5).

## M3 — Web UI (FastAPI + HTMX) ✅

**Goal:** Due-review loop and unlockable-nodes browser preferable to the CLI.

**Done:**

1. `app/main.py` — FastAPI + Jinja2 + HTMX review flow and frontier browser.
2. Due-review screen — `get_due` → reveal → rate via HTMX → `log_review` → next card.
3. Frontier browser — `browse_nodes` / `browse_summary` with mastered (inked),
   unlockable (outlined), locked (faint) per HLD §8.
4. Palette + typography — kinari, ai-iro, shu-iro, sumi; DM Sans + Noto Sans JP.

**Run locally:**

```sh
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Port **8000** is forwarded in the Dev Container.

**Acceptance criteria:** ✅ Daily reviews available through the web UI
(`/review`, HTMX rating, FSRS `due_at` persisted).

## M4 — Immersion + role-play learning clients ✅

**Goal:** Exposure events and production reviews from real use.

**Done:**

1. `core/resolve.py` — SudachiPy tokenization, node lookup, `process_immersion_text`
   → `log_encounter` for matches; unmatched tokens returned (advisor input only).
2. `core/graph.py` `get_weak_nodes()` — elevated lapse-rate nodes for grounding.
3. `core/roleplay.py` — frontier/weak/goal grounding, Anthropic chat, production reviews.
4. `scripts/immersion_ingest.py` — CLI for subtitle/session text ingest.
5. `scripts/roleplay_session.py` — CLI conversation loop with `/rate` production logging.
6. Web UI — `/immersion` (paste text → resolve) and `/roleplay` (grounded chat).

**Env vars (role-play):** `ANTHROPIC_API_KEY` (optional — stub mode without it).

**Acceptance criteria:** ✅ Immersion logs `encounters`; role-play logs `reviews` with
`retrieval_mode=production`, `module=roleplay`.

## M5 — Advisor approval workflow ✅

**Goal:** An approved graph change proposal becomes a real edge in the knowledge graph.

**Done:**

1. `decide_proposal(proposal_id, approved)` — transactional approve/reject;
   `add_node` / `add_prereq` payloads promoted into `nodes`/`prereqs`.
2. `run_advisor(unmatched_terms)` — LLM prompt with frontier, weak nodes, goal,
   unmatched immersion terms; stub mode without `ANTHROPIC_API_KEY`.
3. Web UI `/advisor` — generate proposals, approve/reject via HTMX.

**Acceptance criteria:** ✅ Approved `add_prereq` inserts a real `prereqs` row
(`tests/test_advisor.py` + verification query 7).

## M6 — Containerize and deploy ✅

**Goal:** Runnable on Apex Flare; passes HLD §9 deployment checks 1–2.

**Done:**

1. `Dockerfile` — multi-stage production image (app + Alembic + pg client 16).
2. `docker-compose.prod.yml` — `app` + `db` services, port 8000.
3. `scripts/app-entrypoint.sh` — migrate → seed → uvicorn.
4. Alembic — `001_initial_schema` (from `sql/schema.sql`), `002_encounters_ts_index`.
5. `scripts/deploy-drill.sh` — migration drill + pg_dump/pg_restore round trip.
6. `docs/DEPLOY.md` — production runbook; CI `build` job builds Docker image.

**Run production stack:**

```sh
docker compose -f docker-compose.prod.yml up --build
```

**Verify drills:**

```sh
bash scripts/deploy-drill.sh
```

**Acceptance criteria:**

- ✅ Check 1: Alembic upgrade preserves node count (`scripts/migration-drill.sh`)
- ✅ Check 2: pg_dump/pg_restore round trip (`scripts/backup-restore-drill.sh`)
- ⏳ Check 3: Two weeks daily use without schema wipe — manual in production

---

## M7 — Business/BJT layer + MCP interface ✅

**Goal:** Close the "grades 1–6 to office-ready" gap with real content, and
make `mcp_server/` a first-class interface.

**Done:**

1. `seed/ingest_business.py` — 21 keigo nodes (17 with `component` edges to
   base verbs) + 35 BJT nodes across 6 CAN-DO tiers + 6 new gate nodes
   (`gate_business_entry`, `gate_bjt_j4`..`gate_bjt_j1plus`). Reuses the M1
   gate mechanism — no changes to `core/graph.py`.
2. Legacy 5-node keigo proof-of-concept removed on ingest.
3. `sql/verification_queries.sql` — check 9 (business-layer gating).
4. `sql/kotobase_seed.dump` refreshed. New totals: 10,423 nodes, 12,375
   track tags, 13,126 prereqs.
5. `mcp_server/server.py` — 13 tools covering the full `core/` surface.
   See `docs/HLD.md` §13 for which pieces stay app-native (FSRS review).
6. `mcp_server/claude_desktop_config.example.txt` — local Claude Desktop setup.
7. `docs/HLD.md` §3.4, §12–14 — business layer provenance and MCP decision.
8. `tests/test_business_gates.py`, `tests/test_mcp_server.py` — pytest coverage.

**MCP setup (local):**

```sh
pip install -e ".[dev]"
python3 -m mcp_server.server   # stdio — see mcp_server/claude_desktop_config.example.txt
```

**Acceptance criteria:** ✅ Business-gate tests pass; MCP tool tests pass in
CI; `pyproject.toml` includes `mcp[cli]`; seed snapshot includes business layer.

---

## M8 — Grammar, collocations, pitch accent, typed production ✅

**Goal:** Close gaps from learner-perspective review — grammar coverage,
collocations, pitch accent metadata, objective typed grading for due reviews.

**Done:**

1. `examples` table — `alembic/versions/003_examples_table.py`, 75 cloze-ready rows.
2. `seed/ingest_grammar.py` — 40 JLPT grammar + 5 written-register forms; 4 grammar-tier gates.
3. `seed/ingest_collocations.py` — 30 collocations with `component` vocab edges.
4. `seed/ingest_supplementary.py` — counters, formal numbers/dates, email conventions.
5. `seed/enrich_pitch_accent.py` — 6,625 nodes enriched from kanjium `accents.txt`.
6. `core/grading.py` — typed production grading; due cards = production, frontier intros = recognition.
7. Web UI — `/review/{id}/answer` endpoint + updated review templates + feedback CSS.
8. `sql/verification_queries.sql` — checks 10–13.
9. `scripts/ingest-post-seed.sh` — orchestrates M7+M8 post-seed ingest.
10. `tests/test_grading.py`, `tests/test_grammar_gates.py`, updated `test_web.py`.

**Acceptance criteria:** ✅ Grading + grammar-gate tests pass; seed snapshot
refreshed (10,524 nodes); `fetch_data.sh` includes `accents.txt`.

---

## What's next — real usage

Engineering milestones M1–M8 are complete. Start **HLD §9 check 3**:

1. **Daily reviews** — web UI (`bash scripts/dev-web.sh` → `/review`); due cards use typed answers.
2. **Tutor / immersion / advisor** — connect Claude Desktop via `mcp_server/` (HLD §13).
3. **Two-week clock** — use the system daily without a schema wipe.
4. **Production** (optional) — `docker compose -f docker-compose.prod.yml up --build` when check 3 is on track.
5. **Local-file progress DR** — web UI `/backup` export/import (`kotobase-progress-v1` JSON).

### Backlog (GitHub Issues)

Post-milestone work is **issue-driven**. Do not add new task checklists here.

- Umbrella: [#5 Backlog: HLD §9 check 3 live-use feedback](https://github.com/flemingss/Kotabase-NG/issues/5)
- Labels: `live-use`, `backlog`, `content`, plus `bug` / `enhancement`
- Agent rules: `AGENTS.md`, `.cursor/rules/github-issues.mdc` (local + Cursor Cloud)

Refresh the seed snapshot after intentional graph changes: `bash scripts/pg-dump-seed.sh`.

---

## Pre-clock hardening ✅

See [`docs/TURNOVER.md`](docs/TURNOVER.md). Critical fix: frozen `001_initial_schema.py`
+ `scripts/fresh-migration-drill.sh` for empty-DB migrations. Deploy drills and
M8 regression tests green — ready for HLD §9 check 3.

**Usability pass ✅** — `GETTING_STARTED.md`, README reorder, home-page hints,
kanjium fetch URL fix. See [`docs/TURNOVER.md`](docs/TURNOVER.md).

**Frontier sequencing fix ✅** — weighted interleave ordering (kanji-led, not
kanji-exclusive), reading-length proxy, verification queries 14–16.

**Grammar expansion + examples exposure ✅** — `get_node()` returns `examples`;
N4/N3/N2 grammar tripled (8→28 each) via `seed/ingest_grammar_expansion.py`;
verification queries 17–18; seed snapshot refreshed.
