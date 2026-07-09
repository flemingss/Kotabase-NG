"""
Domain API — graph queries. See docs/HLD.md section 4 and docs/GLOSSARY.md.

get_frontier returns unlockable nodes: unknown nodes with satisfied prerequisites.
- component edges: strict AND (all requires known/mastered)
- sequence edges to gate nodes: threshold on source_tier kanji (meta.threshold, default 0.8)
- sequence edges to non-gate nodes: strict (requires known/mastered)
"""
from .db import get_conn

# Shared prerequisite-satisfaction checks (frontier / browse access).
_UNMET_COMPONENT = """
    SELECT 1 FROM prereqs p
    JOIN learner_state ps ON ps.node_id = p.requires_node_id
    WHERE p.node_id = n.id
      AND p.reason = 'component'
      AND ps.status NOT IN ('known', 'mastered')
"""
_UNMET_SEQUENCE_GATE = """
    SELECT 1 FROM prereqs p
    JOIN nodes gn ON gn.id = p.requires_node_id
    WHERE p.node_id = n.id
      AND p.reason = 'sequence'
      AND gn.meta->>'kind' = 'synthetic_gate'
      AND (
        SELECT COUNT(*) FILTER (WHERE gls.status IN ('known', 'mastered'))::float
               / NULLIF(COUNT(*), 0)
        FROM track_tags tt
        JOIN learner_state gls ON gls.node_id = tt.node_id
        WHERE tt.track = gn.meta->>'source_track'
          AND tt.tier = gn.meta->>'source_tier'
      ) < COALESCE((gn.meta->>'threshold')::float, 0.8)
"""
_UNMET_SEQUENCE_STRICT = """
    SELECT 1 FROM prereqs p
    JOIN nodes gn ON gn.id = p.requires_node_id
    JOIN learner_state ps ON ps.node_id = p.requires_node_id
    WHERE p.node_id = n.id
      AND p.reason = 'sequence'
      AND COALESCE(gn.meta->>'kind', '') <> 'synthetic_gate'
      AND ps.status NOT IN ('known', 'mastered')
"""
_PREREQS_SATISFIED = f"""
    NOT EXISTS ({_UNMET_COMPONENT})
    AND NOT EXISTS ({_UNMET_SEQUENCE_GATE})
    AND NOT EXISTS ({_UNMET_SEQUENCE_STRICT})
"""


def get_node(node_id: str) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM nodes WHERE id = %s", (node_id,))
        node = cur.fetchone()
        if not node:
            return None
        cur.execute("SELECT track, tier FROM track_tags WHERE node_id = %s", (node_id,))
        node["tags"] = cur.fetchall()
        cur.execute(
            "SELECT requires_node_id, reason FROM prereqs WHERE node_id = %s", (node_id,)
        )
        node["prereqs"] = cur.fetchall()
        return dict(node)


def get_frontier(limit: int = 20, track: str | None = None) -> list[dict]:
    """
    Unlockable nodes: status 'unknown' with all prerequisites satisfied.
    Synthetic gate nodes are excluded from results.

    Ordering is a deliberate crawl-walk-run pass, not alphabetical: kanji
    and vocab surface before grammar and collocations (foundational units
    before things built from them), and kanji secondarily orders by real
    frequency rank (meta.freq, from KANJIDIC2) where available, so common
    characters surface before rare ones within the same tier. This was a
    real bug, not a style choice -- the previous `ORDER BY n.type, n.label`
    sorted 'collocation' before 'grammar' before 'kanji' alphabetically,
    so a brand-new user's very first frontier call returned business
    collocations ahead of any kanji. Confirmed and fixed after watching
    a live GUI test surface it.
    """
    query = f"""
        SELECT n.id, n.type, n.label, n.reading, n.meaning
        FROM nodes n
        JOIN learner_state ls ON ls.node_id = n.id AND ls.status = 'unknown'
        WHERE COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
          AND {_PREREQS_SATISFIED}
    """
    params: list = []
    if track:
        query += """
            AND EXISTS (
                SELECT 1 FROM track_tags t WHERE t.node_id = n.id AND t.track = %s
            )
        """
        params.append(track)
    query += """
        ORDER BY
          CASE n.type
            WHEN 'kanji' THEN 0
            WHEN 'vocab' THEN 1
            WHEN 'grammar' THEN 2
            WHEN 'collocation' THEN 3
            ELSE 4
          END,
          COALESCE((n.meta->>'freq')::int, 99999),
          n.label
        LIMIT %s
    """
    params.append(limit)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(query, params)
        return [dict(r) for r in cur.fetchall()]


