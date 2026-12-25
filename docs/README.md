# Milestone di valutazione · guida operativa

Lo stato corrente e il diagramma sono nella [roadmap](ROADMAP.md).
Il [disegno della valutazione](EVALUATION_DESIGN.md) definisce il metodo;
il [PRD](PRD.md) serve ai task sui requisiti del prodotto.
Le regole di consultazione sono in `AGENTS.md`: leggere soltanto quanto serve
al task. Lo [storico](archive/README.md) non è un prerequisito automatico.

I [casi interessanti per demo e presentazione](DEMO_QUERIES.md) si consultano
solo per registrarli, recuperarli o preparare questi materiali.

## Stato da cui ripartire

- M1 conclusa: identità e integrità degli input e verifica separata dei quattro indici.
- M2a conclusa sul campione; M2b è un extra opzionale finale.
- M3 iniziale conclusa; estensione approvata a 20 query, registro con ID e hash separato.
- M4 conclusa: ranking congelati, 2.000 coppie test e 50 di sviluppo disgiunte.
- M4u conclusa: UI locale cieca, coda delle 50 coppie di sviluppo e ripresa persistente.
- Le 50 coppie sono annotate; tre rettifiche autorizzate conservano gli originali.
- M5 conclusa: Terra Batch low, quattro esempi (2+/2−) scelti dal gruppo e configurazione congelata.
- M6 iniziale ed estensione concluse: 8.000/8.000 giudizi, riusando i 2.000 originali.
- M7 conclusa: 420 coppie sulle 20 query, due etichette complete per coppia,
  140 per annotatore; originali e quattro revisioni conservati.
- M8 conclusa: metriche LLM-only, PPI e HT per entrambe le rubriche,
  k=5,10 e IC simultanei separati per rubrica. Prossimo passo M9.
- Ricalcolo M8 richiesto dal gruppo concluso: Capped Recall macro,
  equivalente a precision normalizzata e F1 normalizzata; risultati
  ordinari precedenti conservati. Nessun avvio M9.
- Decisione M8 corrente: Precision@10 ordinaria e NDCG@10; T07 esclusa
  dalla sola Precision di joinabilità (19 query), NDCG su tutte le venti.
  Rilevanza semantica su tutte le venti query; FP/FN osservati e stimati
  con HT diretto, coerente con i residui PPI.
- IC M8 aggiornati: famiglie esatte separate per Precision e NDCG,
  ciascuna al 95% entro rubrica; sensibilità normale marginale della sola
  Precision, con diagnostiche per i residui rari. Nessun avvio M9.
- Branch principale: `main`, consolidato dalla versione di riferimento
  `analisi-dataset`; cronologie dei branch precedenti integrate il 25 dicembre.

## Completamento umano delle top-10

**Raccolta conclusa il 21 dicembre:** 270/270 coppie con entrambi i voti,
una revisione; 690 coppie umane totali, di cui tutte le 481 nell'unione
top-10. Il [ricalcolo a k=10,20](../results/validation/evaluation-after-top10-census-20261221/metrics.csv)
conserva gli intervalli dove rimangono quantità stimate: Recall/F1,
top-20 e NDCG@10 di joinabilità per tre query con ideale incerto.
Precision@10 e NDCG@10 semantica sono esatte rispetto ai giudizi umani.
Gli IC principali sono quelli del disegno umano; le diagnostiche normali
della Precision@20 osservano residui tutti nulli nella coda e non attestano
assenza di errori nelle coppie non auditate.

Su richiesta del gruppo si valutano anche tutte le coppie mancanti
nell'unione delle top-10 dei tre motori, sulle venti query congelate.
Deduplicazione per `(query_id, candidate_column_id)`: 481 coppie complessive,
211 già valutate nell'audit M7 e **270 nuove**, tutte assegnate a **Luca**.
La stessa candidata recuperata da più motori compare una volta per query;
la stessa candidata associata a query diverse costituisce coppie distinte.

