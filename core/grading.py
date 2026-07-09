"""
Typed-production grading (M8). See docs/HLD.md section 15.

Replaces self-rated recognition as the default review mode for anything
already in rotation (get_due results): the prompt shows the meaning, the
learner types the Japanese answer through their real OS IME, and the
outcome is derived from whether the typed text actually matches -- not
self-reported. This is deliberately more rigorous than the recognition
self-rate flow, and typing through an IME to answer is itself real IME
practice, not a separate exercise.

First exposure to a brand-new node (via get_frontier, not get_due) stays
recognition-mode self-rating in app/main.py -- you can't be graded on
producing something you've never seen once.

Grading precedence:
  1. Exact match on node.label (after NFKC normalization) -> correct, 'good'.
  2. Match against node.meta.accepted_alternates, if present -> correct, 'good'.
  3. Reading matches (label doesn't) -> a real, specific signal: the learner
     knows the sound but chose the wrong kanji, or typed kana instead of
     kanji. Graded 'hard', not a flat wrong -- this is diagnostic, not noise.
  4. Otherwise -> incorrect, 'again'.
"""
import unicodedata

from .db import get_conn
from .reviews import log_review


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def grade_production(node_id: str, answer: str, *, module: str = "srs") -> dict:
    """
    Compare a typed answer against the node's canonical form, derive an FSRS
    outcome from correctness, log it via log_review, and return the result
    for the UI to display (correct/incorrect, expected answer, any note).
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT label, reading, meta FROM nodes WHERE id = %s", (node_id,))
        node = cur.fetchone()
    if not node:
        raise ValueError(f"unknown node_id: {node_id}")

    label = _normalize(node["label"])
    submitted = _normalize(answer)
    alternates = [_normalize(a) for a in (node["meta"] or {}).get("accepted_alternates", [])]
    readings = [_normalize(r) for r in (node["reading"] or "").split(";") if r.strip()]

    if submitted == label or submitted in alternates:
        outcome, correct, note = "good", True, None
    elif submitted in readings:
        outcome, correct, note = "hard", False, "correct reading, but the kanji form wasn't produced"
    else:
        outcome, correct, note = "again", False, None

    result = log_review(node_id, outcome, retrieval_mode="production", module=module)
    return {
        "correct": correct,
        "outcome": outcome,
        "expected": node["label"],
        "expected_reading": node["reading"],
        "note": note,
        "fsrs": result["fsrs"],
    }
