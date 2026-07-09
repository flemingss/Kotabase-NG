"""M3/M8: FastAPI web UI smoke tests."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from core import get_frontier, log_review
from core.db import get_conn

client = TestClient(app)


def test_home_page():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Kotabase" in resp.text
    assert "Start review" in resp.text
    assert "Getting Started" in resp.text
    assert "Claude Desktop via MCP" in resp.text
    assert "long-term retention" in resp.text


def test_review_page():
    resp = client.get("/review")
    assert resp.status_code == 200
    assert "Review" in resp.text


def test_frontier_page():
    resp = client.get("/frontier?tier=grade_1")
    assert resp.status_code == 200
    assert "Frontier" in resp.text
    assert "node-cell" in resp.text


def test_rate_review_via_htmx():
    card = get_frontier(1)[0]
    resp = client.post(
        f"/review/{card['id']}/rate",
        data={"outcome": "good", "new": "true"},
    )
    assert resp.status_code == 200
    assert "Logged" in resp.text

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT fsrs FROM learner_state WHERE node_id = %s", (card["id"],))
        row = cur.fetchone()
    assert row["fsrs"] is not None
    assert "due_at" in row["fsrs"]


def test_browse_summary():
    from core import browse_summary

    summary = browse_summary("kyoiku", "grade_1")
    assert "unlockable" in summary
    assert summary["mastered"] + summary["learning"] + summary["unlockable"] + summary["locked"] > 0


def test_production_answer_via_htmx():
    card = get_frontier(1)[0]
    log_review(card["id"], "good")
    due_at = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE learner_state
            SET fsrs = jsonb_set(COALESCE(fsrs, '{}'::jsonb), '{due_at}', %s::jsonb)
            WHERE node_id = %s
            """,
            (f'"{due_at}"', card["id"]),
        )
        conn.commit()

    resp = client.post(
        f"/review/{card['id']}/answer",
        data={"answer": card["label"], "new": "false"},
    )
    assert resp.status_code == 200
    assert "Correct" in resp.text
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT retrieval_mode, outcome FROM reviews WHERE node_id = %s ORDER BY id DESC LIMIT 1",
            (card["id"],),
        )
        row = cur.fetchone()
    assert row["retrieval_mode"] == "production"
    assert row["outcome"] == "good"


def test_review_recognition_mode_for_frontier_intro():
    resp = client.get("/review?new=1")
    assert resp.status_code == 200
    assert "first look" in resp.text
    assert "Reveal meaning" in resp.text
    assert "answer-input" not in resp.text


def test_review_production_mode_for_due_card():
    card = get_frontier(1)[0]
    log_review(card["id"], "good")
    due_at = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE learner_state
            SET fsrs = jsonb_set(COALESCE(fsrs, '{}'::jsonb), '{due_at}', %s::jsonb)
            WHERE node_id = %s
            """,
            (f'"{due_at}"', card["id"]),
        )
        conn.commit()

    resp = client.get("/review")
    assert resp.status_code == 200
    assert "typed answer" in resp.text
    assert "answer-input" in resp.text
    assert "Reveal meaning" not in resp.text
