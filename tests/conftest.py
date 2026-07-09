"""Shared pytest fixtures — reset learner state and test graph artifacts."""
import pytest

from core.db import get_conn

_TEST_GRAPH_CLEANUP = """
DELETE FROM prereqs
 WHERE node_id LIKE 'vocab_test%' OR node_id LIKE 'vocab_web%' OR node_id LIKE 'vocab_stub%'
    OR requires_node_id LIKE 'vocab_test%' OR requires_node_id LIKE 'vocab_web%'
    OR requires_node_id LIKE 'vocab_stub%';
DELETE FROM reviews
 WHERE node_id LIKE 'vocab_test%' OR node_id LIKE 'vocab_web%' OR node_id LIKE 'vocab_stub%';
DELETE FROM learner_state
 WHERE node_id LIKE 'vocab_test%' OR node_id LIKE 'vocab_web%' OR node_id LIKE 'vocab_stub%';
DELETE FROM track_tags
 WHERE node_id LIKE 'vocab_test%' OR node_id LIKE 'vocab_web%' OR node_id LIKE 'vocab_stub%';
DELETE FROM nodes
 WHERE id LIKE 'vocab_test%' OR id LIKE 'vocab_web%' OR id LIKE 'vocab_stub%';
DELETE FROM advisor_proposals
 WHERE payload::text LIKE '%vocab_test%'
    OR payload::text LIKE '%vocab_web%'
    OR payload::text LIKE '%vocab_stub%'
    OR payload::text LIKE '%vocab_mcp_test%'
    OR rationale LIKE '%pytest MCP%';
"""


@pytest.fixture(autouse=True)
def _reset_learner_state():
    yield
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE learner_state SET status = 'unknown', fsrs = NULL")
        cur.execute(_TEST_GRAPH_CLEANUP)
        conn.commit()
