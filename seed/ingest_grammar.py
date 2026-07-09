"""
Grammar layer (M8). See docs/HLD.md section 15.

Provenance note, same honesty as seed/ingest_business.py: there is no single
clean open dataset for JLPT grammar points the way there was for vocab --
sourcing is scattered across community repos of varying quality. This is
hand-curated against the standard JLPT grammar-point canon (the same content
every major JLPT prep text covers), not derived from a scraped list.

Gating reuses the existing mechanism a third time: grammar nodes carry
track='jlpt' tier='N5'..'N1', same as vocab, and sequence-gate on
gate_grammar_n4..n1 -- which check the COMBINED population of vocab+grammar
tagged at the prior tier (the gate query doesn't filter by node type, only
by track+tier), so "ready for N4 grammar" genuinely means "N5 substantially
done, words and patterns both." N5 itself is ungated, same precedent as N5
vocab. Written-register forms (dearu-tai) are a separate small set gated on
gate_business_entry instead, since JLPT doesn't cover written register.

Run after seed/ingest.py and seed/ingest_business.py:
    python3 -m seed.ingest_grammar
"""
import hashlib
import json

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

# (label, meaning, tier, sentence_ja, cloze_template, sentence_en)
GRAMMAR = [
    # N5
    ("〜てください", "please do", "N5", "ここに名前を書いてください。", "ここに名前を{blank}。", "Please write your name here."),
    ("〜ないでください", "please don't do", "N5", "ここで写真を撮らないでください。", "ここで写真を{blank}。", "Please don't take photos here."),
    ("〜ています", "progressive/continuous state", "N5", "今、雨が降っています。", "今、雨が{blank}。", "It's raining right now."),
    ("〜たいです", "want to do", "N5", "日本語を勉強したいです。", "日本語を{blank}。", "I want to study Japanese."),
    ("〜ましょう", "let's do", "N5", "一緒に昼ご飯を食べましょう。", "一緒に昼ご飯を{blank}。", "Let's eat lunch together."),
    ("〜ことができる", "can do (potential via koto)", "N5", "彼は漢字を読むことができます。", "彼は漢字を{blank}。", "He can read kanji."),
    ("〜前に", "before doing", "N5", "寝る前に歯を磨きます。", "{blank}歯を磨きます。", "I brush my teeth before sleeping."),
    ("〜ながら", "while doing", "N5", "音楽を聞きながら勉強します。", "音楽を{blank}勉強します。", "I study while listening to music."),
    # N4
    ("〜たら", "conditional: if/when", "N4", "天気がよかったら、公園に行きます。", "天気が{blank}、公園に行きます。", "If the weather is good, I'll go to the park."),
    ("〜ば", "conditional: if", "N4", "急げば、間に合います。", "{blank}、間に合います。", "If you hurry, you'll make it in time."),
    ("〜のに", "although, despite (contrary to expectation)", "N4", "頑張ったのに、失敗しました。", "頑張った{blank}、失敗しました。", "Even though I tried hard, I failed."),
    ("〜ようだ", "seems like, appears that", "N4", "彼は忙しいようだ。", "彼は忙しい{blank}。", "It seems he's busy."),
    ("〜そうだ（様態）", "looks like (visual conjecture)", "N4", "雨が降りそうだ。", "雨が{blank}。", "It looks like it's going to rain."),
    ("〜はずだ", "should be, expected to be", "N4", "会議は3時に始まるはずだ。", "会議は3時に{blank}。", "The meeting should start at 3."),
    ("〜ように（目的）", "so that, in order to", "N4", "遅れないように、早く家を出た。", "{blank}、早く家を出た。", "I left home early so as not to be late."),
    ("使役形（〜させる）", "causative: to make/let someone do", "N4", "先生は学生に本を読ませた。", "先生は学生に本を{blank}。", "The teacher made the students read the book."),
    # N3
    ("〜わけではない", "doesn't necessarily mean that", "N3", "忙しいわけではないが、時間がない。", "忙しい{blank}が、時間がない。", "It's not that I'm busy, but I don't have time."),
    ("〜ばかり", "only, just did", "N3", "彼はいつも文句ばかり言っている。", "彼はいつも文句{blank}言っている。", "He's always just complaining."),
    ("〜てしまう", "completive, often with regret", "N3", "大事な書類をなくしてしまった。", "大事な書類を{blank}。", "I ended up losing an important document."),
    ("〜に対して", "towards, in contrast to", "N3", "彼の意見に対して反対した。", "彼の意見{blank}反対した。", "I opposed his opinion."),
    ("〜という", "called, that (quotative/definitional)", "N3", "山田という人が来ました。", "山田{blank}人が来ました。", "Someone named Yamada came."),
    ("〜たとたん", "the moment that", "N3", "ドアを開けたとたん、犬が飛び出してきた。", "ドアを{blank}、犬が飛び出してきた。", "The moment I opened the door, the dog jumped out."),
    ("〜つつある", "in the process of", "N3", "状況は改善しつつある。", "状況は{blank}。", "The situation is in the process of improving."),
    ("使役受身形（〜させられる）", "causative-passive: made to do (against one's will)", "N3", "彼は上司に残業させられた。", "彼は上司に{blank}。", "He was made to work overtime by his boss."),
    # N2
    ("〜に基づいて", "based on", "N2", "データに基づいて計画を立てた。", "データ{blank}計画を立てた。", "We made the plan based on the data."),
    ("〜に応じて", "according to, in response to", "N2", "経験に応じて給料が決まる。", "経験{blank}給料が決まる。", "Salary is decided according to experience."),
    ("〜にもかかわらず", "despite, in spite of", "N2", "雨にもかかわらず、試合は行われた。", "雨{blank}、試合は行われた。", "Despite the rain, the match was held."),
    ("〜反面", "on the other hand, while also", "N2", "この仕事は給料がいい反面、忙しい。", "この仕事は給料がいい{blank}、忙しい。", "This job pays well, but on the other hand it's busy."),
    ("〜ものの", "although (formal)", "N2", "約束したものの、行けなかった。", "約束した{blank}、行けなかった。", "Although I promised, I couldn't go."),
    ("〜限り", "as long as, to the extent that", "N2", "私が知る限り、彼は正直だ。", "私が知る{blank}、彼は正直だ。", "As far as I know, he's honest."),
    ("〜に伴い", "along with, as a result of", "N2", "人口増加に伴い、住宅が不足している。", "人口増加{blank}、住宅が不足している。", "Along with population growth, housing is in short supply."),
    ("〜をめぐって", "surrounding, regarding (a dispute/topic)", "N2", "その土地をめぐって争いが起きた。", "その土地{blank}争いが起きた。", "A dispute arose over that land."),
    # N1
    ("〜ならでは", "uniquely characteristic of", "N1", "これは彼ならではのアイデアだ。", "これは{blank}のアイデアだ。", "This is an idea unique to him."),
    ("〜を余儀なくされる", "forced to, left with no choice but to", "N1", "台風で試合の中止を余儀なくされた。", "台風で試合の中止{blank}。", "Due to the typhoon, we were forced to cancel the match."),
    ("〜ずにはいられない", "can't help but", "N1", "その映画を見ると、泣かずにはいられない。", "その映画を見ると、{blank}。", "Watching that movie, I can't help but cry."),
    ("〜きらいがある", "tend to (negative nuance)", "N1", "彼は物事を悲観的に考えるきらいがある。", "彼は物事を悲観的に考える{blank}。", "He tends to think about things pessimistically."),
    ("〜に至って", "reaching the point of", "N1", "事態がここに至って、ようやく対策を取った。", "事態がここ{blank}、ようやく対策を取った。", "Once things reached this point, we finally took action."),
    ("〜べからず", "must not (formal prohibition)", "N1", "芝生に入るべからず。", "芝生に{blank}。", "Do not enter the lawn."),
    ("〜んがため", "in order to (literary)", "N1", "生きんがために働く。", "{blank}働く。", "One works in order to live."),
    ("〜まじき", "unbefitting, should not (formal censure)", "N1", "それは許すまじき行為だ。", "それは{blank}行為だ。", "That is an unforgivable act."),
]

