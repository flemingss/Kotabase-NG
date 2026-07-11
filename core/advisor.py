"""
LLM advisor. See docs/HLD.md section 6.

The advisor calls propose() only; decide_proposal(approved=True) is the sole
promotion path into nodes/prereqs.
"""
from __future__ import annotations

import json
import os
import re

from psycopg2.extras import Json

from .db import get_conn
from .goal import get_goal
from .graph import get_frontier, get_weak_nodes

DEFAULT_MODEL = "claude-sonnet-4-20250514"

ADVISOR_PROMPT = """You are advising on a Japanese learner's knowledge graph. Given:
- frontier: unlockable nodes the learner could study next
- weak nodes: elevated again/hard lapse rate
- unmatched immersion terms: tokens seen in immersion but not in the graph
- goal: learner focus settings

Propose up to 5 graph changes as a JSON array only (no markdown):
[{"kind": "add_node"|"add_prereq", "payload": {...}, "rationale": "<one sentence>"}]

Payload shapes:
- add_node: {"id": "vocab_<slug>", "type": "vocab|kanji|grammar", "label": "...", "reading": "...", "meaning": "...", "meta": {}, "tags": [{"track": "...", "tier": "..."}]}
- add_prereq: {"node_id": "...", "requires_node_id": "...", "reason": "component"}

Only propose additions grounded in the input — do not invent vocabulary absent from unmatched terms or frontier context. Prefer add_prereq to link unmatched terms to existing nodes when possible."""


def _validate_proposal_payload(kind: str, payload: dict) -> None:
    """Reject malformed payloads at propose-time (before they sit in pending)."""
    if not isinstance(payload, dict):
        raise ValueError("proposal payload must be a dict")
    if kind == "add_node":
        missing = [k for k in ("id", "type", "label") if not payload.get(k)]
        if missing:
            raise ValueError(
                "add_node requires id, type, and label "
                f"(missing: {', '.join(missing)})"
            )
    elif kind == "add_prereq":
        if "from" in payload or "to" in payload:
            raise ValueError(
                "add_prereq requires node_id and requires_node_id "
                "(not from/to). Example: "
                '{"node_id": "vocab_…", "requires_node_id": "kanji_…", "reason": "component"}'
            )
        missing = [k for k in ("node_id", "requires_node_id") if not payload.get(k)]
        if missing:
            raise ValueError(
                "add_prereq requires node_id and requires_node_id "
                f"(missing: {', '.join(missing)}). "
                'Example: {"node_id": "vocab_…", "requires_node_id": "kanji_…", '
                '"reason": "component"}'
            )
        reason = payload.get("reason", "component")
        if reason not in ("component", "sequence", "llm_proposed"):
            raise ValueError(
                f"add_prereq reason must be component, sequence, or llm_proposed (got {reason!r})"
            )
    elif kind == "reorder":
        pass


def propose(kind: str, payload: dict, rationale: str) -> int:
    if kind not in ("add_node", "add_prereq", "reorder"):
        raise ValueError(f"invalid proposal kind: {kind}")
    _validate_proposal_payload(kind, payload)
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO advisor_proposals (kind, payload, rationale) VALUES (%s, %s, %s) RETURNING id",
            (kind, Json(payload), rationale),
        )
        proposal_id = cur.fetchone()["id"]
        conn.commit()
        return proposal_id


def list_proposals(status: str = "pending") -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM advisor_proposals WHERE status = %s ORDER BY created_at",
            (status,),
        )
        return [dict(r) for r in cur.fetchall()]


