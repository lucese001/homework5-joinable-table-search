"""Read-only comparison of native chart endpoints with frozen design intervals."""
import csv, json, math
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[2]
live = json.loads((here/'live-ci-audit.json').read_text(encoding='utf-8'))['structuredContent']
slides = {s['objectId']:s for s in live['slides']}
rows = list(csv.DictReader((root/'results/validation/evaluation-after-top10-census-20261221/metrics.csv').open()))
full = json.loads((root/'results/validation/evaluation-after-top10-census-20261221/metrics.json').read_text())
checks = []

def text(e):
    return ''.join(t.get('textRun',{}).get('content','') for t in e.get('shape',{}).get('text',{}).get('textElements',[])).strip()

def geometry(e):
    t,s=e['transform'],e['size']
    assert t['unit']=='EMU'
    return (t['translateX']/12700,t['translateY']/12700,
            s['width']['magnitude']*t['scaleX']/12700,
            s['height']['magnitude']*t['scaleY']/12700)

def caps(sid, origin, y, cap):
    found=[]
    for e in slides[sid]['pageElements']:
        if 'shape' not in e or text(e): continue
        x,ey,w,h=geometry(e)
        if math.isclose(ey,y,abs_tol=.02) and math.isclose(w,1.3,abs_tol=.02) and math.isclose(h,12,abs_tol=.02) and origin-.1<=x<=origin+246+.1:
            found.append((x-origin)/246*cap)
    return sorted(found)

for metric,sid in [('ndcg','eval_ndcg_with_ci'),('precision','eval_06b'),('recall','eval_recall_ci')]:
    for rubric,origin in [('joinability',156),('semantic_relevance',600)]:
        for j,engine in enumerate(['lexical','semantic','hybrid']):
            for k in ([10] if metric=='recall' else [10,20]):
                row=next(r for r in rows if r['rubric']==rubric and r['engine']==engine and int(r['k'])==k)
                expected=[float(row[metric+'_low']),float(row[metric+'_high'])]
                y=(244+55*j) if metric=='recall' else (236+66*j+(23 if k==20 else 0))
                found=caps(sid,origin,y,.125 if metric=='recall' else 1)
                degenerate=math.isclose(*expected,abs_tol=1e-10)
                if degenerate:
                    assert not found,(metric,rubric,engine,k,found)
                else:
                    assert len(found)==2,(metric,rubric,engine,k,found)
                    assert all(math.isclose(a,b,abs_tol=1e-7) for a,b in zip(found,expected)),(found,expected)
                checks.append(dict(metric=metric,rubric=rubric,engine=engine,k=k,
                                   expected=expected,live_caps=found,degenerate=degenerate))

maximum=json.loads((root/'demo/valutazione/recall-top10-20261221/maximum.json').read_text())
for rubric,origin in [('joinability',156),('semantic_relevance',600)]:
    found=caps('eval_recall_ci',origin,409,.125)
    expected=maximum[rubric]['ci']
    assert len(found)==2 and all(math.isclose(a,b,abs_tol=1e-7) for a,b in zip(found,expected))
    checks.append(dict(metric='maximum_recall',rubric=rubric,k=10,expected=expected,live_caps=found,degenerate=False))

normal=[]
for rubric,b in full['rubrics'].items():
    for engine,c in b['engines'].items():
        v=c['20'];n=v['normal_precision_sensitivity']
        normal.append(dict(rubric=rubric,engine=engine,point=n['point'],normal_ci=n['ci'],
                           design_ci=v['selected_precision']['ci95_simultaneous']))
result=dict(status='pass',presentation_id=live['presentationId'],revision=live['revisionId'],
            compared=len(checks),displayed_nondegenerate=sum(not c['degenerate'] for c in checks),
            exact_quantities=sum(c['degenerate'] for c in checks),checks=checks,
            normal_precision20_sensitivity=normal)
(here/'live-ci-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ['checks','normal_precision20_sensitivity']},indent=2))
print(json.dumps(normal,indent=2))
