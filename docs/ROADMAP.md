# Roadmap · analisi Tables e valutazione AI

Aggiornamento: 13 dicembre 2026. Milestone 1–3 completate; selezione della milestone 4 revisionata;
milestone 5 con protocollo v2 e due mini test eseguiti. Restano giudizi esterni e audit.

**Analisi statistica completata:** rigenerate da zero tutte le statistiche full e deepening,
compresi G01–G07, in `results/analysis/analisi-full-02-20261211-r03/`.
Unici input: sei Parquet di `analisi-full-02`, relativi manifest e i due indici
Elasticsearch della stessa generazione. Nessun report storico, altro Parquet
o vecchio aggregato entra nel calcolo. Le uscite precedenti restano archiviate.
Questa richiesta sostituisce il precedente vincolo di produrre solo i grafici mancanti.

## 1. Input e isolamento Git

- [x] Definire perimetro e roadmap.
- [x] Verificare `data/raw/tables.json`: 15.278.412.180 byte, 550.271 righe fisiche,
  SHA-256 `7cab75eee7a298e18fd9c64cd6f8f041d0f7969cd2f7e23d94890a9328433800`.
- [x] Collegare il lavoro a `lucese001/homework5-joinable-table-search` e creare
  un branch dedicato, preservando i file locali e la storia del repository.
  Branch: [`analysis/tables-ai-20261211`](https://github.com/lucese001/homework5-joinable-table-search/tree/analysis/tables-ai-20261211), base `9b6e061`.
- [x] Verificare risorse e fixture, inclusi i sei Parquet con audit.
- [x] Validare il campione uniforme di 200 tabelle, seed 42, prima del full:
  selezione identica a M1, conteggi riconciliati con M2 e sei Parquet verificati.
- [x] Produrre in una generazione separata `registry.parquet`, `catalog.parquet`,
  `columns.parquet`, `cells.parquet`, `frequencies.parquet` e il derivato
  `description-inputs/description_inputs.parquet`.
- [x] Validare conteggi, schemi, hash, appartenenze e manifest, compreso quello
  separato del sesto file. Conservare generazione e raw originali.

Completamento: sei Parquet validati e report di riconciliazione. Indicizzazione
successiva completata su richiesta; generazione non attivata.

Budget usato per la build: DuckDB 512 MB, due thread, batch da 8 MiB,
riserva disco 8 GiB. Generazione full validata: `analisi-full-02`. La fixture
`analisi-fixture-20261211` ha 3 tabelle accettate e uno scarto verificabile;
il raw full è stato controllato con una scansione completa di byte e hash.
[Verifica del raw](../results/validation/analysis-raw-input-20261211.json).

Il tentativo `analisi-full-01` ha completato la proiezione e la compattazione,
ma l'audit globale delle celle ha esaurito il limite di 512 MB. Rimane conservato
e inattivo. Il recupero usa gli adattatori esistenti in una generazione nuova,
verifica ogni digest e offset delle righe raw e applica la stessa uguaglianza
celle–distinti su **32 partizioni complete per tabella**. Nessun campionamento
e nessuna modifica al motore lessicale. [Procedura](ANALYSIS_EVALUATION.md#recupero-dopo-il-limite-di-memoria).

Esito full: **550.271 tabelle**, **2.469.387 colonne**, **43.452.478 celle**,
25.174.440 appartenenze e 9.357.185 valori distinti. Sei schemi e hash verificati;
il derivato conserva 542.770 righe ready e 7.501 skipped,
con motivi nel manifest separato. Audit 32/32 e riconciliazione con M2 riusciti.
[Report full](../results/validation/analysis-full-summary-20261211.json).

Indici Elasticsearch 8.19.0 generati e verificati su `http://127.0.0.1:9220`:
`mentor-lexical-analisi-full-02-exact` (**2.355.380 documenti**) e
`mentor-lexical-analisi-full-02-catalog` (**550.271 documenti**).
Fixture di integrazione e campione superati; ogni documento full riconciliato,
posting rappresentative complete, zero campi ignorati e indici bloccati in scrittura.
Il manifest `indexes.json` resta accanto ai Parquet; nessuna attivazione.
[Report indici](../results/validation/analysis-index-summary-20261211.json).

## 2. Rigenerazione completa del dataset

- [x] Ricalcolare G01–G07 dai nuovi Parquet, senza riutilizzare aggregati.
- [x] Rigenerare D01–D12 e I01: forma, densità, stati delle celle, copertura ×
  unicità, concentrazione, provenienza, contributi al costo e statistiche degli indici.
- [x] Verificare hash e UUID, coordinate complete e costi su partizioni esatte
  per valore e per colonna, mantenendo DuckDB a 512 MB.
- [x] Pubblicare **20 grafici PNG/SVG**, aggregati JSON e manifest nella
  [cartella unica](../results/analysis/analisi-full-02-20261211-r03/index.html).

Completamento: aggregati e figure riconciliati, con popolazione, unità,
denominatore, snapshot e limiti. [Matrice e comandi](ANALYSIS_EVALUATION.md).
Le descrittive full sono completate. I quattro probe di singoli valori sono
diagnostici con letture complete; non sostituiscono le 10 query pilot e 50 finali.

## 3. Progetto del backend iniziale

- [x] Distinguere ricerca nel catalogo V2 e home HTTP BM25.
- [x] Documentare criticità, contratto proposto e confronti di adozione.

Il prodotto di questa milestone è il [progetto](INITIAL_SEARCH_DESIGN.md),
senza modifiche a UI o motore lessicale.

## 4. Query e schede per l'altra chat

- [x] Implementare selezione deterministica, schede cieche e importazione.
- [x] Sull’indice full ora verificato selezionare **10 query pilot e 50 finali**,
  seed 42, almeno **20 candidati esterni** e overlap positivo.
- [x] Separare pilot/finale per provenienza, massimo una query per tabella,
  stratificare per cardinalità e costo; non selezionare in base ai giudizi AI.
- [x] Congelare top-20, configurazione, evidenze, ID e hash; esportare schede.

La selezione originaria di 60 query/top-20 è archiviata. Correnti **58 query**:
**8 pilot e 50 finali**, **580 coppie top-10**. Due posti pilot restano da completare
con nuove sorgenti: almeno 7 record validi e meno del 50% di distinti numerici.
Party resta fra le sorgenti già mantenute. Nessuna sostituzione automatica.
Screening completo di 600 colonne: 445 ammissibili.
Minimo fra le selezionate: 20 candidati esterni; nessun gruppo
di provenienza condiviso fra pilot e finale. Schede cieche e ZIP separati pronti.
[Esito e hash](../results/validation/ai-milestone4-summary-20261212.json) ·
[Consegna all’altra chat](AI_EVALUATION.md#campagna-full-congelata--12-dicembre-2026).

## 5. Rilevanza semantica e pubblicazione · protocollo v2

- [x] Introdurre `relevant`, `not_relevant`, `undetermined`, con motivazioni
  ed evidenze; distinguere rilevanza semantica e correttezza dell'overlap.
- [x] Derivare top-10 corrente: **80 coppie pilot e 500 finali**, con originali
  conservati solo nell'archivio locale e nuova identità della revisione v2.
- [x] Eseguire il mini test sintetico: 16 tabelle, quattro query, 60 giudizi
  binari completi congelati prima della ricerca; attesi manuali e Brute Force.
  Recall soltanto qui, con denominatore esaustivo.
- [x] Conservare tre pilot × top-10: **30 giudizi originali dell'assistente**, dopo la revisione,
  prima dell'associazione al ranking; 13 rilevanti, 11 non rilevanti, 6 non determinabili.
- [x] Implementare P@1/5/10, Success@1/5/10, MRR@10, completezza e limiti
  semantici; bootstrap finale distinto. Nessuna recall, F1 o nDCG sul corpus reale.
- [x] Completare misure top-10 seriali: un warm-up, 5 ripetizioni pilot e 20
  finali, posting complete e parità col congelato, senza Brute Force sul full.
  Esito: **1.040 ripetizioni mantenute**, 58 warm-up esclusi, zero errori.
- [ ] Importare i **50 giudizi pilot e 500 finali** ancora attesi dall'altra chat.
- [ ] Completare i due posti pilot con nuove sorgenti ammissibili prima di
  dichiarare raggiunto l'obiettivo 10 pilot/50 finali.
- [ ] Seconda lettura cieca di due coppie per query più tutti i non determinabili;
  conservare originali e disaccordi. Il mini audit comprende 11 coppie.
- [ ] Pubblicare l'efficacia finale dopo giudizi e audit completi; eventuali
  disaccordi restano non determinabili fino a decisione esplicita.

[Due mini report e stato](../results/evaluations/semantic-v2-20261213-r02/README.md)
· [Protocollo e consegna corrente](AI_EVALUATION.md). Nessuna soglia minima
di precisione: una valutazione verificabile può concludersi con risultati
negativi o incertezza residua. Il giudice AI è una ground truth operativa,
non una verifica indipendente. L'effetto operativo del join è fuori perimetro.

## Vincoli e verifiche già eseguite

Modificare solo analisi, progetto del backend iniziale e valutazione; preservare
UI, motore lessicale e componenti estranei per il merge dei due fork. Dati e
artefatti pesanti restano fuori da Git. Nessun lavoro su BiColumns.

29 test mirati superati su fixture; strumenti verificati anche sul caso 10+50.
Suite offline del 13 dicembre nel checkout Git: **315 superati, 6 integrazioni deselezionate**,
inclusi audit e costi partizionati, attesi indipendenti ed equivalenza degli aggregati.
Una prova di integrazione lessicale separata è passata su Elasticsearch.
La verifica pre-build precedente ne contava 285.
[Verifica pre-build](../results/validation/analysis-prebuild-summary-20261211.json)
· [Verifica campione](../results/validation/analysis-sample-summary-20261211.json).
Le query sono congelate; i nuovi giudizi seguono il protocollo semantico v2.
Restano le annotazioni esterne e la seconda lettura cieca; il mini test reale
ha 30 giudizi espliciti dell'assistente, separati dalle etichette della fixture.
[Validazione della nuova analisi](../results/analysis/analisi-full-02-20261211-r03/validation.json).
