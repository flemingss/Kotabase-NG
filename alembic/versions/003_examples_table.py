"""Add examples table — supports grammar cloze production and vocab-in-context (M8)."""

from alembic import op

revision = "003_examples_table"
down_revision = "002_encounters_ts_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE examples (
            id             BIGSERIAL PRIMARY KEY,
            node_id        TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
            sentence_ja    TEXT NOT NULL,
            sentence_reading TEXT,
            sentence_en    TEXT NOT NULL,
            cloze_template TEXT,
            source         TEXT NOT NULL DEFAULT 'hand_curated'
        )
        """
    )
    op.execute("CREATE INDEX idx_examples_node ON examples(node_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS examples")
