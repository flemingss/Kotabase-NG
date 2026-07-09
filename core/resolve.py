"""
Immersion token resolution. See docs/HLD.md section 7.

Tokenizes Japanese text (SudachiPy), resolves against graph nodes, logs encounters.
Unresolved tokens are returned for advisor input — not stored as domain entities.
"""
from __future__ import annotations

from sudachipy import Dictionary, SplitMode

from .db import get_conn
from .reviews import log_encounter

_TOKENIZER = Dictionary().create()
_CONTENT_POS = frozenset({"名詞", "動詞", "形容詞", "副詞", "形状詞", "代名詞"})


def katakana_to_hiragana(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def tokenize(text: str) -> list[dict]:
    """Return content tokens: surface, reading (hiragana), pos."""
    tokens = []
    for morpheme in _TOKENIZER.tokenize(text, SplitMode.C):
        pos = morpheme.part_of_speech()[0]
        if pos not in _CONTENT_POS:
            continue
        surface = morpheme.surface()
        if not surface or surface.isspace():
            continue
        reading = katakana_to_hiragana(morpheme.reading_form())
        tokens.append({"surface": surface, "reading": reading, "pos": pos})
    return tokens


def lookup_node(surface: str, reading: str | None = None) -> dict | None:
    """Resolve a token to a vocab or kanji node."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, type, label, reading, meaning
            FROM nodes
            WHERE type = 'vocab' AND label = %s
            ORDER BY CASE WHEN reading = %s THEN 0 ELSE 1 END
            LIMIT 1
            """,
            (surface, reading or ""),
        )
        row = cur.fetchone()
        if row:
            return dict(row)

        if len(surface) == 1 and "\u4e00" <= surface <= "\u9fff":
            cur.execute(
                """
                SELECT id, type, label, reading, meaning
                FROM nodes WHERE type = 'kanji' AND label = %s LIMIT 1
                """,
                (surface,),
            )
            row = cur.fetchone()
            if row:
                return dict(row)

        if reading:
            cur.execute(
                """
                SELECT id, type, label, reading, meaning
                FROM nodes
                WHERE type = 'vocab' AND reading = %s
                LIMIT 1
                """,
                (reading,),
            )
            row = cur.fetchone()
            if row:
                return dict(row)
    return None


def process_immersion_text(
    text: str,
    *,
    context: str | None = None,
    module: str = "immersion",
    log_matches: bool = True,
) -> dict:
    """
    Tokenize text, resolve nodes, optionally log_encounter for matches.
    Returns {matched: [...], unmatched: [...], encounter_count: int}.
    """
    matched: list[dict] = []
    unmatched: list[str] = []
    seen_nodes: set[str] = set()
    seen_unmatched: set[str] = set()

    for tok in tokenize(text):
        surface = tok["surface"]
        node = lookup_node(surface, tok["reading"])
        if node:
            if node["id"] not in seen_nodes:
                seen_nodes.add(node["id"])
                entry = {**node, "surface": surface}
                matched.append(entry)
                if log_matches:
                    log_encounter(node["id"], module, context)
        elif surface not in seen_unmatched:
            seen_unmatched.add(surface)
            unmatched.append(surface)

    return {
        "matched": matched,
        "unmatched": unmatched,
        "encounter_count": len(matched) if log_matches else 0,
    }
