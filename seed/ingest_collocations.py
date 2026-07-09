"""
Collocations (M8). See docs/HLD.md section 15.

type='collocation' has existed in the schema since the original design and
was unused until now. No open dataset exists for this the way it did for
kanji/JLPT vocab -- the standard reference (Shoji's "Common Japanese
Collocations") is a physical book, not structured data. Hand-curated, same
provenance category as seed/ingest_business.py.

Gating extends the 'component' edge type to a new level: instead of
vocab->kanji, this is collocation->vocab. Same mechanism, same strict-AND
semantics, no new gate nodes needed -- a collocation becomes reachable once
its constituent words are known, which is the actually-correct prerequisite
(you can't produce 影響を及ぼす naturally without already knowing 影響 and
及ぼす individually).

Run after seed/ingest.py: python3 -m seed.ingest_collocations
"""
import hashlib
import json

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

# (label, reading, meaning, [component word labels], sentence_ja, cloze, sentence_en)
COLLOCATIONS = [
    ("電話をかける", "でんわをかける", "to make a phone call", ["電話", "かける"], "後で電話をかけます。", "後で{blank}。", "I'll make a phone call later."),
    ("風邪をひく", "かぜをひく", "to catch a cold", ["風邪", "ひく"], "昨日、風邪をひいた。", "昨日、{blank}。", "I caught a cold yesterday."),
    ("目が覚める", "めがさめる", "to wake up, become awake", ["目", "覚める"], "夜中に目が覚めた。", "夜中に{blank}。", "I woke up in the middle of the night."),
    ("会議を開く", "かいぎをひらく", "to hold a meeting", ["会議", "開く"], "来週、会議を開きます。", "来週、{blank}。", "We'll hold a meeting next week."),
    ("責任を持つ", "せきにんをもつ", "to take responsibility", ["責任", "持つ"], "自分の仕事に責任を持つ。", "自分の仕事に{blank}。", "Take responsibility for your own work."),
    ("影響を及ぼす", "えいきょうをおよぼす", "to have an effect/influence on", ["影響"], "円安は物価に影響を及ぼす。", "円安は物価に{blank}。", "The weak yen affects prices."),
    ("役割を果たす", "やくわりをはたす", "to fulfill a role", ["役割"], "彼はチームで重要な役割を果たした。", "彼はチームで重要な{blank}。", "He fulfilled an important role on the team."),
    ("決定を下す", "けっていをくだす", "to make a decision (formal)", ["決定"], "最終的な決定を下した。", "最終的な{blank}。", "We made the final decision."),
    ("時間がかかる", "じかんがかかる", "to take time", ["時間", "かかる"], "この作業は時間がかかる。", "この作業は{blank}。", "This task takes time."),
    ("気をつける", "きをつける", "to be careful, pay attention", ["気"], "車に気をつけてください。", "車に{blank}。", "Please be careful of cars."),
    ("気に入る", "きにいる", "to take a liking to", ["気"], "新しい部屋を気に入った。", "新しい部屋を{blank}。", "I took a liking to the new room."),
    ("迷惑をかける", "めいわくをかける", "to cause trouble/inconvenience", ["迷惑", "かける"], "皆さんに迷惑をかけました。", "皆さんに{blank}。", "I caused everyone trouble."),
    ("準備を整える", "じゅんびをととのえる", "to complete preparations", ["準備"], "出発の準備を整えた。", "出発の{blank}。", "I completed preparations to depart."),
    ("契約を結ぶ", "けいやくをむすぶ", "to conclude a contract", ["契約書"], "新しい会社と契約を結んだ。", "新しい会社と{blank}。", "We concluded a contract with the new company."),
    ("意見を述べる", "いけんをのべる", "to state an opinion (formal)", [], "会議で意見を述べた。", "会議で{blank}。", "I stated my opinion at the meeting."),
    ("質問に答える", "しつもんにこたえる", "to answer a question", ["答える"], "先生の質問に答えた。", "先生の{blank}。", "I answered the teacher's question."),
    ("目標を達成する", "もくひょうをたっせいする", "to achieve a goal", [], "今年の目標を達成した。", "今年の{blank}。", "I achieved this year's goal."),
    ("利益を上げる", "りえきをあげる", "to generate profit", [], "新製品は大きな利益を上げた。", "新製品は大きな{blank}。", "The new product generated large profits."),
    ("文句を言う", "もんくをいう", "to complain", ["言う"], "彼はいつも文句を言う。", "彼はいつも{blank}。", "He's always complaining."),
    ("予定を立てる", "よていをたてる", "to make a plan/schedule", ["予定"], "旅行の予定を立てた。", "旅行の{blank}。", "I made plans for the trip."),
    ("手続きを取る", "てつづきをとる", "to carry out a procedure", [], "必要な手続きを取った。", "必要な{blank}。", "I carried out the necessary procedure."),
    ("注意を払う", "ちゅういをはらう", "to pay attention (formal)", ["注意"], "細部に注意を払う。", "細部に{blank}。", "Pay attention to detail."),
    ("効果がある", "こうかがある", "to be effective", [], "この薬はよく効果がある。", "この薬はよく{blank}。", "This medicine is quite effective."),
    ("力を入れる", "ちからをいれる", "to put effort/emphasis into", ["力"], "英語の勉強に力を入れている。", "英語の勉強に{blank}。", "I'm putting effort into studying English."),
    ("気が付く", "きがつく", "to notice, realize", ["気"], "間違いに気が付いた。", "間違いに{blank}。", "I noticed the mistake."),
    ("夢を叶える", "ゆめをかなえる", "to make a dream come true", ["夢"], "留学の夢を叶えた。", "留学の{blank}。", "I made my dream of studying abroad come true."),
    ("経験を積む", "けいけんをつむ", "to accumulate experience", [], "現場で経験を積んだ。", "現場で{blank}。", "I accumulated experience on-site."),
    ("信頼を得る", "しんらいをえる", "to gain trust", [], "顧客の信頼を得た。", "顧客の{blank}。", "We gained the customer's trust."),
    ("進捗を報告する", "しんちょくをほうこくする", "to report progress", ["進捗状況", "報告書"], "毎週、進捗を報告する。", "毎週、{blank}。", "I report progress every week."),
    ("会議に出席する", "かいぎにしゅっせきする", "to attend a meeting", ["会議"], "午後の会議に出席します。", "午後の{blank}。", "I'll attend the afternoon meeting."),
]


