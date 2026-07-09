# Kotobase — High-Level Design v2.0

**Design status:** build reference. Supersedes `kotobase_core_hld_v1_4.md` — not as
a revision of it, but as a deliberate rescope. That document was ready for
implementation and never got built; four revisions of hardening an
event-sourced, hexagonal, multi-adapter architecture for a single learner is
itself the failure mode it warned about in its own risk table ("scope
gravity"). This document is written to be finished, not just correct.

**What changed.** The old design modeled a platform: pluggable adapters behind
a versioned Core Port, event sourcing with upcasters and replay, milestone
exit gates with 12-point checklists. This design models a **knowledge graph** of the Japanese acquisition journey, a
**learner progress** layer on top, and **learning clients** that read and write
through a plain **domain API** — no ports, no adapters, no event log. Where the old
document asked "how do we make this survive years of dogfooding by an
unknown set of future adapters," this one asks "what does a single learner
actually need to go from zero to job-ready." Everything not in service of
that question was cut.

**Status as of this document.** This isn't a from-scratch plan. The graph
schema, a real curriculum-grounded seed (2,383 kanji, 7,972 vocab, 11,157
auto-derived prerequisite edges), and three verification queries already run
against a local Postgres instance. §12 describes exactly what exists. This
document exists to take that from proof-of-concept to buildable end state.

---

## 1. Vision and scope

**Product vision.** One authoritative model of what a single learner knows,
is learning, and hasn't reached yet, across kana, kanji, vocabulary, grammar,
and register — grounded against real Japanese sources rather than authored
by hand — with learning tools (SRS, immersion, role-play, an LLM tutor)
plugged in as thin clients against that model. An LLM advisor may propose
changes to the model; only the learner approves them.

**In scope.** Single learner, single deployment, self-hosted. Text-first.
Journey scope is kana through business-register/near-native — the graph
already carries both the native-curriculum literacy backbone (kyōiku/jōyō
kanji) and the JLPT cross-reference tier as tags on the same nodes, not
parallel tracks.

**Deliberately out of scope, and why:**

| Cut from v1.4 | Why it doesn't earn its cost here |
|---|---|
| Event sourcing, upcasters, replay | Solves "reconstruct state after schema evolves" for a system with many writers over years. One learner, one writer — a migrations tool (Alembic) covers this. |
| Hexagonal Core Port / adapter abstraction | Solves "swap adapters without touching domain logic." There is no second adapter to swap to. A plain Python function module is the entire contract. |
| Multi-tenant | There is one tenant. |
| M0–M6 exit-gate governance | Solves coordination across contributors/time. It's one person; the risk it guards against (scope gravity) is better guarded by keeping this document short. |
| TTS/STT, pitch accent, handwriting | Genuinely later. Nullable hooks aren't needed speculatively — add them when a learning client needs them. |

**Non-goals (unchanged from v1.4):** replacing real-world practice; social
features; becoming a media host.

---

## 2. Domain vocabulary

See [`GLOSSARY.md`](GLOSSARY.md) for the full mapping to standard software terms.

| Term | Definition |
|---|---|
| **Node** | One learnable entity: kanji, vocab item, grammar pattern, or (later) collocation. Stable id, label, reading, meaning. |
| **Prerequisite edge** (`prereqs`) | Directed dependency `node → requires_node` with `reason`: `component` (strict AND — vocab requires component kanji), `sequence` (threshold gate — grade ordering), or `llm_proposed` (draft, pending approval). |
| **Curriculum tag** (`track_tags`) | `(node, track, tier)` triple from a source curriculum — `kyoiku:grade_2`, `jlpt:N4`, `keigo:kenjougo_1`. Enables multi-source tagging without duplicate nodes. |
| **Synthetic gate node** | Aggregate prerequisite representing "grade N substantially known," sequencing kanji without pairwise edges. See §3.2. |
| **Learner state** | Per-node progress (`unknown` / `active` / `learning` / `known` / `mastered` / `suspended`) plus FSRS scheduling payload. The only per-learner mutable graph overlay. |
| **Frontier** (unlockable nodes) | Unknown nodes whose prerequisites are satisfied — `get_frontier()` is the shared query for "what can be learned next." |
| **Review** | Append-only recall attempt (outcome, channel, retrieval mode, timestamp). Drives FSRS. |
| **Exposure event** (`encounters`) | Logged passive input from immersion. Does not schedule reviews. |
| **Graph change proposal** | LLM-suggested mutation (`add_node` / `add_prereq` / `reorder`) in `pending` until human approval. |
| **Learning client** | Thin client (SRS, immersion, role-play, tutor) that calls the domain API (§4) only — never the database. |

---

## 3. Data model

Already implemented in `sql/schema.sql` and seeded in `sql/kotobase_seed.dump`.

```mermaid
erDiagram
  nodes ||--o{ prereqs : "node_id"
  nodes ||--o{ track_tags : "node_id"
  nodes ||--o| learner_state : "node_id"
  nodes ||--o{ reviews : "node_id"
  nodes ||--o{ encounters : "node_id"
  nodes {
    text id PK
    text type
    text label
    text reading
    text meaning
    jsonb meta
  }
  prereqs {
    text node_id FK
    text requires_node_id FK
    text reason
  }
  track_tags {
    text node_id FK
    text track
    text tier
  }
  learner_state {
    text node_id PK
    text status
    jsonb fsrs
    timestamptz last_touched
  }
  reviews {
    bigserial id PK
    text node_id FK
    timestamptz ts
    text outcome
    text channel
    text retrieval_mode
  }
```

### 3.1 Why `reason` on `prereqs` matters

The frontier query (§4) treats prereqs differently depending on `reason`:

- **`component`** — strict AND. A vocab word needs *every* kanji it's
  written with known before it's a fair candidate. This is already proven
  (§12): 残念 correctly requires both 残 and 念.
- **`sequence`** / gate edges — soft threshold. You don't need literally
  every grade-2 kanji known before grade-3 becomes fair game; you need
  *most* of them. See §3.3.
- **`llm_proposed`** — inert until an `advisor_proposals` row is approved
  and a real `component`/`sequence` edge is written. Never gates anything
  on its own.

### 3.2 Known gap this document closes: kanji sequencing

At handoff, kanji nodes carry grade as a *tag*, not an edge — so the
frontier query correctly gates vocab (via `component` edges) but doesn't
yet gate kanji against each other by grade. Decision:

Introduce **gate nodes**, one per kyōiku grade and one for general jōyō:
`gate_kyoiku_2` … `gate_kyoiku_6`, `gate_joyo_general`. Each gate node:

- Has a `sequence` prereq edge *from* every kanji in the *next* tier
  (e.g. every grade-3 kanji requires `gate_kyoiku_3`... to be precise: every
  grade-3 kanji requires `gate_kyoiku_2`, gating grade 3 on grade 2's gate).
- Has a `meta.threshold` (default `0.8`) — the fraction of the *previous*
  grade's kanji that must be `known`/`mastered` for the gate itself to
  count as satisfied.

The frontier function computes gate satisfaction by fraction, not strict
AND, and treats an unsatisfied gate as an unmet `sequence` prereq the same
way an unmet `component` prereq blocks a vocab word. This is a small,
mechanical addition to `seed/ingest.py` (generate 5 gate nodes + ~2,300
edges from existing tag data) and to the frontier query (branch on
`reason`). No schema change required — `prereqs.reason` already exists for
this.

### 3.3 Goal profile

`goal.profile` is a small JSON blob, not a versioned schema: `{"focus":
"reading-first", "notes": "prioritize business vocab once N3 kanji
solid"}`. It's read by the advisor (§6) and by learning client ranking logic as a
soft signal, not a hard filter. Deliberately unstructured — formalize only
if a real need shows up.

### 3.4 The business layer: what "grades 1–6" actually cover, and don't

Worth stating precisely, since it's a common point of confusion: kyōiku
grades 1–6 (1,006 kanji) are *only* the elementary-literacy layer. The
graph's real character-literacy ceiling is the complete jōyō set — kyōiku
plus the remaining 1,130 kanji (`joyo:joyo_general`), 2,136 total. There is
no further official kanji tier past jōyō; it's explicitly designed as the
complete character set for a functioning adult, so nothing sits above it in
the kanji dimension.

**JLPT is a cross-reference tag on vocab, not a competing backbone.**
Vocab nodes only ever carry `jlpt` tags (never `kyoiku`/`joyo` — those are
kanji-only), and vocab prereqs already run through kanji `component` edges,
which *are* grounded in the real MEXT backbone. JLPT exists as a tag because
there's no equivalent official "vocabulary by school grade" list — native
students acquire vocabulary through reading, not a curriculum table — so
JLPT is the best available structured vocabulary dataset, not a rival
sequencing scheme.

**BJT sits above jōyō completion, and its content has different provenance
than the rest of the graph.** The Business Japanese Proficiency Test is
explicitly a communicative-competence test (emails, meetings, negotiations
scored 0–800 across six CAN-DO tiers, J5→J1+) — not a vocabulary checklist
the way JLPT effectively is. There is no official BJT word list to ingest.
The `bjt` and expanded `keigo` tracks (`seed/ingest_business.py`) are
therefore hand-curated, organized under BJT's real tier structure and
Bunka-chō's real five-category keigo classification (敬語の指針, 2007), not
derived from a scraped dataset the way `kanji.json` and the JLPT CSVs were.
Treat this layer's size as a reasonable starting set, not a complete
curriculum — there's no dataset to scale it against the way kanji/JLPT
scaled.

Gating reuses the exact gate-node mechanism from §3.2 with zero query
changes: `gate_business_entry` (source `joyo:joyo_general`, threshold 0.8)
blocks all business content until jōyō is substantially known; each BJT
tier gates on the previous tier the same way kyōiku grades gate on each
other. A handful of keigo forms additionally carry real `component` edges
to their plain-form base verb where that verb already exists from JLPT
ingestion (申し上げる requires 言う, いらっしゃる requires 行く and 来る,
etc.) — the same two edge types the rest of the graph uses, not a third
mechanism invented for this layer. Proven end to end: nothing in `keigo`/
`bjt` reaches the frontier at baseline; marking all kyōiku+jōyō known opens
exactly the gate-satisfied subset (business_entry-gated items with no
outstanding component prereq) and nothing further up the BJT tier chain
(§ verification query 9).

---

## 4. Domain API

One Python package (`core/`), imported directly by the web UI and scripts —
no network hop, no versioned HTTP contract, because there is exactly one
process talking to this database. If a second consumer needs remote access,
wrap this package in a thin FastAPI layer then; don't build the wrapper
speculatively.

| Function | Does |
|---|---|
| `get_node(id)` | Fetch one node with its tags and prereqs. |
| `get_frontier(limit, track=None)` | Nodes with all `component` prereqs known and all `sequence`/gate prereqs above threshold, not yet known. The shared "what's next" query. |
| `get_due(limit)` | Nodes with `learner_state.fsrs.due_at <= now()`, ordered by overdue-ness. What SRS pulls from. |
| `log_review(node_id, outcome, channel, retrieval_mode, rt_ms, module)` | Appends to `reviews`, recomputes FSRS state via `core/fsrs.py`, updates `learner_state`. `module` = learning client id. One transaction. |
| `log_encounter(node_id, module, context)` | Appends exposure event to `encounters`. `module` = learning client id. Never touches FSRS. |
| `get_goal()` / `set_goal(profile)` | Read/write the single-row goal table. |
| `propose(kind, payload, rationale)` | Advisor writes a pending row to `advisor_proposals`. Never writes to `nodes`/`prereqs` directly. |
| `list_proposals(status='pending')` / `decide_proposal(id, approved: bool)` | Human review loop. Approval performs the actual `nodes`/`prereqs` insert inside the same transaction as marking the proposal decided. |

This table *is* the contract. A learning client is anything that only calls these
functions.

---

## 5. FSRS integration

`learner_state.fsrs` stores `{stability, difficulty, due_at, reps,
lapses}`. `core/fsrs.py` wraps `py-fsrs`: given the current fsrs state and
a review outcome (`again`/`hard`/`good`/`easy`, mapping to ratings 1–4),
compute the next state and `due_at`. Default FSRS parameters to start;
revisit only if calibration against your own review history says
otherwise — don't pre-tune against no data.

`log_review` is the only writer to `learner_state.fsrs`. Learning clients never
compute FSRS themselves; they call `log_review` and get back the updated
state if they need to display it (e.g. "next review in 3 days").

---

## 6. LLM advisor

Runs on demand (a button in the web UI, or a scheduled job later — start with
on demand). Input: current frontier, recent review error patterns (nodes
with elevated `again`/`hard` rate), recent encounters not yet backed by a
node (immersion content referencing something outside the graph), and
`goal.profile`. Output: a JSON list of proposals, each `{kind, payload,
rationale}`, written via `propose()`.

Prompt contract (illustrative, refine in implementation):

```
You are advising on a Japanese learner's knowledge graph. Given:
- frontier: [...]
- weak nodes (elevated lapse rate): [...]
- unmatched immersion terms: [...]
- goal: {...}
Propose up to 5 graph changes as JSON: [{"kind": "add_node"|"add_prereq"|"reorder",
"payload": {...}, "rationale": "<one sentence>"}]. Only propose additions
grounded in what's given — don't invent vocabulary not present in the input.
```

The advisor never calls `nodes`/`prereqs` insert functions directly — only
`propose()`. This is the one hard boundary carried over from the old
design's Core Port philosophy, kept because it's cheap and it's the thing
that keeps "what you know" trustworthy.

---

## 7. Learning clients

Each is a thin client. None gets its own schema.

- **SRS review** — calls `get_due`, presents recognition/production
  prompts, calls `log_review`. The daily-use core; build this first (M2).
- **Immersion** — reads Emby (or any media source) subtitle/session data,
  resolves tokens against `nodes` (SudachiPy tokenization, as in the old
  design), calls `log_encounter` for resolved matches. Unresolved tokens
  are just skipped, not stored — they become advisor input (§6) instead of
  a formal "Unresolved Token" domain concept.
- **Role-play** — LLM-generated conversation, grounded by frontier +
  weak-node context so it exercises what's actually due. Turns the
  learner produces get logged as `reviews` with `retrieval_mode:
  production`.
- **LLM tutor** — freeform chat, same grounding as role-play, lower
  structure. Good candidate for reusing the role-play grounding code.

---

## 8. Web UI direction

**Stack.** FastAPI + Jinja2 + HTMX, matching the earlier stack decision and
the "portable, easy to run solo" constraint — server-rendered, no SPA
build step, no client state management for what's fundamentally a
database-browsing-and-review app. Postgres throughout (already proven
locally); no SQLite detour.

**Visual direction** (a starting point to refine when you actually build
it, not a locked spec): the generic AI-template defaults — cream-and-
terracotta, near-black-and-neon, broadsheet-hairlines — don't fit this
subject and should be avoided on purpose. A direction actually grounded in
the material:

- **Palette** — drawn from traditional Japanese pigment names rather than
  a generic accent color, since that's the actual visual vocabulary of the
  subject: `#F7F5F0` (生成り, kinari — paper), `#1B3A4B` (藍色, ai-iro —
  indigo, primary), `#9E2A2B` (朱色, shu-iro — vermilion, for due/attention
  states), `#2C2C2C` (墨, sumi — ink, text), `#8A8776` (muted stone, for
  disabled/unlearned states).
- **Type** — a clean geometric sans for Latin UI chrome, paired with a
  proper CJK web font for Japanese text (Noto Sans JP or similar) —
  something most templates never have to think about, but this app can't
  skip it.
- **Signature element** — the frontier itself, visualized as a graph where
  mastered nodes render filled/inked (sumi), frontier nodes render
  outlined, and locked nodes render faint. This isn't decoration — it's
  the actual mechanic (§3, §4) made visible, which is the point: a good
  signature element encodes real content instead of sitting on top of it.

**Screens, roughly in build order:** due-review loop (M2) → frontier
browser (M2) → advisor proposal review (M4) → immersion/role-play session
views (M3).

---

## 9. Deployment path

Local Postgres (proven, §12) → containerize (a `Dockerfile` + `docker-
compose.yml` for app+db) → validate on a scratch namespace on Apex Flare,
kept isolated from anything else running → promote to a real always-on
deployment only after:

1. A full migration drill (Alembic) that doesn't lose seeded data.
2. A `pg_dump`/`pg_restore` round trip proven on the container, not just
   bare Postgres.
3. Real usage — a couple weeks of actual daily reviews — without a schema
   change forcing a wipe.

No formal exit-gate packet. Three checkable things, done once, is the
right amount of ceremony for one learner's data.

---

## 10. Build order

| Milestone | Deliverable | Acceptance criteria |
|---|---|---|
| **M0** | Repo scaffold, this document, existing schema/seed | Done — see §12 |
| **M1** | Synthetic gate nodes + threshold gating (§3.2); domain API live against real DB | `get_frontier` gates kanji by grade, not just vocab by component |
| **M2** | FSRS wiring (§5) + minimal SRS client, even CLI-first | Real review session updates `learner_state` correctly |
| **M3** | Web UI (§8): due-review + unlockable-nodes browser | Preferable to the CLI for daily use |
| **M4** | Immersion + role-play learning clients | Exposure events and production reviews from real use |
| **M5** | Advisor approval workflow | An approved proposal is a real prerequisite edge |
| **M6** | Containerize, deploy to Apex Flare per §9 | Passes the three deployment checks |

Don't start M(n+1) because M(n)'s code exists — start it because you're
actually using M(n) and want more. If a milestone isn't pulling its
weight, cut it rather than finishing it out of momentum.

---

## 11. Risks

| Risk | Mitigation |
|---|---|
| Scope gravity (again) | This document is ~1/3 the length of v1.4 on purpose. If a future revision starts adding ports/events/gates back in without a concrete pain point forcing it, that's the signal to stop and cut, not to harden further. |
| Advisor drift | Advisor never writes directly (§6) — proposals require approval. |
| Kanji/vocab data goes stale | `seed/fetch_data.sh` re-pulls from source; re-running `ingest.py` is idempotent (`ON CONFLICT DO NOTHING`). |
| Single-person bus factor | This document plus the verification queries in `sql/verification_queries.sql` are the executable documentation — a future you (or anyone else) can re-derive intent from what actually runs, not just prose. |

---

## 12. Current state

M1–M6 complete (see `docs/FINDINGS.md` for the authoritative, continuously
updated status — this section is a snapshot, that file is the source of
truth). Gate-node kanji sequencing, FSRS, the web UI, immersion/role-play,
the advisor approval loop, and containerized deployment are all built and
proven, not just designed. The business/BJT layer (§3.4) and the MCP
interface (§13) are the most recent additions on top of that baseline.

M7 — real usage — is the current phase: HLD §9 check 3, two weeks of daily
reviews without a schema wipe, before promoting to Apex Flare.

---

## 13. MCP as the primary interface for everything except FSRS review

Decision, reached after weighing it against just building more app screens:
almost the entire LLM-facing surface of this system — tutoring, role-play,
lesson planning, advisor proposals *and* approval, immersion resolution,
search, progress stats — collapses into MCP tools (`mcp_server/`) called
through an already-paid-for Claude or ChatGPT subscription, rather than
the app calling the Anthropic API directly or building bespoke chat screens
around it.

**Tools (`mcp_server/server.py`):** `frontier`, `node`, `weak_nodes`,
`search_node`, `progress_summary`, `record_review`, `record_encounter`,
`resolve_immersion`, `propose_addition`, `pending_proposals`, `decide`,
`goal`, `set_learner_goal`. Each is a thin pass-through to `core/` — no
domain logic lives in the MCP layer itself.

**What stays app-native, and why.** The FSRS due-review loop (`/review`)
is deliberately *not* an MCP tool flow. It needs fast, unambiguous button-
tap grading — again/hard/good/easy — not typed chat, and FSRS's scheduling
quality depends on consistent rating semantics that a model inferring
"good" vs "hard" from free-form conversation can't guarantee the same way.
That's the one piece of this system that's a deterministic algorithm, not
a conversation, and it should keep behaving like one.

**Which subscriptions actually support this, checked rather than assumed:**

- **Claude** — Free/Pro/Max/Team/Enterprise all support custom MCP
  connectors (claude.ai, Cowork). Claude Desktop additionally supports
  fully local (`stdio`) servers that never touch the public internet —
  the safest default, and the one to reach for first.
- **ChatGPT** — Plus and up support full read/write MCP via "Developer
  Mode" (Settings → Connectors → Advanced). Genuinely comparable to
  Claude's support, with one real difference: ChatGPT cannot reach
  localhost at all, so even personal use needs a public tunnel (ngrok or
  similar) — the same exposure tradeoff as Claude's *remote* connector
  path, without Claude Desktop's safer local option.
- **Gemini** — unresolved at the consumer tier. Enterprise/Vertex/Gemini
  CLI have documented MCP support; the regular consumer chat app doesn't
  have an equivalent, documented, settled feature yet.

Given Claude is first choice and ChatGPT second, both mechanically work
today. Exposure is the one real decision to make deliberately: Claude
Desktop's local `stdio` path needs nothing public-facing at all; both
Claude's remote connectors and ChatGPT's Developer Mode require a publicly
reachable server with real auth if used from a phone or without Desktop
installed. Start local; treat public exposure as a considered upgrade, not
a default. See `mcp_server/claude_desktop_config.example.txt`.

---

## 14. Business + MCP layer (M7)

- **Business/BJT seed** (`seed/ingest_business.py`) — 21 keigo nodes (17
  with real `component` edges to their plain-form base verb), 35 BJT nodes
  across 6 CAN-DO tiers, 6 new gate nodes (`gate_business_entry` +
  5 BJT-tier gates), 56 `sequence`/`component` edges. Graph totals:
  10,423 nodes, 12,375 track tags, 13,126 prereq edges.
- **Gating proven at three points:** (1) baseline — zero business-layer
  nodes reachable with everything `unknown`; (2) after simulating full jōyō
  completion — exactly the gate-satisfied subset opens (business_entry-gated
  items with no outstanding `component` prereq); (3) BJT J4 confirmed still
  locked at that same point. Verification query 9 encodes this as a
  regression check.
- **`mcp_server/`** — 13 tools, thin pass-through to `core/`. Local setup:
  `python3 -m mcp_server.server` (stdio) or `--http` for remote connectors.
- `sql/kotobase_seed.dump` refreshed with the business layer included.
  `sql/verification_queries.sql` now has 9 checks.

Next real increment: hand this state to the M7 real-usage clock (§9 check
3) with the business layer available from day one, and let `mcp_server/`
carry tutor/role-play/advisor/immersion work instead of building further
on the corresponding web screens.

---

## 15. M8: grammar, collocations, pitch accent, typed production

Added after the business layer and MCP interface, closing gaps identified
from the learner-perspective review. Same principle as everything else
here: reuse existing mechanisms before inventing new ones, and be explicit
about provenance where content is hand-curated versus ingested.

**Grammar** — 40 JLPT grammar points (N5–N1) plus 5 written-register forms.
Tagged `track='jlpt'` like vocab. Gating reuses M1 gate nodes:
`gate_grammar_n4`..`n1` check combined vocab+grammar population per tier.
Written-register forms gate on `gate_business_entry`.

**Collocations** — 30 hand-curated `type='collocation'` nodes, gated via
`component` edges to constituent vocab (same mechanism as vocab→kanji).

**Pitch accent** — `meta.pitch_accent` from kanjium `accents.txt`. Metadata
only; not a quizzable mechanic without audio (§8).

**Typed production** — `core/grading.py` grades typed answers for `get_due()`
cards; brand-new `get_frontier()` cards stay recognition/self-rated.

**New table:** `examples` — cloze-ready sentences for grammar/collocations.
Migration `003_examples_table`.
