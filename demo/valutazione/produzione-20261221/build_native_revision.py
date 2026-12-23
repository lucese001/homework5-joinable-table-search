"""Generate bounded native edits for query tables, pool provenance, and metrics."""
import json,copy,sys,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('presentation_helpers',ROOT/'scripts/evaluation/build_results_slides.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
raw=json.loads((HERE/'raw-before-formula-revision.json').read_text(encoding='utf-8'))['structuredContent']
data=json.loads((HERE/'native-revision-data.json').read_text(encoding='utf-8'))
slides={s['objectId']:s for s in raw['slides']}
req=b.REQ
notes={}
clone_id='eval_ndcg_with_ci'
source=slides['eval_05']
mapping={source['objectId']:clone_id,**{e['objectId']:f'{clone_id}_t{i}' for i,e in enumerate(source['pageElements'])}}
duplicate={'duplicateObject':dict(objectId=source['objectId'],objectIds=mapping)}
clone=copy.deepcopy(source);clone['objectId']=clone_id
for e in clone['pageElements']:e['objectId']=mapping[e['objectId']]
slides[clone_id]=clone

def add(k,v):b.add(k,v)
def color(hex):return b.rgb(hex)
def shape_text(e):return ''.join(t.get('textRun',{}).get('content','') for t in e.get('shape',{}).get('text',{}).get('textElements',[])).strip()
def replace(e,txt,size=None):
    oid=e['objectId'];run=next((x['textRun'] for x in e['shape']['text']['textElements'] if x.get('textRun',{}).get('content','').strip()),None)
    style={k:v for k,v in run['style'].items() if k in ['fontFamily','fontSize','bold','italic','foregroundColor','weightedFontFamily','underline']}
    if size:style['fontSize']=dict(magnitude=size,unit='PT')
    add('deleteText',dict(objectId=oid,textRange=dict(type='ALL')));add('insertText',dict(objectId=oid,insertionIndex=0,text=txt))
    add('updateTextStyle',dict(objectId=oid,textRange=dict(type='ALL'),style=style,fields=','.join(style)))
def clean_body(sid,title=None,subtitle=None):
    s=slides[sid]
    if title:replace(s['pageElements'][2],title,34 if len(title)>48 else 36)
    if subtitle:replace(s['pageElements'][3],subtitle,19 if len(subtitle)>75 else 21)
    for e in s['pageElements'][7:]:add('deleteObject',dict(objectId=e['objectId']))
    # Leave room for equations above the template footer.
    for i,y in [(5,510),(6,514)]:
        t=copy.deepcopy(s['pageElements'][i]['transform']);t['translateY']=y*(12700 if t['unit']=='EMU' else 1)
        add('updatePageElementTransform',dict(objectId=s['pageElements'][i]['objectId'],applyMode='ABSOLUTE',transform=t))
def txt(sid,v,x,y,w,h,size=20,color=b.NAVY,bold=False,fill=None):return b.text(sid,v,x,y,w,h,size,color,bold,fill)
def row_table(sid,cells,x,y,widths,rowh=23,size=14):b.table(sid,cells,x,y,widths,rowh,size)

def query_table(sid,q):
    s=slides[sid]
    for e in s['pageElements']:
        if 'image'in e:add('deleteObject',dict(objectId=e['objectId']))
        if shape_text(e)=='Da 4 a 868 valori distinti':replace(e,'Bassa e alta cardinalità',23)
    title='North American Numbering Plan' if q['query_id']=='T07' else q['title']
    txt(sid,title,552,167,360,48,22,b.TEAL,True)
    oid=f'r2_{sid}_query_table'
    add('createTable',dict(objectId=oid,rows=6,columns=1,elementProperties=dict(pageObjectId=sid,size=dict(width=dict(magnitude=350,unit='PT'),height=dict(magnitude=198,unit='PT')),transform=b.transform(552,223))))
    add('updateTableColumnProperties',dict(objectId=oid,columnIndices=[0],tableColumnProperties=dict(columnWidth=dict(magnitude=350,unit='PT')),fields='columnWidth'))
    add('updateTableRowProperties',dict(objectId=oid,rowIndices=list(range(6)),tableRowProperties=dict(minRowHeight=dict(magnitude=32,unit='PT')),fields='minRowHeight'))
    for r,value in enumerate([q['header']]+q['values']):
        loc=dict(rowIndex=r,columnIndex=0)
        add('insertText',dict(objectId=oid,cellLocation=loc,insertionIndex=0,text=value))
        add('updateTextStyle',dict(objectId=oid,cellLocation=loc,textRange=dict(type='ALL'),style=dict(fontFamily=b.FONT,fontSize=dict(magnitude=19,unit='PT'),bold=r==0,foregroundColor=dict(opaqueColor=dict(rgbColor=color('FFFFFF' if r==0 else b.NAVY)))),fields='fontFamily,fontSize,bold,foregroundColor'))
    for r in range(6):
        add('updateTableCellProperties',dict(objectId=oid,tableRange=dict(location=dict(rowIndex=r,columnIndex=0),rowSpan=1,columnSpan=1),tableCellProperties=dict(tableCellBackgroundFill=dict(solidFill=dict(color=dict(rgbColor=color(b.TEAL if r==0 else (b.PALE if r%2 else 'E0EDF1'))),alpha=1)),contentAlignment='MIDDLE'),fields='tableCellBackgroundFill,contentAlignment'))
    add('updateTableBorderProperties',dict(objectId=oid,tableRange=dict(location=dict(rowIndex=0,columnIndex=0),rowSpan=6,columnSpan=1),borderPosition='ALL',tableBorderProperties=dict(tableBorderFill=dict(solidFill=dict(color=dict(rgbColor=color('FFFFFF')),alpha=1)),weight=dict(magnitude=1,unit='PT'),dashStyle='SOLID'),fields='tableBorderFill,weight,dashStyle'))
    le=q['counts']['lexical'];se=q['counts']['semantic']
    if q['query_id']=='T11':
        row_table(sid,[['Semantica','Lessicale','Semantico'],['Positivi /10',f"{le['semantic']}/10",f"{se['semantic']}/10"],['NDCG@10',b.pct(le['semantic_ndcg'],2)+'%',b.pct(se['semantic_ndcg'],2)+'%']],552,432,[112,119,119],21,13)
        txt(sid,'NDCG@10 = DCG@10 / IDCG@10',48,462,450,27,15,b.GRAY)
    else:
        row_table(sid,[['Join','Lessicale','Semantico'],['Corretti /10',f"{le['join']}/10",f"{se['join']}/10"]],552,438,[112,119,119],25,15)
    notes[sid]=f"Query {q['query_id']}: tabella nativa, cinque valori originali dal registro congelato, nessun conteggio di distinti. I voti umani restano invariati. Confronto lessicale/semantico: {le} / {se}. Per Megacity si riportano i giudizi di rilevanza semantica e la NDCG semantica, non il join. Formula NDCG per query: DCG/IDCG. Per le altre due query si mostra soltanto quanti risultati sono positivi per il join nella top10."

for sid,q in zip(['eval_02','eval_02_continents','eval_02_french'],data['examples']):query_table(sid,q)

sid='eval_03'
clean_body(sid,subtitle='Dalle fonti al pool: 8.000 coppie, deduplicate per query e candidata.')
for y,v,label in [(167,'8.000','coppie · 20 query × 400 candidate'),(274,'690','coppie umane · audit 420 + completamento 270'),(381,'481','coppie top 10 · tutte valutate dagli umani')]:
    txt(sid,v,48,y,410,58,43,b.TEAL,True);txt(sid,label,48,y+60,410,39,19,b.GRAY)
txt(sid,'Provenienza effettiva del pool',490,159,422,34,22,b.TEAL,True)
txt(sid,'Ogni coppia appartiene a un solo gruppo.',48,485,445,26,14,b.GRAY)
notes[sid]='Il pie chart mostra le quote osservate sulle8000coppie, non le quote nominali del solo H1: H0top30=1395(17,4375%); motori31–500=4956(61,95%); KG/cluster=1322(16,525%); residuo=327(4,0875%). H0 è l’unione delle teste dei tre motori. Le provenienze possono essere multiple, lo strato campionato è unico. 690coppieumane,481nell’unionetop10. Pool e voti invariati.'

def m(rub,e,k):return next(r for r in data['metrics'] if r['rubric']==rub and r['engine']==e and int(r['k'])==k)
def light(hex):
    return ''.join(f'{round(int(hex[i:i+2],16)*.45+255*.55):02X}' for i in [0,2,4])
def paired_panel(sid,title,x,y,metric,rubric=None,ci=False):
    w=420;left=x+108;span=246;cap=0.1 if metric=='recall' else 1.0
    txt(sid,title,x,y,w,30,24,b.TEAL,True)
    txt(sid,'Scuro: @10 · chiaro: @20' if rubric else 'Scuro: Join · chiaro: Semantica',x,y+34,w,24,14,b.GRAY)
    for tick in [0,cap/2,cap]:
        xx=left+span*tick/cap;b.box(sid,xx,y+65,.6,197,b.RULE)
        txt(sid,str(round(tick*100)),xx-22,y+265,44,22,12,b.GRAY)
    for i,(engine,label,ec) in enumerate(zip(b.ENGINES,b.LABELS,b.ENGINE_COLORS)):
        yy=y+73+i*66;txt(sid,label,x,yy+5,104,30,17,b.GRAY)
        for j in [0,1]:
            row=m(rubric,engine,10 if j==0 else 20) if rubric else m('joinability' if j==0 else 'semantic_relevance',engine,10)
            v=float(row[metric]);lo=float(row[metric+'_low']);hi=float(row[metric+'_high']);pos=yy+j*23
            b.box(sid,left,pos,max(1,span*v/cap),16,ec if j==0 else light(ec))
            if ci and hi-lo>1e-10:
                b.box(sid,left+lo*span/cap,pos+7,max(1,(hi-lo)*span/cap),1.6,b.NAVY)
                for z in [lo,hi]:b.box(sid,left+z*span/cap,pos+2,1.3,12,b.NAVY)
            txt(sid,b.pct(v),left+span+6,pos-5,60,25,17,b.NAVY,True)

for sid,ci in [('eval_06',False),('eval_06b',True)]:
    clean_body(sid,'Quello che nascondono le metriche','Precision@10 e Recall@10 · prima le stime, poi gli intervalli nella copia successiva.')
    paired_panel(sid,'Precision@10 (%)',48,161,'precision',ci=ci)
    paired_panel(sid,'Recall@10 (%)',492,161,'recall',ci=ci)
    txt(sid,'Precision ideale stimata · Join: 100% [98,4–100]',48,447,864,22,14,b.TEAL,True)
    txt(sid,'Semantica: 100% · ideale = media_q min(R_q,10) / 10',48,467,864,22,14,b.GRAY)
    txt(sid,'P@10 = T@10 / (Q × 10)',48,489,420,25,18,b.NAVY)
    txt(sid,'Recall@10 = T@10 / R',492,489,420,25,18,b.NAVY)
    txt(sid,'T: positivi recuperati; R: positivi nel pool. Precision Join: 19 query; Recall: 20.',48,516,700,18,11.5,b.GRAY)
    notes[sid]='Precision@10 e pooledRecall@10 nella stessa slide: due grafici, ciascuno con tre motori e due rubriche. Colore scuroJoin e chiaroSemantica. La PrecisionJoin escludeT07 e usa19query; tutte le Recall e Precisionsemantica usano20query. Formula P=T/(Qk), Recall=T/R, con T coerente con l’ambito del grafico. La testa è censita: tutti gli ICPrecision10 sono degeneri, nessuna barra artificiale. Gli ICRecall non nulli appaiono nella copia successiva. Precision ideale: media min(Rq,10)/10, stessi ambiti; puntoJoin100% con IC98,421–100, Sem100%esatta. Non è un ideale di Recall e non è una misura sul corpus. Gli IC sono quelli validati del disegno.'

for sid,ci in [('eval_05',False),(clone_id,True)]:
    clean_body(sid,'NDCG: qualità del ranking a 10 e 20','Due criteri di rilevanza; nella copia successiva compaiono gli intervalli.')
    paired_panel(sid,'Join · NDCG (%)',48,161,'ndcg','joinability',ci)
    paired_panel(sid,'Semantica · NDCG (%)',492,161,'ndcg','semantic_relevance',ci)
    txt(sid,'NDCG@k = (1/Q) Σ_q [ DCG_q@k / IDCG_q@k ]',48,452,864,29,19,b.NAVY)
    txt(sid,'DCG_q@k = Σ_(r=1..k) y_qr / log2(r+1)',48,482,864,27,17,b.NAVY)
    txt(sid,'IDCG: ordinamento ideale dei positivi disponibili. Media su 20 query; y è binario.',48,513,700,20,12,b.GRAY)
    notes[sid]='NDCGmacrobinaria,20query, punti@10scuri e@20chiari. Il primo passaggio mostrai punti,il successivo mostra tutti gli IC non degeneri. NDCGjoin@10 mantiene IC per l’ideale delle queryT07/T18/T19; semantica@10èesatta. @20entrambeincerte. Formula mediaqDCGq/IDCGq,DCGsommarilevanza/log2(r+1). I limiti sono quelli validati, non una normale a varianza osservata nulla. IDCGusa min(Rq,k) positivi. Nessun testappaiatodidifferenza inferito dagli IC.'

# Add compact metric definitions to result tables in the hidden appendix.
for sid in ['eval_a02','eval_a03']:
    txt(sid,'P@k = T/(Qk)   ·   Recall@k = T/R   ·   NDCG@k = media_q(DCG_q/IDCG_q)',48,475,864,24,14,b.NAVY)
    txt(sid,'DCG_q@k = Σ_(r=1..k) y_qr / log2(r+1)',48,500,700,23,14,b.GRAY)
    for i,y in [(5,510),(6,514)]:
        t=copy.deepcopy(slides[sid]['pageElements'][i]['transform']);t['translateY']=y*(12700 if t['unit']=='EMU' else 1)
        add('updatePageElementTransform',dict(objectId=slides[sid]['pageElements'][i]['objectId'],applyMode='ABSOLUTE',transform=t))

# Definitions also accompany the short metric references in explanatory slides.
txt('eval_08','Recall@k = positivi recuperati / positivi nel pool',48,514,700,22,14,b.GRAY)
for sid in ['eval_09','eval_a01']:
    txt(sid,'P@k = T/(Qk) · Recall@k = T/R · NDCG@k = media_q(DCG_q/IDCG_q)',48,493,700,27,13.5,b.GRAY)

# Keep the user's terminology throughout visible and hidden slide text.
for old,new in [('Joinabilità','Join'),('joinabilità','join'),('JOINABILITÀ','JOIN')]:
    add('replaceAllText',dict(containsText=dict(text=old,matchCase=True),replaceText=new))

order=[s['objectId'] for s in raw['slides']];order.insert(order.index('eval_05')+1,clone_id)
out=dict(presentation_id=raw['presentationId'],duplicate=duplicate,requests=req,notes=notes,order=order,
    pool_pie=data['pool_pie'],pie_request={'createImage':dict(objectId='r2_pool_provenance',url=data['pool_pie'],elementProperties=dict(pageObjectId='eval_03',size=dict(width=dict(magnitude=390,unit='PT'),height=dict(magnitude=312,unit='PT')),transform=b.transform(506,194)))},
    scope='native Google Slides only; no PowerPoint generation',new_slide=clone_id)
(HERE/'native-revision-requests.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(requests=len(req),slides=len(order),new_slide=clone_id)))
