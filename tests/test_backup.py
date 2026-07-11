"""Local-file progress backup (export / replace-import)."""
import json

from fastapi.testclient import TestClient

from app.main import app
from core.backup import FORMAT_ID, export_progress, import_progress
from core.db import get_conn
from core.goal import get_goal, set_goal
from core.reviews import log_encounter, log_review

client = TestClient(app)


def _sample_unknown_node() -> str:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN learner_state ls ON ls.node_id = n.id
            WHERE ls.status = 'unknown'
              AND COALESCE(n.meta->>'kind', '') <> 'synthetic_gate'
            LIMIT 1
            """
        )
        row = cur.fetchone()
        assert row
        return row["id"]


def test_export_import_roundtrip_preserves_progress():
    node_id = _sample_unknown_node()
    set_goal({"focus": "backup-test", "notes": "roundtrip"})
    log_review(node_id, "good", module="srs")
    log_encounter(node_id, module="immersion", context="backup-test")

    snapshot = export_progress()
    assert snapshot["format"] == FORMAT_ID
    assert any(r["node_id"] == node_id for r in snapshot["learner_state"] if r["status"] != "unknown")
    assert any(r["node_id"] == node_id for r in snapshot["reviews"])
    assert any(e["node_id"] == node_id for e in snapshot["encounters"])
    assert snapshot["goal"]["profile"]["focus"] == "backup-test"

    # Wipe progress, then restore from snapshot
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE learner_state SET status = 'unknown', fsrs = NULL, last_touched = NULL")
        cur.execute("DELETE FROM reviews")
        cur.execute("DELETE FROM encounters")
        cur.execute("UPDATE goal SET profile = '{}'::jsonb WHERE id = 1")
        conn.commit()

    counts = import_progress(snapshot)
    assert counts["reviews"] >= 1
    assert counts["encounters"] >= 1

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT status, fsrs FROM learner_state WHERE node_id = %s", (node_id,))
        row = cur.fetchone()
        assert row["status"] != "unknown"
        assert row["fsrs"] is not None
        cur.execute("SELECT COUNT(*) AS n FROM reviews WHERE node_id = %s", (node_id,))
        assert cur.fetchone()["n"] >= 1
        cur.execute("SELECT COUNT(*) AS n FROM encounters WHERE node_id = %s", (node_id,))
        assert cur.fetchone()["n"] >= 1

    assert get_goal()["profile"]["focus"] == "backup-test"


def test_import_skips_missing_node_ids():
    snapshot = export_progress()
    snapshot["reviews"] = list(snapshot["reviews"]) + [
        {
            "node_id": "vocab_missing_backup_xyz",
            "ts": "2026-01-01T00:00:00+00:00",
            "outcome": "good",
            "channel": "reading",
            "retrieval_mode": "recognition",
            "rt_ms": None,
            "module": "srs",
        }
    ]
    snapshot["learner_state"] = list(snapshot["learner_state"]) + [
        {
            "node_id": "vocab_missing_backup_xyz",
            "status": "known",
            "fsrs": None,
            "last_touched": None,
        }
    ]
    counts = import_progress(snapshot)
    assert "vocab_missing_backup_xyz" in counts["skipped_node_ids"]
    assert counts["skipped_count"] >= 1


def test_import_rejects_unknown_format():
    try:
        import_progress({"format": "nope"})
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "unsupported backup format" in str(exc)


def test_backup_download_and_restore_endpoints():
    node_id = _sample_unknown_node()
    log_review(node_id, "hard", module="srs")

    resp = client.get("/backup/export")
    assert resp.status_code == 200
    assert "attachment" in resp.headers.get("content-disposition", "")
    payload = resp.json()
    assert payload["format"] == FORMAT_ID

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE learner_state SET status = 'unknown', fsrs = NULL WHERE node_id = %s", (node_id,))
        cur.execute("DELETE FROM reviews WHERE node_id = %s", (node_id,))
        conn.commit()

    restore = client.post(
        "/backup/import",
        files={"file": ("progress.json", json.dumps(payload), "application/json")},
        data={"confirm": "replace"},
    )
    assert restore.status_code == 200
    assert "Restored" in restore.text

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT status FROM learner_state WHERE node_id = %s", (node_id,))
        assert cur.fetchone()["status"] != "unknown"
