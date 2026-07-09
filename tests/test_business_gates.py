"""M7: business/BJT gate threshold gating for get_frontier."""
import pytest

from core.db import get_conn
from core.graph import get_frontier


def _business_track_ids(track: str) -> set[str]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE t.track = %s
              AND COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
            """,
            (track,),
        )
        return {row["id"] for row in cur.fetchall()}


def _joyo_kanji_ids() -> list[str]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE t.track = 'joyo' AND t.tier = 'joyo_general'
            """
        )
        return [row["id"] for row in cur.fetchall()]


def _set_status(node_ids: list[str], status: str):
    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(
            "UPDATE learner_state SET status = %s WHERE node_id = %s",
            [(status, nid) for nid in node_ids],
        )
        conn.commit()


def _business_in_frontier() -> set[str]:
    frontier_ids = {row["id"] for row in get_frontier(limit=5000)}
    business_ids = _business_track_ids("keigo") | _business_track_ids("bjt")
    return frontier_ids & business_ids


def _bjt_j4_in_frontier() -> set[str]:
    frontier_ids = {row["id"] for row in get_frontier(limit=5000)}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE t.track = 'bjt' AND t.tier = 'J4'
            """
        )
        j4_ids = {row["id"] for row in cur.fetchall()}
    return frontier_ids & j4_ids


@pytest.fixture
def joyo_ids():
    return _joyo_kanji_ids()


def test_business_blocked_at_baseline():
    """M7 acceptance: no keigo/bjt nodes reachable when everything is unknown."""
    assert len(_business_in_frontier()) == 0


def test_business_unlocks_after_joyo_completion(joyo_ids):
    """M7 acceptance: jōyō substantially known opens business-entry-gated subset."""
    assert len(joyo_ids) > 0
    threshold_count = int(len(joyo_ids) * 0.8)
    known_ids = joyo_ids[:threshold_count]
    unknown_ids = joyo_ids[threshold_count:]
    _set_status(known_ids, "known")
    _set_status(unknown_ids, "unknown")
    assert len(_business_in_frontier()) > 0


def test_bjt_j4_still_locked_after_joyo_completion(joyo_ids):
    """M7 acceptance: BJT J4 stays locked until J5 tier is substantially known."""
    assert len(joyo_ids) > 0
    threshold_count = int(len(joyo_ids) * 0.8)
    _set_status(joyo_ids[:threshold_count], "known")
    _set_status(joyo_ids[threshold_count:], "unknown")
    assert len(_bjt_j4_in_frontier()) == 0


def test_business_gates_exist():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS n FROM nodes
            WHERE meta->>'kind' = 'synthetic_gate'
              AND meta->>'source_track' = 'bjt'
            """
        )
        assert cur.fetchone()["n"] == 5
