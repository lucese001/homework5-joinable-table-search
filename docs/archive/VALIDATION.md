# Validazione di Source Discovery

Il protocollo distingue correttezza, efficacia ed efficienza. Per l'Homework 5, le prove principali riguardano MergeList e Mentor Tables. Recupero semantico e join composto hanno evidenze dedicate. [Requisiti accademici](../PRD.md)

## Qualità del corpus

Per ogni generazione registrare hash del raw, configurazione, versione degli schemi e identità dell'indice. Riconciliare letti, accettati, scarti, colonne, documenti e frequenze secondo il contratto di build. Pubblicare conteggi, medie, distribuzioni e percentili di dimensioni, null, vuoti e distinti insieme a frequenze, lunghezze delle posting e ripetizioni delle chiavi. Dichiarare denominatore e metodo per ciascuna misura. Usare questi dati per motivare gli strati di query e i casi estremi della demo. [Contratto dati](ARCHITECTURE.md)

## Correttezza con attesi verificabili

Costruire fixture piccole con risultati calcolati a mano per valori nulli, duplicati, pari merito, query senza risultati e posting multipagina. Confrontare automaticamente le liste ordinate di MergeList e Brute Force a parità di input, normalizzazione e k. Verificare che l'anteprima applichi l'uguaglianza dichiarata: due chiavi semanticamente affini possono produrre zero match e una chiave ripetuta può produrre più righe. Eseguire i test di integrazione Elasticsearch separatamente. [Verifica MergeList esistente](../../results/validation/m4-summary.json)

Per la chiave composta, usare una sorgente con `(San Pietro, RM)` e tre righe candidate `(San Pietro, MI)`, `(Altro, RM)` e `(San Pietro, RM)`. Il join per città trova due righe. Il join composto trova solo la terza. Rimuovendo la terza, resta una sola riga sorgente senza match, anche se ciascuna componente compare nella candidata. Aggiungere una chiave incompleta e un caso con due righe per lato sulla stessa tupla, che deve produrre quattro abbinamenti. Verificare anche la distinzione tra zero match accertati e assenza di match nel campione.

## Progressione delle prove

### Collaudo dei percorsi di ricerca dell’Explorer

Il 18 dicembre 2026 la suite offline ha superato 272 test. Le fixture coprono l’ordine esatto con spareggio IDF prima del top-k, il ripiego su ID colonna, il ramo KG prima della fusione testuale e la distinzione tra coppie esatte e semantiche. La suite Elasticsearch richiede un’istanza isolata. I suoi sette casi sono stati saltati perché gli URL di test non erano configurati.

Lo smoke test in lettura su `mentor-full-02` ha restituito sei risultati per modo. Con `Solar System` nell’header, le singole richieste Lessicale, Semantica e Ibrida hanno impiegato circa 1,10 s, 3,25 s e 1,28 s. La pubblicazione riportava 541.945 tabelle profilate su 550.271. Il KG era disponibile e Ibrida ha restituito candidati da entrambi i rami. Con `UN continental region` e `UN statistical region` come colonne sorgenti, le tre modalità di join hanno impiegato circa 4,18 s, 0,58 s e 2,96 s, con entrambi i profili disponibili. Il join esatto su `UN continental region` ha applicato l’IDF e ha contato 61.147 colonne candidate in circa 5,24 s.

Le misure sono richieste singole di smoke test. Ripetendo il join esatto con batch delle posting di 1 e 3, ordine e punteggi IDF sono risultati identici. Le fixture locali prive di indici attivi sono state verificate offline. Il collaudo live su una generazione separata di campione richiede il ripristino degli indici corrispondenti.

Playwright ha verificato le tre modalità in entrambi i percorsi, le azioni delle card, i badge KG e di provenienza, l’evidenziazione della colonna candidata anche nell’overlay e il pannello delle evidenze vuoto con overlap zero. L’overlay Embedding si apre anche dalla mappa a schermo intero e restituisce il focus al pulsante della tabella quando si preme Escape.

Il ricollaudo sulla porta abituale `8503` ha riprodotto il disallineamento fra la UI aggiornata e il vecchio processo API sulla `8511`. Playwright ha verificato l’avviso con la vecchia API, poi il recupero della selezione e l’invito a ricalcolare un risultato precedente dopo l’aggiornamento. Con Explorer 12 e servizio API 13, il launcher ha riutilizzato entrambi i processi al secondo avvio. Il collaudo ha usato gli indici esistenti di `mentor-full-02` su `9220` e ha ripetuto i flussi di ricerca, le azioni sulle card e l’apertura dal cluster sulla porta abituale.

Il ricollaudo della paginazione su `8503` ha verificato il passaggio da tastiera alla seconda pagina, la ricarica, la cronologia e l’ultima pagina. `Solar System` ha restituito 1.044 tabelle nel catalogo, 1.093 in Ibrida e 50 in Semantica. Il join esatto da `UN continental region` ha reso navigabili 61.147 colonne. Il KG resta confinato ai primi 50 candidati testuali. I test su fixture confrontano tutte le pagine del join esatto con gli attesi e verificano che la fusione conservi candidati oltre la vecchia finestra.

