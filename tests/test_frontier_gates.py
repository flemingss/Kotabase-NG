"""M1: synthetic gate threshold gating for get_frontier."""
import pytest

from core.db import get_conn
from core.graph import get_frontier


def _grade2_kanji_ids():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE t.track = 'kyoiku' AND t.tier = 'grade_2'
            """
        )
        return [row["id"] for row in cur.fetchall()]


def _grade3_in_frontier():
    frontier_ids = {row["id"] for row in get_frontier(limit=5000)}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE t.track = 'kyoiku' AND t.tier = 'grade_3'
            """
        )
        grade3_ids = {row["id"] for row in cur.fetchall()}
    return frontier_ids & grade3_ids


def _set_kanji_status(node_ids: list[str], status: str):
    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(
            "UPDATE learner_state SET status = %s WHERE node_id = %s",
            [(status, nid) for nid in node_ids],
        )
        conn.commit()


@pytest.fixture
def grade2_ids():
    return _grade2_kanji_ids()


def test_grade3_blocked_when_grade2_unknown(grade2_ids):
    """M1 acceptance: grade-3 kanji excluded until grade-2 gate satisfied."""
    assert len(grade2_ids) > 0
    _set_kanji_status(grade2_ids, "unknown")
    assert len(_grade3_in_frontier()) == 0


def test_grade3_unlocks_after_eighty_percent_grade2(grade2_ids):
    """M1 acceptance: ~80% grade-2 known/mastered unlocks grade-3 kanji."""
    assert len(grade2_ids) > 0
    threshold_count = int(len(grade2_ids) * 0.8)
    known_ids = grade2_ids[:threshold_count]
    unknown_ids = grade2_ids[threshold_count:]
    _set_kanji_status(known_ids, "known")
    _set_kanji_status(unknown_ids, "unknown")
    assert len(_grade3_in_frontier()) > 0


def test_synthetic_gates_not_in_frontier():
    rows = get_frontier(limit=5000)
    assert not any(row["id"].startswith("gate_") for row in rows)
