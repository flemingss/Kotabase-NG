"""
Business/keigo layer — the top of the journey, above jōyō completion.

Provenance is different from seed/ingest.py and worth being explicit about:
kanji.json and the JLPT CSVs are real, sourced, third-party datasets. There is
no equivalent dataset here. The BJT (Business Japanese Proficiency Test) is
explicitly a communicative-competence test, not a vocabulary/grammar
checklist — it has no official word list to ingest, the way JLPT effectively
does. This module is hand-curated content, organized under BJT's real
six-tier CAN-DO structure (J5 -> J1+) and Bunka-cho's real five-category
keigo classification (2007, "keigo no shishin"), not derived from a scraped
official list. Treat counts here as a reasonable starting set, not a
complete curriculum the way the kanji/JLPT layer is.

Gating: everything here requires jōyō substantially known (gate_business_entry,
reusing the exact gate-node mechanism from seed/ingest.py -- no new query
logic needed, see core/graph.py). BJT tiers gate on each other the same way
kyoiku grades do. A handful of keigo forms also get real 'component' prereqs
on their plain-form base verb, where that verb already exists in the vocab
set from JLPT ingestion (e.g. 申し上げる requires 言う) -- these are the two
real edge types this whole graph uses, applied consistently here too.

Run after seed/ingest.py: python3 -m seed.ingest_business
"""
import hashlib
import json

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

GATE_THRESHOLD = 0.8

# M0 proof-of-concept keigo nodes superseded by the Bunka-cho hand-curated set.
LEGACY_KEIGO_IDS = (
    "gram_sonkeigo_irassharu",
    "gram_bikago_o_gohan",
    "gram_teineigo_desu_masu",
    "gram_kenjougo_moushiageru",
    "gram_kenjougo2_itasu",
)


def biz_id(label: str, reading: str) -> str:
    h = hashlib.md5(f"{label}|{reading}".encode("utf-8")).hexdigest()[:10]
    return f"biz_{h}"


# ---------------------------------------------------------------------------
# Keigo: Bunka-cho's 2007 five-category classification (keigo no shishin).
# (label, reading, meaning, category, [plain-form labels this requires])
# ---------------------------------------------------------------------------
KEIGO = [
    # Sonkeigo -- respectful, elevates the other person's action
    ("いらっしゃる", "いらっしゃる", "respectful: to go / come / be", "sonkeigo", ["行く", "来る"]),
    ("おっしゃる", "おっしゃる", "respectful: to say", "sonkeigo", ["言う"]),
    ("なさる", "なさる", "respectful: to do", "sonkeigo", ["する"]),
    ("ご覧になる", "ごらんになる", "respectful: to see / look at", "sonkeigo", ["見る"]),
    ("召し上がる", "めしあがる", "respectful: to eat / drink", "sonkeigo", ["食べる"]),
    ("くださる", "くださる", "respectful: to give (to the speaker)", "sonkeigo", []),
    # Kenjougo I -- humble, lowers the speaker's action toward the referent
    ("伺う", "うかがう", "humble: to visit / ask / hear", "kenjougo_1", ["行く", "聞く"]),
    ("申し上げる", "もうしあげる", "humble: to say", "kenjougo_1", ["言う"]),
    ("差し上げる", "さしあげる", "humble: to give", "kenjougo_1", []),
    ("拝見する", "はいけんする", "humble: to see / look at", "kenjougo_1", ["見る"]),
    ("お目にかかる", "おめにかかる", "humble: to meet", "kenjougo_1", ["会う"]),
    ("いただく", "いただく", "humble: to receive / eat / drink", "kenjougo_1", ["食べる"]),
    # Kenjougo II / teichougo -- humble-neutral, no specific target elevated
    ("参る", "まいる", "humble-neutral: to go / come", "kenjougo_2", ["行く", "来る"]),
    ("申す", "もうす", "humble-neutral: to say", "kenjougo_2", ["言う"]),
    ("いたす", "いたす", "humble-neutral: to do", "kenjougo_2", ["する"]),
    ("おる", "おる", "humble-neutral: to be / exist", "kenjougo_2", []),
    ("存じる", "ぞんじる", "humble-neutral: to know / think", "kenjougo_2", ["知る"]),
    # Teineigo -- polite baseline
    ("でございます", "でございます", "formal polite copula", "teineigo", []),
    ("ございます", "ございます", "formal polite 'aru'", "teineigo", []),
    # Bikago -- beautification prefix (pattern, not a single word)
    ("お+noun", "お", "beautification prefix, native-reading nouns", "bikago", []),
    ("ご+noun", "ご", "beautification prefix, Sino-Japanese nouns", "bikago", []),
]

