"""
Pitch accent enrichment (M8). See docs/HLD.md section 15.

Enriches existing vocab nodes with pitch accent data from kanjium
(mifunetoshiro/kanjium, accents.txt -- 124,137 words, mora-position accent
patterns derived from EDRDG sources). Pure metadata: no new nodes, no new
edges, matches purely on (label, reading) against nodes already ingested
by seed/ingest.py.

Honest limitation: pitch accent is fundamentally an ear/mouth skill.
Listening and speech are out of scope for this system (see HLD section 8),
so this data is reference metadata the LLM tutor can surface in
conversation ("that word drops pitch after the second mora") -- it is not
a first-class quizzable review mechanic without an audio loop this system
deliberately doesn't have.

Run after seed/ingest.py: python3 -m seed.enrich_pitch_accent
"""
import json
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

DATA = Path(__file__).parent.parent / "data"


def load_accents() -> dict[tuple[str, str], list[int]]:
    accents: dict[tuple[str, str], list[int]] = {}
    path = DATA / "accents.txt"
    with path.open(encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 3:
                continue
            word, reading, pattern = parts
            try:
                patterns = [int(p) for p in pattern.split(",")]
            except ValueError:
                continue
            accents[(word, reading)] = patterns
    return accents


def main():
    accents = load_accents()

    conn = psycopg2.connect(**DB)
    cur = conn.cursor()
    cur.execute("SELECT id, label, reading, meta FROM nodes WHERE type IN ('vocab', 'kanji')")
    rows = cur.fetchall()

    updates = []
    for node_id, label, reading, meta in rows:
        readings = [r.strip() for r in (reading or "").split(";") if r.strip()]
        for r in readings:
            key = (label, r)
            if key in accents:
                new_meta = dict(meta or {})
                new_meta["pitch_accent"] = accents[key]
                updates.append((json.dumps(new_meta), node_id))
                break

    execute_values(
        cur,
        "UPDATE nodes SET meta = data.meta::jsonb FROM (VALUES %s) AS data(meta, id) WHERE nodes.id = data.id",
        updates,
    )
    conn.commit()
    print(f"accent entries loaded: {len(accents)}")
    print(f"nodes enriched:        {len(updates)} / {len(rows)} vocab+kanji nodes checked")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
