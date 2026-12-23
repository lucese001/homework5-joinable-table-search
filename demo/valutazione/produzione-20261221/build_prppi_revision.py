"""Native-only Precision/Recall and PPI revision; frozen measurements unchanged."""
import copy
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location('helpers', ROOT / 'scripts/evaluation/build_results_slides.py')
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
raw = json.loads((HERE / 'raw-before-prppi.json').read_text(encoding='utf-8'))['structuredContent']
data = json.loads((HERE / 'native-revision-data.json').read_text(encoding='utf-8'))
slides = {s['objectId']:s for s in raw['slides']}
b.uid = lambda sid: unique(sid)
counter = 0
def unique(sid):
    global counter
    counter += 1
    return f'prppi_{sid}_{counter:04d}'
def add(k,v): b.add(k,v)
def text(e): return ''.join(t.get('textRun',{}).get('content','') for t in e.get('shape',{}).get('text',{}).get('textElements',[])).strip()
def replace(e,value,size=None):
    oid=e['objectId']
    run=next(t['textRun'] for t in e['shape']['text']['textElements'] if t.get('textRun',{}).get('content','').strip())
    style={k:v for k,v in run['style'].items() if k in ['fontFamily','fontSize','bold','italic','foregroundColor','weightedFontFamily','underline']}
    if size: style['fontSize']={'magnitude':size,'unit':'PT'}
    add('deleteText',{'objectId':oid,'textRange':{'type':'ALL'}})
    add('insertText',{'objectId':oid,'insertionIndex':0,'text':value})
    add('updateTextStyle',{'objectId':oid,'textRange':{'type':'ALL'},'style':style,'fields':','.join(style)})
def txt(sid,v,x,y,w,h,size=20,color=b.NAVY,bold=False): return b.text(sid,v,x,y,w,h,size,color,bold)
clones=[]
def clone(source,sid):
    s=slides[source]
    mapping={source:sid,**{e['objectId']:f'{sid}_tpl_{i}' for i,e in enumerate(s['pageElements'])}}
    clones.append({'duplicateObject':{'objectId':source,'objectIds':mapping}})
    new=copy.deepcopy(s); new['objectId']=sid
    for e in new['pageElements']: e['objectId']=mapping[e['objectId']]
    slides[sid]=new
clone('eval_04','eval_ppi_example')
clone('eval_06','eval_recall')
clone('eval_06b','eval_recall_ci')

def clean(sid,title,subtitle):
    s=slides[sid]
    replace(s['pageElements'][2],title,36)
    replace(s['pageElements'][3],subtitle,20)
    for e in s['pageElements'][7:]: add('deleteObject',{'objectId':e['objectId']})
    for i,y in [(5,510),(6,514)]:
        transform=copy.deepcopy(s['pageElements'][i]['transform'])
        transform['translateY']=y*(12700 if transform['unit']=='EMU' else 1)
        add('updatePageElementTransform',{'objectId':s['pageElements'][i]['objectId'],'applyMode':'ABSOLUTE','transform':transform})
def metric(rub,engine,k): return next(r for r in data['metrics'] if r['rubric']==rub and r['engine']==engine and int(r['k'])==k)
def light(c): return ''.join(f'{round(int(c[i:i+2],16)*.45+255*.55):02X}' for i in [0,2,4])
def panel(sid,title,x,y,measure,rub,ci):
    cap=.25 if measure=='recall' else 1.
    left=x+108;span=246
    txt(sid,title,x,y,420,30,24,b.TEAL,True)
    txt(sid,'Scuro: @10 · chiaro: @20',x,y+34,420,24,14,b.GRAY)
    for tick in [0,cap/2,cap]:
        xx=left+span*tick/cap
        b.box(sid,xx,y+65,.6,197,b.RULE)
        label=f'{tick*100:g}'.replace('.',',')
        txt(sid,label,xx-22,y+265,44,22,12,b.GRAY)
    for i,(engine,label,color) in enumerate(zip(b.ENGINES,b.LABELS,b.ENGINE_COLORS)):
        yy=y+73+i*66
        txt(sid,label,x,yy+5,104,30,17,b.GRAY)
        for j,k in enumerate([10,20]):
            row=metric(rub,engine,k)
            v,lo,hi=[float(row[measure+suffix]) for suffix in ['', '_low','_high']]
            pos=yy+j*23
            b.box(sid,left,pos,max(1,span*v/cap),16,color if j==0 else light(color))
            if ci and hi-lo>1e-10:
                b.box(sid,left+lo*span/cap,pos+7,max(1,(hi-lo)*span/cap),1.6,b.NAVY)
                for z in [lo,hi]: b.box(sid,left+z*span/cap,pos+2,1.3,12,b.NAVY)
            txt(sid,b.pct(v),left+span+6,pos-5,60,25,17,b.NAVY,True)