# ---------------------------------------------------------------------------
# BJT business vocabulary/phrases, organized by the real six CAN-DO tiers.
# (label, reading, meaning)
# ---------------------------------------------------------------------------
BJT_TIERS = {
    "J5": [  # greetings, minimal business context
        ("お世話になっております", "おせわになっております", "standard business email opener"),
        ("よろしくお願いいたします", "よろしくおねがいいたします", "polite closing: please treat me favorably"),
        ("初めまして", "はじめまして", "nice to meet you (formal first meeting)"),
        ("名刺", "めいし", "business card"),
        ("会社", "かいしゃ", "company"),
        ("部署", "ぶしょ", "department"),
    ],
    "J4": [  # minimal independent office communication
        ("出張", "しゅっちょう", "business trip"),
        ("会議", "かいぎ", "meeting"),
        ("資料", "しりょう", "materials / documents"),
        ("締め切り", "しめきり", "deadline"),
        ("担当者", "たんとうしゃ", "person in charge"),
        ("恐れ入ります", "おそれいります", "polite: sorry to trouble you / excuse me"),
    ],
    "J3": [  # simple emails, short unsupported meetings
        ("ご確認ください", "ごかくにんください", "please confirm"),
        ("添付", "てんぷ", "attachment"),
        ("承知いたしました", "しょうちいたしました", "understood (humble, business register)"),
        ("打ち合わせ", "うちあわせ", "business meeting / discussion"),
        ("見積もり", "みつもり", "quotation / estimate"),
        ("納期", "のうき", "delivery deadline"),
    ],
    "J2": [  # independent tasks: reports, client discussions
        ("報告書", "ほうこくしょ", "report"),
        ("ご検討いただけますでしょうか", "ごけんとういただけますでしょうか", "very polite: could you please consider"),
        ("交渉", "こうしょう", "negotiation"),
        ("契約書", "けいやくしょ", "contract"),
        ("進捗状況", "しんちょくじょうきょう", "progress status"),
        ("提案書", "ていあんしょ", "proposal document"),
    ],
    "J1": [  # negotiation, presentations, leading discussions
        ("折衝", "せっしょう", "negotiation / coordination (formal)"),
        ("ご意向", "ごいこう", "your intention (honorific)"),
        ("御社", "おんしゃ", "your company (spoken, formal)"),
        ("弊社", "へいしゃ", "our company (humble)"),
        ("善処いたします", "ぜんしょいたします", "diplomatic: I will handle it appropriately"),
        ("稟議書", "りんぎしょ", "internal approval document (ringi)"),
    ],
    "J1+": [  # strategic, cross-cultural mastery
        ("経営戦略", "けいえいせんりゃく", "management strategy"),
        ("収益性", "しゅうえきせい", "profitability"),
        ("意思決定", "いしけってい", "decision-making"),
        ("根回し", "ねまわし", "behind-the-scenes consensus building"),
        ("経営陣", "けいえいじん", "management / executives"),
    ],
}

BJT_TIER_ORDER = ["J5", "J4", "J3", "J2", "J1", "J1+"]

GATE_DEFS = [
    ("gate_business_entry", "joyo", "joyo_general", "Business-track entry gate (jōyō substantially known)"),
    ("gate_bjt_j4", "bjt", "J5", "BJT J4 gate"),
    ("gate_bjt_j3", "bjt", "J4", "BJT J3 gate"),
    ("gate_bjt_j2", "bjt", "J3", "BJT J2 gate"),
    ("gate_bjt_j1", "bjt", "J2", "BJT J1 gate"),
    ("gate_bjt_j1plus", "bjt", "J1", "BJT J1+ gate"),
]

# tier -> gate that must be satisfied before this tier is reachable
TIER_ENTRY_GATE = {
    "J5": "gate_business_entry",
    "J4": "gate_bjt_j4",
    "J3": "gate_bjt_j3",
    "J2": "gate_bjt_j2",
    "J1": "gate_bjt_j1",
    "J1+": "gate_bjt_j1plus",
}


