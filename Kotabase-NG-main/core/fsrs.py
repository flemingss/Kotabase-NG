"""
FSRS scheduling. See docs/HLD.md section 5.

Wraps py-fsrs: given learner_state.fsrs and a review outcome, compute the next
{stability, difficulty, due_at, reps, lapses}.
"""
import hashlib
from datetime import timezone

from fsrs import Card, Rating, Scheduler, State

OUTCOME_TO_RATING = {
    "again": Rating.Again,
    "hard": Rating.Hard,
    "good": Rating.Good,
    "easy": Rating.Easy,
}

_scheduler = Scheduler()


def node_card_id(node_id: str) -> int:
    return int(hashlib.md5(node_id.encode()).hexdigest()[:15], 16)


def card_from_fsrs(node_id: str, fsrs: dict | None) -> Card:
    if not fsrs:
        card = Card()
        card.card_id = node_card_id(node_id)
        return card
    data = {k: v for k, v in fsrs.items() if k not in ("reps", "lapses")}
    if "due_at" in data:
        data["due"] = data.pop("due_at")
    card = Card.from_dict(data)
    card.card_id = node_card_id(node_id)
    return card


def fsrs_from_card(card: Card, reps: int, lapses: int) -> dict:
    data = card.to_dict()
    data["due_at"] = data.pop("due")
    data["reps"] = reps
    data["lapses"] = lapses
    return data


def status_from_card(card: Card, outcome: str) -> str:
    if card.state == State.Review:
        return "known"
    if outcome == "again" or card.state in (State.Learning, State.Relearning):
        return "learning"
    return "known"


def schedule(node_id: str, fsrs: dict | None, outcome: str) -> dict:
    """Return updated learner_state fields: status, fsrs payload."""
    rating = OUTCOME_TO_RATING[outcome]
    card = card_from_fsrs(node_id, fsrs)
    card, _log = _scheduler.review_card(card, rating)
    reps = (fsrs or {}).get("reps", 0) + 1
    lapses = (fsrs or {}).get("lapses", 0) + (1 if outcome == "again" else 0)
    new_fsrs = fsrs_from_card(card, reps, lapses)
    # Normalise due_at to UTC ISO string for JSON storage.
    due = card.due
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    new_fsrs["due_at"] = due.astimezone(timezone.utc).isoformat()
    return {
        "status": status_from_card(card, outcome),
        "fsrs": new_fsrs,
    }
