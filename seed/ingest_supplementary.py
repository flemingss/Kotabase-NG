"""
Supplementary vocab (M8): counters, formal numbers/dates/money, business
email conventions. See docs/HLD.md section 15.

Three small, bounded, hand-curated sets, deliberately not treated as one
undifferentiated pile because they gate differently:

- Counters (josuushi) are basic general Japanese, not business-specific --
  tagged jlpt:N5 like any other N5 vocab, no special gate. Sound-change
  irregularities (一本/ippon, 三本/sanbon) noted in meta for the tutor to
  surface, not modeled as separate nodes.
- Formal numbers/dates (fiscal quarters, era-name dates) and email
  conventions (seasonal greetings) are business-context specific --
  tagged bjt:J3, gated on gate_bjt_j3 like the rest of that tier.

Run after seed/ingest_business.py: python3 -m seed.ingest_supplementary
"""
import hashlib
import json

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

# (label, reading, meaning, note)
COUNTERS = [
    ("〜個", "こ", "counter: small objects (general)", "regular readings"),
    ("〜本", "ほん", "counter: long thin objects", "sound changes: 一本 ippon, 三本 sanbon, 六本 roppon, 八本 happon, 十本 juppon"),
    ("〜枚", "まい", "counter: flat thin objects (paper, tickets)", "regular readings"),
    ("〜匹", "ひき", "counter: small animals", "sound changes: 一匹 ippiki, 三匹 sanbiki, 六匹 roppiki, 八匹 happiki"),
    ("〜人", "にん", "counter: people", "irregular: 一人 hitori, 二人 futari, then regular -nin from 三人"),
    ("〜冊", "さつ", "counter: bound objects (books)", "sound changes: 一冊 issatsu, 八冊 hassatsu, 十冊 jussatsu"),
    ("〜台", "だい", "counter: machines, vehicles", "regular readings"),
    ("〜回", "かい", "counter: times/occurrences", "sound changes: 一回 ikkai, 六回 rokkai, 八回 hakkai, 十回 jukkai"),
    ("〜歳", "さい", "counter: age (years old)", "irregular: 二十歳 hatachi"),
    ("〜階", "かい", "counter: floor (of a building)", "sound changes same pattern as 回: 三階 sangai, 何階 nangai"),
]

NUMBERS_DATES = [
    ("第1四半期", "だいいちしはんき", "1st fiscal quarter (Q1)", "上半期/下半期 split the fiscal year into first/second half"),
    ("上半期", "かみはんき", "first half of the fiscal year", ""),
    ("下半期", "しもはんき", "second half of the fiscal year", ""),
    ("年度", "ねんど", "fiscal/academic year (not calendar year)", "Japan's fiscal year usually runs April to March"),
    ("令和", "れいわ", "Reiwa era name (used in formal dates)", "era name + year, e.g. 令和6年 = 2024"),
    ("〜円", "えん", "yen (formal amount reading)", "large amounts often read in 万/億 units, not raw digits"),
    ("〜万円", "まんえん", "ten-thousand yen unit", "e.g. 300万円 = 3,000,000 yen"),
    ("消費税", "しょうひぜい", "consumption tax", "commonly referenced in formal price/invoice contexts"),
]

EMAIL_CONVENTIONS = [
    ("時下ますますご清栄のこととお慶び申し上げます", "じかますますごせいえいのこととおよろこびもうしあげます", "formal seasonal opening: trusting you are thriving (business letter)", "used in formal written correspondence, not everyday email"),
    ("平素より大変お世話になっております", "へいそよりたいへんおせわになっております", "formal opener: thank you for your continued support", "more formal than お世話になっております alone"),
    ("何卒よろしくお願い申し上げます", "なにとぞよろしくおねがいもうしあげます", "formal closing: kindly request your favorable consideration", "more formal closing than よろしくお願いいたします"),
    ("まずは取り急ぎご連絡まで", "まずはとりいそぎごれんらくまで", "closing: this is a brief/urgent notice (formal email sign-off)", "signals a quick, informal-but-formal-register close"),
]


def sup_id(label: str, reading: str) -> str:
    return f"sup_{hashlib.md5(f'{label}|{reading}'.encode()).hexdigest()[:10]}"


def main():
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    nodes, tags, sequence_edges = [], [], []

    for label, reading, meaning, note in COUNTERS:
        nid = sup_id(label, reading)
        meta = json.dumps({"source": "counters_hand_curated", "note": note})
        nodes.append((nid, "vocab", label, reading, meaning, meta))
        tags.append((nid, "jlpt", "N5"))
        # no sequence gate -- ungated like other N5 vocab

    for label, reading, meaning, note in NUMBERS_DATES + EMAIL_CONVENTIONS:
        nid = sup_id(label, reading)
        meta = json.dumps({"source": "business_supplement_hand_curated", "note": note})
        nodes.append((nid, "vocab", label, reading, meaning, meta))
        tags.append((nid, "bjt", "J3"))
        sequence_edges.append((nid, "gate_bjt_j3", "sequence"))

    execute_values(cur, "INSERT INTO nodes (id, type, label, reading, meaning, meta) VALUES %s ON CONFLICT DO NOTHING", nodes)
    execute_values(cur, "INSERT INTO track_tags (node_id, track, tier) VALUES %s ON CONFLICT DO NOTHING", tags)
    execute_values(cur, "INSERT INTO prereqs (node_id, requires_node_id, reason) VALUES %s ON CONFLICT DO NOTHING", sequence_edges)
    execute_values(cur, "INSERT INTO learner_state (node_id, status) VALUES %s ON CONFLICT DO NOTHING", [(n[0], "unknown") for n in nodes])

    conn.commit()
    print(f"counters:            {len(COUNTERS)}")
    print(f"numbers/dates:       {len(NUMBERS_DATES)}")
    print(f"email conventions:   {len(EMAIL_CONVENTIONS)}")
    print(f"total nodes:         {len(nodes)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