notes={}
for measure,ids,title in [('precision',['eval_06','eval_06b'],'Precision'),('recall',['eval_recall','eval_recall_ci'],'Recall')]:
    for sid,ci in zip(ids,[False,True]):
        clean(sid,title,'Confronto @10 e @20 · '+('intervalli dove resta incertezza.' if ci else 'nella copia successiva compaiono gli intervalli.'))
        panel(sid,'Join · '+title,48,161,measure,'joinability',ci)
        panel(sid,'Semantica · '+title,492,161,measure,'semantic_relevance',ci)
        if measure=='precision':
            ideal=data['ideal_precision']
            def idealstr(r,k):
                d=ideal[f'{r}_{k}'];v=b.pct(d['estimate'])
                return v+(f" [{b.pct(d['low'])}–{b.pct(d['high'])}]" if ci and abs(d['high']-d['low'])>1e-10 else '')
            txt(sid,f"Ideale Join · @10: {idealstr('joinability',10)} · @20: {idealstr('joinability',20)}",48,445,864,23,14,b.TEAL,True)
            txt(sid,f"Ideale Semantica · @10: {idealstr('semantic_relevance',10)} · @20: {idealstr('semantic_relevance',20)} · valori in %",48,466,864,23,14,b.GRAY)
            txt(sid,'Precision@k = TP@k / (TP@k + FP@k)',48,489,864,29,21)
            txt(sid,'TP: veri positivi; FP: falsi positivi. Join: 19 query; Semantica: 20.',48,517,720,19,12,b.GRAY)
            notes[sid]='Precision aggregata: TP/(TP+FP), dove TP+FP = Q × k. Il grafico usa gli stessi valori congelati della baseline: Join su 19 query, senza T07; semantica su 20. Scuro @10, chiaro @20; stessa composizione della NDCG. Prima slide con stime, copia successiva con tutti gli intervalli non degeneri. La top 10 è censita e la sua Precision è esatta. La top 20 è parzialmente stimata. Precision ideale: media per query di min(Rq,k)/k; punti e intervalli dal calcolo già validato. TP/FP riguardano il motore di ricerca rispetto al giudizio umano, non la confusione del giudice LLM.'
        else:
            txt(sid,'Recall@k = TP@k / (TP@k + FN@k) = TP@k / P',48,449,864,34,22)
            txt(sid,'TP: veri positivi; FN: positivi non recuperati; P: tutti i positivi nel pool.',48,485,864,28,16,b.GRAY)
            txt(sid,'20 query · Recall aggregata nel pool congelato; non misura la Recall sul corpus.',48,516,730,20,12,b.GRAY)
            notes[sid]='Recall aggregata nel pool: TP/(TP+FN), con P = TP+FN uguale al totale dei positivi nel pool. Le due rubriche usano tutte le 20 query. Scuro @10, chiaro @20. Stessi dati e intervalli congelati, senza nuovi giudizi o ricalcoli del metodo. La copia successiva aggiunge tutti gli intervalli non degeneri, sia a 10 sia a 20. FN è il numero stimato di positivi del pool che il motore non recupera nei primi k; non è il falso negativo del giudice LLM. Non si generalizza al corpus o a nuove query.'

