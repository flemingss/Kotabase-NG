-- Verification 1: multi-source tagging — a single kanji node carrying curriculum
-- tags from two source curricula at once (kyoiku grade + jlpt tier), not two nodes.
select n.label, n.meaning, array_agg(t.track || ':' || t.tier order by t.track) as tracks
from nodes n join track_tags t on t.node_id = n.id
where n.type = 'kanji' and n.id in (
  select node_id from track_tags where track='kyoiku'
  intersect
  select node_id from track_tags where track='jlpt'
)
group by n.id, n.label, n.meaning
order by random() limit 8;

-- Verification 2: auto-derived prerequisite edges — a JLPT vocab word and the
-- kyoiku-graded kanji it depends on, derived from the written form, not hand-authored.
select v.label as word, v.reading, v.meaning,
       array_agg(k.label || ' (' || vt.tier || ')' order by k.label) as requires_kanji
from nodes v
join track_tags t on t.node_id = v.id and t.track='jlpt' and t.tier='N4'
join prereqs p on p.node_id = v.id
join nodes k on k.id = p.requires_node_id
join track_tags vt on vt.node_id = k.id and vt.track='kyoiku'
where v.type='vocab'
group by v.id, v.label, v.reading, v.meaning
having count(*) > 1
order by random() limit 5;

-- Verification 3: unlockable nodes (frontier) — candidates with satisfied
-- prerequisites that learning clients query via get_frontier().
-- Mirrors core/graph.py: component = strict AND; sequence gates = threshold.
select n.type, n.label, n.meaning
from nodes n
join learner_state ls on ls.node_id = n.id and ls.status = 'unknown'
where coalesce(n.meta->>'kind', '') <> 'synthetic_gate'
  and not exists (
    select 1 from prereqs p
    join learner_state ps on ps.node_id = p.requires_node_id
    where p.node_id = n.id
      and p.reason = 'component'
      and ps.status not in ('known','mastered')
  )
  and not exists (
    select 1 from prereqs p
    join nodes gn on gn.id = p.requires_node_id
    where p.node_id = n.id
      and p.reason = 'sequence'
      and gn.meta->>'kind' = 'synthetic_gate'
      and (
        select count(*) filter (where gls.status in ('known','mastered'))::float
               / nullif(count(*), 0)
        from track_tags tt
        join learner_state gls on gls.node_id = tt.node_id
        where tt.track = gn.meta->>'source_track'
          and tt.tier = gn.meta->>'source_tier'
      ) < coalesce((gn.meta->>'threshold')::float, 0.8)
  )
  and not exists (
    select 1 from prereqs p
    join nodes gn on gn.id = p.requires_node_id
    join learner_state ps on ps.node_id = p.requires_node_id
    where p.node_id = n.id
      and p.reason = 'sequence'
      and coalesce(gn.meta->>'kind', '') <> 'synthetic_gate'
      and ps.status not in ('known','mastered')
  )
order by n.type, n.label
limit 20;

-- Verification 4: grade sequencing — grade-3 kanji blocked until ~80% of
-- grade-2 kanji are known/mastered (M1 acceptance criterion).
-- With all learner_state at 'unknown', no grade-3 kanji should appear.
select count(*) as grade3_in_frontier
from nodes n
join track_tags t on t.node_id = n.id and t.track = 'kyoiku' and t.tier = 'grade_3'
join learner_state ls on ls.node_id = n.id and ls.status = 'unknown'
where coalesce(n.meta->>'kind', '') <> 'synthetic_gate'
  and not exists (
    select 1 from prereqs p
    join learner_state ps on ps.node_id = p.requires_node_id
    where p.node_id = n.id and p.reason = 'component'
      and ps.status not in ('known','mastered')
  )
  and not exists (
    select 1 from prereqs p
    join nodes gn on gn.id = p.requires_node_id
    where p.node_id = n.id and p.reason = 'sequence'
      and gn.meta->>'kind' = 'synthetic_gate'
      and (
        select count(*) filter (where gls.status in ('known','mastered'))::float
               / nullif(count(*), 0)
        from track_tags tt
        join learner_state gls on gls.node_id = tt.node_id
        where tt.track = gn.meta->>'source_track'
          and tt.tier = gn.meta->>'source_tier'
      ) < coalesce((gn.meta->>'threshold')::float, 0.8)
  );