def get_proposal(proposal_id: int) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM advisor_proposals WHERE id = %s", (proposal_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def _apply_add_node(cur, payload: dict) -> None:
    node_id = payload["id"]
    meta = payload.get("meta") or {}
    cur.execute(
        """
        INSERT INTO nodes (id, type, label, reading, meaning, meta)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO NOTHING
        """,
        (
            node_id,
            payload["type"],
            payload["label"],
            payload.get("reading"),
            payload.get("meaning"),
            Json(meta),
        ),
    )
    cur.execute(
        """
        INSERT INTO learner_state (node_id, status)
        VALUES (%s, 'unknown')
        ON CONFLICT (node_id) DO NOTHING
        """,
        (node_id,),
    )
    for tag in payload.get("tags") or []:
        cur.execute(
            """
            INSERT INTO track_tags (node_id, track, tier)
            VALUES (%s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            (node_id, tag["track"], tag["tier"]),
        )


def _apply_add_prereq(cur, payload: dict) -> None:
    reason = payload.get("reason", "component")
    if reason == "llm_proposed":
        reason = "component"
    if reason not in ("component", "sequence"):
        raise ValueError(f"invalid prereq reason on approval: {reason}")
    cur.execute(
        """
        INSERT INTO prereqs (node_id, requires_node_id, reason)
        VALUES (%s, %s, %s)
        ON CONFLICT DO NOTHING
        """,
        (payload["node_id"], payload["requires_node_id"], reason),
    )


def _apply_proposal(cur, kind: str, payload: dict) -> None:
    if isinstance(payload, str):
        payload = json.loads(payload)
    if kind == "add_node":
        _apply_add_node(cur, payload)
    elif kind == "add_prereq":
        _apply_add_prereq(cur, payload)
    elif kind == "reorder":
        raise ValueError("reorder proposals are not yet supported")
    else:
        raise ValueError(f"unknown proposal kind: {kind}")


def decide_proposal(proposal_id: int, approved: bool) -> None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM advisor_proposals WHERE id = %s FOR UPDATE",
            (proposal_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError(f"proposal not found: {proposal_id}")
        if row["status"] != "pending":
            raise ValueError(f"proposal already decided: {row['status']}")

        if approved:
            try:
                _apply_proposal(cur, row["kind"], row["payload"])
            except KeyError as exc:
                raise ValueError(
                    f"proposal #{proposal_id} has a malformed payload "
                    f"(missing {exc}); reject it or re-propose with the "
                    "correct keys — add_prereq needs node_id and requires_node_id"
                ) from exc

        cur.execute(
            """
            UPDATE advisor_proposals
            SET status = %s, decided_at = now()
            WHERE id = %s
            """,
            ("approved" if approved else "rejected", proposal_id),
        )
        conn.commit()


def gather_advisor_input(unmatched_terms: list[str] | None = None) -> dict:
    return {
        "frontier": get_frontier(10),
        "weak": get_weak_nodes(5),
        "goal": get_goal().get("profile", {}),
        "unmatched": unmatched_terms or [],
    }


def _parse_proposals_json(text: str) -> list[dict]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("advisor response must be a JSON array")
    return data


def run_advisor(unmatched_terms: list[str] | None = None) -> list[int]:
    """
    On-demand advisor: gather context, call LLM, write proposals via propose().
    Returns created proposal ids. Stub mode without ANTHROPIC_API_KEY creates
    a demo add_prereq from first unmatched term when possible.
    """
    context = gather_advisor_input(unmatched_terms)
    api_key = os.environ.get("ANTHROPIC_API_KEY")

    if not api_key:
        return _stub_proposals(context)

    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    user_content = json.dumps(context, ensure_ascii=False, default=str)
    response = client.messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
        max_tokens=2048,
        system=ADVISOR_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )
    raw = response.content[0].text
    proposals = _parse_proposals_json(raw)

    ids = []
    for item in proposals[:5]:
        kind = item.get("kind")
        payload = item.get("payload", {})
        rationale = item.get("rationale", "")
        if kind and payload:
            ids.append(propose(kind, payload, rationale))
    return ids


def _stub_proposals(context: dict) -> list[int]:
    """Deterministic proposals for dev/test without API key."""
    import hashlib

    ids = []
    unmatched = context.get("unmatched") or []
    frontier = context.get("frontier") or []
    if unmatched and frontier:
        term = unmatched[0]
        slug = hashlib.md5(term.encode()).hexdigest()[:8]
        node_id = f"vocab_stub_{slug}"
        target = frontier[0]
        ids.append(
            propose(
                "add_node",
                {
                    "id": node_id,
                    "type": "vocab",
                    "label": term,
                    "reading": term,
                    "meaning": f"(proposed from immersion: {term})",
                    "meta": {"source": "advisor_stub"},
                    "tags": [],
                },
                f"Add immersion term '{term}' seen outside the graph.",
            )
        )
        ids.append(
            propose(
                "add_prereq",
                {
                    "node_id": node_id,
                    "requires_node_id": target["id"],
                    "reason": "component",
                },
                f"Link proposed vocab to frontier node {target['label']}.",
            )
        )
    return ids