WRITTEN_REGISTER = [
    ("である", "formal written copula (report/academic register)", "これは重要な問題である。", "これは重要な問題{blank}。", "This is an important issue."),
    ("ではない（である体）", "formal written negative", "これは単純な問題ではない。", "これは単純な問題{blank}。", "This is not a simple issue."),
    ("〜とされる", "is considered to be, is said to be", "この方法が最も効果的だとされる。", "この方法が最も効果的だ{blank}。", "This method is considered the most effective."),
    ("〜と言える", "it can be said that", "成功したと言える。", "成功した{blank}。", "It can be said that it succeeded."),
    ("〜ことが求められる", "it is required that", "迅速な対応が求められる。", "迅速な対応{blank}。", "A swift response is required."),
]

GATE_DEFS = [
    ("gate_grammar_n4", "jlpt", "N5", "Grammar N4 gate (N5 vocab+grammar substantially known)"),
    ("gate_grammar_n3", "jlpt", "N4", "Grammar N3 gate"),
    ("gate_grammar_n2", "jlpt", "N3", "Grammar N2 gate"),
    ("gate_grammar_n1", "jlpt", "N2", "Grammar N1 gate"),
]
TIER_GATE = {"N5": None, "N4": "gate_grammar_n4", "N3": "gate_grammar_n3", "N2": "gate_grammar_n2", "N1": "gate_grammar_n1"}
GATE_THRESHOLD = 0.8


