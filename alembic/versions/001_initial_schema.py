"""Initial schema baseline — frozen snapshot of sql/schema.sql as of M0-M5.

This is a static snapshot, not a live read of sql/schema.sql, deliberately:
schema.sql is meant to always reflect current state (and gets edited as the
graph evolves), while this migration must represent a fixed historical
point. Reading the live file here caused a real bug (found M8): editing
schema.sql to add the examples table made this migration silently create
it too, colliding with 003_examples_table.py on a fresh database. Every
schema change from here on is a NEW migration file, appending to history
rather than mutating this one.
"""

from alembic import op

revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

_STATEMENTS = [
    """
CREATE TABLE nodes (
    id          TEXT PRIMARY KEY,       -- stable slug, e.g. 'kanji_4e00', 'vocab_3f8a1c'
    type        TEXT NOT NULL CHECK (type IN ('kanji','vocab','grammar','collocation')),
    label       TEXT NOT NULL,          -- the term itself, e.g. '一', '会う'
    reading     TEXT,
    meaning     TEXT,
    meta        JSONB NOT NULL DEFAULT '{}'::jsonb,  -- strokes, source ids, etc
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
""",
    """
CREATE TABLE prereqs (
    node_id          TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    requires_node_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    reason           TEXT NOT NULL DEFAULT 'component',  -- 'component' | 'sequence' | 'llm_proposed'
    PRIMARY KEY (node_id, requires_node_id),
    CHECK (node_id <> requires_node_id)
);
""",
    """
CREATE TABLE track_tags (
    node_id  TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    track    TEXT NOT NULL,   -- 'kyoiku' | 'joyo' | 'jlpt' | 'keigo'
    tier     TEXT NOT NULL,   -- 'grade_2' | 'N4' | 'sonkeigo' etc
    PRIMARY KEY (node_id, track, tier)
);
""",
    """
CREATE TABLE learner_state (
    node_id       TEXT PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
    status        TEXT NOT NULL DEFAULT 'unknown'
                  CHECK (status IN ('unknown','active','learning','known','mastered','suspended')),
    fsrs          JSONB,        -- stability, difficulty, due_at, reps, lapses
    last_touched  TIMESTAMPTZ
);
""",
    """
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
""",
    """
CREATE TABLE encounters (
    id       BIGSERIAL PRIMARY KEY,
    node_id  TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    ts       TIMESTAMPTZ NOT NULL DEFAULT now(),
    module   TEXT NOT NULL,
    context  TEXT   -- short source note, e.g. episode/scene id
);
""",
    """
CREATE TABLE goal (
    id        INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),  -- single-row settings table
    profile   JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
""",
    """
CREATE TABLE advisor_proposals (
    id          BIGSERIAL PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('add_node','add_prereq','reorder')),
    payload     JSONB NOT NULL,
    rationale   TEXT,
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at  TIMESTAMPTZ
);
""",
    """
CREATE INDEX idx_prereqs_requires ON prereqs(requires_node_id);
""",
    """
CREATE INDEX idx_track_tags_track ON track_tags(track, tier);
""",
    """
CREATE INDEX idx_reviews_node_ts ON reviews(node_id, ts);
""",
    """
CREATE INDEX idx_learner_state_status ON learner_state(status);
"""
]


def upgrade() -> None:
    for stmt in _STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS advisor_proposals CASCADE")
    op.execute("DROP TABLE IF EXISTS goal CASCADE")
    op.execute("DROP TABLE IF EXISTS encounters CASCADE")
    op.execute("DROP TABLE IF EXISTS reviews CASCADE")
    op.execute("DROP TABLE IF EXISTS learner_state CASCADE")
    op.execute("DROP TABLE IF EXISTS track_tags CASCADE")
    op.execute("DROP TABLE IF EXISTS prereqs CASCADE")
    op.execute("DROP TABLE IF EXISTS nodes CASCADE")