def remove_legacy_keigo(cur) -> int:
    """Drop M0 proof-of-concept keigo nodes superseded by the hand-curated set."""
    cur.execute(
        """
        DELETE FROM prereqs
        WHERE node_id = ANY(%s) OR requires_node_id = ANY(%s)
        """,
        (list(LEGACY_KEIGO_IDS), list(LEGACY_KEIGO_IDS)),
    )
    cur.execute("DELETE FROM track_tags WHERE node_id = ANY(%s)", (list(LEGACY_KEIGO_IDS),))
    cur.execute("DELETE FROM reviews WHERE node_id = ANY(%s)", (list(LEGACY_KEIGO_IDS),))
    cur.execute("DELETE FROM encounters WHERE node_id = ANY(%s)", (list(LEGACY_KEIGO_IDS),))
    cur.execute("DELETE FROM learner_state WHERE node_id = ANY(%s)", (list(LEGACY_KEIGO_IDS),))
    cur.execute(
        "DELETE FROM nodes WHERE id = ANY(%s) AND type = 'grammar'",
        (list(LEGACY_KEIGO_IDS),),
    )
    return cur.rowcount


def build_gate_nodes():
    nodes = []
    for gate_id, track, tier, label in GATE_DEFS:
        meta = json.dumps({
            "kind": "synthetic_gate",
            "threshold": GATE_THRESHOLD,
            "source_track": track,
            "source_tier": tier,
        })
        nodes.append((gate_id, "grammar", label, "", f"≥{int(GATE_THRESHOLD * 100)}% of {track}:{tier} known", meta))
    return nodes


def build_keigo(vocab_label_to_id: dict[str, str]):
    nodes, tags, component_edges, sequence_edges = [], [], [], []
    for label, reading, meaning, category, requires in KEIGO:
        nid = f"gram_{category}_{hashlib.md5(label.encode()).hexdigest()[:8]}"
        meta = json.dumps({"source": "bunkacho_keigo_no_shishin_hand_curated"})
        nodes.append((nid, "grammar", label, reading, meaning, meta))
        tags.append((nid, "keigo", category))
        sequence_edges.append((nid, "gate_business_entry", "sequence"))
        for base in requires:
            base_id = vocab_label_to_id.get(base)
            if base_id:
                component_edges.append((nid, base_id, "component"))
    return nodes, tags, component_edges, sequence_edges


def build_bjt():
    nodes, tags, sequence_edges = [], [], []
    for tier in BJT_TIER_ORDER:
        gate_id = TIER_ENTRY_GATE[tier]
        for label, reading, meaning in BJT_TIERS[tier]:
            nid = biz_id(label, reading)
            meta = json.dumps({"source": "bjt_can_do_hand_curated"})
            nodes.append((nid, "vocab", label, reading, meaning, meta))
            tags.append((nid, "bjt", tier))
            sequence_edges.append((nid, gate_id, "sequence"))
    return nodes, tags, sequence_edges


def main():
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    removed = remove_legacy_keigo(cur)

    cur.execute("SELECT label, id FROM nodes WHERE type = 'vocab'")
    vocab_label_to_id = {label: nid for label, nid in cur.fetchall()}

    gate_nodes = build_gate_nodes()
    keigo_nodes, keigo_tags, keigo_component_edges, keigo_sequence_edges = build_keigo(vocab_label_to_id)
    bjt_nodes, bjt_tags, bjt_sequence_edges = build_bjt()

    all_nodes = gate_nodes + keigo_nodes + bjt_nodes
    all_tags = keigo_tags + bjt_tags
    all_prereqs = keigo_component_edges + keigo_sequence_edges + bjt_sequence_edges

    execute_values(cur, "INSERT INTO nodes (id, type, label, reading, meaning, meta) VALUES %s ON CONFLICT DO NOTHING", all_nodes)
    execute_values(cur, "INSERT INTO track_tags (node_id, track, tier) VALUES %s ON CONFLICT DO NOTHING", all_tags)
    execute_values(cur, "INSERT INTO prereqs (node_id, requires_node_id, reason) VALUES %s ON CONFLICT DO NOTHING", all_prereqs)
    execute_values(cur, "INSERT INTO learner_state (node_id, status) VALUES %s ON CONFLICT DO NOTHING",
                    [(n[0], "unknown") for n in all_nodes])

    conn.commit()
    print(f"legacy keigo removed: {removed}")
    print(f"gate nodes:       {len(gate_nodes)}")
    print(f"keigo nodes:      {len(keigo_nodes)}  ({len(keigo_component_edges)} component edges to base verbs)")
    print(f"bjt nodes:        {len(bjt_nodes)}  across {len(BJT_TIER_ORDER)} tiers")
    print(f"sequence edges:   {len(keigo_sequence_edges) + len(bjt_sequence_edges)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
