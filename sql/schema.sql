-- Kotobase schema
-- Knowledge graph (nodes + prereqs + track_tags) is the authoritative curriculum
-- structure. learner_state is per-learner progress. reviews and encounters are
-- append-only audit logs. Learning clients read/write through the domain API only.

CREATE TABLE nodes (
    id          TEXT PRIMARY KEY,       -- stable slug, e.g. 'kanji_4e00', 'vocab_3f8a1c'
    type        TEXT NOT NULL CHECK (type IN ('kanji','vocab','grammar','collocation')),
    label       TEXT NOT NULL,          -- the term itself, e.g. '一', '会う'
    reading     TEXT,
    meaning     TEXT,
    meta        JSONB NOT NULL DEFAULT '{}'::jsonb,  -- strokes, source ids, etc
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE prereqs (
    node_id          TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    requires_node_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    reason           TEXT NOT NULL DEFAULT 'component',  -- 'component' | 'sequence' | 'llm_proposed'
    PRIMARY KEY (node_id, requires_node_id),
    CHECK (node_id <> requires_node_id)
);

-- Multi-source tagging: one node, multiple curriculum tags, no duplicate nodes.
CREATE TABLE track_tags (
    node_id  TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    track    TEXT NOT NULL,   -- 'kyoiku' | 'joyo' | 'jlpt' | 'keigo'
    tier     TEXT NOT NULL,   -- 'grade_2' | 'N4' | 'sonkeigo' etc
    PRIMARY KEY (node_id, track, tier)
);

CREATE TABLE learner_state (
    node_id       TEXT PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
    status        TEXT NOT NULL DEFAULT 'unknown'
                  CHECK (status IN ('unknown','active','learning','known','mastered','suspended')),
    fsrs          JSONB,        -- stability, difficulty, due_at, reps, lapses
    last_touched  TIMESTAMPTZ
);

-- Append-only. Cheap to keep, gives streaks/consistency stats and an audit trail
-- for free. This is the "make sure I'm consistent" data.
CREATE TABLE reviews (
    id             BIGSERIAL PRIMARY KEY,
    node_id        TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    ts             TIMESTAMPTZ NOT NULL DEFAULT now(),
    outcome        TEXT NOT NULL CHECK (outcome IN ('again','hard','good','easy')),
    channel        TEXT NOT NULL DEFAULT 'reading' CHECK (channel IN ('reading','listening','writing','speaking')),
    retrieval_mode TEXT NOT NULL DEFAULT 'recognition' CHECK (retrieval_mode IN ('recognition','production')),
    rt_ms          INTEGER,
    module         TEXT NOT NULL DEFAULT 'srs'   -- learning client id: srs | immersion | roleplay | tutor
);

CREATE TABLE encounters (
    id       BIGSERIAL PRIMARY KEY,
    node_id  TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    ts       TIMESTAMPTZ NOT NULL DEFAULT now(),
    module   TEXT NOT NULL,
    context  TEXT   -- short source note, e.g. episode/scene id
);

-- Example sentences: vocab-in-context and grammar cloze source (M8, see docs/HLD.md §15).
CREATE TABLE examples (
    id               BIGSERIAL PRIMARY KEY,
    node_id          TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    sentence_ja      TEXT NOT NULL,
    sentence_reading TEXT,
    sentence_en      TEXT NOT NULL,
    cloze_template   TEXT,
    source           TEXT NOT NULL DEFAULT 'hand_curated'
);
CREATE INDEX idx_examples_node ON examples(node_id);

CREATE TABLE goal (
    id        INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),  -- single-row settings table
    profile   JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Graph change proposals: LLM suggests, human approves before nodes/prereqs mutate.
CREATE TABLE advisor_proposals (
    id          BIGSERIAL PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('add_node','add_prereq','reorder')),
    payload     JSONB NOT NULL,
    rationale   TEXT,
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at  TIMESTAMPTZ
);

CREATE INDEX idx_prereqs_requires ON prereqs(requires_node_id);
CREATE INDEX idx_track_tags_track ON track_tags(track, tier);
CREATE INDEX idx_reviews_node_ts ON reviews(node_id, ts);
CREATE INDEX idx_learner_state_status ON learner_state(status);
