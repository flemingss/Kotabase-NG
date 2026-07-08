"""
Idempotent ingest: build the knowledge graph from curriculum source files.

  kanji.json   (KANJIDIC2-derived) — grade and JLPT curriculum tags per kanji
  n1..n5.csv   (JLPT vocabulary lists) — vocab nodes tagged by JLPT tier

Multi-source tagging: a kanji node carries both kyoiku/joyo and jlpt tags
(canonical entity model — no duplicate nodes). Prerequisite edges from vocab
to component kanji are derived by scanning written forms against the kanji set.
"""
import csv
import hashlib
import json
import re
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

DATA = Path(__file__).parent.parent / "data"

KANJI_RE = re.compile(r"[\u4e00-\u9fff]")


def kanji_node_id(char: str) -> str:
    return f"kanji_{ord(char):x}"


def vocab_node_id(expression: str, reading: str) -> str:
    h = hashlib.md5(f"{expression}|{reading}".encode("utf-8")).hexdigest()[:10]
    return f"vocab_{h}"


def load_kanji():
    raw = json.loads((DATA / "kanji.json").read_text(encoding="utf-8"))
    nodes, tags = [], []
    for char, info in raw.items():
        grade = info.get("grade")
        jlpt = info.get("jlpt_new")
        # Keep general-use script: kyoiku (1-6), remaining joyo (8), or anything
        # with a JLPT tier. Skip pure name-kanji (jinmeiyou) noise otherwise.
        if grade not in (1, 2, 3, 4, 5, 6, 8) and jlpt is None:
            continue
        nid = kanji_node_id(char)
        meanings = info.get("meanings") or []
        readings = (info.get("readings_on") or []) + (info.get("readings_kun") or [])
        meta = {"strokes": info.get("strokes"), "freq": info.get("freq"), "source": "kanjidic2"}
        nodes.append((nid, "kanji", char, ", ".join(readings[:4]), ", ".join(meanings[:3]), json.dumps(meta)))
        if grade in (1, 2, 3, 4, 5, 6):
            tags.append((nid, "kyoiku", f"grade_{grade}"))
        elif grade == 8:
            tags.append((nid, "joyo", "joyo_general"))
        if jlpt is not None:
            tags.append((nid, "jlpt", f"N{jlpt}"))
    return nodes, tags


def load_vocab():
    nodes, tags, kanji_chars_seen = [], [], set()
    seen_ids = set()
    for level in (1, 2, 3, 4, 5):
        path = DATA / f"n{level}.csv"
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                expr, reading, meaning = row["expression"].strip(), row["reading"].strip(), row["meaning"].strip()
                if not expr:
                    continue
                nid = vocab_node_id(expr, reading)
                if nid in seen_ids:
                    continue
                seen_ids.add(nid)
                meta = json.dumps({"source": "jlpt-word-list"})
                nodes.append((nid, "vocab", expr, reading, meaning[:200], meta))
                tags.append((nid, "jlpt", f"N{level}"))
                kanji_chars_seen.update(KANJI_RE.findall(expr))
    return nodes, tags


def derive_prereqs(vocab_nodes, known_kanji_ids):
    edges = []
    for nid, _type, expr, *_ in vocab_nodes:
        for ch in set(KANJI_RE.findall(expr)):
            kid = kanji_node_id(ch)
            if kid in known_kanji_ids:
                edges.append((nid, kid, "component"))
    return edges


# Synthetic gate nodes (HLD §3.2, M1): grade-N kanji require gate_kyoiku_(N-1),
# satisfied when ≥threshold of the gate's source_tier kanji are known/mastered.
GATE_DEFS = [
    ("gate_kyoiku_2", "kyoiku", "grade_2", "Grade 2 proficiency gate"),
    ("gate_kyoiku_3", "kyoiku", "grade_3", "Grade 3 proficiency gate"),
    ("gate_kyoiku_4", "kyoiku", "grade_4", "Grade 4 proficiency gate"),
    ("gate_kyoiku_5", "kyoiku", "grade_5", "Grade 5 proficiency gate"),
    ("gate_kyoiku_6", "kyoiku", "grade_6", "Grade 6 proficiency gate"),
    ("gate_joyo_general", "kyoiku", "grade_6", "Jōyō general proficiency gate"),
]
DEFAULT_GATE_THRESHOLD = 0.8


def build_gate_nodes():
    nodes = []
    for gate_id, track, tier, label in GATE_DEFS:
        meta = json.dumps({
            "kind": "synthetic_gate",
            "threshold": DEFAULT_GATE_THRESHOLD,
            "source_track": track,
            "source_tier": tier,
        })
        nodes.append((gate_id, "grammar", label, "", f"≥{int(DEFAULT_GATE_THRESHOLD * 100)}% of {tier} kanji known", meta))
    return nodes


def derive_sequence_prereqs(kanji_tags):
    """Grade-N (N≥3) kanji → gate_kyoiku_(N-1); jōyō general → gate_joyo_general."""
    grade_by_node = {
        node_id: int(tier.removeprefix("grade_"))
        for node_id, track, tier in kanji_tags
        if track == "kyoiku" and tier.startswith("grade_")
    }
    edges = []
    for node_id, grade in grade_by_node.items():
        if grade >= 3:
            edges.append((node_id, f"gate_kyoiku_{grade - 1}", "sequence"))
    joyo_nodes = [nid for nid, track, tier in kanji_tags if track == "joyo" and tier == "joyo_general"]
    for node_id in joyo_nodes:
        edges.append((node_id, "gate_joyo_general", "sequence"))
    return edges


def main():
    kanji_nodes, kanji_tags = load_kanji()
    vocab_nodes, vocab_tags = load_vocab()
    gate_nodes = build_gate_nodes()
    known_kanji_ids = {n[0] for n in kanji_nodes}
    component_edges = derive_prereqs(vocab_nodes, known_kanji_ids)
    sequence_edges = derive_sequence_prereqs(kanji_tags)
    prereq_edges = component_edges + sequence_edges
    all_nodes = kanji_nodes + vocab_nodes + gate_nodes

    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    execute_values(cur,
        "INSERT INTO nodes (id, type, label, reading, meaning, meta) VALUES %s ON CONFLICT DO NOTHING",
        all_nodes)

    execute_values(cur,
        "INSERT INTO track_tags (node_id, track, tier) VALUES %s ON CONFLICT DO NOTHING",
        kanji_tags + vocab_tags)

    execute_values(cur,
        "INSERT INTO prereqs (node_id, requires_node_id, reason) VALUES %s ON CONFLICT DO NOTHING",
        prereq_edges)

    execute_values(cur,
        "INSERT INTO learner_state (node_id, status) VALUES %s ON CONFLICT DO NOTHING",
        [(n[0], "unknown") for n in gate_nodes])

    conn.commit()
    print(f"kanji nodes:   {len(kanji_nodes)}")
    print(f"vocab nodes:   {len(vocab_nodes)}")
    print(f"gate nodes:    {len(gate_nodes)}")
    print(f"track tags:    {len(kanji_tags) + len(vocab_tags)}")
    print(f"component edges: {len(component_edges)}")
    print(f"sequence edges:  {len(sequence_edges)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
