"""
Kotobase-NG MCP server. See docs/HLD.md section 13.

Every tool is a thin pass-through to core/ -- no new domain logic lives here.
This is the interactive interface for everything except FSRS due-review,
which stays in the web UI (app/) on purpose: fast button-tap grading beats
a chat turn per card, and FSRS's scheduling quality depends on consistent
rating semantics that free-form chat grading can't guarantee. Everything
else -- tutoring, role-play, lesson planning, advisor proposals and
approval, immersion resolution, search, and progress stats -- is a genuine
conversation and belongs here instead of a bespoke screen.

Run locally over stdio (Claude Desktop, ChatGPT via a bridge):
    python3 -m mcp_server.server
Run over HTTP for a remote/custom connector:
    python3 -m mcp_server.server --http
"""
import sys

from mcp.server.fastmcp import FastMCP

from core.advisor import decide_proposal, list_proposals, propose
from core.db import get_conn
from core.goal import get_goal, set_goal
from core.graph import get_frontier, get_node, get_weak_nodes
from core.resolve import process_immersion_text
from core.reviews import log_encounter, log_review

mcp = FastMCP(
    name="kotobase-ng",
    instructions=(
        "Tools for a single learner's Japanese acquisition graph -- kana "
        "through business-ready, grounded against MEXT kyoiku/joyo kanji, "
        "JLPT as a cross-reference tag, and BJT for the business layer. "
        "frontier() finds what's unlockable next. weak_nodes() finds what "
        "needs review. record_review()/record_encounter() log evidence. "
        "propose_addition() suggests a graph change for the learner to "
        "approve -- never treat it as already applied. Use search_node() "
        "to ground answers in the actual graph instead of guessing."
    ),
)


@mcp.tool()
def frontier(limit: int = 10, track: str | None = None) -> list[dict]:
    """Get nodes (kanji/vocab/grammar) that are unlocked -- all prerequisites
    satisfied -- but not yet known. track filters to one of: kyoiku, joyo,
    jlpt, keigo, bjt."""
    return get_frontier(limit=limit, track=track)


@mcp.tool()
def node(node_id: str) -> dict | None:
    """Get full detail on one node: label, reading, meaning, tags, prereqs."""
    return get_node(node_id)


@mcp.tool()
def weak_nodes(limit: int = 10, min_reviews: int = 2) -> list[dict]:
    """Get nodes with an elevated again/hard rate -- what the learner is
    actually struggling with. Use this for 'help me with weak cards' or to
    ground role-play/tutor content in real difficulty, not guesses."""
    return get_weak_nodes(limit=limit, min_reviews=min_reviews)


