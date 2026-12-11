# Validazione di Source Discovery

Il protocollo distingue correttezza, efficacia ed efficienza. Per l'Homework 5, le prove principali riguardano MergeList e Mentor Tables. Recupero semantico e join composto hanno evidenze dedicate. [Requisiti accademici](PRD.md)

## Qualità del corpus

Per ogni generazione registrare hash del raw, configurazione, versione degli schemi e identità dell'indice. Riconciliare letti, accettati, scarti, colonne, documenti e frequenze secondo il contratto di build. Pubblicare conteggi, medie, distribuzioni e percentili di dimensioni, null, vuoti e distinti insieme a frequenze, lunghezze delle posting e ripetizioni delle chiavi. Dichiarare denominatore e metodo per ciascuna misura. Usare questi dati per motivare gli strati di query e i casi estremi della demo. [Contratto dati](ARCHITECTURE.md)

## Correttezza con attesi verificabili

Costruire fixture piccole con risultati calcolati a mano per valori nulli, duplicati, pari merito, query senza risultati e posting multipagina. Confrontare automaticamente le liste ordinate di MergeList e Brute Force a parità di input, normalizzazione e k. Verificare che l'anteprima applichi l'uguaglianza dichiarata: due chiavi semanticamente affini possono produrre zero match e una chiave ripetuta può produrre più righe. Eseguire i test di integrazione Elasticsearch separatamente. [Verifica MergeList esistente](../results/validation/m4-summary.json)

Per la chiave composta, usare una sorgente con `(San Pietro, RM)` e tre righe candidate `(San Pietro, MI)`, `(Altro, RM)` e `(San Pietro, RM)`. Il join per città trova due righe. Il join composto trova solo la terza. Rimuovendo la terza, resta una sola riga sorgente senza match, anche se ciascuna componente compare nella candidata. Aggiungere una chiave incompleta e un caso con due righe per lato sulla stessa tupla, che deve produrre quattro abbinamenti. Verificare anche la distinzione tra zero match accertati e assenza di match nel campione.

## Progressione delle prove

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

Nel sintetico, gli attesi manuali devono restare indipendenti dagli output e da Brute Force. Il confronto differenziale copre query aggiuntive. Per i test offline di ranking semantico usare profili e vettori controllati, con casi di recupero senza overlap e falsi positivi dal grafo. L'inferenza locale ha una verifica separata di fedeltà delle descrizioni e qualità del recupero. [Matrice delle fixture](../data/synthetic/README.md)

### Estrazione e verifica dei campioni

**Pool uniforme.** Selezionare 200 record raw con seed 42 mediante reservoir sampling in una scansione completa. Riutilizzare il [campionatore esistente](../src/data/discovery.py) se supera i controlli del protocollo. Applicare le regole ordinarie di accettazione dopo il prelievo. Riportare gli scarti e mantenere la selezione originale. Una scansione di prefisso è un test del lettore e non soddisfa il protocollo del pool.

**Casi mirati.** Partire dall'inventario del corpus e indicare ID e motivo della scelta. Coprire anomalie strutturali, coppie di colonne con overlap, chiavi ripetute e link risolvibili. Includere entrambe le tabelle quando lo scenario richiede una coppia. Riportare gli esiti separatamente dal pool uniforme.

Per ciascun set salvare algoritmo o criterio di selezione, versione, seed quando applicabile, hash del raw, posizioni estratte, ID leggibili, hash del campione, conteggi e motivi degli scarti. Versionare manifest e istruzioni e conservare i dati reali localmente. Riutilizzare il pool quando raw e manifest coincidono. In una verifica di riproducibilità, ripetere la selezione con gli stessi parametri e confrontare posizioni e hash.

Registrare tempi, memoria, scarti e copertura dei profili. Controllare le corrispondenze esatte con Brute Force e ispezionare un insieme limitato di descrizioni e anteprime. Ricondurre i difetti a regressioni sintetiche quando possibile. Usare il campione per autorizzare il passaggio tecnico al full. Efficacia e prestazioni del corpus completo si misurano sul suo indice.

## Campagna di efficacia sul corpus Mentor

