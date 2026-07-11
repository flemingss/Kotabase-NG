"""Grammar expansion + get_node examples exposure."""
from core.graph import get_frontier, get_node
from core.db import get_conn


def test_get_node_includes_examples_for_grammar():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id FROM nodes n
            JOIN examples e ON e.node_id = n.id
            WHERE n.type = 'grammar'
            LIMIT 1
            """
        )
        row = cur.fetchone()
        assert row, "expected at least one grammar node with an example"
        node_id = row["id"]

    node = get_node(node_id)
    assert node is not None
    assert "examples" in node
    assert len(node["examples"]) >= 1
    assert node["examples"][0]["sentence_ja"]


def test_grammar_expansion_tier_counts():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT t.tier, COUNT(*) AS n
            FROM nodes n
            JOIN track_tags t ON t.node_id = n.id
            WHERE n.type = 'grammar' AND t.track = 'jlpt'
            GROUP BY t.tier
            """
        )
        counts = {r["tier"]: r["n"] for r in cur.fetchall()}
    assert counts.get("N4", 0) >= 28
    assert counts.get("N3", 0) >= 28
    assert counts.get("N2", 0) >= 28


def test_grammar_expansion_locked_at_baseline():
    """New N4+ points stay behind gates; only N5-ish grammar on frontier at zero history."""
    frontier = get_frontier(50, track="jlpt")
    grammar = [n for n in frontier if n["type"] == "grammar"]
    with get_conn() as conn, conn.cursor() as cur:
        for node in grammar:
            cur.execute(
                """
                SELECT tier FROM track_tags
                WHERE node_id = %s AND track = 'jlpt'
                """,
                (node["id"],),
            )
            tiers = {r["tier"] for r in cur.fetchall()}
            assert "N4" not in tiers and "N3" not in tiers and "N2" not in tiers, node


def test_no_duplicate_grammar_labels():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT label, COUNT(*) AS n FROM nodes
            WHERE type = 'grammar'
            GROUP BY label HAVING COUNT(*) > 1
            """
        )
        dupes = cur.fetchall()
    assert dupes == []
