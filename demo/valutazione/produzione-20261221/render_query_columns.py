"""Render exact frozen query values as table images, at most eight values."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent/'query-columns'
OUT.mkdir(exist_ok=True)
queries=pq.read_table(ROOT/'results/validation/local/evaluation/m7-twenty-query-pools-20261219/queries.parquet').to_pylist()
manifest=[]
for qid in ('T06','T11','T13'):
    q=next(x for x in queries if x['query_id']==qid)
    values=q['values'][:8]
    assert len(values)<=8 and len(values)==len(set(values))
    fig,ax=plt.subplots(figsize=(6,6),dpi=180)
    fig.patch.set_facecolor('white');ax.axis('off')
    title=q['title'].replace('_',' ')
    if qid=='T13': title='88 modern constellations\nin different languages'
    fig.text(.055,.945,title,ha='left',va='top',fontsize=18,color='#112A41',fontweight='bold',fontfamily='DejaVu Sans')
    table=ax.table(cellText=[[v] for v in values],colLabels=[q['header']],cellLoc='left',colLoc='left',bbox=[.01,.12,.98,.69])
    table.auto_set_font_size(False);table.set_fontsize(20)
    for (r,c),cell in table.get_celld().items():
        cell.set_edgecolor('white');cell.set_linewidth(1.5)
        cell.set_facecolor('#096E80' if r==0 else ('#F0F6F8' if r%2 else '#E0EDF1'))
        cell.set_text_props(color='white' if r==0 else '#112A41',weight='bold' if r==0 else 'normal',fontfamily='DejaVu Sans')
        cell.PAD=.05
    fig.text(.055,.075,f"{len(values)} di {q['distinct_count']} valori distinti",ha='left',fontsize=12,color='#4C6270')
    fig.subplots_adjust(left=.045,right=.955,bottom=.07,top=.93)
    path=OUT/f'{qid}.png';fig.savefig(path,dpi=180);plt.close(fig)
    manifest.append(dict(query_id=qid,column_id=q['column_id'],title=q['title'],header=q['header'],distinct_count=q['distinct_count'],shown_values=values,image=str(path.resolve())))
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(images=len(manifest),max_values=max(len(x['shown_values']) for x in manifest))))