La coda supplementare è già preparata. Per avviarla o riprenderla:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\evaluation\Start-HumanReview.ps1 -Port 8506 -Queue results/validation/local/evaluation/top10-completion-20261220/queue.sqlite -OpenBrowser
```

In VS Code è disponibile **Mentor · Valuta top-10 mancanti (Luca)**.
Aprire <http://127.0.0.1:8506>, scegliere Luca e assegnare entrambi i voti.
Persistenza, revisione append-only e tabelle originali usano la UI esistente.
Il conteggio iniziale è 0/270; le 211 coppie precedenti non vanno rivalutate.
La coda M7 su 8504 e tutti i suoi originali restano separati.

`ready.json` attesta solo la preparazione, non giudizi già raccolti.
`census_manifest.parquet` conserva appartenenze ai ranking, hash e scope;
i metadati dei ranking non vengono esposti nell'interfaccia.
Si riusa la riserva residua di 23 correzioni della campagna, condivisa con M7:
non è una nuova riserva. Il massimo M7 passa da 604 a 874 atti, più i 50 del
pilot ripetuto separato (924 cumulativi); i 270 nuovi invii sono autorizzati
dalla richiesta di completare le top-10.

Solo per una **nuova** preparazione, su directory inesistente:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.top10_completion --generation results/validation/local/evaluation/m7-twenty-query-pools-20261219 --audit results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite --output results/validation/local/evaluation/top10-completion-nuova --annotator Luca
```

Non rigenerare una coda per riprenderla. Il comando verifica gli artefatti
congelati, l'identità di pool e audit, gli stamp del corpus già attestato,
l'unicità e le evidenze originali; crea zero giudizi. Le nuove coppie non
sono un'estensione casuale dell'audit M7: nessuna probabilità originale
viene modificata e nessuna metrica è ricalcolata automaticamente.

Ricalcolo offline, conservando i risultati storici e usando un output nuovo:

```powershell
.\.venv\Scripts\python.exe -m analysis.evaluation_m8.after_top10_census --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --queue results/validation/local/evaluation/top10-completion-20261220/queue.sqlite --output results/validation/evaluation-after-top10-census-nuovo
```

La Precision di joinabilità esclude T07 anche a k=20; NDCG, Recall e F1
mantengono tutte le venti query. Le posizioni mancanti contano zero:
il lessicale restituisce 394 posizioni su 400 a k=20 (T18 ha 14 hit).
I punti PPI raw e proiettati, il confronto HT/LLM e tutte le diagnostiche
rimangono nel JSON; i limiti umani non sono centrati sui punti proiettati.

## Ambiente

Comandi dalla root, con Python 3.12 e l'ambiente `.venv` già disponibile.
Solo se l'ambiente manca:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Interfacce correnti

L'Explorer è `demo/web.py` con asset HTML/CSS/JavaScript in `demo/web_assets/`;
usare il task **Mentor · Avvia progetto e apri Explorer**, che esegue il launcher
`scripts/data/Start-LexicalExplorer.ps1`. L'API è sulla porta 8511 e l'Explorer
sulla 8503. Il Dev Container avvia la stessa UI con Uvicorn; API e corpus devono
essere configurati separatamente. La UI delle annotazioni è `demo/human_review.py`
con asset in `demo/human_assets/`, avviata dai comandi delle sezioni M4u/M7.

