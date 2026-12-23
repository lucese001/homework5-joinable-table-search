"""Prepare native Google Slides requests from frozen evaluation artifacts.

No network mutations: a connected-tool caller applies the saved requests.
"""
from __future__ import annotations

import csv
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "demo/valutazione/produzione-20261221"
PRES = "1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8"
TEMPLATE = json.loads((OUT / "raw-template.json").read_text(encoding="utf-8"))["structuredContent"]
METRICS = list(csv.DictReader((ROOT / "results/validation/evaluation-after-top10-census-20261221/metrics.csv").open()))
FONT = "Quattrocento Sans"
NAVY, TEAL, GRAY = "112A41", "096E80", "4C6270"
PALE, RULE, ORANGE = "F0F6F8", "CBDEE5", "EA7936"
ENGINE_COLORS = [TEAL, "70A8BA", ORANGE]
ENGINES = ["lexical", "semantic", "hybrid"]
LABELS = ["Lessicale", "Semantico", "Ibrido"]
REQ, MANIFEST, NOTES = [], [], {}
STYLES = {}
counter = 0


def rgb(s):
    return {k: int(s[i:i+2], 16)/255 for k, i in zip(("red", "green", "blue"), (0, 2, 4))}


def add(key, body):
    REQ.append({key: body})


def uid(slide):
    global counter
    counter += 1
    return f"{slide}_e{counter:04}"


def transform(x, y):
    return dict(scaleX=1, scaleY=1, translateX=x, translateY=y, unit="PT")


def box(slide, x, y, w, h, fill=None):
    oid = uid(slide)
    add("createShape", dict(objectId=oid, shapeType="RECTANGLE", elementProperties=dict(pageObjectId=slide,
        size=dict(width=dict(magnitude=w, unit="PT"), height=dict(magnitude=h, unit="PT")), transform=transform(x,y))))
    props = dict(outline=dict(propertyState="NOT_RENDERED"), contentAlignment="MIDDLE")
    props["shapeBackgroundFill"] = dict(solidFill=dict(color=dict(rgbColor=rgb(fill)), alpha=1)) if fill else dict(propertyState="NOT_RENDERED")
    add("updateShapeProperties", dict(objectId=oid, shapeProperties=props, fields="outline,contentAlignment,shapeBackgroundFill"))
    return oid


def text(slide, value, x, y, w, h, size=20, color=NAVY, bold=False, fill=None, align="START", link=None):
    oid = box(slide,x,y,w,h,fill)
    add("insertText", dict(objectId=oid, insertionIndex=0, text=value))
    style = dict(fontFamily=FONT, fontSize=dict(magnitude=size,unit="PT"), bold=bold,
        foregroundColor=dict(opaqueColor=dict(rgbColor=rgb(color))))
    if link:
        style["link"] = dict(pageObjectId=link) if link.startswith("eval_") else dict(url=link)
    add("updateTextStyle",dict(objectId=oid,textRange=dict(type="ALL"),style=style,fields=",".join(style)))
    add("updateParagraphStyle",dict(objectId=oid,textRange=dict(type="ALL"),style=dict(alignment=align,
        spaceAbove=dict(magnitude=0,unit="PT"),spaceBelow=dict(magnitude=0,unit="PT"),lineSpacing=105),fields="alignment,spaceAbove,spaceBelow,lineSpacing"))
    return oid


def replace(oid, value, size=None):
    # Exemplars have one meaningful style run plus a terminal newline.
    add("deleteText",dict(objectId=oid,textRange=dict(type="ALL")))
    add("insertText",dict(objectId=oid,insertionIndex=0,text=value))
    # deleteText ALL removes inherited run styles; reconstruct from the exemplar.
    style=copy.deepcopy(STYLES.get(oid,{}))
    if size:
        style['fontSize']=dict(magnitude=size,unit="PT")
    if style:
        add("updateTextStyle",dict(objectId=oid,textRange=dict(type="ALL"),style=style,fields=','.join(style)))