### Contratto dei Parquet e degli indici

- **Preprocessing.** Verificare header tardivi, testo assente, null, vuoti, letterali validi e ripetizioni. Confrontare celle conservate, distinti, frequenze e documenti dell'indice con gli attesi manuali. Un valore ripetuto in una colonna contribuisce una sola volta alla posting.
- **Termini lunghi.** Usare valori multibyte a cavallo del limite in byte e un valore lungo comune a più colonne. Simulare una collisione nel digest e verificare sia i candidati restituiti dall'indice sia le appartenenze confermate. Il falso candidato deve essere escluso. Provare anche Parquet assente o incompatibile, con errore esplicito al posto di un ranking incompleto.
- **Build e ranking.** Simulare un errore bulk per singolo documento e verificare che la generazione resti inattiva. Per le posting multipagina provare `k=1` e verificare comunque la lettura completa. Confrontare il ranking con attesi manuali e Brute Force.
- **Costi.** Su campione e full misurare separatamente dimensioni dei Parquet e di ciascun indice, tempo e risorse di build, lookup dei metadati dopo il ranking, costo delle verifiche per valori lunghi e copertura degli indici di scoperta. Riportare numero di candidati grezzi e appartenenze confermate per i probe che usano il percorso digest. [Specifiche di build](ARCHITECTURE.md)

### Livelli della pipeline

| Livello | Atteso verificabile | Evidenza da conservare |
|---|---|---|
| Sintetico manuale | Dal JSONL all'anteprima, ogni scenario coincide con gli attesi indipendenti. La build riconcilia record letti, accettati, scarti, colonne, documenti e frequenze. | Fixture e attesi versionati, report di riconciliazione ed esito del confronto. Verificare anche la pipeline con un indice Elasticsearch isolato. |
| Stress sintetico | Con `k=1` si leggono tutte le pagine necessarie. Le tabelle larghe restano sparse e le chiavi ripetute rispettano cardinalità e limiti di anteprima. | Versione del generatore, seed, parametri, contatori e verifiche sui limiti. |
| Campioni Mentor | Il pool uniforme si riproduce e i casi mirati sono tracciabili. Entrambi attraversano la stessa pipeline con scarti spiegati, parità con Brute Force sul proprio indice e risorse misurate. | Manifest distinti, report di build e ricerca, controllo di un piccolo insieme di descrizioni e anteprime. |
| Full | La nuova generazione supera le riconciliazioni prima dell'attivazione. Le prove finali seguono query, k, configurazioni e criteri di giudizio congelati. | Manifest full, report di validazione, configurazioni e risultati della campagna finale. |

Nel sintetico, gli attesi manuali devono restare indipendenti dagli output e da Brute Force. Il confronto differenziale copre query aggiuntive. Per i test offline di ranking semantico usare profili e vettori controllati, con casi di recupero senza overlap e falsi positivi dal grafo. L'inferenza locale ha una verifica separata di fedeltà delle descrizioni e qualità del recupero. [Matrice delle fixture](../../data/synthetic/README.md)

### Estrazione e verifica dei campioni

**Pool uniforme.** Selezionare 200 record raw con seed 42 mediante reservoir sampling in una scansione completa. Riutilizzare il [campionatore esistente](../../src/data/discovery.py) se supera i controlli del protocollo. Applicare le regole ordinarie di accettazione dopo il prelievo. Riportare gli scarti e mantenere la selezione originale. Una scansione di prefisso è un test del lettore e non soddisfa il protocollo del pool.

**Casi mirati.** Partire dall'inventario del corpus e indicare ID e motivo della scelta. Coprire anomalie strutturali, coppie di colonne con overlap, chiavi ripetute e link risolvibili. Includere entrambe le tabelle quando lo scenario richiede una coppia. Riportare gli esiti separatamente dal pool uniforme.

Per ciascun set salvare algoritmo o criterio di selezione, versione, seed quando applicabile, hash del raw, posizioni estratte, ID leggibili, hash del campione, conteggi e motivi degli scarti. Versionare manifest e istruzioni e conservare i dati reali localmente. Riutilizzare il pool quando raw e manifest coincidono. In una verifica di riproducibilità, ripetere la selezione con gli stessi parametri e confrontare posizioni e hash.

Registrare tempi, memoria, scarti e copertura dei profili. Controllare le corrispondenze esatte con Brute Force e ispezionare un insieme limitato di descrizioni e anteprime. Ricondurre i difetti a regressioni sintetiche quando possibile. Usare il campione per autorizzare il passaggio tecnico al full. Efficacia e prestazioni del corpus completo si misurano sul suo indice.

## Nuovo benchmark di join: riferimento operativo

