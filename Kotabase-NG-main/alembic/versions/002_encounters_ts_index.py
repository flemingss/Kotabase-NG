"""Add encounters timestamp index — migration drill revision (M6)."""

from alembic import op

revision = "002_encounters_ts_index"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_encounters_ts ON encounters(ts)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_encounters_ts")