def base(sid, title, subtitle, number, exemplar=12, hidden=False, keep_body=False, note=""):
    src=TEMPLATE["slides"][exemplar]
    mapping={src["objectId"]:sid}
    mapping.update({e["objectId"]:f"{sid}_t{i}" for i,e in enumerate(src["pageElements"])})
    for e in src['pageElements']:
        run=next((r['textRun'] for r in e.get('shape',{}).get('text',{}).get('textElements',[])
                  if r.get('textRun',{}).get('content','').strip()),None)
        if run:
            STYLES[mapping[e['objectId']]]={k:v for k,v in run['style'].items()
                if k in ('fontFamily','fontSize','bold','italic','foregroundColor','weightedFontFamily','underline')}
    add("duplicateObject",dict(objectId=src["objectId"],objectIds=mapping))
    # First seven source elements are the exact template header/footer family.
    ids=[mapping[e["objectId"]] for e in src["pageElements"]]
    for i, value in [(1,"Misurazioni e risultati" if not hidden else "Valutazione · Approfondimento"),(2,title),(3,subtitle),(6,number)]:
        replace(ids[i],value,34 if i==2 and len(title)>48 else (36 if i==2 else None))
    removed=[]
    if not keep_body:
        for i in range(7,len(ids)):
            add("deleteObject",dict(objectId=ids[i]));removed.append(src["pageElements"][i]["objectId"])
    add("updateSlideProperties",dict(objectId=sid,slideProperties=dict(isSkipped=hidden),fields="isSkipped"))
    MANIFEST.append(dict(id=sid,title=title,hidden=hidden,exemplar=src["objectId"],construction="duplicate exemplar",
        mapping=mapping,body_disposition="reuse native tables/text" if keep_body else "new evidence composition: error bars/formulas/cards require different structural slots",
        removed=removed,media_mapping="no image or video slots in selected exemplar"))
    NOTES[sid]=note
    return ids


def cell_table(oid, cells, size=20):
    for r,row in enumerate(cells):
        for c,value in enumerate(row):
            loc=dict(rowIndex=r,columnIndex=c)
            add("deleteText",dict(objectId=oid,cellLocation=loc,textRange=dict(type="ALL")))
            add("insertText",dict(objectId=oid,cellLocation=loc,insertionIndex=0,text=str(value)))
            add("updateTextStyle",dict(objectId=oid,cellLocation=loc,textRange=dict(type="ALL"),style=dict(fontFamily=FONT,
                fontSize=dict(magnitude=size,unit="PT"),bold=r==0,foregroundColor=dict(opaqueColor=dict(rgbColor=rgb("FFFFFF" if r==0 else NAVY)))),
                fields="fontFamily,fontSize,bold,foregroundColor"))


def table(slide, cells, x,y,widths,rowh=38,size=19):
    # Native editable cell shapes, preserving the template's colored header and alternating rows.
    for r,row in enumerate(cells):
        xx=x
        for c,(value,w) in enumerate(zip(row,widths)):
            text(slide,str(value),xx,y+r*rowh,w-1,rowh-1,size,"FFFFFF" if r==0 else NAVY,r==0,
                 TEAL if r==0 else (PALE if r%2 else "E0EDF1"))
            xx+=w


def metric(rubric,engine,k):
    return next(r for r in METRICS if r["rubric"]==rubric and r["engine"]==engine and int(r["k"])==k)


def pct(v, digits=1):
    return f"{100*float(v):.{digits}f}".replace(".",",")


def datum(row,name,ci=True):
    p=pct(row[name]);lo=pct(row[name+"_low"]);hi=pct(row[name+"_high"])
    return f"{p} [{lo}; {hi}]" if ci and abs(float(row[name+"_high"])-float(row[name+"_low"]))>1e-10 else p


def panel(slide,rubric,metric_name,k,x,y,w,h,show_ci=True,title=None):
    text(slide,title or rubric,x,y,w,30,22,TEAL,True)
    left=x+100; span=w-161
    for tick in (0,50,100):
        xx=left+span*tick/100
        box(slide,xx,y+45,0.6,h-75,RULE)
        text(slide,str(tick),xx-22,y+h-30,44,20,12,GRAY,align="CENTER")
    for i,(engine,label,color) in enumerate(zip(ENGINES,LABELS,ENGINE_COLORS)):
        row=metric(rubric,engine,k);v=float(row[metric_name]);lo=float(row[metric_name+"_low"]);hi=float(row[metric_name+"_high"])
        yy=y+(50 if h<200 else 62)+i*(34 if h<200 else 53)
        text(slide,label,x,yy-5,98,28,17,GRAY)
        box(slide,left,yy+1,max(1,span*v),18,color)
        if show_ci and hi-lo>1e-10:
            box(slide,left+lo*span,yy+8,max(1,(hi-lo)*span),2,NAVY)
            for bound in (lo,hi):box(slide,left+bound*span,yy+3,1.5,12,NAVY)
        text(slide,pct(v),left+span+6,yy-3,58,27,19,NAVY,True)