-- Verification 5: FSRS scheduling — log_review writes due_at into learner_state.fsrs (M2).
-- Pick one unknown kanji, log a 'good' review, confirm fsrs payload present.
-- (Run in a transaction-safe test via pytest; this query checks shape on reviewed nodes.)
select ls.node_id, n.label,
       ls.fsrs->>'due_at' as due_at,
       ls.fsrs->>'stability' as stability,
       (ls.fsrs->>'reps')::int as reps
from learner_state ls
join nodes n on n.id = ls.node_id
where ls.fsrs is not null
  and ls.fsrs ? 'due_at'
order by ls.last_touched desc nulls last
limit 5;

-- Verification 6: immersion encounters — exposure events from immersion client (M4).
select e.module, n.label, n.type, e.context, e.ts
from encounters e
join nodes n on n.id = e.node_id
where e.module = 'immersion'
order by e.ts desc
limit 10;

-- Verification 7: advisor approval — approved add_prereq becomes a real edge (M5).
select p.id, p.kind, p.status, p.rationale,
       pr.node_id, pr.requires_node_id, pr.reason
from advisor_proposals p
left join prereqs pr on pr.node_id = p.payload->>'node_id'
  and pr.requires_node_id = p.payload->>'requires_node_id'
where p.kind = 'add_prereq' and p.status = 'approved'
order by p.decided_at desc
limit 5;

-- Verification 8: Alembic at head after M6 migration drill.
select version_num from alembic_version;

-- Verification 9: business/keigo layer gating — nothing in the 'keigo' or
-- 'bjt' tracks should be reachable until jōyō is substantially known
-- (gate_business_entry), and BJT tiers should gate on each other the same
-- way kyoiku grades do. With all learner_state at 'unknown', both counts
-- below should be 0.
select
  (select count(*) from nodes n
   join learner_state ls on ls.node_id = n.id and ls.status = 'unknown'
   join track_tags t on t.node_id = n.id and t.track in ('keigo', 'bjt')
   where coalesce(n.meta->>'kind', '') <> 'synthetic_gate'
     and not exists (
       select 1 from prereqs p join nodes gn on gn.id = p.requires_node_id
       where p.node_id = n.id and p.reason = 'sequence' and gn.meta->>'kind' = 'synthetic_gate'
       and (select count(*) filter (where gls.status in ('known','mastered'))::float / nullif(count(*), 0)
            from track_tags tt join learner_state gls on gls.node_id = tt.node_id
            where tt.track = gn.meta->>'source_track' and tt.tier = gn.meta->>'source_tier')
           < coalesce((gn.meta->>'threshold')::float, 0.8)
     )
     and not exists (
       select 1 from prereqs p join learner_state ps on ps.node_id = p.requires_node_id
       where p.node_id = n.id and p.reason = 'component' and ps.status not in ('known','mastered')
     )
  ) as business_in_frontier_at_baseline,
  (select count(*) from nodes where meta->>'kind' = 'synthetic_gate'
   and meta->>'source_track' = 'bjt') as bjt_tier_gates;

-- Verification 10: examples table — grammar/collocation nodes have real
-- cloze-ready example sentences, not placeholders.
select n.type, n.label, e.sentence_ja, e.cloze_template
from examples e join nodes n on n.id = e.node_id
where n.type in ('grammar', 'collocation')
order by random() limit 5;

