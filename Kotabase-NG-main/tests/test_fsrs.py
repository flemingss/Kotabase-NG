"""M2: FSRS scheduling and log_review integration."""
from datetime import datetime, timezone

import pytest

from core.db import get_conn
from core.fsrs import schedule
from core.goal import get_goal, set_goal
from core.graph import get_due
from core.reviews import log_review


@pytest.fixture
def sample_node_id():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN learner_state ls ON ls.node_id = n.id AND ls.status = 'unknown'
            WHERE n.type = 'kanji'
            LIMIT 1
            """
        )
        row = cur.fetchone()
        assert row, "need at least one unknown kanji in seed"
        return row["id"]


def test_schedule_sets_future_due_at():
    result = schedule("kanji_test", None, "good")
    due = datetime.fromisoformat(result["fsrs"]["due_at"])
    assert due > datetime.now(timezone.utc)
    assert result["fsrs"]["reps"] == 1
    assert result["fsrs"]["lapses"] == 0
    assert result["fsrs"]["stability"] is not None


def test_schedule_again_increments_lapses():
    first = schedule("kanji_test2", None, "good")
    second = schedule("kanji_test2", first["fsrs"], "again")
    assert second["fsrs"]["lapses"] == 1
    assert second["fsrs"]["reps"] == 2


def test_log_review_persists_fsrs(sample_node_id):
    result = log_review(sample_node_id, "good")
    assert "due_at" in result["fsrs"]

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT fsrs, status FROM learner_state WHERE node_id = %s",
            (sample_node_id,),
        )
        row = cur.fetchone()
    assert row["fsrs"]["due_at"] == result["fsrs"]["due_at"]
    assert row["status"] in ("learning", "known")


def test_get_due_includes_reviewed_card(sample_node_id):
    past = schedule(sample_node_id, None, "good")
    past["fsrs"]["due_at"] = "2000-01-01T00:00:00+00:00"
    with get_conn() as conn, conn.cursor() as cur:
        from psycopg2.extras import Json

        cur.execute(
            """
            UPDATE learner_state
            SET fsrs = %s, status = 'learning'
            WHERE node_id = %s
            """,
            (Json(past["fsrs"]), sample_node_id),
        )
        conn.commit()

    due = get_due(limit=100)
    assert any(row["id"] == sample_node_id for row in due)


def test_goal_roundtrip():
    set_goal({"focus": "reading-first", "notes": "test"})
    goal = get_goal()
    assert goal["profile"]["focus"] == "reading-first"
    set_goal({})