def slides():
    s="eval_01"
    ids=base(s,"Che cosa significa trovare una buona colonna?","Joinabilità e rilevanza semantica sono due obiettivi distinti.","01 / 09",keep_body=True,
        note="40 s. Caso Luca 137, ordinal137, task WPYGCa-0rtD2kFf2Nf26zvsh. Sorgente T14 senatori, candidata fiori statali. Umano join1/sem0. Terra1, Luna1: anche esempio di falso positivo semantico. Il ranking lessicale è8. Presentare la semantica come criterio di pertinenza del benchmark; non negare che le tabelle condividano una chiave valida.")
    replace(ids[7],"SENATORI USA · STATE",18);replace(ids[8],"FIORI STATALI · STATE",18)
    cell_table(ids[9],[["State"],["Alabama"],["Alaska"],["Arizona"],["California"]])
    cell_table(ids[10],[["State"],["Alabama"],["Alaska"],["Arizona"],["California"]])
    replace(ids[11],"Joinabilità: 1    ·    Rilevanza semantica: 0\nLa stessa chiave non basta a rendere pertinente il risultato.",22)

    s="eval_02"
    ids=base(s,"Query scelte per mettere il sistema alla prova","Difficoltà e diversità sono intenzionali: non sono query casuali.","02 / 09",exemplar=11,keep_body=True,
        note="75 s complessivi, inclusa la variante tramite pulsante. Divisione manuale comunicata dal gruppo:7 semantiche,7 lessicali,6 miste; mappa completa query/gruppi non disponibile, non inferirla dal focus nel registro. Cardinalità4-868 da queries.parquet. 14 hit antibiotici, molte hit circa17mila come comunicato dal gruppo. Hit non significa positivi umani. Il pool400 combina fonti anche quando un motore ha poche hit. Prefissi telefonici: valori numerici identificativi, non misure quantitative.")
    for i,v in {7:"Prefissi numerici   →   Continenti ambigui   →   Costellazioni in francese",8:"7",9:"query semantiche",10:"7",11:"query lessicali",12:"6",13:"query miste",15:"CARDINALITÀ DIVERSE",16:"Da 4 a 868 valori distinti\nQuery manuali, stesso protocollo",17:"VOLUMI DIVERSI",18:"Da 14 a circa 17.000 hit\nPool di 400 candidate per query"}.items():replace(ids[i],v)

    s="eval_02b"
    ids=base(s,"La query è in francese, il risultato in inglese","Costellazioni: un test linguistico con risultati diversi fra i motori.","02 / 09",keep_body=True,
        note="Variante interattiva della slide2. Luca145, task EFFCRK2bB4wxOWyH9RBkdOHd: French della tabella multilingue contro Cosmic Call/Constellation. Overlap completo2 (non zero). Terra/Luna/umano1. Rank lessicale59, semantico8, ibrido22. Non attribuire traduzioni automatiche non verificate ai valori mostrati. Luca154 resta alternativa: Messierobjects, lessicale8, semantico404, overlap3.")
    replace(ids[7],"SORGENTE · FRENCH",18);replace(ids[8],"COSMIC CALL · CONSTELLATION",18)
    cell_table(ids[9],[["French"],["Andromède"],["Machine Pneumatique"],["Oiseau de Paradis"],["Aigle"]])
    cell_table(ids[10],[["Constellation"],["Cygnus"],["Sagitta"],["Cassiopeia"],["Orion"]])
    replace(ids[11],"Posizione: lessicale 59°   ·   semantico 8°   ·   ibrido 22°\nGiudizi umani: joinabilità 1, rilevanza semantica 1.",21)

    s="eval_03"
    ids=base(s,"Come abbiamo costruito la misura","Ogni coppia query–candidata viene giudicata una sola volta.","03 / 09",exemplar=11,keep_body=True,
        note="45 s. AuditM7:420 coppie SRSWOR stratificate, quattro gruppi top10×Terra. Supplemento270: censimento mirato delle mancanti, non un nuovo campione casuale della coda. 690 coppie con due etichette finali=1380voti. Unione top10 dei tre motori481, tutte umane. Residuo audit originale fuori dall'unione209. Non generalizzare alle query future o a tutto il corpus. Stesso candidato con query differenti è coppia differente.")
    for i,v in {7:"20 query    →    400 candidate per query    →    LLM + controllo umano",8:"8.000",9:"coppie nel pool congelato",10:"690",11:"coppie con due giudizi umani",12:"481",13:"coppie nell’unione top 10",15:"DUE PASSI UMANI",16:"420 nell’audit originale\n+ 270 per completare le top 10",17:"TESTA E CODA",18:"Top 10 interamente giudicata\n209 coppie auditate nella coda"}.items():replace(ids[i],v)

    s="eval_04"
    base(s,"Prediction Powered Inference","Possiamo accelerare la costruzione di una ground truth usando LLM?","04 / 09",
        note="85 s. Dati descrittivi sulle690coppie giudicate, non stimati sull'intero pool; set stratificato e arricchito con testa, non rappresentativo8000. Terra giudica joinabilità; Luna giudica semantica, quattro esempi semantici da audit: non test indipendente puro. JoinTP358FP92FN30TN210; semTP449FP72FN48TN121. FPR=FP/(FP+TN), FNR=FN/(FN+TP). PositiviTerra450 vsumano388; Luna521vs497. PaperYuetalSIGIR2026arxiv2602.17170 su overrating inIR, non prova universale sul nostro giudice. CasoLuca137: Luna1umano0. PPI corregge stime, non trasforma etichette automatiche in gold umana. IC dipendono da variabilitàresidui e disegno, non solo differenzamedia.")
    text(s,"UN RISCHIO GIÀ STUDIATO",48,173,240,26,15,TEAL,True)
    text(s,"When LLM Judges\nInflate Scores",48,210,240,70,25,NAVY,True)
    text(s,"Yu et al. · SIGIR 2026\nSovrastima della rilevanza\nin giudizi automatici.",48,289,240,85,18,GRAY)
    text(s,"arXiv:2602.17170",48,378,240,28,16,TEAL,link="https://arxiv.org/abs/2602.17170")
    table(s,[["690 coppie umane","FPR","FNR"],["Joinabilità","30,46%","7,73%"],["Rilevanza semantica","37,31%","9,66%"]],315,177,[265,145,145],47,20)
    text(s,"FPR = FP / negativi umani     FNR = FN / positivi umani",315,326,555,30,15,GRAY)
    text(s,"Positivi LLM / umani: 450 / 388 e 521 / 497",315,367,555,30,20,TEAL,True)
    text(s,"Esempio: senatori / fiori statali\nLLM semantico: 1   →   umano: 0",315,405,555,52,19,NAVY)
    text(s,"Stima automatica  +  correzione umana pesata",48,463,650,30,23,TEAL,True)

    s="eval_05"
    base(s,"NDCG@10: quale motore ordina meglio?","Stesse query e candidate; due criteri di rilevanza distinti.","05 / 09",
        note="90 s. NDCG binaria macro su20query. PuntiPPI validati dopo censimento. Join CI lessicale76.26-76.94, sem74.17-76.48,ibr65.69-67.14. Semanticaesatta85.168/89.672/78.036. Le top10 tutteumane rendonoDCGesatto; IDCGjoinrimane incertoT07T18T19. NDCGsemexactrispettoetichetteumane. Nienteinferenzaaqueryfuture. ICmarginaliseparati non testappaiatodidifferenza. Non dichiarare vittoriasignificativasemplicedalbarplot.")
    panel(s,"joinability","ndcg",10,48,171,420,244,True,"Joinabilità")
    panel(s,"semantic_relevance","ndcg",10,492,171,420,244,True,"Rilevanza semantica")
    text(s,"Top 10 tutte umane: DCG noto. L’ideale può restare stimato.",48,434,864,38,23,TEAL,True)
    text(s,"Joinabilità: IC residui su T07, T18, T19. Semantica: nessuna incertezza da campionamento.",48,473,864,24,14,GRAY)

    for show_ci,s in [(False,"eval_06"),(True,"eval_06b")]:
        base(s,"Quello che nascondono le metriche","Precision@10 è censita; NDCG@20 e Recall dipendono ancora dalla coda.","06 / 09",
            note="90 s con varianteCI. Tutte le barre non degeneri vanno mostrate. Prima viewpunti poi pulsanteCI e interpretazione solo dopo. PrecisionJ:19queryesclusaT07; sem20. NDCG20eRecall10:20query. ICcorrenti esatti deldisegno; non presentare normali varianzazero come assenzaincertezza. Gli ICdi join e semnonhannocoperturacongiunta95. Recall riferimento100% èideale teoriconelpool, nonunmotore. PooledRecallmicro, non corpusrecall. Metrichecompletek10/20inappendice.")
        text(s,"PRECISION@10 · TUTTE UMANE",48,166,864,24,16,TEAL,True)
        table(s,[["Rubrica","Lessicale","Semantico","Ibrido"],["Joinabilità","80,0%","74,7%","67,9%"],["Semantica","83,5%","89,0%","76,5%"]],48,196,[190,220,220,234],30,17)
        # Two compact panels and a recall table preserve enough room for labels.
        for rubric,xx,label in [("joinability",48,"NDCG@20 · Joinabilità"),("semantic_relevance",345,"NDCG@20 · Semantica")]:
            panel(s,rubric,"ndcg",20,xx,295,280,167,show_ci,label)
        table(s,[["Recall@10","Join","Sem."],["Lessicale",datum(metric("joinability","lexical",10),"recall",show_ci),datum(metric("semantic_relevance","lexical",10),"recall",show_ci)],
            ["Semantico",datum(metric("joinability","semantic",10),"recall",show_ci),datum(metric("semantic_relevance","semantic",10),"recall",show_ci)],
            ["Ibrido",datum(metric("joinability","hybrid",10),"recall",show_ci),datum(metric("semantic_relevance","hybrid",10),"recall",show_ci)],
            ["Ideale pool","100%","100%"]],650,305,[92,85,85],29,12 if show_ci else 15)
        text(s,"Valori in %. IC al 95% secondo il disegno; confronto condizionato ai pool.",48,469,630,24,13,GRAY)

    s="eval_07"
    base(s,"Che cosa ci saremmo persi nella top 10?","Due omissioni diverse: di un motore oppure di tutti e tre.","07 / 09",
        note="80 s. Caso145 tuttaunionhead perchésem8: non provaomissione tuttiimotori. CasoT13Stargate/deviceConstellation ènell'auditoriginale, top10False, labeljoin1sem1. Candidate mentor:5a709152c868a712fd732457:2. Ranklex13sem306hybridnull. Header/celle da corpus: TaurusAurigaEridanusOrionCanisMinorMonoceros. TitoloStargatecontestonarrativodichiarato; pertinenzareferenzasecondorubricaumana. Non sostenerecheabbiamoesauritotuttalacoda ocheilpoolcopreilcorpus.")
    text(s,"PERSO DA DUE MOTORI",48,177,410,27,17,TEAL,True)
    text(s,"Costellazioni francesi\n→ Cosmic Call in inglese",48,217,410,72,29,NAVY,True)
    table(s,[["Lessicale","Semantico","Ibrido"],["59°","8°","22°"]],48,313,[132,132,132],45,22)
    text(s,"Positivo umano 1/1\nIl semantico lo trova nella top 10.",48,419,410,61,21,GRAY)
    box(s,477,177,1,297,RULE)
    text(s,"PERSO DA TUTTI E TRE",510,177,402,27,17,TEAL,True)
    text(s,"Costellazioni francesi\n→ Stargate · Constellation",510,217,402,72,29,NAVY,True)
    table(s,[["Lessicale","Semantico","Ibrido"],["13°","306°","—"]],510,313,[132,132,132],45,22)
    text(s,"Positivo umano 1/1\nLo abbiamo trovato auditando oltre la testa.",510,419,402,61,21,TEAL,True)

    s="eval_08"
    base(s,"Perché abbiamo campionato in profondità","Guardare oltre i primi risultati rende misurabili le omissioni.","08 / 09",
        note="65 s. Contrapposto metodologico nonvalutazionesuperioritàuniversale: piùquery/top10supportamegliovariabilitàtralequeryma nonidentificadenominatorerecallsenzaaltrigiudizi. Disegnoattuale20manuali,pool400; auditprobabilisticofuoritesta209. Censimentotesta481. CampionamentoH0H1pooldiversodaauditumano. Non confondereprofonditàrun306conrangouniversale306delpool: runcongelatodellospecificomotore. Non inferenzasull'interocorpus. Profonditànonècensimento400: campionamentosoltanto.")
    text(s,"UNA QUERY · 400 CANDIDATE",48,177,350,28,17,TEAL,True)
    box(s,55,225,320,205,PALE);box(s,55,225,320,18,TEAL)
    text(s,"TOP 10",70,250,140,28,19,TEAL,True)
    text(s,"La qualità della testa",70,280,280,28,20,NAVY)
    for yy in (330,360,394):box(s,64,yy,300,4,ORANGE)
    text(s,"Audit casuale nella coda",70,437,320,30,20,GRAY)
    for yy,num,title,body in [(180,"1","Trovare positivi omessi","Esempi utili oltre le top 10."),(280,"2","Stimare il totale dei positivi","Il denominatore della Recall nel pool."),(380,"3","Correggere il giudice LLM","Anche dove il ranking non mostra risultati.")]:
        text(s,num,430,yy+4,52,46,34,TEAL,True)
        text(s,title,497,yy,415,36,24,NAVY,True)
        text(s,body,497,yy+40,415,43,20,GRAY)
    text(s,"Profondità nel pool congelato: non è una misura della Recall sull’intero corpus.",48,486,864,28,16,TEAL,True)

    s="eval_09"
    base(s,"Cosa ci portiamo a casa","Tre risultati da leggere insieme.","09 / 09",
        note="30 s. Conclusioni descrittive delbenchmark20querymanuali. Miglioremetododipendedall'obiettivo; allinearerubricaprodotto. TestacensitaforniPrecisionesatta; NDCG puòavereincertezzasull'ideale. ProfonditàconsentestimedenominatoreRecall, nonrisolvetutto. Nessunaablationneldeckperdecisioneutente. Ringraziare/passareallademo; linkproseguimentoallademonelcopiaintegrata gestitodall'ordineslide.")
    for yy,number,title,body in [(180,"01","L’obiettivo conta","Joinabilità e pertinenza possono premiare motori diversi."),(280,"02","La testa ora è interamente giudicata","Precision@10 è nota; NDCG conserva solo l’incertezza dell’ideale."),(380,"03","La coda spiega ciò che manca","La profondità rivela positivi omessi e rende stimabile la Recall.")]:
        text(s,number,48,yy+5,85,50,38,TEAL,True)
        text(s,title,151,yy,761,37,29,NAVY,True)
        text(s,body,151,yy+43,761,40,22,GRAY)

    s="eval_a01"
    base(s,"Come ricaviamo gli intervalli gaussiani?","Derivazione marginale per un totale PPI; censimento e campione restano distinti.","A01 / 07",hidden=True,
        note="Appendicematematicarichiesta. hstratoSRSWOR; Nhpopolazione,nhcampione; e_i=w_i(Y_i-f_i),s_h²varianzacampionariacondivisor nh-1. Testacensita:nh=Nhcontributovarianza0. Seauditnormaleharesiduitutti0,CIcollassatoNONgarantiscecertezza: residuiraripossonoesserenoncampionati. CIpresentatineigraficiprincipalisonoancoraesattideldisegno; formulagaussianaèsensibilitàmarginalesoloconcondizionisoddisfatte. RatioRecall/NDCGnecessitanocovarianze/delta, nonautomaticamente1.96SEtotale. SogliaIDCG=min(R,k)nonliscia; approccioinadeguatovicinoaR0ocountpiccoli. Umanireferenzafissa,nonvarianzainterannotatore.")
    text(s,"1   Residuo pesato",48,171,260,32,21,TEAL,True)
    text(s,"e_i = w_i (Y_i − f_i)",337,171,575,35,27,NAVY)
    text(s,"2   Totale corretto",48,222,260,32,21,TEAL,True)
    text(s,"T_hat = Σ_i w_i f_i + Σ_h N_h mean_h(e)",337,222,575,35,24,NAVY)
    text(s,"3   Varianza con FPC",48,273,260,32,21,TEAL,True)
    text(s,"V_hat = Σ_h N_h² (1 − n_h/N_h) s_h² / n_h",337,273,575,35,23,NAVY)
    text(s,"4   IC normale 95%",48,324,260,32,21,TEAL,True)
    text(s,"IC95 = T_hat ± 1,96 sqrt(V_hat)",337,324,575,35,25,NAVY)
    text(s,"Precision: dividere per Qk. n_h ≥ 2; se n_h = N_h, il contributo di varianza è zero.",48,378,864,35,18,GRAY)
    text(s,"Limiti: residui rari e varianza osservata zero; IC marginali, non simultanei.\nRecall/NDCG richiedono propagazione e covarianze. I grafici usano gli IC validati del disegno.",48,425,864,65,19,TEAL,True)

    for k,s,number in [(10,"eval_a02","A02 / 07"),(20,"eval_a03","A03 / 07")]:
        base(s,f"Tutte le metriche @{k}","Percentuali; intervallo dove resta incertezza. Joinabilità Precision: 19 query, altre misure: 20.",number,hidden=True,
            note="FonteCSVresults/validation/evaluation-after-top10-census-20261221/metrics.csv. OgniICnondegenerepreservato. NDCGmacro, PrecisionQkconT07esclusasoloperjoin; pooledRecallmicroeF1micro20query. Intervalliesattidelcampionamentocondizionatialpool; nonnormaliverrzero. Le cifrearrotondatenonmodificanolostatoesatto/incerto. LLMpredizionifisse; etichetteumanereferenzadeldisegno.")
        for rubric,y,label in [("joinability",170,"JOINABILITÀ"),("semantic_relevance",327,"RILEVANZA SEMANTICA")]:
            text(s,label,48,y,864,24,16,TEAL,True)
            cells=[["Motore","NDCG","Precision","Recall","F1"]]
            for e,l in zip(ENGINES,LABELS):
                r=metric(rubric,e,k);cells.append([l]+[datum(r,m) for m in ("ndcg","precision","recall","f1")])
            table(s,cells,48,y+28,[110,189,189,188,188],29,14)

    s="eval_a04"
    base(s,"Da quali conteggi arrivano FPR e FNR?","Confronto con i voti umani finali: i denominatori fanno parte del risultato.","A04 / 07",hidden=True,
        note="690coppieosservate,481headcensus. Rubriche:joinTerra,semLuna. I tassiono sulseteffettivogiudicato, senzaICdicampionamentoperdescriverequelset; nonsonostimerappresentativedegli8000. Ilset690nonèSRS. FPsu69013.33/10.43%, FNsu6904.35/6.96%, diversi daFPR/FNR. I690includono quattroesempifewshotLuna: accordononindipendenteperquattrocasi.")
    table(s,[["Scope / rubrica","TP","FP","FN","TN","FPR","FNR"],
        ["690 · Joinabilità","358","92","30","210","30,46%","7,73%"],
        ["690 · Semantica","449","72","48","121","37,31%","9,66%"],
        ["481 top 10 · Join","302","55","23","101","35,26%","7,08%"],
        ["481 top 10 · Sem.","359","43","28","51","45,74%","7,24%"]],48,185,[239,75,75,75,75,162,163],44,18)
    text(s,"FPR = FP / (FP + TN)       FNR = FN / (FN + TP)",48,426,864,36,24,TEAL,True)
    text(s,"Descrizione dei casi valutati; per generalizzare al pool servono pesi e intervalli.",48,470,864,28,17,GRAY)

    s="eval_a05"
    ids=base(s,"Un esempio riuscito: antibiotici e chinoloni","Luca 120 · Due giudizi positivi, ma l’ibrido lo colloca fuori dalla top 10.","A05 / 07",hidden=True,keep_body=True,
        note="Casoordinal120, assegnazione121/270. TaskPsToliOuiWMdRh8kQ7vzg0Ho. T18sourcementor:5a70b301c868a712fd768a5d:0 candidate mentor:5a708ae4c868a712fd72ae4d:0. Overlap5su6distinticandidata, non6su6; evitareaffermazioneallcandidatesmatch. Umano1/1,Terra1Luna1. Rank2/4/12. Ivaloriesemplificatividellasorgentesonoverificatinellacolonnacompletadall'overlap,nonnecessariamenteprimarigadellavista.")
    replace(ids[7],"LIST OF ANTIBIOTICS",18);replace(ids[8],"QUINOLONE · DRUG",18)
    vals=[["Generic name"],["Ciprofloxacin"],["Gatifloxacin"],["Levofloxacin"],["Moxifloxacin"]]
    cell_table(ids[9],vals);cell_table(ids[10],[["Drug"]]+vals[1:])
    replace(ids[11],"Rank: lessicale 2°   ·   semantico 4°   ·   ibrido 12°\nOverlap: 5 dei 6 distinti candidati. Giudizi umani: 1 / 1.",22)

    s="eval_a06"
    ids=base(s,"Quando la colonna è formattata male","Luca 138 · Il contesto è chimico, i valori estratti sono proprietà degli elementi.","A06 / 07",hidden=True,keep_body=True,
        note="TaskiHAA9mLwOYPP50Ts75_O7rqr; T08period5chemicalelement controLanthanideChemicalelement. Sorgente18distinti,candidata9. Umano join0sem1; Terra0Luna1: nonfalsopositivoautomatico. Rankssemantic16hybrid3lexnull; overlap0. Mostrarecomeformattazionetraspostapuòrendereheaderingannevole; nonaffermarebugcorrettosenzaanalisi.")
    replace(ids[7],"PERIOD 5 · CHEMICAL ELEMENT",18);replace(ids[8],"LANTHANIDE · CHEMICAL ELEMENT",18)
    cell_table(ids[9],[["Chemical element"],["Rubidium"],["Strontium"],["Yttrium"],["Zirconium"]],18)
    cell_table(ids[10],[["Chemical element"],["Atomic number"],["electron configuration"],["E° Ln/Ln"],["1st Ionisation energy"]],18)
    replace(ids[11],"Overlap 0   ·   Joinabilità 0   ·   Rilevanza semantica 1\nRank: semantico 16°, ibrido 3°.",22)

    s="eval_a07"
    base(s,"Astronomi in tabelle con titoli diversi","Luca 191 e 243 · Casi pertinenti, recuperati dal lessicale nei ranking congelati.","A07 / 07",hidden=True,
        note="Noteoriginaliutente: 'senza corrispondenze', conservateinDEMO_QUERIES. Verifichecompletelookup:191overlap7,lex5;243overlap10,lex3. Entrambi semantic/hybridnullrun. Nonprovasemanticzerooverlap. 191creatorChinesestarmaps vsastronomers;243personsnamedafterscientificlaws. Labels1/1suentrambi. Task6kkhEHRbCXDVU7zHvTJBnqJj/NFTxr4QuJUe1JfcHNk7FaF1O.")
    text(s,"CHINESE STAR MAPS · CREATOR",48,181,410,33,20,TEAL,True)
    text(s,"Wu Xian\nGan De\nShi Shen\nGuo Shoujing",48,232,410,139,27,NAVY)
    text(s,"Lessicale: 5°\n7 nomi in comune con la sorgente",48,403,410,60,22,TEAL,True)
    text(s,"SCIENTIFIC LAWS · PERSON(S)",510,181,402,33,20,TEAL,True)
    text(s,"Albert Einstein\nFrank Drake\nIsaac Newton\nJohannes Kepler",510,232,402,139,27,NAVY)
    text(s,"Lessicale: 3°\n10 nomi in comune con la sorgente",510,403,402,60,22,TEAL,True)


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    slides()
    # Retain ALL original slides; the new section is inserted after the search section.
    originals=[s["objectId"] for s in TEMPLATE["slides"]]
    new=[m["id"] for m in MANIFEST]
    order=originals[:14]+new[:11]+originals[14:17]+new[11:]+originals[17:]
    assert len(new)==18, len(new)
    assert len(set(order))==len(order)==43
    result=dict(presentation_id=PRES,requests=REQ,manifest=MANIFEST,notes=NOTES,
        order=order,section_ids=new,source_slide_ids=originals,excludes="ablation",
        narrative_seconds=[40,75,45,85,90,90,80,65,30])
    assert sum(result["narrative_seconds"])==600
    (OUT/"build-requests.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"slide-map.json").write_text(json.dumps(MANIFEST,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(dict(slides=len(new),requests=len(REQ),target=PRES)))


if __name__=="__main__":
    main()
