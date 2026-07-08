"""M4: immersion resolution and role-play helpers."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from core import (
    build_grounding_context,
    chat_turn,
    get_weak_nodes,
    log_production_review,
    lookup_node,
    process_immersion_text,
    tokenize,
)
from core.db import get_conn

client = TestClient(app)


def test_tokenize_japanese():
    tokens = tokenize("寿司を食べる")
    surfaces = [t["surface"] for t in tokens]
    assert "寿司" in surfaces
    assert "食べる" in surfaces


def test_lookup_known_vocab():
    # 会う is common in JLPT seed
    node = lookup_node("会う")
    assert node is not None
    assert node["type"] == "vocab"


def test_process_immersion_logs_encounters():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT label FROM nodes WHERE type='vocab' LIMIT 1")
        label = cur.fetchone()["label"]

    before = _encounter_count()
    result = process_immersion_text(
        f"今日は{label}について勉強します。",
        context="test",
        module="immersion",
    )
    assert result["encounter_count"] >= 1
    assert any(m["label"] == label for m in result["matched"])
    assert _encounter_count() == before + result["encounter_count"]


def test_process_immersion_dry_run():
    result = process_immersion_text("テスト", log_matches=False)
    assert result["encounter_count"] == 0


def test_get_weak_nodes_empty_at_baseline():
    nodes = get_weak_nodes(5, min_reviews=99)
    assert nodes == []


def test_build_grounding_context():
    ctx = build_grounding_context(3, 3)
    assert "frontier" in ctx
    assert isinstance(ctx["frontier"], list)


def test_chat_turn_stub_without_api_key():
    with patch.dict("os.environ", {}, clear=True):
        turn = chat_turn([])
    assert "messages" in turn
    assert turn["messages"][-1]["role"] == "assistant"


def test_log_production_review():
    from core import get_frontier

    card = get_frontier(1)[0]
    result = log_production_review(card["id"], "good")
    assert "due_at" in result["fsrs"]

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT retrieval_mode, module FROM reviews
            WHERE node_id = %s ORDER BY id DESC LIMIT 1
            """,
            (card["id"],),
        )
        row = cur.fetchone()
    assert row["retrieval_mode"] == "production"
    assert row["module"] == "roleplay"


def test_immersion_page():
    resp = client.get("/immersion")
    assert resp.status_code == 200
    assert "Immersion" in resp.text


def test_immersion_post():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT label FROM nodes WHERE type='vocab' LIMIT 1")
        label = cur.fetchone()["label"]
    resp = client.post("/immersion", data={"text": label, "context": "web-test"})
    assert resp.status_code == 200
    assert "Matched" in resp.text


def test_roleplay_page():
    resp = client.get("/roleplay")
    assert resp.status_code == 200
    assert "Role-play" in resp.text


def test_roleplay_start():
    resp = client.post("/roleplay/start")
    assert resp.status_code == 200
    assert "Partner" in resp.text or "assistant" in resp.text.lower() or "ANTHROPIC" in resp.text


def _encounter_count() -> int:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*)::int AS c FROM encounters")
        return cur.fetchone()["c"]
