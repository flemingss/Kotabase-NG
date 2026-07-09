"""M8: grammar tier gate threshold gating for get_frontier."""

from core.db import get_conn
from core.graph import get_frontier


def _n4plus_grammar_in_frontier() -> set[str]:
    frontier_ids = {row["id"] for row in get_frontier(limit=5000)}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE n.type = 'grammar'
              AND t.track = 'jlpt'
              AND t.tier IN ('N4', 'N3', 'N2', 'N1')
              AND COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
            """
        )
        grammar_ids = {row["id"] for row in cur.fetchall()}
    return frontier_ids & grammar_ids


def _jlpt_tier_node_ids(tier: str) -> list[str]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE t.track = 'jlpt' AND t.tier = %s
            """,
            (tier,),
        )
        return [row["id"] for row in cur.fetchall()]


def _set_status(node_ids: list[str], status: str):
    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(
            "UPDATE learner_state SET status = %s WHERE node_id = %s",
            [(status, nid) for nid in node_ids],
        )
        conn.commit()


def test_n4plus_grammar_blocked_at_baseline():
    assert len(_n4plus_grammar_in_frontier()) == 0


def test_n4_grammar_unlocks_after_n5_completion():
    n5_ids = _jlpt_tier_node_ids("N5")
    assert len(n5_ids) > 0
    threshold_count = int(len(n5_ids) * 0.8)
    _set_status(n5_ids[:threshold_count], "known")
    _set_status(n5_ids[threshold_count:], "unknown")
    assert len(_n4plus_grammar_in_frontier()) > 0


def test_grammar_gates_exist():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS n FROM nodes
            WHERE meta->>'kind' = 'synthetic_gate'
              AND id LIKE 'gate_grammar_%'
            """
        )
        assert cur.fetchone()["n"] == 4
