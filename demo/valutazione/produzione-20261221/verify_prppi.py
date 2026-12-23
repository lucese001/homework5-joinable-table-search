"""Readback and full-deck rendering for the native-only PPI revision."""
import json
from pathlib import Path
import pymupdf
from PIL import Image, ImageDraw

base=Path(__file__).parent
raw=json.loads((base/'raw-prppi-output.json').read_text(encoding='utf-8'))['structuredContent']
slides=raw['slides']
out=base/'prppi-render'
out.mkdir(exist_ok=True)
doc=pymupdf.open(base/'prppi-qa.pdf')
assert len(doc)==len(slides)==49
for page,slide in zip(doc,slides):
    page.get_pixmap(matrix=pymupdf.Matrix(1.25,1.25)).save(out/(slide['objectId']+'.png'))
for start in range(0,len(slides),8):
    sheet=Image.new('RGB',(1600,1900),'#ddd');draw=ImageDraw.Draw(sheet)
    for j,s in enumerate(slides[start:start+8]):
        im=Image.open(out/(s['objectId']+'.png'));im.thumbnail((790,445))
        x,y=(j%2)*800,(j//2)*475
        sheet.paste(im,(x,y+25));draw.text((x+5,y+5),f"{start+j+1}: {s['objectId']}",fill='black')
    sheet.save(out/f'contact-{start//8+1}.png')
def texts(s): return [''.join(t.get('textRun',{}).get('content','') for t in e.get('shape',{}).get('text',{}).get('textElements',[])).strip() for e in s.get('pageElements',[])]
byid={s['objectId']:s for s in slides}
metrics=json.loads((base/'native-revision-data.json').read_text(encoding='utf-8'))['metrics']
for measure,ids,title in [('precision',['eval_06','eval_06b'],'Precision'),('recall',['eval_recall','eval_recall_ci'],'Recall')]:
    for sid in ids:
        ts=texts(byid[sid])
        assert title in ts
        assert sum(t=='Scuro: @10 · chiaro: @20' for t in ts)==2
        for r in metrics:
            if int(r['k']) in [10,20]: assert f"{100*float(r[measure]):.1f}".replace('.',',') in ts
        assert any('TP@k / (TP@k + '+('FP@k' if measure=='precision' else 'FN@k')+')' in t for t in ts)
for sid in ['eval_04','eval_ppi_example']:
    s=byid[sid]
    assert any('bullet' in t.get('paragraphMarker',{}) for e in s['pageElements'] for t in e.get('shape',{}).get('text',{}).get('textElements',[]))
assert len([e for e in byid['eval_ppi_example']['pageElements'] if 'table' in e])==2
assert slides[20]['objectId']=='eval_04' and slides[21]['objectId']=='eval_ppi_example'
alltext='\n'.join(t for s in slides for t in texts(s))
assert '\ufffd' not in alltext
assert 'P@k = T/(Qk)' not in alltext and 'Recall@k = T/R' not in alltext
assert 'Quello che nascondono le metriche' not in alltext
result={'slides':len(slides),'rendered_pages':len(doc),'precision_recall':'Join and Semantica panels; paired @10/@20; all source values found','classical_formulas':True,'ppi_native_bullets':True,'ppi_example_native_tables':2,'unchanged_inputs':'same frozen metrics and existing human example; no new measurements'}
(base/'verification-prppi.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
