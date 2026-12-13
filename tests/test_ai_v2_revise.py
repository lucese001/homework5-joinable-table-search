from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from experiments.ai_common import checked_bundle,load,sha,write
from experiments import ai_v2 as v2
from experiments.ai_v2_revise import revise
from experiments.ai_v2_synthetic import freeze,run
from src.search.contracts import Metrics
from test_ai_v2 import campaign


def test_revision_withdraws_sources_everywhere_without_rejudging(tmp_path):
    original=tmp_path/'old';original.mkdir()
    campaign(original/'campaign',pilots=6)
    v2.prepare(original/'campaign',original/'evaluation')
    meta,queries,pairs=v2.evaluation(original/'evaluation')
    mini={h['pair_id'] for q in queries if q['query_id'] in meta['mini_query_ids'] for h in q['hits']}
    (original/'responses-mini').mkdir()
    judgments=[{'pair_id':p,'evidence_hash':pairs[p]['evidence_hash'],'label':'relevant',
                'reason':'Same city role.','evidence_refs':['source.header']} for p in sorted(mini)]
    write(original/'responses-mini'/'original.json',v2.response(meta,judgments,'original-judge'))
    response_hash=sha(original/'responses-mini'/'original.json')
    before=sha(original/'evaluation'/'manifest.json')
    snapshot=SimpleNamespace(identity='snapshot',path=tmp_path/'snapshot',guard=lambda:None)
    def observed(backend,values,excluded,k):
        q=next(q for q in queries if q['excluded_ids']==excluded)
        hits=[SimpleNamespace(column_id=h['column_id'],overlap=h['overlap']) for h in q['hits']]
        return SimpleNamespace(hits=hits,metrics=Metrics(postings_read=21,candidate_count=20)),{}
    with patch('experiments.ai_v2.observed_search',side_effect=observed):
        for split in ('pilot','final'):
            v2.measure(original/'evaluation',snapshot,None,original/f'efficiency-{split}',split)
    freeze(original/'synthetic-gold');run(original/'synthetic-gold',original/'synthetic-report')
    withdrawn=next(q for q in queries if q['query_id']==meta['mini_query_ids'][0])
    output=tmp_path/'revised'
    result=revise(original,[withdrawn['table_id']],output)
    new_meta,new_queries,new_pairs=v2.evaluation(output/'evaluation')
    assert result=={'retained_queries':6,'mini_queries':4,'mini_pairs':40,'query_slots_pending':1}
    assert new_meta['evaluation_id']!=meta['evaluation_id']
    assert all(q['table_id']!=withdrawn['table_id'] for q in new_queries)
    assert len(new_pairs)==60
    assert all(withdrawn['table_id']!=p['source']['table_id'] for p in new_pairs.values())
    assert load(output/'mini-score'/'metrics.json')['received_pairs']==40
    assert load(output/'mini-score'/'metrics.json')['label_counts']=={'relevant':40}
    for batch in load(output/'mini-score'/'judgments-original.json'):
        for judgment in batch['response']['judgments']:
            assert judgment in judgments
    assert len(load(output/'efficiency-pilot'/'measurements.json'))==5
    assert checked_bundle(output/'presentation-mini')['results']==40
    assert len(load(output/'audit-mini'/'assigned.json'))==8
    checked_bundle(output/'handoff')
    assert sha(original/'evaluation'/'manifest.json')==before
    assert sha(original/'responses-mini'/'original.json')==response_hash
    # Even complete annotations for the retained cohort cannot fill a withdrawn query slot.
    scored={}
    for split in ('pilot','final'):
        primary=tmp_path/f'{split}-primary';primary.mkdir()
        required={h['pair_id'] for q in new_queries if q['split']==split for h in q['hits']}
        items=[{'pair_id':p,'evidence_hash':new_pairs[p]['evidence_hash'],'label':'relevant',
                'reason':'Same city role.','evidence_refs':['source.header']} for p in sorted(required)]
        write(primary/'one.json',v2.response(new_meta,items,'primary-fixture'))
        audit=tmp_path/f'{split}-audit';v2.export_audit(output/'evaluation',primary,audit,split)
        assigned=set(load(audit/'assigned.json'))
        secondary=tmp_path/f'{split}-secondary';secondary.mkdir()
        write(secondary/'one.json',v2.response(new_meta,[j for j in items if j['pair_id'] in assigned],'secondary-fixture'))
        scored[split]=tmp_path/f'{split}-reviewed'
        assert v2.score(output/'evaluation',primary,scored[split],split=split,audit_root=audit,
                        audit_responses=secondary)['status']=='complete'
    from experiments.ai_v2_report import effectiveness
    assert effectiveness(output/'evaluation',scored['pilot'],scored['final'],tmp_path/'report')['status']=='provisional'
