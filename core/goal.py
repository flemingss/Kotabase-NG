"""
Goal profile settings. See docs/HLD.md section 3.3 and section 4.
"""
import json

from .db import get_conn


def get_goal() -> dict:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT profile, updated_at FROM goal WHERE id = 1")
        row = cur.fetchone()
        if not row:
            return {}
        profile = row["profile"]
        if isinstance(profile, str):
            profile = json.loads(profile)
        return {"profile": profile, "updated_at": row["updated_at"]}


def set_goal(profile: dict) -> None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO goal (id, profile, updated_at)
            VALUES (1, %s, now())
            ON CONFLICT (id) DO UPDATE SET profile = EXCLUDED.profile, updated_at = now()
            """,
            (json.dumps(profile),),
        )
        conn.commit()
