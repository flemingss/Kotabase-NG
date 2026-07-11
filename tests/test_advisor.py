"""M5: advisor proposal workflow."""
import pytest

from fastapi.testclient import TestClient

from app.main import app
from core import decide_proposal, get_node, list_proposals, propose, run_advisor
from core.db import get_conn

client = TestClient(app)


@pytest.fixture
def frontier_node():
    from core import get_frontier

    nodes = get_frontier(1)
    assert nodes
    return nodes[0]


def test_propose_and_approve_add_node():
    pid = propose(
        "add_node",
        {
            "id": "vocab_test_advisor_m5",
            "type": "vocab",
            "label": "テスト",
            "reading": "てすと",
            "meaning": "test",
            "meta": {},
            "tags": [{"track": "jlpt", "tier": "N5"}],
        },
        "test node for M5",
    )
    decide_proposal(pid, True)
    node = get_node("vocab_test_advisor_m5")
    assert node is not None
    assert node["label"] == "テスト"

    decided = [p for p in list_proposals("approved") if p["id"] == pid]
    assert len(decided) == 1


def test_propose_and_approve_add_prereq(frontier_node):
    node_pid = propose(
        "add_node",
        {
            "id": "vocab_test_advisor_m5",
            "type": "vocab",
            "label": "テスト",
            "reading": "てすと",
            "meaning": "test",
            "meta": {},
            "tags": [{"track": "jlpt", "tier": "N5"}],
        },
        "test node for prereq link",
    )
    decide_proposal(node_pid, True)

    pid = propose(
        "add_prereq",
        {
            "node_id": "vocab_test_advisor_m5",
            "requires_node_id": frontier_node["id"],
            "reason": "component",
        },
        "link test vocab to frontier kanji",
    )
    decide_proposal(pid, True)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM prereqs
            WHERE node_id = %s AND requires_node_id = %s AND reason = 'component'
            """,
            ("vocab_test_advisor_m5", frontier_node["id"]),
        )
        assert cur.fetchone() is not None


def test_reject_does_not_apply(frontier_node):
    pid = propose(
        "add_prereq",
        {
            "node_id": "vocab_test_reject",
            "requires_node_id": frontier_node["id"],
            "reason": "component",
        },
        "should be rejected",
    )
    decide_proposal(pid, False)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM prereqs WHERE node_id = %s",
            ("vocab_test_reject",),
        )
        assert cur.fetchone() is None


def test_decide_twice_raises(frontier_node):
    pid = propose(
        "add_prereq",
        {
            "node_id": "vocab_test_twice",
            "requires_node_id": frontier_node["id"],
            "reason": "component",
        },
        "once only",
    )
    decide_proposal(pid, False)
    with pytest.raises(ValueError, match="already decided"):
        decide_proposal(pid, False)


def test_run_advisor_stub():
    ids = run_advisor(["寿司"])
    assert len(ids) >= 1
    pending = list_proposals("pending")
    assert any(p["id"] in ids for p in pending)


def test_advisor_page():
    resp = client.get("/advisor")
    assert resp.status_code == 200
    assert "Advisor" in resp.text


def test_advisor_run_htmx():
    resp = client.post("/advisor/run", data={"unmatched": "寿司, ラーメン"})
    assert resp.status_code == 200
    assert "proposal" in resp.text.lower() or "Created" in resp.text


def test_advisor_approve_flow(frontier_node):
    pid = propose(
        "add_node",
        {
            "id": "vocab_web_approve_test",
            "type": "vocab",
            "label": "web",
            "reading": "web",
            "meaning": "web test",
            "meta": {},
        },
        "web approve test",
    )
    resp = client.post(f"/advisor/{pid}/decide", data={"approved": "true"})
    assert resp.status_code == 200
    assert "approved" in resp.text.lower()


def test_propose_rejects_from_to_prereq_keys():
    with pytest.raises(ValueError, match="node_id and requires_node_id"):
        propose(
            "add_prereq",
            {"from": "kanji_4e00", "to": "kanji_65e5"},
            "malformed shake-down shape",
        )


def test_propose_rejects_incomplete_add_node():
    with pytest.raises(ValueError, match="add_node requires"):
        propose("add_node", {"id": "vocab_test_incomplete"}, "missing fields")


def test_approve_malformed_legacy_payload_gives_clear_error():
    """Pre-validation rows (e.g. proposal #127) still reject cleanly; approve explains."""
    from psycopg2.extras import Json

    from core.db import get_conn

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO advisor_proposals (kind, payload, rationale)
            VALUES ('add_prereq', %s, %s)
            RETURNING id
            """,
            (Json({"from": "kanji_4e00", "to": "kanji_65e5"}), "legacy malformed"),
        )
        pid = cur.fetchone()["id"]
        conn.commit()

    with pytest.raises(ValueError, match="malformed payload"):
        decide_proposal(pid, True)

    decide_proposal(pid, False)
    decided = [p for p in list_proposals("rejected") if p["id"] == pid]
    assert decided
