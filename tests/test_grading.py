"""M8: typed-production grading."""
import pytest

from core.db import get_conn
from core.grading import grade_production
from core import get_frontier, log_review


@pytest.fixture
def sample_vocab():
    card = get_frontier(1, track="jlpt")[0]
    log_review(card["id"], "good")
    return card


def test_grade_production_correct(sample_vocab):
    result = grade_production(sample_vocab["id"], sample_vocab["label"])
    assert result["correct"] is True
    assert result["outcome"] == "good"
    assert result["fsrs"]["due_at"]


def test_grade_production_wrong(sample_vocab):
    result = grade_production(sample_vocab["id"], "totally wrong")
    assert result["correct"] is False
    assert result["outcome"] == "again"


def test_grade_production_reading_only(sample_vocab):
    reading = (sample_vocab.get("reading") or "").split(";")[0].strip()
    if not reading or reading == sample_vocab["label"]:
        pytest.skip("no distinct reading to test")
    result = grade_production(sample_vocab["id"], reading)
    assert result["correct"] is False
    assert result["outcome"] == "hard"
    assert result["note"]


def test_grade_production_persists_review(sample_vocab):
    grade_production(sample_vocab["id"], sample_vocab["label"])
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT retrieval_mode, outcome FROM reviews WHERE node_id = %s ORDER BY id DESC LIMIT 1",
            (sample_vocab["id"],),
        )
        row = cur.fetchone()
    assert row["retrieval_mode"] == "production"
    assert row["outcome"] == "good"
