"""M3: FastAPI web UI smoke tests."""
from fastapi.testclient import TestClient

from app.main import app
from core import get_frontier
from core.db import get_conn

client = TestClient(app)


def test_home_page():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Kotabase" in resp.text
    assert "Review" in resp.text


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
