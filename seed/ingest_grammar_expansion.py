"""
Grammar expansion (post-M8). See docs/HLD.md section 15 for the original
grammar layer's design and provenance notes -- same rules apply here:
hand-curated against the standard JLPT grammar canon, no open dataset
exists for this the way there was for vocab.

Why this exists: an MCP-based tutor audit (Claude Desktop, Haiku 4.5)
correctly flagged N4-N3-N2 grammar coverage as sparse -- confirmed
directly: 8 points per tier existed against real study-guide coverage of
90-120+ per tier, roughly 7-10%. This adds 20 non-overlapping points to
each of N4, N3, N2 specifically -- the three tiers a "textbook -> N2
immersion floor" goal actually depends on (N5 was already adequate; N1
wasn't the stated goal). Still not claiming full 100+ coverage -- this
roughly triples the tested tiers, not completes them.

Reuses the existing gate_grammar_n4/n3/n2 nodes from seed/ingest_grammar.py
-- no new gate infrastructure, same mechanism, zero query changes.

Run after seed/ingest_grammar.py: python3 -m seed.ingest_grammar_expansion
"""
import hashlib
import json

import psycopg2
from psycopg2.extras import execute_values

from core.db import DB

# (label, meaning, tier, sentence_ja, cloze_template, sentence_en)
GRAMMAR = [
    # N4 additions (gate_grammar_n4 already exists)
    ("〜すぎる", "too much / excessively", "N4", "食べすぎると太りますよ。", "食べ{blank}と太りますよ。", "If you eat too much you'll gain weight."),
    ("〜やすい / 〜にくい", "easy to / hard to do", "N4", "この本はとても分かりやすい。", "この本はとても{blank}。", "This book is very easy to understand."),
    ("〜てもいい", "may do, permission", "N4", "もう帰ってもいいですか。", "もう{blank}ですか。", "May I go home now?"),
    ("〜てはいけない", "must not do", "N4", "ここで泳いではいけません。", "ここで{blank}。", "You must not swim here."),
    ("〜なければならない", "must do", "N4", "明日までに終わらせなければならない。", "明日までに{blank}。", "It must be finished by tomorrow."),
    ("〜なくてもいい", "don't have to do", "N4", "心配しなくてもいいですよ。", "{blank}ですよ。", "You don't have to worry."),
    ("〜と思う", "I think that", "N4", "明日は雨が降ると思います。", "明日は雨が{blank}。", "I think it will rain tomorrow."),
    ("〜つもりだ", "intend to", "N4", "来年、留学するつもりです。", "来年、留学する{blank}。", "I intend to study abroad next year."),
    ("〜予定だ", "scheduled to", "N4", "来週、大阪へ出張する予定です。", "来週、大阪へ出張する{blank}。", "I'm scheduled for a business trip to Osaka next week."),
    ("受身形（〜られる）", "passive voice", "N4", "先生に褒められました。", "先生に{blank}。", "I was praised by the teacher."),
    ("〜まま", "as is, unchanged state", "N4", "靴を履いたまま部屋に入った。", "靴を{blank}部屋に入った。", "He entered the room with his shoes still on."),
    ("〜ば〜ほど", "the more..., the more...", "N4", "考えれば考えるほど分からなくなる。", "考えれば{blank}分からなくなる。", "The more I think about it, the less I understand."),
    ("〜たばかり", "just did", "N4", "今、起きたばかりです。", "今、{blank}です。", "I just woke up."),
    ("〜てからでないと", "not until after doing", "N4", "確認してからでないと出せません。", "確認{blank}出せません。", "I can't submit it until I've confirmed."),
    ("〜において", "at, in (formal)", "N4", "会議において決定されました。", "会議{blank}決定されました。", "It was decided at the meeting."),
    ("〜として", "as, in the role of", "N4", "責任者として対応します。", "責任者{blank}対応します。", "I'll handle it as the person in charge."),
    ("〜てほしい", "want someone to do", "N4", "早く来てほしいです。", "早く{blank}です。", "I want you to come soon."),
    ("〜ようになる", "come to do, reach a state", "N4", "日本語が話せるようになりました。", "日本語が話せる{blank}。", "I've come to be able to speak Japanese."),
    ("〜くせに", "even though (critical)", "N4", "知っているくせに教えてくれない。", "知っている{blank}教えてくれない。", "Even though he knows, he won't tell me."),
    ("〜次第", "as soon as", "N4", "到着次第、連絡します。", "到着{blank}、連絡します。", "I'll contact you as soon as I arrive."),
    # N3 additions (gate_grammar_n3 already exists)
    ("〜あげく", "in the end, after all that", "N3", "さんざん悩んだあげく、辞めることにした。", "さんざん悩んだ{blank}、辞めることにした。", "After agonizing over it, I decided to quit."),
    ("〜おかげで", "thanks to", "N3", "先生のおかげで合格しました。", "先生の{blank}合格しました。", "Thanks to the teacher, I passed."),
    ("〜せいで", "because of (blame)", "N3", "雨のせいで遅れました。", "雨の{blank}遅れました。", "I was late because of the rain."),
    ("〜以上（は）", "now that, since", "N3", "約束した以上は守るべきだ。", "約束した{blank}守るべきだ。", "Now that I've promised, I should keep it."),
    ("〜からといって", "just because", "N3", "若いからといって無理はできない。", "若い{blank}無理はできない。", "Just because you're young doesn't mean you can overdo it."),
    ("〜ことなく", "without doing", "N3", "休むことなく働き続けた。", "休む{blank}働き続けた。", "He kept working without resting."),
    ("〜さえ（ば）", "if only, even", "N3", "時間さえあれば行きたい。", "時間{blank}あれば行きたい。", "If only I had time, I'd like to go."),
    ("〜次第だ", "it depends on", "N3", "結果は本人の努力次第です。", "結果は本人の努力{blank}です。", "The result depends on the person's own effort."),
    ("〜たびに", "every time", "N3", "彼女に会うたびに元気をもらう。", "彼女に{blank}元気をもらう。", "Every time I meet her, I get energized."),
    ("〜っぽい", "-ish, seems like", "N3", "彼はまだ子供っぽい。", "彼はまだ{blank}。", "He's still childish."),
    ("〜とおり（に）", "as, in the way of", "N3", "説明したとおりにやってください。", "説明した{blank}やってください。", "Please do it as I explained."),
    ("〜ながらも", "although, while", "N3", "忙しいながらも参加した。", "忙しい{blank}参加した。", "Although busy, I still participated."),
    ("〜における", "in, at (formal, attributive)", "N3", "現代社会における課題だ。", "現代社会{blank}課題だ。", "It's an issue in modern society."),
    ("〜まい", "will not (formal negative volition)", "N3", "もう二度と行くまい。", "もう二度と{blank}。", "I will never go again."),
    ("〜恐れがある", "there is a risk that", "N3", "台風が上陸する恐れがある。", "台風が上陸する{blank}。", "There's a risk the typhoon will make landfall."),
    ("〜がち", "tend to, prone to (negative)", "N3", "最近、忘れがちです。", "最近、{blank}です。", "I've been forgetful lately."),
    ("〜かねない", "might well, risk of", "N3", "無理な運転は事故につながりかねない。", "無理な運転は事故に{blank}。", "Reckless driving could well lead to an accident."),
    ("〜かねる", "cannot readily do (polite refusal)", "N3", "その質問にはお答えしかねます。", "その質問には{blank}。", "I'm not able to answer that question."),
    ("〜てからというもの", "ever since", "N3", "引っ越してからというもの忙しい。", "引っ越した{blank}忙しい。", "Ever since I moved, I've been busy."),
    ("〜末に", "after much, in the end", "N3", "長い議論の末に決定した。", "長い議論の{blank}決定した。", "After a long discussion, it was decided."),
    # N2 additions (gate_grammar_n2 already exists)
    ("〜あっての", "which exists thanks to", "N2", "お客様あっての商売だ。", "お客様{blank}商売だ。", "The business exists thanks to the customers."),
    ("〜がてら", "while doing, on the occasion of", "N2", "散歩がてら買い物に行く。", "散歩{blank}買い物に行く。", "I'll go shopping while taking a walk."),
    ("〜きわまりない", "extremely, in the extreme", "N2", "失礼きわまりない態度だ。", "失礼{blank}態度だ。", "It's an extremely rude attitude."),
    ("〜ずくめ", "all, nothing but", "N2", "今年はいいことずくめだった。", "今年はいいこと{blank}だった。", "This year was nothing but good things."),
    ("〜たる（もの）", "as one who is (formal)", "N2", "リーダーたるもの責任を持つべきだ。", "リーダー{blank}責任を持つべきだ。", "One who is a leader should take responsibility."),
    ("〜つ〜つ", "alternating actions", "N2", "道を行きつ戻りつする。", "道を{blank}する。", "Going back and forth along the road."),
    ("〜であれ〜であれ", "whether... or...", "N2", "晴れであれ雨であれ行く。", "晴れ{blank}雨{blank}行く。", "Whether it's sunny or rainy, I'll go."),
    ("〜てからでなければ", "not until (formal)", "N2", "確認してからでなければ判断できない。", "確認{blank}判断できない。", "I can't decide until I've confirmed."),
    ("〜てまで", "to the extent of, even doing", "N2", "借金をしてまで買う必要はない。", "借金を{blank}買う必要はない。", "There's no need to buy it to the extent of going into debt."),
    ("〜と相まって", "combined with", "N2", "円安と相まって輸出が増えた。", "円安{blank}輸出が増えた。", "Combined with the weak yen, exports increased."),
    ("〜ないまでも", "if not..., at least", "N2", "満点は取れないまでも合格はしたい。", "満点は{blank}合格はしたい。", "Even if I can't get a perfect score, I want to at least pass."),
    ("〜にかかわらず", "regardless of", "N2", "天候にかかわらず開催します。", "天候{blank}開催します。", "It will be held regardless of the weather."),
    ("〜にひきかえ", "in contrast to", "N2", "兄にひきかえ弟は真面目だ。", "兄{blank}弟は真面目だ。", "In contrast to his older brother, the younger one is serious."),
    ("〜にもまして", "more than ever", "N2", "今年は例年にもまして暑い。", "今年は例年{blank}暑い。", "This year is hotter than ever before."),
    ("〜べく", "in order to (formal)", "N2", "目標を達成すべく努力する。", "目標を達成する{blank}努力する。", "I'll make an effort in order to achieve the goal."),
    ("〜ゆえに", "because of, therefore (formal)", "N2", "若さゆえの失敗だった。", "若さ{blank}失敗だった。", "It was a mistake because of youth."),
    ("〜を皮切りに", "starting with, triggered by", "N2", "東京公演を皮切りに全国を回る。", "東京公演{blank}全国を回る。", "Starting with the Tokyo performance, we'll tour nationally."),
    ("〜を踏まえて", "based on, taking into account", "N2", "現状を踏まえて計画を立てる。", "現状{blank}計画を立てる。", "I'll make a plan based on the current situation."),
    ("〜んばかりに", "as if about to, almost", "N2", "泣かんばかりに頼んだ。", "{blank}頼んだ。", "He asked as if he were about to cry."),
    ("〜たところで", "even if, no matter how much", "N2", "今さら謝ったところで許されない。", "今さら{blank}許されない。", "Even if you apologize now, it won't be forgiven."),
]

