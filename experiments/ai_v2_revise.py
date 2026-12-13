"""Withdraw query tables from active evaluation without changing retained judgments."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import shutil
import zipfile

from experiments.ai_common import bundle, checked_bundle, fingerprint, load, sha, write
from experiments.ai_source_policy import DEFAULT_POLICY
from experiments.ai_v2 import evaluation, packet_files, response, score, export_audit
from experiments.ai_v2_columns import render
from experiments.ai_v2_report import handoff


def revise(source, excluded_tables, output):
    source, output = Path(source), Path(output)
    if output.exists():
        raise FileExistsError('Choose a new revision directory')
    old_meta, old_queries, old_pairs = evaluation(source/'evaluation')
    excluded = set(excluded_tables)
    queries = [q for q in old_queries if q['table_id'] not in excluded]
    if not excluded or len(queries)==len(old_queries):
        raise ValueError('No matching source tables were selected for withdrawal')
    # Do not silently backfill/reorder a top-ten list if a withdrawn table is a candidate.
    if any(old_pairs[h['pair_id']]['candidate']['table_id'] in excluded for q in queries for h in q['hits']):
        raise ValueError('Withdrawn tables also occur as candidates; explicitly rebuild affected rankings')
    pair_ids = {h['pair_id'] for q in queries for h in q['hits']}
    pairs = {p: v for p, v in old_pairs.items() if p in pair_ids}
    mini_queries = [q['query_id'] for q in queries if q['query_id'] in old_meta['mini_query_ids']]
    if not mini_queries:
        raise ValueError('Withdrawal would remove every judged mini query')
    meta = {k:v for k,v in old_meta.items() if k not in ('files','environment','evaluation_id')}
    meta.update(mini_query_ids=mini_queries, query_counts=dict(Counter(q['split'] for q in queries)),
                pair_counts=dict(Counter(q['split'] for q in queries for _ in q['hits'])),
                parent_evaluation_manifest_sha256=sha(source/'evaluation'/'manifest.json'),
                future_source_policy=DEFAULT_POLICY,
                query_slots_pending=old_meta.get('query_slots_pending',0)+len(old_queries)-len(queries),
                selection_revision={'withdrawn_source_count':len(old_queries)-len(queries),
                                    'replacement':'not selected', 'existing_sources':'retained without retroactive filtering'})
    meta['evaluation_id'] = fingerprint({'metadata':meta,'pair_ids':sorted(pair_ids)})
    new_eval = output/'evaluation'
    with bundle(new_eval,meta,inputs=[source]) as stage:
        write(stage/'queries.json',queries);write(stage/'pairs.json',pairs)
        write(stage/'response-template.json',response(meta,[],'DA_COMPILARE'))
        mini_ids = {h['pair_id'] for q in queries if q['query_id'] in mini_queries for h in q['hits']}
        pilot_ids = {h['pair_id'] for q in queries if q['split']=='pilot' for h in q['hits']}
        final_ids = {h['pair_id'] for q in queries if q['split']=='final' for h in q['hits']}
        for prefix,ids in [('mini',mini_ids),('pilot-remaining',pilot_ids-mini_ids),('pilot-all',pilot_ids),('final',final_ids)]:
            packet_files(stage,meta,pairs,ids,prefix)
            with zipfile.ZipFile(stage/f'{prefix}-packets.zip','w',zipfile.ZIP_DEFLATED) as archive:
                for path in sorted((stage/'packets').glob(f'{prefix}-[0-9]*.md')):
                    archive.write(path,path.name)
    return finish(source,output)


def finish(source,output):
    """Complete an already validated evaluation publication after an interrupted rename."""
    source,output=Path(source),Path(output)
    new_eval=output/'evaluation'
    meta,queries,pairs=evaluation(new_eval)
    if meta['parent_evaluation_manifest_sha256'] != sha(source/'evaluation'/'manifest.json'):
        raise ValueError('Revision belongs to another parent evaluation')
    mini_queries=meta['mini_query_ids']
    mini_ids={h['pair_id'] for q in queries if q['query_id'] in mini_queries for h in q['hits']}
    for dirname in ('responses-mini','responses-pilot','responses-final'):
        (output/dirname).mkdir()
    for path in sorted((source/'responses-mini').glob('*.json')):
        old_response=load(path)
        judgments=[j for j in old_response['judgments'] if j['pair_id'] in mini_ids]
        if not judgments:
            continue
        value=old_response | {'evaluation_id':meta['evaluation_id'],'judgments':judgments,
                              'derived_from_response_sha256':sha(path)}
        write(output/'responses-mini'/path.name,value)
        shutil.copyfile(output/'responses-mini'/path.name,output/'responses-pilot'/path.name)
    score(new_eval,output/'responses-mini',output/'mini-score',split='mini')
    score(new_eval,output/'responses-pilot',output/'pilot-score-provisional',split='pilot')
    export_audit(new_eval,output/'responses-mini',output/'audit-mini','mini')
    for split in ('pilot','final'):
        old=source/f'efficiency-{split}'
        old_manifest=checked_bundle(old)
        saved={k:v for k,v in old_manifest.items() if k not in ('files','environment')}
        saved.update(evaluation_id=meta['evaluation_id'],evaluation_manifest_sha256=sha(new_eval/'manifest.json'),
                     parent_measurement_manifest_sha256=sha(old/'manifest.json'),
                     observation_reuse='retained query observations only; no new timed execution')
        retained={q['query_id'] for q in queries if q['split']==split}
        with bundle(output/f'efficiency-{split}',saved,inputs=[old,new_eval]) as stage:
            write(stage/'measurements.json',[r for r in load(old/'measurements.json') if r['query_id'] in retained])
            write(stage/'errors.json',[r for r in load(old/'errors.json') if r['query_id'] in retained])
            write(stage/'resources.json',load(old/'resources.json'))
    for dirname in ('synthetic-gold','synthetic-report'):
        checked_bundle(source/dirname)
        shutil.copytree(source/dirname,output/dirname)
    render(new_eval,output/'mini-score',output/'presentation-mini')
    handoff(new_eval,output/'audit-mini',output/'handoff')
    return {'retained_queries':len(queries),'mini_queries':len(mini_queries),'mini_pairs':len(mini_ids),
            'query_slots_pending':meta['query_slots_pending']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('--exclude-table',action='append',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(revise(args.source,args.exclude_table,args.output))


if __name__=='__main__':main()
