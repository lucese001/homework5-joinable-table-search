"""Regenerate full and deepening statistics exclusively from one lexical snapshot.

No raw reads, previous analysis inputs, activation or index writes. All published
statistics and figures live in one output directory with a single manifest.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
import math
from pathlib import Path
import platform
import shutil
import subprocess
import time

import duckdb
import matplotlib
import matplotlib.pyplot as plt

from analysis.statistics.deep_analysis import digest, render as render_deep, rows, snapshot_aggregates
from analysis.statistics.generate_statistics import _distribution, _histogram, _power_edges
from analysis.statistics.render_overview import render as render_overview
from experiments.ai_common import Snapshot, verify_descriptions
from src.data.pipeline import connect_analytics
from src.index.identity import client_for
from src.lexical.indexes import checked_count, load_indexes, verify_role


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def progress(message):
    print(message, flush=True)


def transport_metrics(metrics, measurements):
    """Keep measured transport counters, not unused MergeList zero defaults."""
    names=('http_requests','posting_requests','posting_pages','pit_requests','retries','retrieval_time_ms')
    raw=vars(metrics) if not isinstance(metrics,dict) else metrics
    return {name:raw[name] for name in names} | {
        'observed_postings':sum(item['observed'] for item in measurements),
        'values_tested':len(measurements)}


def coordinate_audit(source, work, partitions=32):
    """Independent exact coordinate uniqueness using whole-table partitions."""
    work.mkdir(parents=True,exist_ok=True)
    target=work/'coordinates'
    with connect_analytics(work/'spill', '512MB', 2) as db:
        db.read_parquet(str(source/'cells.parquet')).create_view('cells')
        expected=db.execute('SELECT count(*) FROM cells').fetchone()[0]
        db.execute(f'''COPY (SELECT table_id,column_index,row_index,
            hash(table_id)%{partitions} AS bucket FROM cells) TO ?
            (FORMAT PARQUET,PARTITION_BY(bucket),COMPRESSION ZSTD)''', [str(target)])
    count=0
    for bucket in range(partitions):
        files=list((target/f'bucket={bucket}').glob('*.parquet'))
        if not files:
            continue
        with connect_analytics(work/'spill', '512MB', 2) as db:
            db.read_parquet([str(p) for p in files]).create_view('part')
            n,distinct=db.execute('SELECT count(*),count(DISTINCT (table_id,column_index,row_index)) FROM part').fetchone()
            if n!=distinct:
                raise ValueError(f'Duplicate cell coordinates in partition {bucket}')
            count+=n
        progress(f'Coordinate audit {bucket+1}/{partitions}')
    if count!=expected:
        raise ValueError('Partition copies lost coordinates')
    return {'method':'complete table hash partitions','partitions':partitions,
            'cells':count,'duplicate_coordinates':0}


def overview_aggregates(db, manifest):
    db.execute('''CREATE TEMP TABLE table_metrics AS SELECT t.table_id,t.row_count,t.column_count,
        sum(c.header_count)::BIGINT header_count,sum(c.null_count)::BIGINT null_count,
        sum(c.non_null_count)::BIGINT non_null_count,
        sum(c.distinct_count)::BIGINT distinct_memberships,
        sum(c.null_count)::DOUBLE/nullif(sum(c.null_count+c.non_null_count),0) null_fraction
        FROM t JOIN c USING(table_id) GROUP BY t.table_id,t.row_count,t.column_count''')
    specifications={
        'rows_per_table':'SELECT row_count AS value FROM table_metrics',
        'columns_per_table':'SELECT column_count AS value FROM table_metrics',
        'nulls_per_table':'SELECT null_count AS value FROM table_metrics',
        'distinct_per_column':'SELECT distinct_count AS value FROM c',
        'posting_length':'SELECT df AS value FROM f',
        'null_fraction':'SELECT null_fraction AS value FROM table_metrics WHERE null_fraction IS NOT NULL',
        'uniqueness':'SELECT distinct_count::DOUBLE/non_null_count AS value FROM c WHERE non_null_count>0'}
    distributions,histograms={},{}
    for name,query in specifications.items():
        progress(f'Full distribution: {name}')
        dist=_distribution(db,query,'value')
        dist.update(zip(('p90','p99'),db.execute(f'SELECT quantile_cont(value,.9),quantile_cont(value,.99) FROM ({query})').fetchone()))
        distributions[name]=dist
        edges=([i/10 for i in range(11)]+[math.nextafter(1., math.inf)]
               if name in {'null_fraction','uniqueness'} else _power_edges(math.ceil(dist['max'] or 0)))
        histograms[name]=_histogram(db,query,edges)
    top=rows(db,'SELECT value,df document_frequency FROM f ORDER BY df DESC,value LIMIT 20')
    issues=dict(db.execute('SELECT issue,count(*) FROM (SELECT unnest(issues) issue FROM r) GROUP BY issue').fetchall())
    return {'distributions':distributions,'histograms':histograms,'top_values':top},issues


def partitioned_costs(db, work, partitions=32):
    """Complete membership/frequency join bounded by value hash partitions."""
    base=work/'costs'
    base.mkdir(parents=True,exist_ok=False)
    progress('Partition all distinct memberships and value frequencies')
    db.execute(f'''COPY (SELECT column_id,table_id,distinct_count,q.value,
        hash(q.value)%{partitions} bucket FROM c,unnest(c.values) q(value))
        TO ? (FORMAT PARQUET,PARTITION_BY(bucket),COMPRESSION ZSTD,ROW_GROUP_SIZE 8192)''',
        [str(base/'memberships')])
    db.execute(f'''COPY (SELECT value,df,hash(value)%{partitions} bucket FROM f)
        TO ? (FORMAT PARQUET,PARTITION_BY(bucket),COMPRESSION ZSTD,ROW_GROUP_SIZE 8192)''',
        [str(base/'frequencies')])
    partial=base/'partial';partial.mkdir()
    observed_memberships=observed_values=0
    for bucket in range(partitions):
        members=list((base/'memberships'/f'bucket={bucket}').glob('*.parquet'))
        frequencies=list((base/'frequencies'/f'bucket={bucket}').glob('*.parquet'))
        if not members:
            if frequencies:
                raise ValueError('Frequency without column membership')
            continue
        db.read_parquet([str(p) for p in members]).create_view('cost_members',replace=True)
        db.read_parquet([str(p) for p in frequencies]).create_view('cost_frequencies',replace=True)
        matched,missing=db.execute('''SELECT count(*),count(*) FILTER(WHERE df IS NULL)
            FROM cost_members LEFT JOIN cost_frequencies USING(value)''').fetchone()
        if missing:
            raise ValueError('Column value absent from frequency snapshot')
        observed_memberships+=matched
        observed_values+=db.execute('SELECT count(*) FROM cost_frequencies').fetchone()[0]
        db.execute('''COPY (SELECT column_id,table_id,distinct_count,sum(df)::BIGINT expected_postings
            FROM cost_members JOIN cost_frequencies USING(value) GROUP BY ALL)
            TO ? (FORMAT PARQUET,COMPRESSION ZSTD)''',[str(partial/f'{bucket}.parquet')])
        progress(f'Posting cost partition {bucket+1}/{partitions}')
    expected_memberships=db.execute('SELECT sum(distinct_count) FROM c').fetchone()[0]
    expected_values=db.execute('SELECT count(*) FROM f').fetchone()[0]
    if (observed_memberships,observed_values)!=(expected_memberships,expected_values):
        raise ValueError('Cost partition copies lost rows')
    db.read_parquet(str(partial/'*.parquet')).create_view('partial_costs')
    db.execute(f'''COPY (SELECT *,hash(column_id)%{partitions} bucket FROM partial_costs)
        TO ? (FORMAT PARQUET,PARTITION_BY(bucket),COMPRESSION ZSTD,ROW_GROUP_SIZE 8192)''',
        [str(base/'column-parts')])
    final=base/'complete';final.mkdir()
    for bucket in range(partitions):
        files=list((base/'column-parts'/f'bucket={bucket}').glob('*.parquet'))
        if not files:
            continue
        db.read_parquet([str(p) for p in files]).create_view('column_cost_parts',replace=True)
        db.execute('''COPY (SELECT column_id,table_id,distinct_count,
            sum(expected_postings)::BIGINT expected_postings FROM column_cost_parts GROUP BY ALL)
            TO ? (FORMAT PARQUET,COMPRESSION ZSTD)''',[str(final/f'{bucket}.parquet')])
        progress(f'Column cost reconciliation {bucket+1}/{partitions}')
    db.read_parquet(str(final/'*.parquet')).create_view('costs')
    count,total=db.execute('SELECT count(*),sum(expected_postings) FROM costs').fetchone()
    expected_count=db.execute('SELECT count(*) FROM c WHERE distinct_count>0').fetchone()[0]
    expected_total=db.execute('SELECT sum(df*df) FROM f').fetchone()[0]
    if count!=expected_count or total!=expected_total:
        raise ValueError('Partitioned column costs do not reconcile')
    return {'method':'complete value partitions followed by complete column partitions','partitions':partitions,
            'memberships':observed_memberships,'vocabulary':observed_values,
            'nonempty_columns':count,'sum_expected_postings':total}


def index_statistics(client, source, manifest):
    identities=load_indexes(source,manifest)
    output={}
    for role,identity in identities.items():
        verify_role(client,manifest,role,identity)
        expected=manifest['totals']['nonempty_columns' if role=='exact' else 'accepted_tables']
        count=checked_count(client,identity['index'],{'match_all':{}})
        ignored=checked_count(client,identity['index'],{'exists':{'field':'_ignored'}})
        if count!=expected or ignored:
            raise ValueError(f'Index {role} does not reconcile')
        stats=client.indices.stats(index=identity['index'],metric='store,docs,segments')['indices'][identity['index']]['primaries']
        output[role]={'index':identity['index'],'uuid':identity['uuid'],'documents':count,
                      'expected_documents':expected,'ignored':ignored,'primaries':dict(stats)}
    return output


def render_diagnostics(deep, output):
    cards=[]
    fig,axes=plt.subplots(1,2,figsize=(12,6))
    indexes=deep['index_statistics']
    roles=list(indexes)
    axes[0].bar(roles,[indexes[r]['documents'] for r in roles],color='#277b9e')
    axes[0].set_ylabel('Documenti verificati; unità diverse per ruolo')
    axes[1].bar(roles,[indexes[r]['primaries']['store']['size_in_bytes']/2**20 for r in roles],color='#277b9e')
    axes[1].set_ylabel('Store primario Elasticsearch (MiB, istante osservato)')
    fig.suptitle('I01 · Quanto contengono i nuovi indici?')
    note='Exact: colonne non vuote; catalog: tabelle. UUID e snapshot verificati; zero campi ignorati. Store soggetto a merge interni.'
    fig.text(.04,.02,note,fontsize=8)
    fig.tight_layout(rect=(0,.08,1,.95))
    for extension in ('png','svg'):
        fig.savefig(output/f'I01_indexes.{extension}',dpi=150)
    plt.close(fig)
    cards.append({'id':'I01_indexes','title':'Quanto contengono i nuovi indici?','explanation':note})
    probes=deep['expected_probe_contributions']
    fig,axes=plt.subplots(1,2,figsize=(14,8),sharey=True)
    left=[0]*len(probes)
    for label,counts,color in (
        ('Valore principale',[p['top_values'][0]['df'] if p['top_values'] else 0 for p in probes],'#277b9e'),
        ('Altri fra i primi 10',[sum(v['df'] for v in p['top_values'][1:]) for p in probes],'#75a9bb'),
        ('Resto dei distinti',[p['expected_postings']-sum(v['df'] for v in p['top_values']) for p in probes],'#bc7140')):
        axes[0].barh(range(len(probes)),counts,left=left,label=label,color=color)
        shares=[count/p['expected_postings'] if p['expected_postings'] else 0 for count,p in zip(counts,probes)]
        offsets=[count/p['expected_postings'] if p['expected_postings'] else 0 for count,p in zip(left,probes)]
        axes[1].barh(range(len(probes)),shares,left=offsets,label=label,color=color)
        left=[a+b for a,b in zip(left,counts)]
    axes[0].set_yticks(range(len(probes)),[f'S{i+1:02}' for i in range(len(probes))])
    axes[0].set_xlabel('Posting logiche attese (somma df)')
    axes[1].set_xlabel('Quota del costo della singola colonna')
    axes[1].xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    fig.legend(*axes[1].get_legend_handles_labels(),loc='upper center',
               bbox_to_anchor=(.5,.93),ncol=3,fontsize=9)
    fig.suptitle('D12 · Quali valori dominano il costo atteso?')
    note='Suggerimenti deterministici per strato, seed 42. Non sono le query pilot/finali: candidati non ancora verificati. ID e contributi negli aggregati.'
    fig.text(.03,.02,note,fontsize=8)
    fig.tight_layout(rect=(0,.08,1,.86))
    for extension in ('png','svg'):
        fig.savefig(output/f'D12_probe_costs.{extension}',dpi=150)
    plt.close(fig)
    cards.append({'id':'D12_probe_costs','title':'Quali valori dominano il costo atteso?','explanation':note})
    return cards


def build(source, output, url, *, allow_fixture=False):
    source,output=source.resolve(),output.resolve()
    if output.exists() or output==source or source in output.parents or output in source.parents:
        raise ValueError('Choose a new independent output directory')
    started=time.perf_counter()
    with Snapshot(source) as checked, client_for(url) as client:
        manifest=checked.manifest
        if manifest['input']['scope']!='full' and not allow_fixture:
            raise ValueError('Full corpus required')
        derived=source/'description-inputs'
        verify_descriptions(checked,derived)
        source_files=[source/'manifest.json',source/'indexes.json',
                      *(source/name for name in manifest['artifacts']),
                      derived/'manifest.json',derived/'description_inputs.parquet']
        stamps={p:(p.stat().st_size,p.stat().st_mtime_ns) for p in source_files}
        inputs={p.relative_to(source).as_posix():digest(p) for p in source_files}
        before=index_statistics(client,source,manifest)
        output.mkdir(parents=True)
        work=output/'_work'
        progress('Exact coordinate uniqueness audit')
        audit=coordinate_audit(source,work)
        with connect_analytics(work/'spill','512MB',2) as db:
            for view,name in zip(('r','t','c','x','f'),('registry','catalog','columns','cells','frequencies'),strict=True):
                db.read_parquet(str(source/f'{name}.parquet')).create_view(view)
            progress('Recompute full distributions and issue counts')
            overview,issues=overview_aggregates(db,manifest)
            cost_audit=partitioned_costs(db,work)
            progress('Recompute complete deepening aggregates')
            deep=snapshot_aggregates(db,manifest,coordinates_verified=True,costs_precomputed=True)
            deep['cost_audit']=cost_audit
            expected_populations={'rows_per_table':deep['totals']['accepted_tables'],
                'columns_per_table':deep['totals']['accepted_tables'],
                'nulls_per_table':deep['totals']['accepted_tables'],
                'distinct_per_column':deep['totals']['columns'],
                'posting_length':deep['totals']['vocabulary'],
                'uniqueness':deep['totals']['nonempty_columns']}
            for name,expected in expected_populations.items():
                if overview['distributions'][name]['n']!=expected:
                    raise ValueError(f'Distribution population mismatch: {name}')
            for name,expected in (('shape_log2_bins',deep['totals']['accepted_tables']),
                                  ('key_categories',deep['totals']['columns']),
                                  ('key_map_tenths',deep['totals']['nonempty_columns'])):
                if sum(row['n'] for row in deep[name])!=expected:
                    raise ValueError(f'Deepening population mismatch: {name}')
            db.read_parquet(str(derived/'description_inputs.parquet')).create_view('descriptions')
            deep['description_status']=rows(db,'SELECT status,skip_reason,count(*) n FROM descriptions GROUP BY ALL ORDER BY status,skip_reason')
            deep['coordinate_audit']=audit
            deep['index_statistics']=before
            top_probes=[]
            progress('Read complete postings from the current exact index')
            from src.index.postings import ElasticBackend
            from src.search.contracts import Metrics
            from src.lexical.indexes import VerifiedSession
            backend=ElasticBackend(client,before['exact']['index'],page_size=4000)
            metrics=Metrics()
            with backend.snapshot(metrics) as session:
                verified=VerifiedSession(session,checked.store,float('inf'))
                # Value-level diagnostics; not selected column queries or a benchmark.
                candidates=[overview['top_values'][0]]
                for frequency in (1,10,100):
                    candidates+=rows(db,f'SELECT value,df document_frequency FROM f WHERE df={frequency} ORDER BY value LIMIT 1')
                for item in candidates:
                    tick=time.perf_counter()
                    actual=sum(len(page) for page in verified.posting_pages(item['value']))
                    if actual!=item['document_frequency']:
                        raise ValueError('Live posting frequency differs from current Parquet')
                    top_probes.append({'value':item['value'],'expected':item['document_frequency'],
                                       'observed':actual,'seconds':time.perf_counter()-tick})
            deep['index_value_probes']={'measurements':top_probes,'metrics':transport_metrics(metrics,top_probes),
                'population':f'{len(top_probes)} deterministic value-level diagnostics, full posting reads',
                'cache':'uncontrolled, one pass; diagnostic timings, not a latency benchmark'}
            # Logical contributions for suggestions, no candidate eligibility claims.
            contributions=[]
            selected=[probe['column_id'] for probe in deep['screening_suggestions']]
            if selected:
                marks=','.join('?' for _ in selected)
                db.execute(f'''CREATE TEMP TABLE suggestion_values AS SELECT column_id,
                    unnest(values) AS value FROM c WHERE column_id IN ({marks})''',selected)
                value_rows=rows(db,'''SELECT s.column_id,s.value,f.df FROM suggestion_values s
                    JOIN f USING(value) QUALIFY row_number() OVER(PARTITION BY s.column_id
                    ORDER BY f.df DESC,s.value)<=10 ORDER BY s.column_id,f.df DESC,s.value''')
                for probe in deep['screening_suggestions']:
                    values=[{'value':item['value'],'df':item['df']} for item in value_rows if item['column_id']==probe['column_id']]
                    contributions.append({'column_id':probe['column_id'],'expected_postings':probe['expected_postings'],'top_values':values})
            deep['expected_probe_contributions']=contributions
        after=index_statistics(client,source,manifest)
        if any(before[role]['uuid']!=after[role]['uuid'] for role in before):
            raise ValueError('Index identity changed')
        if any((p.stat().st_size,p.stat().st_mtime_ns)!=stamp for p,stamp in stamps.items()):
            raise ValueError('Input artifacts changed')
        progress('Render all full and deepening figures')
        write(output/'full_aggregates.json',overview)
        totals=deep['totals']
        totals['undefined_null_fraction_tables']=totals['accepted_tables']-overview['distributions']['null_fraction']['n']
        summary={'scope':'full','totals':totals,'issues':issues,
                 'artifact_sha256':{str(output/'full_aggregates.json'):digest(output/'full_aggregates.json')}}
        write(output/'full_summary.json',summary)
        gallery=work/'overview-render'
        rendered=render_overview(output/'full_aggregates.json',output/'full_summary.json',gallery,
                                 source_label=f'Nuovi Parquet {manifest["generation"]}')
        for image in gallery.iterdir():
            if image.suffix in {'.png','.svg'}:
                shutil.move(str(image),str(output/image.name))
        cards=rendered['charts']
        top_shape={'scope':manifest['input']['scope'],'raw_sha256':manifest['raw_sha256'],'totals':totals,
            'index_statistics':before,
            'issues_nonexclusive':issues,'concentration_denominator':totals['distinct_memberships'],
            'concentration_top_only':[]}
        cumulative=0
        for rank,item in enumerate(overview['top_values'],1):
            cumulative+=item['document_frequency']
            top_shape['concentration_top_only'].append([rank,cumulative/totals['distinct_memberships']])
        cards+=render_deep(top_shape,output)+render_deep(deep,output)+render_diagnostics(deep,output)
        write(output/'deepening_aggregates.json',deep)
        write(output/'index_statistics.json',{'indexes':after,'value_probes':deep['index_value_probes']})
        sections=''.join(f'<section><h2>{html.escape(card["title"])}</h2><img src="{card["id"]}.svg"><p>{html.escape(card["explanation"])}</p><a href="{card["id"]}.png">PNG</a></section>' for card in sorted(cards,key=lambda item:item['id']))
        page='<!doctype html><html lang="it"><meta charset="utf-8"><title>Analisi full · '+html.escape(manifest['generation'])+'</title><style>body{font:16px/1.5 system-ui;max-width:1150px;margin:30px auto}img{width:100%}section{margin:40px 0}</style>'
        page+='<h1>Statistiche full e deepening · '+html.escape(manifest['generation'])+'</h1><p>Tutte le misure sono rigenerate dai nuovi Parquet e dai due indici verificati. Percentili esatti quantile_cont; popolazione full. I tempi delle letture diagnostiche non sono benchmark. Latenze di query e join verificati richiedono esperimenti e giudizi separati.</p>'+sections+'</html>'
        (output/'index.html').write_text(page,encoding='utf-8')
        record={'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':'passed',
            'generation':manifest['generation'],'scope':manifest['input']['scope'],
            'raw_sha256_recorded_only':manifest['raw_sha256'],'raw_read':False,
            'inputs_root':str(source),'inputs':inputs,'indexes':after,
            'coordinate_audit':audit,'charts':cards,'chart_count':len(cards),
            'configuration':{'memory_limit':'512MB','threads':2,'percentiles':'exact quantile_cont',
                              'source_policy':'only the supplied generation and its verified physical indexes'},
            'python':platform.python_version(),'duckdb':duckdb.__version__,'matplotlib':matplotlib.__version__,
            'git_revision':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            'code_sha256':{p.name:digest(p) for p in (Path(__file__),Path(__file__).with_name('deep_analysis.py'),Path(__file__).with_name('render_overview.py'),Path(__file__).with_name('generate_statistics.py'))},
            'elapsed_seconds':time.perf_counter()-started,
            'limitations':['No prior report or prior Parquet input.',
                'No relevance judgments, query latency campaign or confirmed join measured.',
                'Raw ingestion statistics are reconstructed from the current registry, not a raw rescan.'],
            'outputs':{p.name:digest(p) for p in sorted(output.iterdir()) if p.is_file() and p.name!='manifest.json'}}
        write(output/'manifest.json',record)
        progress(f'Complete: {len(cards)} charts in {output}')
        return record


def refresh_publication(source, output, url):
    """Refresh presentation of this run's verified new aggregates only."""
    source,output=source.resolve(),output.resolve()
    record_path=output/'manifest.json'
    record=json.loads(record_path.read_text(encoding='utf-8'))
    previous=digest(record_path)
    if source!=Path(record['inputs_root']).resolve() or record['status']!='passed':
        raise ValueError('Publication must belong to this exact verified generation')
    for name,expected in record['outputs'].items():
        if digest(output/name)!=expected:
            raise ValueError(f'Analysis output changed: {name}')
    with Snapshot(source) as checked,client_for(url) as client:
        if checked.identity!=record['inputs']['manifest.json']:
            raise ValueError('Source snapshot changed')
        current=index_statistics(client,source,checked.manifest)
        if any(current[role]['uuid']!=record['indexes'][role]['uuid'] for role in current):
            raise ValueError('Source physical index changed')
        deep=json.loads((output/'deepening_aggregates.json').read_text(encoding='utf-8'))
        probes=deep['index_value_probes']
        probes['metrics']=transport_metrics(probes['metrics'],probes['measurements'])
        replacements=render_deep(deep,output)+render_diagnostics(deep,output)
        record['charts']=[next((new for new in replacements if new['id']==card['id']),card)
                          for card in record['charts']]
        write(output/'deepening_aggregates.json',deep)
        write(output/'index_statistics.json',{'indexes':record['indexes'],'value_probes':probes})
        record.setdefault('publication_history',[]).append({'previous_manifest_sha256':previous,
            'created_at_utc':datetime.now(timezone.utc).isoformat(),
            'git_revision':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            'code_sha256':{p.name:digest(p) for p in (Path(__file__),Path(__file__).with_name('deep_analysis.py'))},
            'reason':'Improve figure legends and cost contributions; expose measured transport counters only. All full aggregates and original measurements unchanged.'})
        record['outputs']={p.name:digest(p) for p in sorted(output.iterdir())
                           if p.is_file() and p.name!='manifest.json'}
        write(record_path,record)
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--url',default='http://127.0.0.1:9220')
    parser.add_argument('--refresh-publication',action='store_true')
    args=parser.parse_args()
    if args.refresh_publication:
        refresh_publication(args.source,args.output,args.url)
    else:
        build(args.source,args.output,args.url)


if __name__=='__main__':
    main()
