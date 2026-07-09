"""Frontier ordering — crawl-walk-run pass for new learners.

Went through two real iterations (see core/graph.py's get_frontier
docstring for the full history). Strict type-priority (kanji fully before
any other type) was the first fix and is what an earlier version of this
test asserted -- but checking the actual numbers (487 ungated kanji vs
1,317 ungated pure-kana vocab at zero history) showed that would mean
roughly 7 weeks of pure kanji before a single basic word appeared. The
current behavior is a weighted interleave: kanji leads, but vocab and
grammar are present from the first handful of cards, not absent for weeks.
"""
from core.graph import get_frontier


def test_frontier_leads_with_highest_frequency_kanji():
    rows = get_frontier(1)
    assert rows[0]["type"] == "kanji"
    assert rows[0]["label"] == "日"  # freq rank 1 in KANJIDIC2 meta


def test_frontier_is_kanji_led_but_not_kanji_exclusive():
    rows = get_frontier(20)
    types_present = {row["type"] for row in rows}
    assert "kanji" in types_present
    # The whole point of the interleave fix: vocab/grammar must be
    # reachable within the first 20 cards, not gated behind exhausting
    # every ungated kanji first.
    assert "vocab" in types_present or "grammar" in types_present
    kanji_count = sum(1 for row in rows if row["type"] == "kanji")
    other_count = len(rows) - kanji_count
    assert kanji_count > other_count  # kanji still leads numerically


def test_frontier_vocab_avoids_reading_length_zero_edge_case():
    # Regression test: nodes with reading='' (not NULL) must not sort as
    # length-zero and jump the queue. Found in testing: ごらんになる and
    # かまう both had reading='' rather than NULL.
    rows = get_frontier(50, track="jlpt")
    vocab_rows = [r for r in rows if r["type"] == "vocab"]
    labels = [r["label"] for r in vocab_rows]
    assert "ごらんになる" not in labels[:3]
    assert "かまう" not in labels[:3]