def get_due(limit: int = 20) -> list[dict]:
    """
    Nodes with fsrs.due_at <= now(), ordered by most overdue first.
    Excludes mastered and suspended items.
    """
    query = """
        SELECT n.id, n.type, n.label, n.reading, n.meaning, ls.fsrs, ls.status
        FROM nodes n
        JOIN learner_state ls ON ls.node_id = n.id
        WHERE ls.fsrs IS NOT NULL
          AND (ls.fsrs->>'due_at')::timestamptz <= now()
          AND ls.status NOT IN ('mastered', 'suspended')
        ORDER BY (ls.fsrs->>'due_at')::timestamptz ASC
        LIMIT %s
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(query, (limit,))
        return [dict(r) for r in cur.fetchall()]


def browse_nodes(
    track: str = "kyoiku",
    tier: str | None = None,
    limit: int = 120,
    offset: int = 0,
) -> list[dict]:
    """
    Nodes with access classification for the frontier browser (M3).
    access: mastered | learning | unlockable | locked
    """
    query = f"""
        SELECT n.id, n.type, n.label, n.reading, n.meaning, ls.status,
          CASE
            WHEN ls.status IN ('known', 'mastered') THEN 'mastered'
            WHEN ls.status IN ('learning', 'active') THEN 'learning'
            WHEN ls.status = 'unknown' AND ({_PREREQS_SATISFIED}) THEN 'unlockable'
            ELSE 'locked'
          END AS access
        FROM nodes n
        JOIN learner_state ls ON ls.node_id = n.id
        JOIN track_tags t ON t.node_id = n.id AND t.track = %s
        WHERE COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
          AND (%s::text IS NULL OR t.tier = %s)
        ORDER BY n.label
        LIMIT %s OFFSET %s
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(query, (track, tier, tier, limit, offset))
        return [dict(r) for r in cur.fetchall()]


def browse_summary(track: str = "kyoiku", tier: str | None = None) -> dict[str, int]:
    """Count nodes by access class for a curriculum filter."""
    query = f"""
        SELECT
          CASE
            WHEN ls.status IN ('known', 'mastered') THEN 'mastered'
            WHEN ls.status IN ('learning', 'active') THEN 'learning'
            WHEN ls.status = 'unknown' AND ({_PREREQS_SATISFIED}) THEN 'unlockable'
            ELSE 'locked'
          END AS access,
          COUNT(*)::int AS count
        FROM nodes n
        JOIN learner_state ls ON ls.node_id = n.id
        JOIN track_tags t ON t.node_id = n.id AND t.track = %s
        WHERE COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
          AND (%s::text IS NULL OR t.tier = %s)
        GROUP BY 1
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(query, (track, tier, tier))
        rows = cur.fetchall()
    summary = {"mastered": 0, "learning": 0, "unlockable": 0, "locked": 0}
    for row in rows:
        summary[row["access"]] = row["count"]
    return summary


def get_weak_nodes(limit: int = 10, min_reviews: int = 2) -> list[dict]:
    """
    Nodes with elevated again/hard rate — role-play and advisor grounding (M4).
    """
    query = """
        SELECT n.id, n.type, n.label, n.reading, n.meaning,
          COUNT(*) FILTER (WHERE r.outcome IN ('again', 'hard'))::float
            / NULLIF(COUNT(*), 0) AS lapse_rate,
          COUNT(*)::int AS review_count
        FROM nodes n
        JOIN reviews r ON r.node_id = n.id
        GROUP BY n.id, n.type, n.label, n.reading, n.meaning
        HAVING COUNT(*) >= %s
        ORDER BY lapse_rate DESC, review_count DESC
        LIMIT %s
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(query, (min_reviews, limit))
        return [dict(r) for r in cur.fetchall()]