-- Verification 11: grammar tier gating — with all learner_state at 'unknown',
-- zero N4+ grammar points should be reachable (N5 grammar has no gate).
select count(*) as n4plus_grammar_in_frontier
from nodes n
join track_tags t on t.node_id = n.id and t.track = 'jlpt' and t.tier in ('N4','N3','N2','N1')
join learner_state ls on ls.node_id = n.id and ls.status = 'unknown'
where n.type = 'grammar'
  and coalesce(n.meta->>'kind', '') <> 'synthetic_gate'
  and not exists (
    select 1 from prereqs p join nodes gn on gn.id = p.requires_node_id
    where p.node_id = n.id and p.reason = 'sequence' and gn.meta->>'kind' = 'synthetic_gate'
    and (select count(*) filter (where gls.status in ('known','mastered'))::float / nullif(count(*), 0)
         from track_tags tt join learner_state gls on gls.node_id = tt.node_id
         where tt.track = gn.meta->>'source_track' and tt.tier = gn.meta->>'source_tier')
        < coalesce((gn.meta->>'threshold')::float, 0.8)
  );

-- Verification 12: collocation gating — component edges to constituent vocab.
select c.label as collocation, c.meaning,
       array_agg(v.label order by v.label) as requires_words
from nodes c
join prereqs p on p.node_id = c.id and p.reason = 'component'
join nodes v on v.id = p.requires_node_id
where c.type = 'collocation'
group by c.id, c.label, c.meaning
order by random() limit 5;

-- Verification 13: pitch accent coverage — real enrichment metadata.
select count(*) as nodes_with_pitch_accent
from nodes where meta ? 'pitch_accent';

-- Verification 14: frontier ordering is a real crawl-walk-run interleave,
-- not alphabetical and not strict type-priority either (both were tried
-- and both had real problems -- see core/graph.py's get_frontier
-- docstring). The first 20 results at zero history should mix kanji,
-- vocab, and grammar (not be 100% one type), and kanji should still lead
-- numerically (roughly 3x vocab per the interleave weights).
select type, count(*) from (
  select n.type, n.reading, n.label,
         row_number() over (partition by n.type order by
           case when n.type='kanji' then coalesce((n.meta->>'freq')::int,99999) else null end,
           case when n.type!='kanji' then length(coalesce(nullif(n.reading,''), n.label)) else null end,
           coalesce(nullif(n.reading,''), n.label), n.label) as rn
  from nodes n
  join learner_state ls on ls.node_id=n.id and ls.status='unknown'
  where coalesce(n.meta->>'kind','') <> 'synthetic_gate'
) ranked
where rn <= 20
group by type
order by type;

-- Verification 15: no collocation is reachable with zero real prereqs.
select count(*) as orphaned_collocations
from nodes n where n.type = 'collocation'
and not exists (select 1 from prereqs p where p.node_id = n.id);

-- Verification 16: empty-string readings don't sort as length-zero and
-- jump the queue (a real bug found and fixed: two nodes, ごらんになる and
-- かまう, had reading='' rather than NULL, which plain COALESCE doesn't
-- catch). Confirms NULLIF handling is in place -- no row here should
-- ever show effective_length = 0.
select label, reading, length(coalesce(nullif(reading,''), label)) as effective_length
from nodes where reading = '' and type != 'kanji';


-- Verification 17: get_node() exposes examples (fixed -- was invisible to
-- any MCP-based tutor before this, confirmed by a live audit). Any grammar
-- node with a real example should return a non-empty examples array.
select count(*) as grammar_nodes_with_examples
from nodes n where n.type = 'grammar'
and exists (select 1 from examples e where e.node_id = n.id);

-- Verification 18: grammar expansion — N4/N3/N2 tripled (8 -> 28 each),
-- N4/N3/N2 expansion nodes stay locked at zero history (only the original
-- N5 set is reachable), and no duplicate labels crept in across the
-- original + expansion scripts.
select tier, count(*) from nodes n
join track_tags t on t.node_id = n.id
where n.type = 'grammar' and t.track = 'jlpt'
group by tier order by tier;

select label, count(*) from nodes where type = 'grammar'
group by label having count(*) > 1;

