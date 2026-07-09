"""M8: collocation component gating for get_frontier."""
from core.db import get_conn
from core.graph import get_frontier


def _collocation_in_frontier() -> set[str]:
    frontier_ids = {row["id"] for row in get_frontier(limit=5000)}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM nodes WHERE type = 'collocation'")
        colloc_ids = {row["id"] for row in cur.fetchall()}
    return frontier_ids & colloc_ids


def _component_vocab_ids(collocation_id: str) -> list[str]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT requires_node_id FROM prereqs
            WHERE node_id = %s AND reason = 'component'
            """,
            (collocation_id,),
        )
        return [row["requires_node_id"] for row in cur.fetchall()]


def _set_status(node_ids: list[str], status: str):
    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(
            "UPDATE learner_state SET status = %s WHERE node_id = %s",
            [(status, nid) for nid in node_ids],
        )
        conn.commit()


def _gated_collocation_id() -> str:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN prereqs p ON p.node_id = n.id AND p.reason = 'component'
            WHERE n.type = 'collocation'
            GROUP BY n.id
            HAVING COUNT(*) >= 2
            LIMIT 1
            """
        )
        row = cur.fetchone()
    assert row is not None
    return row["id"]


def test_collocations_with_components_blocked_at_baseline():
    colloc_id = _gated_collocation_id()
    assert colloc_id not in _collocation_in_frontier()


def test_no_orphaned_collocations():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS n FROM nodes n
            WHERE n.type = 'collocation'
              AND NOT EXISTS (SELECT 1 FROM prereqs p WHERE p.node_id = n.id)
            """
        )
        assert cur.fetchone()["n"] == 0


def test_collocation_unlocks_when_components_known():
    colloc_id = _gated_collocation_id()
    component_ids = _component_vocab_ids(colloc_id)
    assert len(component_ids) >= 2
    _set_status(component_ids, "known")
    assert colloc_id in _collocation_in_frontier()
