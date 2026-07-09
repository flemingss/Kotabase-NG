"""Frontier ordering — crawl-walk-run pass for new learners."""
from core.graph import get_frontier


def test_frontier_starts_with_kanji_at_baseline():
    rows = get_frontier(10)
    assert len(rows) == 10
    assert all(row["type"] == "kanji" for row in rows)
    labels = [row["label"] for row in rows]
    assert labels[0] == "日"  # freq rank 1 in KANJIDIC2 meta
    assert "一" in labels
    assert "人" in labels