@mcp.tool()
def search_node(query: str, limit: int = 10) -> list[dict]:
    """Look up nodes by label, reading, or meaning (partial match).
    Multi-word queries AND each whitespace-separated term across those fields
    (e.g. "day sun" matches meanings containing both day and sun). Empty
    query is rejected — this is search, not browse-all."""
    terms = [t for t in (query or "").split() if t]
    if not terms:
        raise ValueError("search_node query must be non-empty")
    clauses = []
    params: list = []
    for term in terms:
        like = f"%{term}%"
        clauses.append(
            "(n.label ILIKE %s OR n.reading ILIKE %s OR n.meaning ILIKE %s)"
        )
        params.extend([like, like, like])
    where = " AND ".join(clauses)
    params.append(limit)
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT n.id, n.type, n.label, n.reading, n.meaning, ls.status
            FROM nodes n
            LEFT JOIN learner_state ls ON ls.node_id = n.id
            WHERE COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
              AND ({where})
            ORDER BY n.type, n.label
            LIMIT %s
            """,
            params,
        )
        return [dict(r) for r in cur.fetchall()]


@mcp.tool()
def progress_summary() -> dict:
    """Get counts by status per track/tier -- 'how am I doing' at a glance.
    Useful for goal-setting conversations and for calibrating lesson plans
    to where the learner actually is, not where they assume they are."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT t.track, t.tier,
                   COUNT(*) FILTER (WHERE ls.status IN ('known','mastered')) AS known,
                   COUNT(*) AS total
            FROM track_tags t
            JOIN nodes n ON n.id = t.node_id
            JOIN learner_state ls ON ls.node_id = t.node_id
            WHERE COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
            GROUP BY t.track, t.tier
            ORDER BY t.track, t.tier
            """
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.execute(
            "SELECT COUNT(DISTINCT DATE(ts)) AS active_days, COUNT(*) AS total_reviews "
            "FROM reviews WHERE ts > now() - interval '30 days'"
        )
        recent = dict(cur.fetchone())
    return {"by_tier": rows, "last_30_days": recent}


@mcp.tool()
def record_review(
    node_id: str,
    outcome: str,
    channel: str = "reading",
    retrieval_mode: str = "recognition",
    module: str = "tutor",
) -> dict:
    """Log a recall attempt for a node. outcome must be one of:
    'again', 'hard', 'good', 'easy'. Use this after actually quizzing the
    learner on a specific node -- asking them to produce or recognize it --
    not for passive mentions in conversation. Returns the updated FSRS
    state (due_at etc)."""
    return log_review(node_id, outcome, channel=channel, retrieval_mode=retrieval_mode, module=module)


@mcp.tool()
def record_encounter(node_id: str, context: str | None = None) -> str:
    """Log a passive exposure to a node (seen/heard, not quizzed)."""
    log_encounter(node_id, module="tutor", context=context)
    return f"logged encounter for {node_id}"


@mcp.tool()
def resolve_immersion(text: str, context: str | None = None) -> dict:
    """Tokenize a piece of Japanese text (subtitle line, article snippet,
    conversation) and resolve tokens against the graph. Logs encounters for
    matched nodes automatically. Returns {matched, unmatched, encounter_count}
    -- unmatched terms are good candidates for propose_addition, not silently
    dropped."""
    return process_immersion_text(text, context=context, module="immersion")


@mcp.tool()
def propose_addition(kind: str, payload: dict, rationale: str) -> str:
    """Propose a graph change. Does NOT modify the graph — queues for learner
    approval via decide(). kind must be one of:
      - add_node: payload requires id, type, label; optional reading, meaning,
        meta, tags (list of {track, tier})
      - add_prereq: payload requires node_id (the dependent) and
        requires_node_id (the prerequisite); optional reason
        (component|sequence|llm_proposed). Do NOT use from/to keys.
      - reorder: accepted into the queue but not yet applicable on approve.
    Always tell the learner the proposal is queued, not applied."""
    proposal_id = propose(kind, payload, rationale)
    return f"proposal #{proposal_id} queued for review, not yet applied"


@mcp.tool()
def pending_proposals() -> list[dict]:
    """List advisor proposals awaiting the learner's approval."""
    return list_proposals(status="pending")


@mcp.tool()
def decide(proposal_id: int, approved: bool) -> str:
    """Approve or reject a pending proposal. Approving promotes it into a
    real node/prereq in the same transaction -- this is the only path a
    graph change can take. Rejecting always works, even for malformed
    payloads (e.g. add_prereq that used from/to instead of
    node_id/requires_node_id). Read the proposal back to the learner
    before approving."""
    decide_proposal(proposal_id, approved)
    return f"proposal #{proposal_id} {'approved and applied' if approved else 'rejected'}"


@mcp.tool()
def goal() -> dict:
    """Get the learner's current goal profile (focus areas, notes)."""
    return get_goal()


@mcp.tool()
def set_learner_goal(profile: dict) -> str:
    """Update the learner's goal profile. profile is a free-form dict, e.g.
    {"focus": "business-track", "notes": "prioritize BJT J3 before more N1 vocab"}."""
    set_goal(profile)
    return "goal updated"


if __name__ == "__main__":
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
