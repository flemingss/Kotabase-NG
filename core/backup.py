"""
Learner progress backup (local-file DR).

Exports/imports progress overlay only — not the knowledge graph.
Approved graph mutations (nodes/prereqs) are not included; restore onto the
current seeded graph. Rows whose node_id is missing from the current graph
are skipped with a warning count (seed/ingest drift). See docs/DEPLOY.md.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from psycopg2.extras import Json

from .db import get_conn

FORMAT_ID = "kotobase-progress-v1"


def _jsonable(row: dict) -> dict:
    out = {}
    for key, value in row.items():
        if hasattr(value, "isoformat"):
            out[key] = value.isoformat()
        else:
            out[key] = value
    return out


def _alembic_version(cur) -> str | None:
    cur.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'alembic_version'
        ) AS present
        """
    )
    if not cur.fetchone()["present"]:
        return None
    cur.execute("SELECT version_num FROM alembic_version LIMIT 1")
    row = cur.fetchone()
    return row["version_num"] if row else None


def _existing_node_ids(cur, node_ids: set[str]) -> set[str]:
    if not node_ids:
        return set()
    cur.execute("SELECT id FROM nodes WHERE id = ANY(%s)", (list(node_ids),))
    return {r["id"] for r in cur.fetchall()}


def export_progress() -> dict[str, Any]:
    """Snapshot learner progress tables into a portable dict."""
    with get_conn() as conn, conn.cursor() as cur:
        version = _alembic_version(cur)
        cur.execute(
            "SELECT node_id, status, fsrs, last_touched FROM learner_state ORDER BY node_id"
        )
        learner_state = [_jsonable(dict(r)) for r in cur.fetchall()]
        cur.execute(
            """
            SELECT node_id, ts, outcome, channel, retrieval_mode, rt_ms, module
            FROM reviews ORDER BY id
            """
        )
        reviews = [_jsonable(dict(r)) for r in cur.fetchall()]
        cur.execute(
            "SELECT node_id, ts, module, context FROM encounters ORDER BY id"
        )
        encounters = [_jsonable(dict(r)) for r in cur.fetchall()]
        cur.execute("SELECT id, profile, updated_at FROM goal WHERE id = 1")
        goal_row = cur.fetchone()
        goal = _jsonable(dict(goal_row)) if goal_row else {"id": 1, "profile": {}}
        cur.execute(
            """
            SELECT id, kind, payload, rationale, status, created_at, decided_at
            FROM advisor_proposals ORDER BY id
            """
        )
        proposals = [_jsonable(dict(r)) for r in cur.fetchall()]

    return {
        "format": FORMAT_ID,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "alembic_version": version,
        "learner_state": learner_state,
        "reviews": reviews,
        "encounters": encounters,
        "goal": goal,
        "advisor_proposals": proposals,
    }


def import_progress(data: dict[str, Any], *, replace: bool = True) -> dict[str, Any]:
    """
    Restore a progress snapshot. replace=True clears reviews/encounters/proposals
    and resets learner_state before applying the file (default DR path).

    Rows referencing node_ids absent from the current graph are skipped
    (seed/ingest drift); counts include applied + skipped.
    """
    if not replace:
        raise ValueError("merge import is not supported; use replace=True")
    if not isinstance(data, dict) or data.get("format") != FORMAT_ID:
        raise ValueError(f"unsupported backup format (expected {FORMAT_ID})")

    learner_state = data.get("learner_state") or []
    reviews = data.get("reviews") or []
    encounters = data.get("encounters") or []
    goal = data.get("goal") or {"profile": {}}
    proposals = data.get("advisor_proposals") or []

    referenced = {
        row["node_id"]
        for row in (*learner_state, *reviews, *encounters)
        if row.get("node_id")
    }

    applied = {"learner_state": 0, "reviews": 0, "encounters": 0, "advisor_proposals": 0}
    skipped: list[str] = []

    with get_conn() as conn, conn.cursor() as cur:
        known = _existing_node_ids(cur, referenced)
        missing = sorted(referenced - known)
        skipped = missing

        cur.execute("DELETE FROM reviews")
        cur.execute("DELETE FROM encounters")
        cur.execute("DELETE FROM advisor_proposals")
        cur.execute(
            "UPDATE learner_state SET status = 'unknown', fsrs = NULL, last_touched = NULL"
        )

        for row in learner_state:
            node_id = row.get("node_id")
            if node_id not in known:
                continue
            cur.execute(
                """
                UPDATE learner_state
                SET status = %s, fsrs = %s, last_touched = %s
                WHERE node_id = %s
                """,
                (
                    row.get("status", "unknown"),
                    Json(row["fsrs"]) if row.get("fsrs") is not None else None,
                    row.get("last_touched"),
                    node_id,
                ),
            )
            if cur.rowcount:
                applied["learner_state"] += 1

        for row in reviews:
            node_id = row.get("node_id")
            if node_id not in known:
                continue
            cur.execute(
                """
                INSERT INTO reviews
                    (node_id, ts, outcome, channel, retrieval_mode, rt_ms, module)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    node_id,
                    row.get("ts"),
                    row["outcome"],
                    row.get("channel", "reading"),
                    row.get("retrieval_mode", "recognition"),
                    row.get("rt_ms"),
                    row.get("module", "srs"),
                ),
            )
            applied["reviews"] += 1

        for row in encounters:
            node_id = row.get("node_id")
            if node_id not in known:
                continue
            cur.execute(
                """
                INSERT INTO encounters (node_id, ts, module, context)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    node_id,
                    row.get("ts"),
                    row.get("module", "immersion"),
                    row.get("context"),
                ),
            )
            applied["encounters"] += 1

        profile = goal.get("profile") if isinstance(goal, dict) else {}
        cur.execute(
            """
            INSERT INTO goal (id, profile, updated_at)
            VALUES (1, %s, COALESCE(%s::timestamptz, now()))
            ON CONFLICT (id) DO UPDATE
            SET profile = EXCLUDED.profile, updated_at = EXCLUDED.updated_at
            """,
            (Json(profile or {}), goal.get("updated_at") if isinstance(goal, dict) else None),
        )

        for row in proposals:
            cur.execute(
                """
                INSERT INTO advisor_proposals
                    (id, kind, payload, rationale, status, created_at, decided_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    row["id"],
                    row["kind"],
                    Json(row.get("payload") or {}),
                    row.get("rationale") or "",
                    row.get("status", "pending"),
                    row.get("created_at"),
                    row.get("decided_at"),
                ),
            )
            applied["advisor_proposals"] += 1
        if proposals:
            cur.execute(
                """
                SELECT setval(
                    pg_get_serial_sequence('advisor_proposals', 'id'),
                    COALESCE((SELECT MAX(id) FROM advisor_proposals), 1)
                )
                """
            )

        conn.commit()

    return {
        **applied,
        "skipped_node_ids": skipped,
        "skipped_count": len(skipped),
    }