TIER_GATE = {"N4": "gate_grammar_n4", "N3": "gate_grammar_n3", "N2": "gate_grammar_n2"}


def grammar_id(label: str) -> str:
    return f"gram_pt2_{hashlib.md5(label.encode()).hexdigest()[:10]}"


def main():
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()

    nodes, tags, sequence_edges, examples = [], [], [], []
    for label, meaning, tier, sentence_ja, cloze, sentence_en in GRAMMAR:
        nid = grammar_id(label)
        meta = json.dumps({"source": "jlpt_grammar_canon_hand_curated_expansion"})
        nodes.append((nid, "grammar", label, "", meaning, meta))
        tags.append((nid, "jlpt", tier))
        sequence_edges.append((nid, TIER_GATE[tier], "sequence"))
        examples.append((nid, sentence_ja, None, sentence_en, cloze, "hand_curated"))

    execute_values(cur, "INSERT INTO nodes (id, type, label, reading, meaning, meta) VALUES %s ON CONFLICT DO NOTHING", nodes)
    execute_values(cur, "INSERT INTO track_tags (node_id, track, tier) VALUES %s ON CONFLICT DO NOTHING", tags)
    execute_values(cur, "INSERT INTO prereqs (node_id, requires_node_id, reason) VALUES %s ON CONFLICT DO NOTHING", sequence_edges)
    example_node_ids = [e[0] for e in examples]
    cur.execute("DELETE FROM examples WHERE node_id = ANY(%s)", (example_node_ids,))
    execute_values(cur, "INSERT INTO examples (node_id, sentence_ja, sentence_reading, sentence_en, cloze_template, source) VALUES %s", examples)
    execute_values(cur, "INSERT INTO learner_state (node_id, status) VALUES %s ON CONFLICT DO NOTHING", [(n[0], "unknown") for n in nodes])

    conn.commit()
    n4 = sum(1 for _, _, t, *_ in GRAMMAR if t == "N4")
    n3 = sum(1 for _, _, t, *_ in GRAMMAR if t == "N3")
    n2 = sum(1 for _, _, t, *_ in GRAMMAR if t == "N2")
    print(f"N4 grammar added: {n4}")
    print(f"N3 grammar added: {n3}")
    print(f"N2 grammar added: {n2}")
    print(f"total new grammar nodes: {len(nodes)}")
    print(f"examples added: {len(examples)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