La presentazione è conservata in [Google Slides](https://docs.google.com/presentation/d/1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8/edit).
Gli export e le prove locali sono stati eliminati su richiesta del gruppo.
I [dati estratti dalle lavorazioni](../results/analysis/preserved-evidence-20261221/README.md)
e le [note matematiche](archive/evaluation-notes-20261221/README.md) restano conservati.

## Verifiche

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration" --tb=short -q
```

Le prove offline usano fixture e non attestano disponibilità dei servizi o
prestazioni full. Eseguire i controlli live separatamente quando il task li richiede.

## M1 · controllare gli input esistenti

Usare `mentor-full-02` e i relativi manifest, lookup, KG, archivio embedding,
mappe e gerarchia. I quattro indici fisici devono appartenere allo stesso
snapshot. Non mescolare fixture, campioni o generazioni full.

```powershell
New-Item -ItemType Directory -Force results/validation/local/evaluation | Out-Null
.\.venv\Scripts\python.exe -m src.evaluation.verification --output results/validation/local/evaluation/m1-nuova-verifica.json
.\.venv\Scripts\python.exe -m src.evaluation.verification --es-url http://127.0.0.1:9220 --live-output results/validation/local/evaluation/m1-live-nuova-verifica.json
```

Scegliere nomi nuovi: i checkpoint non vengono sovrascritti. Se gli input
mancano, procurarsi il pacchetto del gruppo. Il ripristino è un task specifico:
richiede Docker Desktop, spazio per ZIP/estrazione/indici, ZIP64 e NTFS per
pacchetti grandi. Se il pacchetto locale include `scripts/transfer/`, il comando è:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\transfer\Ripristina-Mentor.ps1
```

Questi script sono locali, non inclusi nel checkout Git. Verificare che siano
disponibili prima dell'uso. Il ripristino dei quattro indici può assegnare nuovi
UUID e aggiorna i riferimenti locali solo dopo i controlli di mapping,
provenienza e conteggi; conserva vettori e cluster del pacchetto. Non eseguirlo
come parte di un semplice controllo M1. I dettagli sono nello storico del
[trasferimento](archive/TRASFERIMENTO_MENTOR.md).

## M2 · studiare cluster e sottocluster

Lo studio full è un extra opzionale finale e non blocca M3. La campagna usa
mappe e KG esistenti, con versioni registrate prima dello screening e congelate
con i pool. L'extra non modifica retroattivamente i risultati della campagna.

Lo studio su campione riusa gli embedding e non attiva mappe:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_clustering_study.py -q --tb=short
.\.venv\Scripts\python.exe -m analysis.clustering_study --output data/processed/clusters/mentor-full-02/experiments/m2-nuovo-campione
```

Usare una directory nuova. Il comando è limitato al campione da 8.192 tabelle;
non esegue M2b. I risultati M2a restano nello storico e negli
aggregati originali; nessun esito sul campione autorizza un'attivazione full.

Per M2b il piano è congelato in `config/clustering_study_full.json`: due thread,
8 GiB RSS, due ore, 2 GiB output; servono almeno 10 GiB di RAM disponibile e
3 GiB di disco libero. Il comando controlla le risorse prima di leggere i dati
e sorveglia il processo di lavoro ogni 0,2 secondi. I limiti possono essere
superati brevemente fra due osservazioni. Non chiudere applicazioni dell'utente.

```powershell
.\.venv\Scripts\python.exe -m analysis.clustering_full_study --output data/processed/clusters/mentor-full-02/experiments/m2b-nuovo-full --preflight-output results/validation/local/evaluation/m2b-nuovo-preflight.json
```

Usare percorsi nuovi e creare prima la directory dei checkpoint come in M1.
Un preflight bloccato non crea la generazione. Se il worker parte, richiedere
sia `report.json` completo sia il checkpoint `*-monitor.json` con stato `passed`;
`RUN_INVALID.json` segnala una generazione non valida. Nessuna mappa viene attivata.
Il preflight del 19 dicembre è [conservato](../results/validation/evaluation-m2b-preflight-20261219.json):
il blocco riguarda soltanto l'extra opzionale e non impedisce M3.

## M3 · cinque query approvate

Il gruppo ha approvato **cinque query di test**, elencate solo nel
[registro definitivo](../analysis/TEST_QUERIES_20261219.md) e nel relativo CSV:
Player di UEFA Champions League, Artist di Seven Ages of Rock, City degli
Europei U23, Chemical name e IOC-Code degli ASEAN School Games.
Le liste candidate superate sono state tolte da analysis; le evidenze originali
restano nello storico locale ignorato da Git.

La decisione sostituisce le precedenti quote di venti test e due numeriche:
le fasce di hit restano descrittori osservati. La campagna non include query
numeriche e non permette conclusioni su nuove query o sul corpus generale.
Il gruppo ha scelto di usare le stesse cinque sorgenti per il pilot del giudice,
con **50 coppie di sviluppo disgiunte dalle 2.000 coppie di test**.

## M4 · ranking e pool riproducibili

[Report M4](archive/EVALUATION_M4_20261219.md) e
[attestazione](../results/validation/evaluation-m4-20261219.json). Generazione valida:
`results/validation/local/evaluation/m4-five-query-20261219-v2`. I Parquet
originali sono locali e non vengono sovrascritti.

I tre motori condividono snapshot, colonne non vuote ed esclusione dell'intera
tabella sorgente. Lessicale: posting complete, overlap/IDF/ID; semantico puro:
kNN sui vettori esistenti; ibrido: RRF60 di testo e vettori. Profondità 500,
num_candidates kNN 2.500, top-30 di ogni motore inclusi integralmente nel pool.

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.build_pools --output results/validation/local/evaluation/m4-nuova-generazione
```

Il percorso deve essere nuovo. Il comando verifica gli input, riusa KG,
cluster e sottocluster attivi, costruisce il residuo completo su disco e salva
Parquet con schemi espliciti: queries, runs, pool e development. Produce 400
coppie/query con H1 75/20/5, N_h/n_h e probabilità registrate; riserva inoltre
10 coppie/query dai motori, esterne al pool di test, per lo sviluppo.
Non rigenera descrizioni o embedding e non chiama modelli.
I ranking e i pool di questa generazione precedono i giudizi; il pilot M5
sceglie il giudice, senza cambiare retroattivamente i motori o i pool.


## M4u · giudizi umani di sviluppo

La ripetizione del pilot a due dimensioni è conclusa: 50/50 coppie
(Luca 17, Forest 17, Dragos 16), con entrambi i voti registrati.
Il task dedicato e l'avvio su porta 8505 sono stati ritirati su richiesta.
Il database locale `pilot-dual-repeat-20261220/queue.sqlite` conserva i giudizi;
i voti storici M5 restano separati. Per continuare l'audit usare il task
**Mentor · Avvia valutazione umana M7**, su <http://127.0.0.1:8504>.

Avviare la UI sulla coda già preparata, senza ricrearla:

```powershell
.\.venv\Scripts\python.exe -m demo.human_review --queue results/validation/local/evaluation/m4u-development-20261219.sqlite
```

Aprire <http://127.0.0.1:8504> e scegliere il proprio nome: Luca, Forest o
Dragos. Le 50 coppie sono assegnate rispettivamente 17/17/16, con ordine
casuale fissato prima dei giudizi. Usare **un'unica coda sul PC**, passando
da un annotatore all'altro; le tre copie indipendenti non costituiscono una
campagna condivisa. La scelta del nome identifica l'annotatore, senza login.

Confrontare le chiavi evidenziate e il contesto; «Apri tabella» permette di
scorrere tutte le righe e colonne originali, una tabella alla volta. I soli
giudizi sono 1 rilevante (anche con conversioni) e 0 non rilevante. I voti
sono immediatamente persistenti e non modificabili dalla UI; ricaricare o
riavviare riprende dalla prima coppia ancora da valutare. Un errore blocca
il voto e richiede di ricaricare la coppia. Non copiare né azzerare il database
per ripetere giudizi: questi rientrano nel budget umano.

La coda e i voti originali rimangono nel database SQLite locale ignorato da
Git. Conservarlo anche dopo i 50 giudizi. Motori, ranking, strati, punteggi e
voti altrui non sono esposti. Nessuna chiamata a modelli o Elasticsearch.
Per la nuova coda M7 si vedano i comandi sotto: 420 coppie, 140 a testa,
più 27 atti di riserva per correzioni. I 50 giudizi originali restano congelati.

Solo per una **nuova** preparazione concordata, su un percorso che non esiste:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.human --generation results/validation/local/evaluation/m4-five-query-20261219-v2 --output results/validation/local/evaluation/m4u-nuova-coda.sqlite
```

Il comando verifica gli hash M4 e del corpus, la disgiunzione delle 50 coppie
dai 2.000 test e il caricamento delle evidenze originali. Non sovrascrive code.
All'avvio e durante l'uso la UI verifica dimensioni e timestamp dello snapshot
attestato; se cambia, blocca il lavoro. Non modificare gli artefatti mentre
si annota. [Report M4u](archive/EVALUATION_M4U_20261219.md).

Prima di iniziare i giudizi, prova browser Windows/Edge su una copia temporanea isolata della coda
(i voti simulati non entrano nella campagna; output nuovo):

```powershell
.\.venv\Scripts\python.exe scripts/evaluation/smoke_human_ui.py --queue results/validation/local/evaluation/m4u-development-20261219.sqlite --output results/validation/local/evaluation/m4u-nuova-prova-browser
```

## M5 · pilot del giudice

Generazione locale: `results/validation/local/evaluation/m5-terra-20261219`.
Braccio aggiuntivo richiesto dal gruppo, con due esempi positivi e due negativi:
`results/validation/local/evaluation/m5-terra-20261219-fourshot`. Le 40 coppie
restano le stesse; i sei esempi esclusi rimangono riservati. Riprendere il nuovo
Batch con lo stesso comando seguente, usando il percorso con suffisso `-fourshot`.
Il [prompt esatto](../prompts/evaluation/judge_it_v1.txt) non richiede spiegazioni.
I [dieci esempi originali e i quattro scelti](../config/evaluation_pilot.json) hanno etichette
ed evidenze originali conservate soltanto nel pacchetto locale; gli altri 40
casi sono uguali per i due bracci. Le tre correzioni 1→0 sono nella tabella
append-only `amendments`; `judgments` conserva i 50 voti originali e la vista
`effective_judgments` espone quelli rettificati. Backup locale prima delle correzioni.

Per riprendere **lo stesso** Batch e raccoglierne l'esito, senza duplicare invii:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.judge_batches --run results/validation/local/evaluation/m5-terra-20261219
```

Il comando conserva ID remoti, richieste e risposte raw, controlla hash e budget
e fa al massimo un retry dei casi irrisolti. Se un invio è incerto lo riconcilia
tramite i metadati remoti; non ne crea automaticamente un altro. Il pilot usa
Batch Responses, Terra low, nessuno strumento esterno e nessun giudizio di test.
Non rigenerare un pacchetto per riprendere un invio già esistente.

I risultati sono in `pilot-report.json`: 35/40 accordi con le etichette umane
per entrambi i bracci, stessi cinque disaccordi, zero irrisolti. Tariffazione
base calcolata dall'usage: 0,0196765 USD senza esempi e 0,0548715 USD con dieci;
totale iniziale 0,074548 USD. Il successivo braccio con quattro esempi ottiene
36/40 accordi, zero irrisolti, e costa 0,0334765 USD: **pilot cumulativo
0,1080245 USD**. Sono costi da token, non una fattura; riserva aggiuntiva
del 10% nel controllo del budget. La richiesta del gruppo di usare quattro
esempi è registrata nel freeze:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.judge_freeze --run results/validation/local/evaluation/m5-terra-20261219-fourshot --arm 4 --authority "scelta esplicita del gruppo"
```

Il freeze è già stato eseguito: non ripeterlo o sovrascrivere `frozen.json`.
La configurazione registra `final_fewshot_count=4` e `fourshot_pairs` come lista
definitiva. Non avvia M6. Proiezione lineare sui 2.000 test: 1,673825 USD;
inclusi tutti i pilot già eseguiti: 1,7818495 USD (circa 1,97 USD con margine
del 10% arrotondato per eccesso). [Report M5](archive/EVALUATION_M5_20261219.md).

## M6 · giudizi sulle 2.000 coppie di test

Generazione locale: `results/validation/local/evaluation/m6-terra-fourshot-20261219`.
Conclusa: **2.000/2.000 coppie**, 982 positivi e 1.018 negativi automatici,
zero duplicati e irrisolti. Costo Batch M6 **1,5289 USD**, cumulativo con M5
**1,6369245 USD**. [Report M6](archive/EVALUATION_M6_20261219.md) e
[attestazione](../results/validation/evaluation-m6-20261219.json).
Il prompt, i quattro esempi e le impostazioni del giudice provengono dal freeze
M5; le candidate sono esattamente i cinque pool M4 da 400. Evidenze originali
lette da Parquet e conservate su disco in `evidence.sqlite`, separate da ranking
e risultati. Nessun embedding, descrizione o indice rigenerato.

Riprendere la stessa generazione e gli stessi Batch, senza duplicare invii:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.annotation_run advance --run results/validation/local/evaluation/m6-terra-fourshot-20261219 --segmented --wait
```

Il Batch unico è stato rifiutato per capacità della coda prima di elaborare
richieste; il trasporto suddivide le stesse richieste in piccoli job, al massimo
due contemporanei, dimezzando la dimensione dopo un rifiuto di capacità.
Questi rifiuti con zero richieste elaborate restano registrati separatamente
dai tentativi di giudizio. Ogni coppia ha al massimo un retry semantico, soltanto
se mancante, invalida o insufficiente, con evidenze più ricche e stesso prompt.
Non convertire casi irrisolti in negativi né creare una nuova generazione per
riprendere questa. Un invio incerto viene riconciliato tramite ID/metadati remoti.
Nella campagna conclusa un job bloccato è stato annullato conservando gli
output parziali: ritentate soltanto dieci coppie mancanti e una insufficiente.

Per la conclusione sono necessari `complete.json`, `judgments_llm.parquet` e
`judgments_llm.jsonl`: esattamente 2.000 coppie uniche con voto 0/1 e provenienza
di richiesta, risposta ed evidenze. `report.json` da solo può essere incompleto.
Una nuova invocazione dopo il completamento verifica gli hash senza chiamare
il modello. Conservare generazione e originali fuori da Git.

## Estensione a 20 query e M7 · audit umano

Le quindici aggiunte sono approvate nel [registro operativo](../analysis/TEST_QUERIES_20_20261219.csv).
Si usa [evaluation_twenty.json](../config/evaluation_twenty.json) senza cambiare
la configurazione e gli artefatti originali delle cinque query. Pool estesi:
`results/validation/local/evaluation/m7-twenty-query-pools-20261219`,
8.000 coppie; T01–T05 riusano ranking e pool originali. Le 150 nuove coppie
di sviluppo restano solo riservate, non assegnate agli annotatori.

La valutazione Terra aggiuntiva riguarda solo T06–T20, con stesso prompt ed
esempi M5, nella generazione `m6-extension-fifteen-terra-20261219`.
Conclusa con 6.000/6.000 esiti nuovi, zero retry: costo aggiuntivo **4,548068 USD**;
totale con tutte le valutazioni precedenti e M5 **6,1849925 USD**.
[Report M7](archive/EVALUATION_M7_20261219.md) e
[attestazione](../results/validation/evaluation-m7-20261219.json).
Una ripresa usa gli stessi Batch, mai un nuovo percorso:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.annotation_run advance --run results/validation/local/evaluation/m6-extension-fifteen-terra-20261219 --segmented --wait
```

La coda M7 è già preparata sulle 8.000 predizioni binarie verificate. Campionamento SRS senza reinserimento nei quattro gruppi globali
(top-10 uniti × voto Terra); i gruppi, le probabilità e i voti Terra restano
fuori dall'interfaccia. La raccolta è stata azzerata su richiesta del gruppo:
101 giudizi e 3 correzioni M7 sono nel solo backup storico locale. Si rifanno
le stesse 420 coppie, con due voti indipendenti (joinabilità e rilevanza
semantica). Al riavvio ogni annotatore ripartiva da 0/140. Il registro della
coda ha un massimo di 604 invii, incluso lo storico e 27 correzioni di
riserva; il limite precedente di 500 è superato dal riavvio autorizzato.
Il successivo pilot ripetuto aggiunge separatamente 50 invii: totale
autorizzato 654. Alla chiusura sono 581/604 nella coda e 631/654 includendo
il pilot ripetuto; restano 23 correzioni disponibili.

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.audit --generation results/validation/local/evaluation/m7-twenty-query-pools-20261219 --predictions results/validation/local/evaluation/m6-terra-fourshot-20261219 results/validation/local/evaluation/m6-extension-fifteen-terra-20261219 --output results/validation/local/evaluation/m7-audit-twenty-20261219
.\.venv\Scripts\python.exe -m demo.human_review --queue results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite
```

In VS Code usare **Terminale → Esegui attività → Mentor · Avvia valutazione umana M7**:
avvia il servizio o riusa quello già attivo sulla stessa coda e apre il browser.

La prima riga del comando è solo per documentare la preparazione già eseguita;
per riavviare usare soltanto la seconda. Non ripetere la preparazione: il database conserva
assegnazioni, originali e revisioni. Aprire <http://127.0.0.1:8504>, scegliere
Luca, Forest o Dragos. **Coppia precedente/successiva** permette di rivedere
soltanto le proprie coppie già annotate; **Riprendi da valutare** torna alla
prima non votata. Selezionare un voto per la joinabilità e uno per la rilevanza
semantica, poi **Salva entrambi i giudizi**. Le due decisioni sono visibili
durante la revisione: modificarle e salvarle registra una correzione senza
cancellare l'originale. I giudizi automatici restano nascosti agli annotatori.
Non è possibile saltare avanti alle coppie non ancora valutate. Gli errori
di caricamento bloccano anche la correzione. A riserva esaurita resta possibile
consultare lo storico; le ulteriori modifiche vengono bloccate.

`ready.json` attesta la preparazione, non la raccolta dei giudizi.
**M7 è conclusa:** 420 valutazioni umane reali, 140 a testa, entrambe le
etichette complete e quattro revisioni. L'export di Forest è archiviato in
`results/validation/local/evaluation/m7-audit-twenty-20261219/imports/forest-20261220/source/`;
backup e report dell'importazione sono nella sottocartella `applied/`.
[Report di chiusura](archive/EVALUATION_M7_COMPLETE_20261220.md) e
[attestazione aggregata](../results/validation/evaluation-m7-completion-20261220.json).
Database operativi, manifest Parquet e risposte Terra restano fuori da Git.
Su richiesta del gruppo del 25 dicembre, l'[archivio umano versionato](../results/validation/human-evaluations-20261225/README.md)
conserva in JSON i voti originali, le revisioni, nove snapshot storici,
l'export Forest e le assegnazioni, organizzati in sole due cartelle:
`pilot/` contiene 50 coppie del pilot a due rubriche, `finale/` le 690 coppie
test. Ogni `valutazioni.json` (anche CSV) affianca `joinability_label` e
`semantic_label` nella stessa riga. I due `storico.json` conservano tutti
gli originali e le revisioni, inclusi i 50 giudizi di sviluppo iniziali a
sola joinabilità; non si inventano etichette semantiche mancanti. Gli originali locali
rimangono intatti; per riprodurre l'export in una directory nuova usare
`scripts/evaluation/export_human_archive.py --output NUOVA_CARTELLA` con
il Python dell'ambiente del progetto. Nessun Parquet o segreto è pubblicato.

Per passare una copia della coda a Forest su un altro PC già dotato dello stesso
corpus, il pacchetto locale include `portable_m7.py`, `queue.sqlite` e
`handoff.json`. Dalla root della repository, eseguire il launcher del pacchetto
oppure `python PERCORSO_PACCHETTO/portable_m7.py --repo .`.
Lo script verifica gli hash del manifest e dei tre artefatti letti dalla UI,
poi adatta percorso e timestamp soltanto nella copia `queue-Forest.sqlite`.
Non rigenera dati o assegnazioni e conserva voti e revisioni. Un successivo
avvio riprende la stessa copia; `--lexical PERCORSO` permette un corpus fuori
dalla posizione standard. Per restituire un backup SQLite coerente usare
`--export`: il file originale del pacchetto e la coda principale restano intatti.
Le copie non si sincronizzano. Per un export JSON a due etichette,
`src.evaluation.import_human` verifica sessione, snapshot, manifest, tutte le
assegnazioni dell'annotatore, ricevute delle celle originali, catena delle
revisioni e budget. L'importazione conserva timestamp e originali e rimappa
gli ID delle revisioni locali al PC dell'annotatore: non sovrascrive i voti
degli altri. Una ripetizione identica non aggiunge righe né consuma altri atti.

Verifica in sola lettura (non crea cartelle):

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.import_human --queue results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite --input PERCORSO_EXPORT.json
```

Per applicare aggiungere `--apply --output NUOVA_CARTELLA_LOCALE`. La cartella
di output deve essere nuova e stare fuori da Git, per esempio sotto
`results/validation/local/evaluation/m7-audit-twenty-20261219/imports/`.
Contiene copia byte per byte dell'export, backup SQLite verificato e report
con la corrispondenza degli ID. La scrittura è una sola transazione: un
conflitto o una modifica concorrente della coda annulla l'intera importazione.
Le righe `final_judgments` espongono i due valori finali derivati dagli
originali e dalle revisioni; non si importa quella proiezione come nuovi voti.

Il riavvio è già stato eseguito: **non ripeterlo**. Il backup della precedente
raccolta è `results/validation/local/evaluation/m7-audit-twenty-20261219/queue-before-dual-labels-20261219.sqlite`.
Il comando dedicato è `python -m src.evaluation.restart_human --queue PATH --backup NUOVO_PATH`:
richiede il server fermo, crea un backup SQLite verificato, conserva le
assegnazioni e rifiuta il reset di una sessione già a due dimensioni.
Le note in DEMO_QUERIES riportano i voti della sessione storica scartata,
non etichette della nuova raccolta.

## M7–M11 · proseguire una milestone alla volta

La [preparazione Luna per la rilevanza semantica](../results/validation/evaluation-luna-semantic-preparation-20261219.json) mantiene
separati pool originali, giudizi Terra, giudizi umani ed eventuali output Luna.
Gli output Luna sono stati validati e consolidati durante M8 come descritto
nel documento dedicato. Il comando seguente verifica soltanto la preparazione:
non legge chiavi, non chiama servizi e non attesta un export finale Luna.

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.semantic_prepare verify --run results/validation/local/evaluation/luna-semantic-twenty-20261219
```

## M8 · metriche e intervalli conclusi

**Aggiornamento IC corrente:** famiglie esatte separate per Precision
(G1/G2) e NDCG (G1-G4), almeno 95% simultaneo sui tre motori entro ciascuna
metrica/rubrica, senza garanzia congiunta tra famiglie. Si aggiunge la
sensibilità normale marginale della sola Precision, approssimata e con
avviso sui residui rari. Punti e NDCG invariati; precedenti IC conservati.
[Report](archive/EVALUATION_M8_CI_FAMILIES_20261220.md),
[JSON](../results/validation/evaluation-m8-ci-families-20261220/metrics.json),
[CSV](../results/validation/evaluation-m8-ci-families-20261220/precision.csv).

Per riprodurre usare due directory nuove, poi il verificatore indipendente:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.precision_intervals --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --selected results/validation/local/evaluation/m8-selected-metrics-20261220 --output results/validation/local/evaluation/m8-ci-nuova-verifica
.\.venv\Scripts\python.exe -m src.evaluation.precision_intervals --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --selected results/validation/local/evaluation/m8-selected-metrics-20261220 --output results/validation/local/evaluation/m8-ci-nuova-riproduzione
.\.venv\Scripts\python.exe -m analysis.evaluation_m8.verify_intervals --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --selected results/validation/local/evaluation/m8-selected-metrics-20261220 --run results/validation/local/evaluation/m8-ci-nuova-verifica --reproduction results/validation/local/evaluation/m8-ci-nuova-riproduzione --output results/validation/local/evaluation/m8-ci-nuovi-aggregati
```

Le **metriche correnti scelte dal gruppo** sono nel
[report](archive/EVALUATION_M8_SELECTED_20261220.md),
[JSON](../results/validation/evaluation-m8-selected-20261220/metrics.json),
[CSV metriche](../results/validation/evaluation-m8-selected-20261220/metrics.csv) e
[CSV errori](../results/validation/evaluation-m8-selected-20261220/errors.csv).
Precision@10 ordinaria: joinabilità su 19 query escludendo T07, semantica
su venti. NDCG@10 resta su venti per entrambe. I riepiloghi successivi
in questa pagina sono baseline storiche conservate.

Riproduzione offline in cartelle nuove:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.final_metrics --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --output results/validation/local/evaluation/m8-selected-nuova-verifica
.\.venv\Scripts\python.exe -m analysis.evaluation_m8.verify_selected --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --run results/validation/local/evaluation/m8-selected-nuova-verifica --output results/validation/local/evaluation/m8-selected-nuovi-aggregati
```

Il **precedente ricalcolo normalizzato**, ora storico, è nel
[report dedicato](archive/EVALUATION_M8_NORMALIZED_20261220.md),
[JSON](../results/validation/evaluation-m8-normalized-20261220/metrics.json) e
[CSV](../results/validation/evaluation-m8-normalized-20261220/metrics.csv).
Le tre etichette precision normalizzata, Capped Recall e F1 normalizzata
sono alias di una sola misura macro; NDCG resta invariata. Punti raw e
proiettati sono distinti; gli IC non dipendono dalla proiezione.

Generazione privata corrente: `results/validation/local/evaluation/m8-normalized-20261220-v2/`.
Per ripetere offline usare una directory nuova:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.normalized_metrics --baseline results/validation/local/evaluation/m8-dual-metrics-20261220-v2 --output results/validation/local/evaluation/m8-normalized-nuova-verifica
.\.venv\Scripts\python.exe -m analysis.evaluation_m8.verify_normalized --run results/validation/local/evaluation/m8-normalized-nuova-verifica --output results/validation/local/evaluation/m8-normalized-nuovi-aggregati
```

Segue la baseline ordinaria originale, conservata per confronto e
provenienza. Il ricalcolo cambia la misura, senza modificare dati o ranking.

[Report e limiti](archive/EVALUATION_M8_20261220.md),
[metriche JSON aggregate](../results/validation/evaluation-m8-20261220/metrics.json),
[CSV](../results/validation/evaluation-m8-20261220/metrics.csv).
Generazione privata completa: `results/validation/local/evaluation/m8-dual-metrics-20261220-v2/`.
Il primo checkpoint senza suffisso è superato; entrambi sono conservati.

Per riprodurre **offline** in una directory nuova, senza invii API né scritture
su pool, ranking o coda umana:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.metrics --generation results/validation/local/evaluation/m7-twenty-query-pools-20261219 --queue results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite --predictions results/validation/local/evaluation/m6-terra-fourshot-20261219 results/validation/local/evaluation/m6-extension-fifteen-terra-20261219 --semantic-run results/validation/local/evaluation/luna-semantic-twenty-20261219 --output results/validation/local/evaluation/m8-nuova-verifica
.\.venv\Scripts\python.exe -m analysis.evaluation_m8.verify_and_export --run results/validation/local/evaluation/m8-nuova-verifica --output results/validation/local/evaluation/m8-nuovi-aggregati
```

Quattro IC di base per rubrica, otto totali; non si promette 95% congiunto
sulle due rubriche. La PPI semantica assume trascurabile la dipendenza dai
quattro esempi umani nel prompt; gli intervalli del disegno umano non usano
Luna. NDCG raw non definita resta `null`, con proiezione separata e flag.

La roadmap stabilisce dipendenze, criteri di completamento e prossimo passo.
EVALUATION_DESIGN governa query manuali, pool, pilot, audit e metriche. Per ora
non sono disponibili comandi operativi per tutte le milestone future: non
scambiare script e campagne storiche per il nuovo flusso.

Quando il task richiede di consultare il corpus nell'Explorer, avviare la task
VS Code **Mentor · Avvia progetto e apri Explorer**. Porte del progetto:
Elasticsearch 9220, API 8511, Explorer <http://127.0.0.1:8503>.
La chiave API serve soltanto ai task che chiamano modelli; conservarla nel `.env`
locale ignorato, mai in Git o nei report.

## Checkpoint di ogni milestone

Preservare il lavoro locale. Verificare prima le fixture pertinenti, poi i dati
previsti dal task; distinguere prove offline, live e giudizi umani. Aggiornare
la roadmap con evidenze, limiti e prossimo passo nello stesso commit, includere
solo i file pertinenti. Pushare `analisi-dataset` soltanto alla conclusione di
una milestone, mai per preparazioni o sottotask. Pull, merge, rigenerazioni e
attivazioni richiedono il perimetro concordato. Fermarsi al riepilogo dello step.