for sid,example in [('eval_04',False),('eval_ppi_example',True)]:
    clean(sid,'Prediction Powered Inference','Possiamo accelerare la costruzione di una ground truth usando LLM?')
    txt(sid,'L’IDEA DEL PPI',48,174,350,28,17,b.TEAL,True)
    bullets='Predizioni LLM sull’intero pool.\nAudit umano: misuriamo gli errori.\nCorrezione pesata della stima e intervalli di confidenza.'
    oid=txt(sid,bullets,48,214,348,192,21)
    add('createParagraphBullets',{'objectId':oid,'textRange':{'type':'ALL'},'bulletPreset':'BULLET_DISC_CIRCLE_SQUARE'})
    add('updateParagraphStyle',{'objectId':oid,'textRange':{'type':'ALL'},'style':{'indentStart':{'magnitude':17,'unit':'PT'},'indentEnd':{'magnitude':0,'unit':'PT'},'indentFirstLine':{'magnitude':0,'unit':'PT'},'spaceBelow':{'magnitude':16,'unit':'PT'}},'fields':'indentStart,indentEnd,indentFirstLine,spaceBelow'})
    txt(sid,'Stime corrette, con controllo umano.',48,412,348,40,19,b.TEAL,True)
    txt(sid,'Yu et al. · When LLM Judges Inflate Scores',48,461,360,25,14,b.GRAY)
    b.text(sid,'SIGIR 2026 · arXiv:2602.17170',48,486,360,24,13,b.TEAL,link='https://arxiv.org/abs/2602.17170')
    if not example:
        b.table(sid,[['690 coppie umane','FPR','FNR'],['Join','30,46%','7,73%'],['Rilevanza semantica','37,31%','9,66%']],444,187,[218,125,125],47,18)
        txt(sid,'FPR = FP / (FP + TN) · FNR = FN / (FN + TP)',444,337,468,40,15,b.GRAY)
        txt(sid,'Positivi LLM / umani',444,389,468,29,21,b.TEAL,True)
        txt(sid,'Join: 450 / 388 · Semantica: 521 / 497',444,422,468,32,20)
        txt(sid,'Descrive le coppie valutate; per il pool servono i pesi.',444,465,468,41,14,b.GRAY)
    else:
        txt(sid,'UN FALSO POSITIVO SEMANTICO',444,174,468,28,17,b.TEAL,True)
        txt(sid,'Senatori USA · State',444,210,226,28,17,b.TEAL,True)
        txt(sid,'Fiori statali · State',686,210,226,28,17,b.TEAL,True)
        source_tables=[e for e in slides['eval_01']['pageElements'] if 'table' in e]
        for j,t in enumerate(source_tables):
            oid=f'prppi_example_state_{j}'
            add('duplicateObject',{'objectId':t['objectId'],'objectIds':{t['objectId']:oid}})
            # Move the editable native table to the new slide via a copy request is unsupported;
            # duplicateObject only copies to its original page. Instead preserve its cells/styles
            # in an explicitly mapped native destination table.
            b.REQ.pop()
            add('createTable',{'objectId':oid,'rows':5,'columns':1,'elementProperties':{'pageObjectId':sid,'size':{'width':{'magnitude':226,'unit':'PT'},'height':{'magnitude':145,'unit':'PT'}},'transform':b.transform(444+j*242,247)}})
            add('updateTableColumnProperties',{'objectId':oid,'columnIndices':[0],'tableColumnProperties':{'columnWidth':{'magnitude':226,'unit':'PT'}},'fields':'columnWidth'})
            add('updateTableRowProperties',{'objectId':oid,'rowIndices':[0,1,2,3,4],'tableRowProperties':{'minRowHeight':{'magnitude':25,'unit':'PT'}},'fields':'minRowHeight'})
            for ri,row in enumerate(t['table']['tableRows']):
                value=''.join(v.get('textRun',{}).get('content','') for v in row['tableCells'][0]['text']['textElements']).strip()
                loc={'rowIndex':ri,'columnIndex':0}
                add('insertText',{'objectId':oid,'cellLocation':loc,'insertionIndex':0,'text':value})
                add('updateTextStyle',{'objectId':oid,'cellLocation':loc,'textRange':{'type':'ALL'},'style':{'fontFamily':b.FONT,'fontSize':{'magnitude':16,'unit':'PT'},'bold':ri==0,'foregroundColor':{'opaqueColor':{'rgbColor':b.rgb('FFFFFF' if ri==0 else b.NAVY)}}},'fields':'fontFamily,fontSize,bold,foregroundColor'})
                add('updateTableCellProperties',{'objectId':oid,'tableRange':{'location':loc,'rowSpan':1,'columnSpan':1},'tableCellProperties':{'tableCellBackgroundFill':{'solidFill':{'color':{'rgbColor':b.rgb(b.TEAL if ri==0 else (b.PALE if ri%2 else 'E0EDF1'))},'alpha':1}},'contentAlignment':'MIDDLE'},'fields':'tableCellBackgroundFill,contentAlignment'})
            add('updateTableBorderProperties',{'objectId':oid,'tableRange':{'location':{'rowIndex':0,'columnIndex':0},'rowSpan':5,'columnSpan':1},'borderPosition':'ALL','tableBorderProperties':{'tableBorderFill':{'solidFill':{'color':{'rgbColor':b.rgb('FFFFFF')},'alpha':1}},'weight':{'magnitude':1,'unit':'PT'},'dashStyle':'SOLID'},'fields':'tableBorderFill,weight,dashStyle'})
        txt(sid,'LLM: rilevante (1) · Umano: non pertinente (0)',444,425,468,36,19,b.TEAL,True)
        txt(sid,'Valori condivisi: il join è valido, la pertinenza no.',444,466,468,38,17)
    notes[sid]='PPI combina molte predizioni automatiche e un audit umano per correggere stime aggregate, usando i pesi del disegno e quantificando l’incertezza. Non trasforma i voti LLM in ground truth umana. Il campione stratificato e il completamento della testa non autorizzano a estendere percentuali grezze alle 8.000 coppie. La divergenza media spiega la correzione; l’ampiezza degli intervalli dipende dalla variabilità residua, dalla dimensione e dal disegno del campione. Articolo preesistente conservato in formato compatto. FPR = FP/(FP+TN), FNR = FN/(FN+TP), rispetto ai giudizi umani. Join: Terra; semantica: Luna, come nei dati congelati. I 690 casi umani hanno Join TP358 FP92 FN30 TN210; semantica TP449 FP72 FN48 TN121. Caso Luca137, task WPYGCa-0rtD2kFf2Nf26zvsh: T14 senatori e candidata fiori statali, valori State condivisi. Umano Join1/sem0; Terra1, Luna1: falso positivo semantico, non errore di join. La copia successiva alla tabella mostra le due colonne con valori già verificati nella slide introduttiva.'

