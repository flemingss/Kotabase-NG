# Domain vocabulary

Canonical mapping between **domain terms** (used in code and schema) and
**standard software terms** (used in design discussion). When in doubt, use the
standard term in prose and the domain term in identifiers.

| Domain term | Standard term | Where it lives |
|-------------|---------------|----------------|
| **Knowledge graph** | Knowledge graph (KG) | `nodes`, `prereqs` — the curriculum structure |
| **Frontier** | Unlockable nodes | `get_frontier()` — unknown nodes whose prerequisites are satisfied |
| **Prerequisite edge** (`prereqs`) | Directed dependency edge | `prereqs` table; `reason` discriminates edge semantics |
| **Curriculum tag** (`track_tags`) | Multi-source taxonomy tag | `(track, tier)` e.g. `kyoiku:grade_2`, `jlpt:N4` |
| **Synthetic gate node** | Aggregate prerequisite / proficiency gate | `gate_kyoiku_*` nodes with `meta.threshold` |
| **Learner state** | Per-entity progress record | `learner_state` — status + FSRS payload |
| **Review** | Recall attempt (audit event) | `reviews` — append-only; drives FSRS |
| **Exposure event** (`encounters`) | Passive input log | `log_encounter()` — does not schedule reviews |
| **Graph change proposal** | Pending mutation / change request | `advisor_proposals` — human approval before apply |
| **Domain API** | Application service layer | `core/` package — sole database access boundary |
| **Learning client** | Thin client / feature application | SRS, immersion, role-play, tutor — call domain API only |
| `reviews.module` | Learning client identifier | DB column name; values: `srs`, `immersion`, `roleplay`, `tutor` |
| **Seed snapshot** | Database baseline dump | `sql/kotobase_seed.dump` — `pg_restore`-able |
| **Verification query** | SQL acceptance test | `sql/verification_queries.sql` — executable specs |
| **Acceptance criteria** | Definition of done | Per-milestone exit tests in `NEXT_STEPS.md` |
| **Prerequisite gating** | Dependency resolution | Logic in `get_frontier` by `prereqs.reason` |

## Prerequisite edge semantics (`prereqs.reason`)

| Value | Standard pattern | Behavior |
|-------|------------------|----------|
| `component` | Strict AND dependency | All required nodes must be `known` or `mastered` |
| `sequence` | Threshold gate | Synthetic gate node satisfied at `meta.threshold` (default 0.8) |
| `llm_proposed` | Draft dependency | Inert until proposal approved and promoted |

## Architecture layers

```
Learning clients (SRS, GUI, immersion, …)
        ↓ calls
Domain API (core/)          ← application service layer, in-process
        ↓ reads/writes
Postgres (knowledge graph + learner state + audit logs)
```

Do not introduce alternate names for these layers (e.g. "brain", "function
surface", "platform module") in new documentation.
