"""Read frozen evidence and prepare a Slides-only revision (no PPT export)."""
import json,sqlite3,csv,hashlib
from pathlib import Path
from collections import Counter
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pyarrow.parquet as pq

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LOCAL=ROOT/'results/validation/local/evaluation'
METRICS=ROOT/'results/validation/evaluation-after-top10-census-20261221/metrics.json'
m=json.loads(METRICS.read_text(encoding='utf-8'))
pool=pq.read_table(LOCAL/'m7-twenty-query-pools-20261219/pool.parquet').to_pylist()
queries={q['query_id']:q for q in pq.read_table(LOCAL/'m7-twenty-query-pools-20261219/queries.parquet').to_pylist()}
runs=pq.read_table(LOCAL/'m7-twenty-query-pools-20261219/runs.parquet').to_pylist()
human={}
for name in ['m7-audit-twenty-20261219','top10-completion-20261220']:
    db=sqlite3.connect((LOCAL/name/'queue.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    human.update({(q,c):(y,s) for q,c,y,s in db.execute('SELECT t.query_id,t.candidate_id,f.label,f.semantic_label FROM tasks t JOIN final_judgments f USING(task_id)')})
examples=[]
for qid in ['T06','T11','T07']:
    q=queries[qid]
    vals=([v for v in q['values'] if v.isdigit()] if qid=='T07' else q['values'])[:5]
    counts={}
    for engine in ['lexical','semantic']:
        rows=[r for r in runs if r['query_id']==qid and r['engine']==engine and r['rank']<=10]
        assert len(rows)==10 and all((qid,r['candidate_column_id']) in human for r in rows)
        p=next(x for x in m['rubrics']['semantic_relevance']['engines'][engine]['10']['per_query'] if x['query_id']==qid)
        counts[engine]=dict(join=sum(human[qid,r['candidate_column_id']][0] for r in rows),semantic=sum(human[qid,r['candidate_column_id']][1] for r in rows),semantic_ndcg=p['estimates']['ppi']['ndcg_raw'])
    examples.append(dict(query_id=qid,title=q['title'],header=q['header'],column_id=q['column_id'],values=vals,counts=counts))

counts=Counter('head' if r['layer']=='H0' else 'engines' if r['stratum'].startswith('engine:') else 'aux' if r['stratum'].startswith('aux:') else 'residual' for r in pool)
assert counts==dict(head=1395,engines=4956,aux=1322,residual=327) and sum(counts.values())==8000
labels=['Testa · unione top 30','Motori · rank 31–500','Grafo e cluster','Residuo']
keys=['head','engines','aux','residual'];colors=['#096E80','#71A8BA','#EA7936','#CBDDE4']
fig,ax=plt.subplots(figsize=(6,4.8),dpi=180)
wedges,_,_=ax.pie([counts[k] for k in keys],colors=colors,startangle=90,counterclock=False,
    autopct=lambda p:f'{p:.1f}%'.replace('.',','),pctdistance=.75,textprops=dict(fontsize=13,color='#112A41'),wedgeprops=dict(edgecolor='white',linewidth=2))
ax.axis('equal');ax.set_position([.12,.29,.76,.66])
fig.legend(wedges,[f'{label} · {counts[k]:,}'.replace(',','.') for label,k in zip(labels,keys)],loc='lower center',frameon=False,fontsize=12,ncol=1,bbox_to_anchor=(.5,.015))
pie=HERE/'pool-provenance.png';fig.savefig(pie,dpi=180,facecolor='white');plt.close(fig)

ideal={}
for rubric in ['joinability','semantic_relevance']:
    for k in [10,20]:
        qs=m['rubrics'][rubric]['engines']['lexical'][str(k)]['per_query']
        qs=[q for q in qs if not(rubric=='joinability' and q['query_id']=='T07')]
        terms=[]
        for q in qs:
            observed=[v[0 if rubric=='joinability' else 1] for (qid,c),v in human.items() if qid==q['query_id']]
            positive=sum(observed);negative=len(observed)-positive
            r=min(400-negative,max(positive,q['estimates']['ppi']['R_raw']))
            lo,hi=q['R_ci'];terms.append((min(k,r),min(k,lo),min(k,hi)))
        ideal[f'{rubric}_{k}']=dict(estimate=sum(t[0] for t in terms)/(len(qs)*k),low=sum(t[1] for t in terms)/(len(qs)*k),high=sum(t[2] for t in terms)/(len(qs)*k),queries=len(qs))
        assert ideal[f'{rubric}_{k}']['low']<=ideal[f'{rubric}_{k}']['estimate']<=ideal[f'{rubric}_{k}']['high']

data=dict(examples=examples,pool_counts=dict(counts),pool_pie=str(pie.resolve()),ideal_precision=ideal,
    metrics=list(csv.DictReader(METRICS.with_suffix('.csv').open())),
    sources=dict(metrics_sha256=hashlib.sha256(METRICS.read_bytes()).hexdigest()),
    ideal_definition='mean_q min(k,R_q)/k on the same query set as the precision; PPI totals projected only to physical human-label bounds; CI from monotone propagation of validated simultaneous R intervals')
(HERE/'native-revision-data.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(examples=[dict(query=x['query_id'],values=x['values'],counts=x['counts']) for x in examples],pool=dict(counts),ideal_precision=ideal),ensure_ascii=True))