**Campagna corrente concordata:** [10 query pilot, 50 finali e giudizi AI in
un'altra chat](AI_EVALUATION.md), solo query con almeno 20 candidati esterni.
La procedura seguente documenta la campagna storica: non cambiarne rubriche,
manifest o risultati e non confrontare direttamente metriche con metodi diversi.

1. **Preparare le query.** Per MergeList includere valori rari, frequenti, assenti e colonne di diversa cardinalità. Per le estensioni aggiungere parafrasi, codici contro nomi estesi, identificativi con overlap accidentale e tabelle collegate ma irrilevanti. Separare le query del pilot da quelle finali. Prima della campagna finale congelare snapshot, query, k, varianti e regole di giudizio.
2. **Giudicare ogni coppia una volta.** Unire il top-k dei sistemi confrontati e deduplicare per query, unità di valutazione e ID del candidato. Valutare la tabella per la navigazione da testo e la coppia di colonne per il join. Presentare schede con intestazioni, esempi e contesto, mescolate e senza sistema o punteggio. Usare le euristiche per scegliere casi informativi. Riutilizzare giudizi soltanto quando snapshot, evidenza e rubriche sono compatibili.
3. **Separare i giudizi.** Valutare l'affinità del contenuto e la compatibilità delle colonne per un join su scale distinte: 0 assente, 1 parziale o condizionata, 2 chiara. Registrare «incerto» a parte. Per il join annotare se serve una conversione e riportare separatamente i match misurati. Far rileggere a un secondo valutatore i casi dubbi e un sottoinsieme estratto con seed registrato. Risolvere i disaccordi conservando giudizi originali e motivazione.
4. **Limitare il lavoro prima di misurare.** Usare il pilot per stimare il numero di candidati unici e il tempo medio per scheda. Ridurre query o profondità del pool prima del congelamento se il carico supera il tempo disponibile. Riportare precisione a k con soglia di rilevanza dichiarata, nDCG a k per giudizi graduati, copertura e risultati per categoria. Contare e segnalare i non giudicati. Se il top-k è incompleto, dichiarare la convenzione e mostrare quanto il risultato può cambiare trattando i non giudicati come rilevanti o irrilevanti.

## Contributo della semantica e del grafo

### Pilot Ollama e budget

1. Sul PC locale, eseguire una fixture e poi lo stesso campione deterministico di 2.000 tabelle per `qwen2.5:1.5b-instruct-q4_K_M` e `qwen3:4b-instruct-2507-q4_K_M`, in directory di output distinte. Registrare token, throughput effettivo, numero di richieste per tabella e picco RAM/VRAM durante la prova. Revisionare 200 tabelle, incluse tabelle larghe e con metadati scarsi. Usare come soglie iniziali il 95% di profili fedeli e il 99% di risultati validi al primo tentativo. Confrontare entrambi i modelli con il riferimento di soli metadati sulle stesse query annotate. Fissare il digest del modello più veloce che supera la verifica.
2. Sul server, confrontare 1, 2, 4 e 8 richieste concorrenti sullo stesso modello GPU. Se la stima GPU resta sopra il budget, provare anche una seconda istanza CPU, con quattro richieste aggiuntive e un limite di 24 CPU logiche. Usare il throughput aggregato di profili validi salvati, comprensivo di scansione Parquet e scritture. Le misure sul PC servono a stimare la durata e a verificare la qualità. La scelta dello scope si basa sulla prova sul server.
3. Per 550.271 tabelle servono 12,74 tabelle/s nell'intera finestra di 12 ore. Con 30 minuti di calibrazione e il 20% di margine servono circa 16,80 tabelle/s se la calibrazione non produce profili riutilizzabili. Il launcher usa il tempo effettivo residuo dopo le verifiche di input, il caricamento del modello e la calibrazione. Un campione usa la stessa selezione al riavvio. I profili già validi si riusano nella stessa generazione.
4. Verificare che disconnessione SSH, riavvio e risposta non valida lascino una run recuperabile. Confrontare gli ID selezionati con gli ID salvati nel Parquet prima di usare la generazione. Riportare separatamente il costo di embedding e indicizzazione. [Procedura operativa](README.md#5-generare-le-descrizioni-con-ollama)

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

Conservare manifest, query, pool, rubriche, giudizi e configurazioni dei run. Il verbale finale distingue prove eseguite, limiti e prove ancora aperte. [Preparazione campagna esistente](../results/validation/m5-preparation-summary.json)

Per la pipeline semantica riportare p50 e p95 per encoding, lookup lessicale e vettoriale, espansione, reranking leggero e risposta completa. Registrare ampiezza delle shortlist, memoria, dimensioni degli indici, tempo di build e costo incrementale del grafo. Selezionare sul pilot il profilo più economico fra quelli che soddisfano i criteri congelati e verificarne la qualità sul set finale. [Pipeline Qwen e grafo](ARCHITECTURE.md)

## Evidenze per presentazione e demo

Per ogni affermazione riportare domanda, corpus, configurazione, metrica e percorso dell'evidenza. Nella demo mostrare in sequenza una ricerca esatta controllabile contro l'oracolo, una scoperta semantica con overlap basso e un'anteprima composta che elimina un falso abbinamento. Collegare i casi alle misure sul full e alle curve di scala. Indicare esplicitamente quali casi sono fixture e quali provengono dal corpus reale.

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

I default di servizio sono 1.000 risultati per pagina e un termine per richiesta.
Le variabili `MENTOR_POSTING_PAGE_SIZE` e `MENTOR_POSTING_BATCH_SIZE` permettono
di provare la configurazione del pilot senza ricostruire gli indici.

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
