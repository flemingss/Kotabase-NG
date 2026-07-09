"""Initial schema baseline — mirrors sql/schema.sql (M0–M5)."""

from pathlib import Path

from alembic import op

revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def _schema_statements() -> list[str]:
    path = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"
    raw = path.read_text(encoding="utf-8")
    statements = []
    buf: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        buf.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(buf))
            buf = []
    return statements


def upgrade() -> None:
    for stmt in _schema_statements():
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
