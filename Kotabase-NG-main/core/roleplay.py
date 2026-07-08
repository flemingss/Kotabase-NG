"""
Role-play learning client helpers. See docs/HLD.md section 7.

Grounds LLM conversation on frontier + weak nodes. Production reviews
logged via log_review(retrieval_mode='production', module='roleplay').
"""
from __future__ import annotations

import json
import os

from .goal import get_goal
from .graph import get_frontier, get_weak_nodes

DEFAULT_MODEL = "claude-sonnet-4-20250514"

SYSTEM_PROMPT = """You are a Japanese conversation partner for a language learner.
Keep replies concise (2-4 sentences). Use natural Japanese appropriate to the learner's level.
Gently encourage use of the target vocabulary listed below when it fits the conversation.
If the learner makes errors, model correct usage without lengthy grammar lectures."""


def build_grounding_context(
    frontier_limit: int = 8,
    weak_limit: int = 5,
) -> dict:
    """Collect frontier nodes, weak nodes, and goal for role-play grounding."""
    frontier = get_frontier(frontier_limit)
    weak = get_weak_nodes(weak_limit)
    goal = get_goal()
    return {
        "frontier": frontier,
        "weak": weak,
        "goal": goal.get("profile", {}),
    }


def grounding_prompt(context: dict | None = None) -> str:
    ctx = context or build_grounding_context()
    lines = [SYSTEM_PROMPT, "", "Target vocabulary (unlockable / due soon):"]
    for node in ctx["frontier"]:
        lines.append(f"- {node['label']} ({node.get('reading') or ''}): {node['meaning']}")
    if ctx["weak"]:
        lines.append("", "Weak nodes (elevated lapse rate — extra practice):")
        for node in ctx["weak"]:
            lines.append(
                f"- {node['label']}: {node['meaning']} "
                f"(lapse rate {node['lapse_rate']:.0%})"
            )
    if ctx["goal"]:
        lines.append("", f"Learner goal: {json.dumps(ctx['goal'], ensure_ascii=False)}")
    return "\n".join(lines)


def chat_turn(messages: list[dict], user_text: str | None = None) -> dict:
    """
    Run one role-play turn. Pass user_text=None to start (assistant opens).
    Returns {reply: str, messages: updated history}.
    """
    history = list(messages)
    if user_text:
        history.append({"role": "user", "content": user_text})

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        stub = (
            "（ANTHROPIC_API_KEY が未設定です。ロールプレイを有効にするには環境変数を設定してください。）"
            if not user_text
            else "（API キー未設定のためスタブ応答です。）"
        )
        history.append({"role": "assistant", "content": stub})
        return {"reply": stub, "messages": history}

    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    system = grounding_prompt()
    response = client.messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
        max_tokens=512,
        system=system,
        messages=history,
    )
    reply = response.content[0].text
    history.append({"role": "assistant", "content": reply})
    return {"reply": reply, "messages": history}


def log_production_review(
    node_id: str,
    outcome: str,
    *,
    channel: str = "speaking",
) -> dict:
    """Log a production review from role-play (delegates to log_review)."""
    from .reviews import log_review

    return log_review(
        node_id,
        outcome,
        channel=channel,
        retrieval_mode="production",
        module="roleplay",
    )