La campagna lessicale/semantica/ibrida segue la [roadmap](../ROADMAP.md), il [diagramma](../ROADMAP.md#processo-di-valutazione), il [disegno binario](../EVALUATION_DESIGN.md) e l’[allegato matematico](02_allegato_matematico_v2_1.md). Prima del pilot confrontare numero e dimensioni dei cluster e dei sottocluster, con criteri fissati senza etichette di test. Le query sono manuali (20 test, di cui 2 numeriche; 6 pilot disgiunte). Sono ammessi ranking corti o vuoti con contributo zero nelle posizioni mancanti; ogni query deve avere almeno 430 candidate valide distinte nell’unione delle fonti; il pool annotato ne contiene 400. H0 unisce i top-30 e H1 è esterno a tutta questa unione: top-500, strati disgiunti e quote motori/ausiliarie/residuo 75/20/5. Unico giudice gpt-6.1-terra low, pilot 0/10 few-shot entro 2 USD, UI prima dei giudizi umani e ablation finale del contesto testuale a vettori invariati.

La rubrica di questo benchmark è binaria, l’audit è probabilistico sui quattro gruppi globali e le stime usano HT/PPI con IC ipergeometrici simultanei. Le procedure graduate storiche sotto non sostituiscono questo disegno e non vanno mescolate con la nuova baseline. La correttezza esatta contro Brute Force resta una verifica separata. Il setup documentale non attesta esecuzioni full o giudizi già acquisiti.

Il [checkpoint M1a del 18 dicembre](EVALUATION_M1A_20261218.md) attesta 49 controlli locali di metadati su `mentor-full-02`. [M1b](EVALUATION_M1B_20261219.md) ha poi concluso M1 con hash completi, integrità e risoluzione degli ID, archivio embedding e verifica live separata dei quattro indici. [M2a](EVALUATION_M2A_20261219.md) contiene lo studio di granularità sul campione; M2b full resta da concordare. I report attestano i rispettivi checkpoint e non una disponibilità permanente dei servizi.

## Campagna storica di efficacia sul corpus Mentor

1. **Preparare le query.** Per MergeList includere valori rari, frequenti, assenti e colonne di diversa cardinalità. Per le estensioni aggiungere parafrasi, codici contro nomi estesi, identificativi con overlap accidentale e tabelle collegate ma irrilevanti. Separare le query del pilot da quelle finali. Prima della campagna finale congelare snapshot, query, k, varianti e regole di giudizio.
2. **Giudicare ogni coppia una volta.** Unire il top-k dei sistemi confrontati e deduplicare per query, unità di valutazione e ID del candidato. Valutare la tabella per la navigazione da testo e la coppia di colonne per il join. Presentare schede con intestazioni, esempi e contesto, mescolate e senza sistema o punteggio. Usare le euristiche per scegliere casi informativi. Riutilizzare giudizi soltanto quando snapshot, evidenza e rubriche sono compatibili.
3. **Separare i giudizi.** Valutare l'affinità del contenuto e la compatibilità delle colonne per un join su scale distinte: 0 assente, 1 parziale o condizionata, 2 chiara. Registrare «incerto» a parte. Per il join annotare se serve una conversione e riportare separatamente i match misurati. Far rileggere a un secondo valutatore i casi dubbi e un sottoinsieme estratto con seed registrato. Risolvere i disaccordi conservando giudizi originali e motivazione.
4. **Limitare il lavoro prima di misurare.** Usare il pilot per stimare il numero di candidati unici e il tempo medio per scheda. Ridurre query o profondità del pool prima del congelamento se il carico supera il tempo disponibile. Riportare precisione a k con soglia di rilevanza dichiarata, nDCG a k per giudizi graduati, copertura e risultati per categoria. Contare e segnalare i non giudicati. Se il top-k è incompleto, dichiarare la convenzione e mostrare quanto il risultato può cambiare trattando i non giudicati come rilevanti o irrilevanti.

## Contributo della semantica e del grafo

### Generazione e indici semantici

La suite offline usa un provider Batch simulato. Copre la risposta fuori ordine, un timeout dopo l’accettazione, il recupero del batch remoto alla ripresa, l’archiviazione di una risposta parziale, il reinvio dei soli mancanti, il blocco prima dell’upload se il budget è insufficiente e il rifiuto di un frammento alterato. La fixture verifica i riferimenti di tabella e colonna e i segnali del ranking.

L’integrazione usa indici temporanei su Elasticsearch 8.19 e vettori controllati. Impostare `MENTOR_SEMANTIC_TEST_URL` su un’istanza di prova ed eseguire il comando seguente.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_semantic_embeddings.py -m integration --tb=short
```

La prova copre ricostruzione da archivio, ricerca lessicale, semantica da testo e ibrida con encoder simulato, esplorazione per tabella e join per significato con zero valori condivisi. La fixture verifica l’ordine dei risultati, la deduplicazione e il ripiego su Lessicale quando l’encoder è indisponibile. Sullo snapshot attivo `mentor-full-02`, la query «risultati elettorali per comune» ha restituito sei tabelle in ciascuna modalità usando gli embedding pubblicati e, per Ibrida e Semantica, un embedding OpenAI della query. È una verifica operativa. La valutazione della pertinenza sul full richiede i giudizi del protocollo.

Per calibrare lo spazio, una prova su Elasticsearch 8.19.0 ha usato le prime 4.096 tabelle descritte di `mentor-full-02` ordinate per SHA-256 della stringa `42:<table_id>`, con 17.159 colonne. I vettori float32 unitari sono stati simulati con seed 42. Il piano e i vettori Parquet occupavano complessivamente 23,0 MB. Dopo refresh e flush, gli indici primari occupavano 88,8 MB. Il preflight del full usa un margine per la crescita e le fusioni dei segmenti.

### Pilot del KG sul catalogo lessicale

Il campione uniforme Mentor da 200 tabelle, seed 42, ha SHA-256
`7bd0deb1ba536dc657741963fff4825f8be35b88d48f35200a2d5d37a681c8d7`.
Il grafo raccoglie 200 appartenenze ad articoli, 747 associazioni distinte a
424 intestazioni normalizzate e 6.970 occorrenze di link, di cui 6 risolte verso
articoli con tabelle nello snapshot.

Su Elasticsearch 8.19 locale, confrontando i primi 10 risultati per `name`, `year`,
`country`, `population`, `team`, `album`, `film`, `city`, `language` e `football`,
il KG modifica l'ordine in 4 query e la composizione del top 10 in una (`name`).
Nei risultati con bonus osservati in queste query l'evidenza è l'intestazione condivisa.
Su 50 richieste per modalità dopo una richiesta di riscaldamento per query, le
latenze client–API–Elasticsearch sono 16,37 ms di mediana e 26,19 ms al p95
per la ricerca lessicale, 17,79 ms e 37,66 ms con il KG. Il pilot usa
TestClient nello stesso processo e i tempi descrivono questa singola prova.
Precisione e nDCG richiedono giudizi di pertinenza per le query provate.

### Pilot Ollama e budget

1. Sul PC locale, eseguire una fixture e poi lo stesso campione deterministico di 2.000 tabelle per `qwen2.5:1.5b-instruct-q4_K_M` e `qwen3:4b-instruct-2507-q4_K_M`, in directory di output distinte. Registrare token, throughput effettivo, numero di richieste per tabella e picco RAM/VRAM durante la prova. Revisionare 200 tabelle, incluse tabelle larghe e con metadati scarsi. Usare come soglie iniziali il 95% di profili fedeli e il 99% di risultati validi al primo tentativo. Confrontare entrambi i modelli con il riferimento di soli metadati sulle stesse query annotate. Fissare il digest del modello più veloce che supera la verifica.
2. Sul server, confrontare 1, 2, 4 e 8 richieste concorrenti sullo stesso modello GPU. Se la stima GPU resta sopra il budget, provare anche una seconda istanza CPU, con quattro richieste aggiuntive e un limite di 24 CPU logiche. Usare il throughput aggregato di profili validi salvati, comprensivo di scansione Parquet e scritture. Le misure sul PC servono a stimare la durata e a verificare la qualità. La scelta dello scope si basa sulla prova sul server.
3. Per 550.271 tabelle servono 12,74 tabelle/s nell'intera finestra di 12 ore. Con 30 minuti di calibrazione e il 20% di margine servono circa 16,80 tabelle/s se la calibrazione non produce profili riutilizzabili. Il launcher usa il tempo effettivo residuo dopo le verifiche di input, il caricamento del modello e la calibrazione. Un campione usa la stessa selezione al riavvio. I profili già validi si riusano nella stessa generazione.
4. Verificare che disconnessione SSH, riavvio e risposta non valida lascino una run recuperabile. Confrontare gli ID selezionati con gli ID salvati nel Parquet prima di usare la generazione. Riportare separatamente il costo di embedding e indicizzazione. [Procedura operativa](OPERATIONS_20261219.md#5-generare-le-descrizioni-con-ollama)

La prova locale su una fixture di due tabelle ha prodotto due descrizioni valide con Qwen2.5 su Docker in WSL 2, usando la CPU. Il test con un endpoint Ollama simulato verifica che il retry recuperi la sola tabella mancante e conservi selezione e profili validi.

La prova precedente con Qwen3 4B ha verificato il download da Ollama e il percorso di avvio da `Avvia.cmd` via SSH verso il WSL locale su una fixture multilingue.

Per il formato `mentor-ollama-profile-v2`, una nuova fixture di cinque tabelle è stata eseguita sul PC su Docker in WSL 2 con CPU e una richiesta concorrente. **Qwen2.5 1.5B ha impiegato 7,1 s e Qwen3 4B 21,1 s**, misurati dal worker con immagini e pesi già disponibili. Entrambi hanno prodotto tre descrizioni, saltato due tabelle e concluso senza pendenti. Sono stati verificati il passaggio al 50%, la chiave dichiarata, i tipi ambigui e l'intervallo in una colonna oltre il primo blocco con estremi fuori dal campione. Il secondo avvio ha riusato i risultati. Il test con endpoint simulato ha verificato che le tabelle saltate non generino richieste e che la ripresa elabori solo quelle pendenti. Questi tempi riguardano la fixture locale. Il pilot sul corpus e la calibrazione sulla RTX 5000 Ada sono previsti dopo la produzione degli artefatti finali.

| Obiettivo | Confronto ed evidenza |
|---|---|
| Fedeltà dei profili | Sugli stessi input confrontare i checkpoint Qwen generativi e i profili da metadati. Verificare che descrizioni e riferimenti siano sostenuti dall'input. Registrare token, throughput, memoria, spazio, copertura, quota di profili validi e fallback. |
| Qualità del recupero | Con query, snapshot e k identici, confrontare lessicale, vettoriale su metadati, vettoriale su descrizioni Qwen, ibrido, ibrido con bonus e ibrido con bonus ed espansione. Su un set ridotto misurare anche la quota di vicini esatti ritrovata dalla ricerca vettoriale approssimata. |
| Contributo del grafo | Confrontare grafo osservato, proiezione pulita e proiezione con inferenza. Misurare recupero dei pertinenti nel pool, precisione, nDCG a k, pertinenti aggiunti solo dall'espansione e falsi positivi introdotti. Tenere separati home, esplorazione da colonna e join. |
| Tenuta dei contratti | Provare link irrisolti, nodi isolati, articoli ad alto grado, archi inferiti fuorvianti, grafo indisponibile e colonne affini con zero overlap. Verificare che le tabelle isolate restino ricercabili e che ranking esatto e match dell'anteprima restino indipendenti dal grafo. |

Tenere disgiunti pilot e prova finale, anche per articolo quando si valuta l'inferenza, per evitare che tabelle strettamente correlate anticipino le etichette finali. Annotare pertinenza e compatibilità di join separatamente. Conservare evidenze, confidenza ed esiti di pruning, inclusi gli archi rimossi. Confrontare confidenza ed esiti umani per fasce prima di usare soglie probabilistiche. Congelare sul pilot checkpoint, precisione, cutoff, pesi e budget. Sul set finale misurare la configurazione selezionata e le varianti di confronto prestabilite.

## Scalabilità e riproducibilità

Costruire sottoinsiemi annidati con selezione deterministica per ID e seed registrato, mantenendo le tabelle di query presenti a ogni scala. Misurare fino al corpus full. Per ogni scala registrare dimensioni effettive e costo delle posting dei valori interrogati. Confrontare le varianti sullo stesso snapshot, con le stesse query, k e semantica del risultato. Ogni ottimizzazione dichiarata esatta deve superare il confronto differenziale sul ranking completo atteso per ciascuna query.

Separare build, ricerca e anteprima. Per la build registrare tempi di preprocessing, profiling e indicizzazione, copertura, fallback, picco di memoria e spazio. Per la ricerca rilevare p50 e p95 con numero di osservazioni, tempi per fase, posting lette, richieste fisiche e picco di memoria. Per l'anteprima rilevare latenza, celle esaminate e raggiungimento dei limiti. Distinguere prove a cache fredda e calda e documentare quali cache si sono potute controllare. Dichiarare hardware, configurazione, warm-up, ripetizioni ed errori. Interpretare le curve con le distribuzioni del corpus. Il pilot fissa il carico di annotazione e supporta eventuali soglie. ProbeSet resta un confronto facoltativo.

Conservare manifest, query, pool, rubriche, giudizi e configurazioni dei run. Il verbale finale distingue prove eseguite, limiti e prove ancora aperte. [Preparazione campagna esistente](../../results/validation/m5-preparation-summary.json)

Per la pipeline semantica riportare p50 e p95 per encoding, lookup lessicale e vettoriale, espansione, reranking leggero e risposta completa. Registrare ampiezza delle shortlist, memoria, dimensioni degli indici, tempo di build e costo incrementale del grafo. Selezionare sul pilot il profilo più economico fra quelli che soddisfano i criteri congelati e verificarne la qualità sul set finale. [Pipeline Qwen e grafo](ARCHITECTURE.md)

## Evidenze per presentazione e demo

Per ogni affermazione riportare domanda, corpus, configurazione, metrica e percorso dell'evidenza. Per statistiche, figure e risultati della valutazione della consegna usare le evidenze del branch `upstream/analysis/tables-ai-20261211`.

### Traccia per la demo dell'Explorer

Avviare la fixture su una radice e porte dedicate, con Elasticsearch 8.19 del progetto sulla 9220.

```powershell
.\scripts\data\Start-LexicalExplorer.ps1 -Scope fixture -Generation join-demo -Source data/synthetic/join_demo.jsonl -Root data/processed/demo-join -ElasticPort 9220 -ApiPort 8512 -ExplorerPort 8504 -Audit -OpenBrowser
```

1. Dalla Home cercare `City`. Confrontare **Ordine testuale** e **Con grafo** e aprire l'evidenza dell'intestazione condivisa.
2. Selezionare `City` da **City population** e premere **Trova colonne per un join**. **City services** condivide 3 dei 4 distinti. `Empty` è tra gli assenti.
3. Selezionare `Reference` da **Survey reference** per mostrare un esito valido senza corrispondenze. Poi selezionarla insieme a `City` di **City population** con Ctrl o Cmd e scegliere **Lessicale** nel pannello **Cerca tabelle per join**. **City services** mostra una copertura media di 37,5%. Aprire **Colonne abbinate** per vedere la coppia che contribuisce al punteggio.
4. Aprire **Stato** e identificare lo snapshot. Sul corpus reale, passare all'Explorer del full attivo e mostrare il catalogo con `population` o la ricerca esatta sulla colonna `UN continental region`.

Gli attesi manuali e i dati della fixture sono documentati accanto al JSONL. Le cardinalità di 9 righe con chiave singola e 6 con chiave composta fanno parte delle prove dell'API locale. [Fixture di demo](../../data/synthetic/README.md)

## Verificare la pipeline lessicale

Eseguire i test offline con il comando ordinario. Per la prova su Elasticsearch,
predisporre un’istanza 8.19 isolata e indicarne l’URL. Il test crea indici con
nomi di generazione univoci e prova indicizzazione, parità con Brute Force,
paginazione, raggruppamento dei termini, stato dello snapshot e rollback.

```powershell
$env:MENTOR_LEXICAL_TEST_URL = 'http://127.0.0.1:19283'
.\.venv\Scripts\python.exe -m pytest tests/test_lexical_pipeline.py -m integration
```

Per confrontare pagine da 1.000 e 4.000 e gruppi di 1 e 4 termini, usare lo
stesso snapshot e le stesse colonne. Il report include parità obbligatoria
con Brute Force, volume di posting, richieste, p50 e p95. Le misure del comando
sono seriali, a cache non azzerata, e riguardano il motore esatto. Per qualificare
un rilascio, aggiungere tempi API e browser per home, apertura, viewport e
anteprima, prove a freddo e concorrenti, misure disco e memoria e giudizi
sulla pertinenza. Fissare budget e soglie sul campione prima del full.

```powershell
.\.venv\Scripts\python.exe -m scripts.index.benchmark_lexical data/processed/lexical/<GENERAZIONE> <ID_COLONNA> --repeats 20 --output <REPORT_JSON>
```

Il servizio usa 1.000 risultati per pagina. Il ranking per colonna usa un termine
per richiesta, mentre il ranking per tabella ne raggruppa fino a otto.
`MENTOR_POSTING_PAGE_SIZE`, `MENTOR_POSTING_BATCH_SIZE` e `MENTOR_MATCH_BATCH_SIZE`
permettono di modificare questi valori senza ricostruire gli indici.

### Verifica dell'Explorer web del 13 dicembre 2026

259 test offline superati e prova di integrazione della pipeline lessicale
superata su Elasticsearch 8.19 locale con indici di fixture univoci. Il ranking
per tabella è confrontato con Brute Force sulle fixture. L'anteprima composta
ha verifiche dedicate sulle tuple di riga.

Tempi mediani di tre richieste seriali locali a cache non azzerata, in millisecondi.
Il campione è stato estratto con seed 42 e costruito in una radice separata. Il full
usa lo snapshot attivo `mentor-full-02` e passa attraverso il proxy dell'Explorer.

| Dati e chiamate | Finestra tabella | Intorno del grafo | Corrispondenze | Catalogo |
|---|---:|---:|---:|---:|
| Campione uniforme di 200 record, chiamate dirette all'app API | 5,5 | 3,7 | 57,0 | — |
| Full, HTTP locale via Explorer | 9,1 | 8,0 | 1.459,4 | 37,4 |

Il probe esatto sul campione usa una colonna. Quello sul full usa `UN continental region`
dalla tabella della popolazione ONU e la prima colonna di `Solar System`, con 20.415
tabelle candidate e 12 mostrate. Il probe testuale full usa `population`. Le latenze
descrivono questi probe, con query, percorsi e cache diversi tra campione e full.
La prova in Chrome sul full ha coperto selezione da più fonti, Invio, riepilogo della
query, anteprima, apertura del grafo dalla scheda e overlay a scorrimento nei due assi.

### Verifica delle ricerche web, dell'API locale e del launcher

- **Offline.** 260 test superati e 6 integrazioni deselezionate. La fixture di demo verifica gli attesi del join singolo e composto sull'API locale e il rifiuto di un piano con snapshot superato. Il test del proxy verifica l'inoltro delle due ricerche e il rifiuto della richiesta di anteprima dal sito. [Comando ordinario](OPERATIONS_20261219.md#4-verifiche-offline)
- **Elasticsearch 8.19.0 isolato.** Con `-m integration`, 5 test superati e 1 saltato perché richiede il Parquet storico del campione M2. La pipeline lessicale è stata verificata contro Brute Force su posting multipagina, compresi ricerca interrotta e cambio di snapshot durante il ranking.
- **Launcher Windows.** Provata la creazione di `.venv` da un checkout separato, seguita da build e avvio della fixture. Verificati riuso, archivio locale valido, rifiuto di archivio assente o corrotto, spazio insufficiente e indice incompleto simulato con un indice fisico privo di manifest finale. Il rollback tra due fixture rifiuta con HTTP 409 un piano della generazione precedente. Con Elasticsearch irraggiungibile, catalogo e anteprima risultano disponibili.
- **Chrome.** Sulla fixture, confrontati ordine testuale e grafo, ripetuta una query dopo un errore simulato, provati gli esiti senza risultati e la ricerca da due fonti. Sul campione uniforme di 200 record con seed 42 è stata verificata la ricerca esatta. Sul full esistente `mentor-full-02` sono stati verificati entrambi i percorsi di ricerca, le rispettive schede e la checklist in sola lettura.

### Confronto accoppiato del derivato per Ollama

Su uno stesso insieme congelato di ID Mentor, usare tre directory di output
nuove. La modalità `legacy` legge il pacchetto V2 dello stesso corpus e selezione.
Le modalità `equivalent` e `curated` leggono il derivato dello snapshot lessicale
corrispondente. Usare lo stesso digest del modello, un solo livello di concorrenza
e lo stesso `fixed-ids.json`. Verificare che gli output confrontati includano gli
stessi ID e riportare separatamente tabelle saltate o pendenti.

Misurare le tre varianti su fedeltà della descrizione, utilità delle etichette,
affermazioni senza evidenza, token e descrizioni valide al secondo. Il manifest
del derivato registra spazio e tempo di preparazione. Includere tabelle larghe,
intestazioni generiche, valori ripetuti e colonne temporali. L’adozione del
derivato come default richiede un miglioramento di almeno uno dei due output,
assenza di aumento degli errori fattuali e rispetto del budget concordato.

## Campione Cluster di Explorer

Su `mentor-full-02`, il pilot parte dalle prime 4.096 tabelle ordinate per SHA-256 di `42:<table_id>`. Per il KG aggiunge fino a tre vicini per seme scegliendo gli articoli risolti e le tabelle di destinazione in ordine deterministico. Per Embedding usa le tabelle del campione con un vettore pubblicato. Il report locale conserva gli ID, l’identità delle sorgenti e la distribuzione completa delle dimensioni.

| Vista | Copertura del pilot | Gruppi | Build locale | Picco memoria del processo | Panoramica JSON |
| --- | --- | --- | --- | --- | --- |
| Grafo dei metadati | 9.470 tabelle, 92 isolate | 188, da 2 a 1.012 tabelle | 8,33 s | 213 MiB | 18,7 kB |
| Embedding | 4.037 tabelle, 59 senza vettore di tabella, 16.944 colonne proiettate | 16, da 70 a 396 tabelle | 10,38 s | 581 MiB | 3,8 kB |

Due build consecutive con lo stesso input hanno prodotto gli stessi digest SQLite. Sul sottoinsieme deterministico di 1.024 vettori, la silhouette coseno è stata 0,0913 con `k = 16`, 0,0906 con `k = 24` e 0,0903 con `k = 32`. La separazione è debole e i gruppi si prestano all’esplorazione. L’esecuzione locale su Windows e Python 3.12 ha usato quattro thread. Le misure si riferiscono al campione e la silhouette è una misura interna sugli embedding.


## Metriche del corpus

Metodologia conservata da DATA_ANALYSIS.md. I probe con seed appartengono
alla campagna storica; le query della nuova campagna sono scelte manualmente.

Le figure per la presentazione spiegano come forma, qualità e contenuto del corpus condizionano la ricerca di colonne e il join. Le descrittive riguardano il full. I probe sono query reali selezionate con un protocollo ripetibile. Gli esempi illustrativi riportano la propria origine. [Figure di riferimento](../../results/figures/overview/index.html)

### Domande a cui rispondono i grafici

| Domanda | Misura e denominatore | Grafico e lettura |
|---|---|---|
| **Che forma hanno le tabelle?** | Conteggi, media, mediana, p90, p95, p99 e massimo di righe e colonne per tabella accettata. Confrontare dimensioni dichiarate, coordinate osservate e celle dati presenti. La densità fisica usa coordinate osservate distinte divise per posizioni dichiarate, con denominatore positivo. | Istogrammi con intervalli espliciti e mappa di densità righe × colonne. Mostrare sia la forma tipica sia la coda. La densità aiuta a capire il costo di materializzare una griglia. |
| **Dove si perdono dati tra raw e indice?** | Record accettati e scartati per motivo sul totale letto. Colonne indicizzabili sul totale fisico delle tabelle accettate. Nella griglia distinguere posizioni assenti, header, testo mancante o nullo, vuoti dopo il trim e celle dati valide. Contare le posizioni osservate una sola volta. | Barre per passaggi con la stessa unità e barre impilate per stato. Annotare conteggio assoluto e denominatore. Se più motivi concorrono allo stesso scarto, distinguere categorie esclusive da conteggi per motivo. |
| **Quali colonne sembrano chiavi utili?** | Unicità = distinti diviso celle dati valide. Copertura = righe dati con valore diviso righe dati eleggibili. Le posizioni header della colonna non entrano nella popolazione delle righe eleggibili. Colonne vuote e denominatori zero hanno una categoria esplicita. | Mappa di densità copertura × unicità. Distinguere colonne costanti, quasi univoche e molto ripetitive. Dichiarare le soglie delle fasce. L'unicità è un indizio da verificare. |
| **Pochi valori dominano il lavoro?** | Frequenza di un valore = numero di colonne distinte che lo contengono. La quota cumulativa delle appartenenze è la somma delle frequenze dei primi valori divisa per la somma di tutte le frequenze. Il volume atteso per una query è la somma delle frequenze dei distinti interrogati. | Curva cumulativa di concentrazione e istogramma delle lunghezze delle posting. Per ogni probe, barre dei contributi principali al volume atteso. |
| **Una query breve può costare più di una lunga?** | Distinti della query, volume atteso e osservato delle posting, numero di candidati, overlap del primo risultato e latenza per regime di cache. L'unità è la query o la sua ripetizione, dichiarata nel grafico. | Dispersione posting lette × latenza, colore per fascia di cardinalità. Collegare i casi estremi alle misure del probe. La dispersione mostra un'associazione osservata. |
| **Overlap alto significa join utile?** | Copertura dei distinti = overlap diviso distinti della query. Quota di righe abbinate = righe sorgente con almeno un match diviso righe sorgente. Fattore di moltiplicazione = righe prodotte diviso righe sorgente. Contare i candidati a pari merito nel perimetro osservato. Separare le misure complete dalle misure sul campione. | Dispersione copertura × moltiplicazione sulle coppie verificate. Confronto affiancato tra chiave singola e composta quando entrambe sono confermate e misurate sulle stesse tabelle. |
| **Quanto contesto di provenienza abbiamo?** | Tabelle con articolo o link sul totale accettato, link risolti sul totale dei link osservati, tabelle per articolo. Nei probe semantici con giudizi, contare candidati pertinenti aggiunti e falsi positivi introdotti dal grafo. | Barre di copertura e distribuzione delle dimensioni dei gruppi per articolo. Mostrare separatamente disponibilità del segnale e utilità osservata. |

Per istogrammi e mappe dichiarare estremi delle classi, trattamento della coda e valori mancanti. Indicare il metodo dei percentili e se la misura è esatta, approssimata o campionaria. Visualizzare i rapporti con denominatore zero come non applicabili. Le risposte testuali descrivono i dati misurati e il segmento selezionato. Se i dati mancano, indicare ciò che serve per ottenere la misura.

### Produzione e riproducibilità

Le frequenze globali contano le appartenenze ai distinti normalizzati per colonna. Il volume atteso delle posting si basa su queste frequenze logiche. Nei probe con valori lunghi, distinguere appartenenze confermate e candidati grezzi da digest, che possono richiedere verifiche aggiuntive. Unicità e frequenze di riga hanno denominatori diversi. Per la moltiplicazione del join, calcolare le frequenze di riga sulle colonne delle sole coppie verificate e dichiarare il perimetro osservato. [Contratto dati e indici](ARCHITECTURE.md)

1. **Descrittive full.** Partire da una generazione validata. Usare scansioni streaming per le riconciliazioni con il raw e aggregazioni DuckDB sui Parquet per colonne, frequenze e segmenti. Conservare separatamente unità di tabella, colonna, cella, valore, query e coppia verificata.
2. **Probe reali.** Selezionare colonne con seed 42 per fasce dichiarate di cardinalità e costo atteso delle posting. Registrare snapshot, algoritmo di selezione, fasce e ID delle colonne. Usare il pilot per fissare il numero di query per fascia, k, ripetizioni e regime di cache. Congelare poi il manifest ed eseguire tutte le varianti confrontate sulle stesse query. I casi illustrativi vengono registrati separatamente. [Protocollo sperimentale](VALIDATION.md)
3. **Pubblicazione.** Un comando esplicito, dato uno snapshot validato e una configurazione, produce un manifest e aggregati versionati per indicatori, distribuzioni, segmenti e probe. Registrare hash del raw, snapshot, revisione del codice, configurazione delle metriche e ambiente di misura. Le figure statiche usano questi aggregati. Selezioni e aggregati deterministici si riconciliano a parità di input. Per latenza e risorse si riproduce la procedura di misura.

### Verifiche prima del full

Usare fixture con attesi manuali per riconciliazioni, estremi delle classi, percentuali, casi vuoti e segmenti. Eseguire due selezioni con lo stesso seed e confrontare gli ID e l'ordine. Verificare che gli aggregati si riconcilino con il manifest e che le figure riportino gli stessi valori.