# Apply classical confusion-matrix notation also to existing compact definitions.
for sid,s in slides.items():
    if sid in ['eval_04','eval_ppi_example','eval_06','eval_06b','eval_recall','eval_recall_ci']: continue
    for e in s['pageElements']:
        value=text(e)
        if 'P@k = T/(Qk)' in value:
            value=value.replace('P@k = T/(Qk)','Precision@k = TP/(TP+FP)').replace('Recall@k = T/R','Recall@k = TP/(TP+FN)')
            replace(e,value)
            transform=copy.deepcopy(e['transform'])
            base_width=e['size']['width']['magnitude']/(12700 if e['size']['width']['unit']=='EMU' else 1)
            transform['scaleX']=864/base_width
            add('updatePageElementTransform',{'objectId':e['objectId'],'applyMode':'ABSOLUTE','transform':transform})
        elif value=='Recall@k = positivi recuperati / positivi nel pool':
            replace(e,'Recall@k = TP@k / (TP@k + FN@k)')

order=[s['objectId'] for s in raw['slides']]
order.insert(order.index('eval_04')+1,'eval_ppi_example')
idx=order.index('eval_06b')+1
order[idx:idx]=['eval_recall','eval_recall_ci']
out={'clones':clones,'requests':b.REQ,'notes':notes,'order':order,'scope':'Google Slides only; same frozen metrics and judgments','exemplars':{'precision_recall':'eval_05 paired @10/@20 chart composition; existing header/footer family','ppi':'eval_04, compact citation plus native bullets; next duplicate replaces error table with verified columns'}}
(HERE/'prppi-requests.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'clones':len(clones),'requests':len(b.REQ),'slides':len(order)}))