def colloc_id(label: str, reading: str) -> str:
    return f"colloc_{hashlib.md5(f'{label}|{reading}'.encode()).hexdigest()[:10]}"


def main():
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    cur.execute("SELECT label, id FROM nodes WHERE type = 'vocab'")
    vocab_label_to_id = {label: nid for label, nid in cur.fetchall()}

    nodes, tags, component_edges, examples = [], [], [], []
    attempted = 0
    for label, reading, meaning, components, sentence_ja, cloze, sentence_en in COLLOCATIONS:
        nid = colloc_id(label, reading)
        meta = json.dumps({"source": "hand_curated_common_collocations"})
        nodes.append((nid, "collocation", label, reading, meaning, meta))
        tags.append((nid, "collocation", "core"))
        matched = 0
        for comp_label in components:
            attempted += 1
            comp_id = vocab_label_to_id.get(comp_label)
            if comp_id:
                component_edges.append((nid, comp_id, "component"))
                matched += 1
        if matched == 0:
            # No resolved component match -- don't leave this free-floating
            # at zero prereqs. Found via a live GUI test: several
            # collocations (mostly ones I gave an empty component list, or
            # where the match failed) were reachable on day one, which is
            # wrong for inherently intermediate phrasing. Fall back to the
            # same floor as N4 grammar (N5 substantially known).
            component_edges.append((nid, "gate_grammar_n4", "sequence"))
        examples.append((nid, sentence_ja, None, sentence_en, cloze, "hand_curated"))

    execute_values(cur, "INSERT INTO nodes (id, type, label, reading, meaning, meta) VALUES %s ON CONFLICT DO NOTHING", nodes)
    execute_values(cur, "INSERT INTO track_tags (node_id, track, tier) VALUES %s ON CONFLICT DO NOTHING", tags)
    execute_values(cur, "INSERT INTO prereqs (node_id, requires_node_id, reason) VALUES %s ON CONFLICT DO NOTHING", component_edges)
    example_node_ids = list({e[0] for e in examples})
    cur.execute("DELETE FROM examples WHERE node_id = ANY(%s)", (example_node_ids,))
    execute_values(cur, "INSERT INTO examples (node_id, sentence_ja, sentence_reading, sentence_en, cloze_template, source) VALUES %s", examples)
    execute_values(cur, "INSERT INTO learner_state (node_id, status) VALUES %s ON CONFLICT DO NOTHING", [(n[0], "unknown") for n in nodes])

    conn.commit()
    n_component = sum(1 for e in component_edges if e[2] == "component")
    n_fallback = sum(1 for e in component_edges if e[2] == "sequence")
    print(f"collocation nodes: {len(nodes)}")
    print(f"component edges:   {n_component} (of {attempted} attempted matches)")
    print(f"fallback gate edges: {n_fallback} (collocations with no resolved component)")
    print(f"examples:          {len(examples)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
