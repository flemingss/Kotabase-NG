"""
Recall and exposure logging. See docs/HLD.md sections 4–5.

log_review appends to reviews and updates learner_state via core/fsrs.py.
Only log_review writes learner_state.fsrs.
"""
import json

from psycopg2.extras import Json

from .db import get_conn
from .fsrs import schedule


def log_review(
    node_id: str,
    outcome: str,
    channel: str = "reading",
    retrieval_mode: str = "recognition",
    rt_ms: int | None = None,
    module: str = "srs",
) -> dict:
    if outcome not in ("again", "hard", "good", "easy"):
        raise ValueError(f"invalid outcome: {outcome}")

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT fsrs FROM learner_state WHERE node_id = %s", (node_id,))
        row = cur.fetchone()
        current_fsrs = row["fsrs"] if row else None
        if isinstance(current_fsrs, str):
            current_fsrs = json.loads(current_fsrs)

        updated = schedule(node_id, current_fsrs, outcome)

        cur.execute(
            """
            INSERT INTO reviews (node_id, outcome, channel, retrieval_mode, rt_ms, module)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (node_id, outcome, channel, retrieval_mode, rt_ms, module),
        )
        cur.execute(
            """
            INSERT INTO learner_state (node_id, status, fsrs, last_touched)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (node_id) DO UPDATE
            SET status = EXCLUDED.status,
                fsrs = EXCLUDED.fsrs,
                last_touched = now()
            """,
            (node_id, updated["status"], Json(updated["fsrs"])),
        )
        conn.commit()
        return updated


def log_encounter(node_id: str, module: str, context: str | None = None) -> None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO encounters (node_id, module, context) VALUES (%s, %s, %s)",
            (node_id, module, context),
        )
        conn.commit()
