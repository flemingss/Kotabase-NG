"""M7: MCP server tools — thin pass-through to core/."""
from mcp_server.server import (
    decide,
    frontier,
    goal,
    pending_proposals,
    propose_addition,
    search_node,
)


def test_frontier_returns_list():
    rows = frontier(limit=5)
    assert isinstance(rows, list)
    assert len(rows) <= 5
    if rows:
        assert "id" in rows[0]


def test_search_node_finds_kanji():
    rows = search_node("一", limit=5)
    assert any(row["type"] == "kanji" for row in rows)


def test_search_node_rejects_empty_query():
    import pytest

    with pytest.raises(ValueError, match="non-empty"):
        search_node("", limit=10)
    with pytest.raises(ValueError, match="non-empty"):
        search_node("   ", limit=10)


def test_search_node_multiword_meaning_and():
    rows = search_node("day sun", limit=10)
    assert any(row["label"] == "日" for row in rows)


def test_goal_roundtrip():
    profile = {"focus": "mcp-test", "notes": "pytest"}
    from mcp_server.server import set_learner_goal

    set_learner_goal(profile)
    assert goal()["profile"] == profile


def test_propose_and_reject_flow():
    proposal_msg = propose_addition(
        "add_node",
        {
            "id": "vocab_mcp_test",
            "type": "vocab",
            "label": "MCPテスト",
            "reading": "えむしーぴーてすと",
            "meaning": "MCP test vocab",
        },
        "pytest MCP tool coverage",
    )
    assert "queued" in proposal_msg
    pending = pending_proposals()
    test_proposals = [p for p in pending if "pytest MCP" in (p.get("rationale") or "")]
    assert test_proposals
    proposal_id = test_proposals[-1]["id"]
    result = decide(proposal_id, approved=False)
    assert "rejected" in result

    with __import__("core.db", fromlist=["get_conn"]).get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM nodes WHERE id = 'vocab_mcp_test'")
        assert cur.fetchone() is None
