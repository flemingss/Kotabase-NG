#!/usr/bin/env python3
"""
Role-play CLI — grounded Japanese conversation with production review logging.

Usage:
  ANTHROPIC_API_KEY=sk-... python3 scripts/roleplay_session.py

Commands during session:
  /quit     — exit
  /rate ID outcome  — log production review (e.g. /rate vocab_abc good)
  /targets  — show frontier + weak nodes
"""
import sys

from core import build_grounding_context, chat_turn, log_production_review


def _print_targets():
    ctx = build_grounding_context()
    print("\n--- Frontier targets ---")
    for n in ctx["frontier"]:
        print(f"  {n['id']}: {n['label']} — {n['meaning']}")
    if ctx["weak"]:
        print("\n--- Weak nodes ---")
        for n in ctx["weak"]:
            print(f"  {n['id']}: {n['label']} (lapse {n['lapse_rate']:.0%})")
    print()


def main() -> int:
    print("Kotabase role-play — type Japanese, /quit to exit, /targets for vocabulary\n")
    messages: list[dict] = []
    turn = chat_turn(messages)
    messages = turn["messages"]
    print(f"Partner: {turn['reply']}\n")

    while True:
        try:
            user = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            return 0

        if not user:
            continue
        if user == "/quit":
            print("Bye.")
            return 0
        if user == "/targets":
            _print_targets()
            continue
        if user.startswith("/rate "):
            parts = user.split()
            if len(parts) != 3:
                print("Usage: /rate <node_id> <again|hard|good|easy>")
                continue
            _, node_id, outcome = parts
            result = log_production_review(node_id, outcome)
            print(f"  Logged production review → next due {result['fsrs']['due_at']}")
            continue

        turn = chat_turn(messages, user)
        messages = turn["messages"]
        print(f"\nPartner: {turn['reply']}\n")


if __name__ == "__main__":
    sys.exit(main())
