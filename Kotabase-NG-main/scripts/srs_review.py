#!/usr/bin/env python3
"""
Minimal SRS review session (M2). Pull due cards, prompt, log review, show next due.

Usage:
  python3 scripts/srs_review.py              # up to 10 cards
  python3 scripts/srs_review.py -n 5         # limit session length
  python3 scripts/srs_review.py --new        # introduce frontier cards when nothing due
"""
import argparse
import sys
from datetime import datetime, timezone

from core import get_due, get_frontier, get_node, log_review

OUTCOMES = {
    "1": "again",
    "2": "hard",
    "3": "good",
    "4": "easy",
    "a": "again",
    "h": "hard",
    "g": "good",
    "e": "easy",
}


def _format_due(due_at: str) -> str:
    due = datetime.fromisoformat(due_at)
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    delta = due - now
    if delta.total_seconds() <= 0:
        return "now (overdue)"
    days = delta.days
    hours, rem = divmod(int(delta.total_seconds()) - days * 86400, 3600)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h"
    return f"{max(1, rem // 60)}m"


def _prompt_outcome() -> str:
    while True:
        choice = input("Rate [1/a=again, 2/h=hard, 3/g=good, 4/e=easy, q=quit]: ").strip().lower()
        if choice in ("q", "quit"):
            return ""
        if choice in OUTCOMES:
            return OUTCOMES[choice]
        print("  Invalid — enter 1-4, a/h/g/e, or q.")


def _review_card(card: dict) -> bool:
    """Review one card. Returns False if user quits."""
    print()
    print(f"  [{card['type']}] {card['label']}")
    if card.get("reading"):
        print(f"  reading: {card['reading']}")
    input("  [Enter to reveal meaning]")
    print(f"  → {card['meaning']}")
    outcome = _prompt_outcome()
    if not outcome:
        return False
    result = log_review(card["id"], outcome)
    due_at = result["fsrs"]["due_at"]
    print(f"  logged {outcome} → next review in {_format_due(due_at)} ({due_at})")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Kotabase SRS review session")
    parser.add_argument("-n", "--limit", type=int, default=10, help="max cards this session")
    parser.add_argument(
        "--new",
        action="store_true",
        help="pull from get_frontier when nothing is due (introduce new cards)",
    )
    args = parser.parse_args()

    queue = get_due(args.limit)
    if not queue and args.new:
        queue = get_frontier(args.limit)
        if queue:
            print(f"No cards due — introducing {len(queue)} from frontier.")

    if not queue:
        print("Nothing to review. Try --new to introduce frontier cards.")
        return 0

    print(f"Session: {len(queue)} card(s)")
    reviewed = 0
    for card in queue:
        node = get_node(card["id"])
        if not node:
            continue
        if not _review_card(node):
            break
        reviewed += 1

    print(f"\nDone — {reviewed} review(s) logged.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