def grammar_id(label: str) -> str:
    return f"gram_pt_{hashlib.md5(label.encode()).hexdigest()[:10]}"


def build_gate_nodes():
    nodes = []
    for gate_id, track, tier, label in GATE_DEFS:
        meta = json.dumps({"kind": "synthetic_gate", "threshold": GATE_THRESHOLD, "source_track": track, "source_tier": tier})
        nodes.append((gate_id, "grammar", label, "", f"≥{int(GATE_THRESHOLD*100)}% of {track}:{tier} known", meta))
    return nodes


def build_grammar():
    nodes, tags, sequence_edges, examples = [], [], [], []
    for label, meaning, tier, sentence_ja, cloze, sentence_en in GRAMMAR:
        nid = grammar_id(label)
        meta = json.dumps({"source": "jlpt_grammar_canon_hand_curated"})
        nodes.append((nid, "grammar", label, "", meaning, meta))
        tags.append((nid, "jlpt", tier))
        gate = TIER_GATE[tier]
        if gate:
            sequence_edges.append((nid, gate, "sequence"))
        examples.append((nid, sentence_ja, None, sentence_en, cloze, "hand_curated"))
    return nodes, tags, sequence_edges, examples


def build_written_register():
    nodes, tags, sequence_edges, examples = [], [], [], []
    for label, meaning, sentence_ja, cloze, sentence_en in WRITTEN_REGISTER:
        nid = grammar_id(label)
        meta = json.dumps({"source": "written_register_hand_curated"})
        nodes.append((nid, "grammar", label, "", meaning, meta))
        tags.append((nid, "register", "dearu_tai"))
        sequence_edges.append((nid, "gate_business_entry", "sequence"))
        examples.append((nid, sentence_ja, None, sentence_en, cloze, "hand_curated"))
    return nodes, tags, sequence_edges, examples


def main():
    gate_nodes = build_gate_nodes()
    g_nodes, g_tags, g_seq, g_examples = build_grammar()
    w_nodes, w_tags, w_seq, w_examples = build_written_register()

    all_nodes = gate_nodes + g_nodes + w_nodes
    all_tags = g_tags + w_tags
    all_seq = g_seq + w_seq
    all_examples = g_examples + w_examples

    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    execute_values(cur, "INSERT INTO nodes (id, type, label, reading, meaning, meta) VALUES %s ON CONFLICT DO NOTHING", all_nodes)
    execute_values(cur, "INSERT INTO track_tags (node_id, track, tier) VALUES %s ON CONFLICT DO NOTHING", all_tags)
    execute_values(cur, "INSERT INTO prereqs (node_id, requires_node_id, reason) VALUES %s ON CONFLICT DO NOTHING", all_seq)
    example_node_ids = list({e[0] for e in all_examples})
    cur.execute("DELETE FROM examples WHERE node_id = ANY(%s)", (example_node_ids,))
    execute_values(cur, "INSERT INTO examples (node_id, sentence_ja, sentence_reading, sentence_en, cloze_template, source) VALUES %s", all_examples)
    execute_values(cur, "INSERT INTO learner_state (node_id, status) VALUES %s ON CONFLICT DO NOTHING", [(n[0], "unknown") for n in all_nodes])

    conn.commit()
    print(f"gate nodes:        {len(gate_nodes)}")
    print(f"grammar points:    {len(g_nodes)}")
    print(f"written register:  {len(w_nodes)}")
    print(f"sequence edges:    {len(all_seq)}")
    print(f"examples:          {len(all_examples)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
