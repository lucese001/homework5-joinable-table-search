# Architettura · Source Discovery

## Struttura dell'Explorer

| Componente | Responsabilità |
|---|---|
| Explorer web | Navigazione, stato della sessione, input e presentazione in HTML, CSS e JavaScript. Starlette serve le pagine e inoltra le richieste autorizzate al backend HTTP locale. |
| Backend Python | Processo separato con API tipizzata per stato, catalogo, ricerca e anteprima. Valida le richieste e traduce indisponibilità, input non valido e snapshot superato in errori distinguibili. |
| Casi d'uso | Consultazione del catalogo, scoperta di candidati e anteprima dell'integrazione. Dipendono da contratti per dati, posting, ricerca semantica e stato delle generazioni. |
| Adattatori | DuckDB riconcilia gli artefatti durante la build. A runtime SQLite indicizza i metadati e i locator, mentre PyArrow legge le finestre Parquet. Elasticsearch fornisce indici distinti per catalogo testuale e ricerca esatta. |
| Bootstrap e build | Comando e processo distinti dal sito. Preparano i servizi e producono, validano e attivano le generazioni consumate dal backend. |

Le risposte di catalogo e ricerca identificano lo snapshot usato. Il backend controlla lo snapshot ricevuto nelle operazioni successive. Se è cambiato, restituisce un errore dedicato e la UI chiede di ricaricare e riconfermare la selezione. [Requisiti di prodotto](../PRD.md)

## Bootstrap e ciclo di vita delle generazioni

Il launcher Windows usa Python 3.12 e Docker Compose oppure un Elasticsearch 8.19 già avviato. Da un checkout crea `.venv` e installa le dipendenze fissate. Per il full standard verifica il raw locale `tables.json` contro l'inventario versionato. Accetta anche un archivio locale con SHA-256 esplicito e verifica il raw dopo l'estrazione.

1. Verificare hash e spazio per estrazione, build, indici e conservazione della generazione attiva. Estrarre solo `tables.json` in un file temporaneo e pubblicarlo in `data/raw/` a estrazione completata. Rifiutare membri ambigui e preservare un raw esistente di provenienza diversa.
2. Avviare Elasticsearch locale e attendere che sia disponibile. Riutilizzare la generazione attiva se compatibile. Per una build esplicita, produrre Parquet, frequenze e indici con nomi isolati per generazione. Registrare hash del raw, revisione del codice, configurazione, versione degli schemi e identità degli indici.
3. Validare artefatti, indici e grafo prima di attivare una build del sito. Cambiare atomicamente il riferimento alla generazione attiva a verifiche concluse. Ripristinare una generazione conservata dopo aver verificato hash e identità degli indici. Le generazioni interrotte restano disponibili per la diagnosi.
4. Avviare backend ed Explorer web, controllarne versione, configurazione e disponibilità. Mostrare URL e stato. All'avvio ordinario verificare manifest, presenza e identità degli artefatti. Ricalcolare gli hash dei file grandi e riconciliare il contenuto durante la build o una verifica esplicita.

Il backend espone in `/status` gli stati e i dettagli di ripristino. La pagina **Stato** presenta catalogo, ricerca testuale, ricerca esatta e grafo, con prerequisito e azione correttiva. Il campo `clustering` riporta per ogni vista l'ambito attivo (`sample` o `full`) e i conteggi di copertura. Nel campione KG include l'espansione dai semi. Nel full semantico include le tabelle pendenti ed escluse riportate dalla pubblicazione degli embedding. I candidati full risiedono in database immutabili separati. La selezione delle due viste cambia con la sostituzione atomica di un solo puntatore per snapshot. La UI segnala un'interruzione di connessione all'API con un messaggio dedicato. Il launcher riporta la fase fallita e un'indicazione di ripristino.

La gerarchia Embedding aggiunge un database immutabile collegato alla build full padre. La pubblicazione usa il medesimo puntatore e lock di attivazione. `clusters/detail` espone i figli del gruppo e accetta un identificativo del figlio insieme alla revisione della gerarchia. Il dettaglio colonne continua a leggere il database padre.

## Dati e identità

La pipeline legge Mentor Tables in streaming e scrive Parquet in batch con schemi espliciti. Il catalogo conserva ID stabili di tabelle e colonne, intestazioni, metadati disponibili e riferimenti alle celle. Le celle conservano `cleanedText`, coordinate originali e flag header per cella. Le anteprime leggono solo i dati richiesti e la UI mantiene la griglia sparsa e rende il testo come dato.

Il pacchetto del catalogo e delle celle è distinto dagli artefatti per gli esperimenti. Manifest e validazioni dichiarano snapshot, provenienza e compatibilità di catalogo, frequenze e indici. Ogni servizio risolve gli ID sullo snapshot cui appartiene il risultato. Se un artefatto è assente o incompatibile, la UI segnala quale operazione è indisponibile. [Avvio e artefatti](../README.md) · [Inventario raw](../../data/raw/README.md)

Il corpus elaborato registra 550.271 tabelle e 2.469.387 colonne, di cui 2.355.380 con almeno un valore. [Scansione](../../results/statistics/discovery-full.json) · [Elaborazione](../../results/statistics/m2-full.json) · [Riconciliazione](../../results/validation/v2-1-full-summary.json) · [Grafici](../../results/figures/overview/index.html)

### Contratto dal raw all'indice

1. Identificare ogni record tramite posizione nel raw e, quando leggibile, ID della tabella. Scartare record non decodificabili o incompatibili con lo schema e tabelle con coordinate duplicate o fuori dimensione. Escludere tutti i record che condividono un ID duplicato, come nella pipeline di riferimento. Ogni scarto riporta posizione, ID disponibile e motivo. Conservare il raw immutato e mantenere sparse le celle mancanti.
2. Derivare per ogni colonna l'insieme dei distinti dalle sole celle dati. Escludere header, testo mancante o nullo e stringhe vuote dopo il trim. Confrontare i valori rimanenti come stringhe sensibili alle maiuscole, senza conversioni numeriche o semantiche. Eventuali varianti di pulizia hanno manifest, indice e risultati distinti.
3. Riconciliare record letti con accettati e scartati, tabelle accettate con righe del catalogo, colonne fisiche con il totale nei Parquet e colonne non vuote con i documenti del full esatto. Per ogni valore, la frequenza conta le colonne distinte che lo contengono. La somma delle frequenze deve coincidere con la somma delle cardinalità distinte delle colonne. Verificare anche la corrispondenza tra frequenze e posting. Un'incoerenza blocca l'attivazione.

Il report del corpus indica perimetro e denominatore di ogni statistica. Riporta distribuzioni e percentili di righe, colonne, null, vuoti e distinti, frequenze per valore, lunghezze delle posting e chiavi ripetute. Distingue misure complete da stime campionarie. Le code delle distribuzioni guidano la scelta di query costose e di casi in cui il join può moltiplicare le righe. [Protocollo](VALIDATION.md)

### Preprocessing e schemi logici dei Parquet

Il lettore scansiona il JSONL in streaming e registra la posizione di origine. Dopo la validazione della struttura, conserva testo osservato, coordinate e stato delle celle, poi deriva i valori di ricerca con la normalizzazione della baseline. I writer lavorano per batch con limiti configurabili di righe e byte. Il manifest registra anche memoria assegnata e spazio temporaneo. Il pilot guida i limiti e la disposizione fisica dei Parquet. Gli schemi logici sono comuni a tutti gli ingressi.

| Artefatto | Unità e contenuto |
|---|---|
| Catalogo | Una voce per tabella accettata con ID, provenienza, dimensioni dichiarate e osservate e riferimento ai dati della tabella. |
| Tabelle sparse | Colonne e celle osservate con coordinate originali, `cleanedText`, stato del testo e flag header. Le posizioni assenti restano rappresentate dall'assenza di una cella. |
| Vista di colonna | Una voce per colonna fisica con ID stabile, tabella e posizione, intestazione, conteggi, distinti normalizzati e indicatori derivati. Conserva i distinti originali per il confronto esatto anche se l'indice usa una codifica diversa. |
| Frequenze globali | Una voce per valore normalizzato con numero di colonne distinte che lo contengono nello scope. |
| Derivati di scoperta | Profili di tabella e colonna e archi di provenienza, riferiti agli ID e allo snapshot. |

Testo osservato e valore normalizzato hanno ruoli distinti. I letterali validi come `0`, `NA` e `null` restano stringhe. Tipi inferiti, sinonimi e conversioni sono segnali separati. Per stimare l'unicità bastano i conteggi della colonna. Per spiegare la cardinalità di un join, calcolare le frequenze di riga per valore o tupla sulle colonne delle coppie selezionate, a partire dalle celle. Il limite di scansione determina il perimetro della misura. La build iniziale non materializza conteggi di riga per ogni coppia valore–colonna. [Definizioni delle metriche del corpus](VALIDATION.md#metriche-del-corpus)

### Ingressi della pipeline e isolamento

La pipeline accetta tre livelli espliciti: corpus sintetico, campione Mentor e corpus full. Il livello campione ha due ingressi distinti, pool uniforme e casi mirati. Tutti usano lo schema JSONL Mentor e lo stesso percorso di parsing, normalizzazione, produzione dei Parquet, indicizzazione e verifica. Ogni ingresso ha una generazione, manifest, directory di output e indici propri. La selezione è esplicita e il nome della generazione identifica anche il perimetro dei risultati.

Il corpus sintetico manuale è versionato con i suoi attesi. I casi di stress si generano in uno spazio di test. Il campione reale viene estratto in streaming dal raw, conservando record e posizione di origine, e resta un artefatto locale. Il manifest del campione lega selezione e contenuto al raw originale. L'applicazione consuma la generazione selezionata e il contratto di snapshot vale anche per le prove ridotte.

La scansione del raw necessaria al campionamento è distinta dalla build full. Il full viene costruito in una nuova generazione dopo i controlli previsti sui livelli ridotti. L'attivazione avviene solo dopo la riconciliazione di artefatti e indici. [Criteri di passaggio](VALIDATION.md) · [Dati sintetici](../../data/synthetic/README.md)

## Aggregati per la presentazione

L'analisi offline usa snapshot validati e conserva manifest, perimetro e versioni delle metriche. Le figure per la presentazione indicano origine, popolazione e configurazione dei probe. [Metriche e figure](VALIDATION.md#metriche-del-corpus)

## Indici per scopo

Il [mapping esatto attuale](../../config/mapping.json) usa un documento per colonna, valori `keyword` e campi accessori come intestazione e conteggi. Il disegno obiettivo separa le appartenenze valore–colonna dagli indici di scoperta. Tutti gli indici identificano la generazione da cui derivano.

| Indice | Documenti e campi | Utilizzo |
|---|---|---|
| Esatto per colonna | Un documento per colonna indicizzabile con ID stabile, ID tabella, posizione e termini distinti per l'uguaglianza esatta, in un campo `keyword` senza tokenizzazione. | Ogni posting rappresenta appartenenza. MergeList conta al massimo un contributo per valore e colonna. Intestazione, conteggi ed esempi si risolvono per ID dopo il ranking. |
| Catalogo per tabella | Un documento per tabella con titolo, intestazioni, metadati disponibili e profilo, con campi lessicali e vettoriali. | Recupero del catalogo dalla home. Le relazioni osservate risiedono nell'artefatto KG della generazione. |
| Scoperta per colonna | ID di colonna e tabella, intestazione, profilo, vettore, indicatori di tipo e copertura. | Recupero semantico ed evidenze. |

### Valori esatti oltre il limite del termine

Misurare in byte UTF-8 il termine effettivamente inviato. Usare uno spazio di chiavi distinto per termini diretti e digest, per esempio prefissi riservati dalla codifica `v1:` e `sha256:`. In indicizzazione e query, se il termine diretto codificato supera il limite del campo, usare SHA-256 dei byte UTF-8 del valore normalizzato. Conservare il valore integrale nel Parquet. La posting del digest contiene candidati. Prima di ogni incremento, verificare l'appartenenza del valore originale nei distinti della colonna dello stesso snapshot. Una collisione aggiunge al più lavoro di verifica. Se manca il Parquet compatibile o la verifica fallisce, interrompere la ricerca con errore. Registrare versione della codifica e numero di valori e appartenenze instradati al percorso digest.

### Build e pubblicazione

La build procede da validazione raw a scrittura e riconciliazione dei Parquet, poi carica gli indici in bulk con ID deterministici, mapping espliciti e limiti per documenti e byte. Verificare anche gli esiti per singolo documento. Uno snapshot con errori di bulk irrisolti o riconciliazioni incomplete resta inattivo.

Registrare hash di input e Parquet, versioni di schema, normalizzazione, mapping e codifica, identità degli indici e conteggi per scope. Prima dell'attivazione, verificare la corrispondenza tra documenti esatti e colonne indicizzabili e riconciliare la somma delle frequenze con la somma dei distinti per colonna. Nei controlli sul percorso digest, confrontare con le frequenze solo le appartenenze confermate. [Verifiche e misure](VALIDATION.md)

## Servizi di scoperta

| Servizio | Ingresso | Risultato e responsabilità |
|---|---|---|
| Catalogo | Richiesta testuale, modalità e snapshot | Tabelle ordinate per BM25 con reranking KG, per kNN o per fusione dei due rami. |
| Join esatto per colonna | Snapshot, ID della colonna e k | MergeList legge tutte le posting e conta i valori distinti condivisi. Ordina per overlap, poi per somma degli IDF dei valori condivisi, poi per ID colonna. k limita il risultato finale. |
| Tabelle candidate per join | Snapshot, selezione di colonne o tabelle e modalità | Una scheda per tabella con le coppie candidate. Lessicale ordina per copertura media, Semantica aggrega i ranghi kNN per colonna e Ibrida fonde le due liste di tabelle con RRF. |
| Esplorazione semantica | Snapshot e ID della tabella o della colonna sorgente | Tabelle ordinate per affinità con la sorgente. Ogni tabella proposta da una colonna è rappresentata dalla colonna più alta nel ranking. Il recupero ammette candidati senza overlap. |

Il punteggio di navigazione del catalogo resta separato da quello di join. La ricerca esatta usa Elasticsearch per le posting logiche con query esatte paginate in una vista coerente. Verifica l'identità di indice e artefatti. Retry e cursori preservano completezza e unicità. Brute Force resta un oracolo indipendente. Le eventuali viste aggregate per tabella dichiarano il proprio ordinamento separatamente. [Manifest dell'indice](../../results/benchmarks/mentor-m3-full-v1-index.json)

Una query senza distinti validi viene rifiutata prima del recupero delle posting. Una ricerca completa può restituire zero risultati. Se un timeout o una pagina incompleta impedisce il conteggio completo, il backend restituisce un errore e scarta il ranking parziale.

Lo spareggio di `POST /exact` legge `frequencies.parquet` della generazione attiva e somma `log(N / df)` sui valori esatti distinti condivisi da ciascuna coppia. `N` conta le colonne non vuote e `df` le colonne che contengono l'intero valore normalizzato. Se l'artefatto manca o non è compatibile, il servizio scioglie le parità per ID colonna e restituisce `tie_breaker=column_id`.

`POST /matches` accetta `mode=lexical|semantic|hybrid` con default `lexical`. Le modalità ammettono copertura parziale ed escludono le tabelle sorgenti. Il ramo semantico conserva, per ogni colonna sorgente e tabella candidata, il miglior candidato e ordina per media di `1 / (60 + rango)` sull'intera selezione. Una colonna senza abbinamento contribuisce zero. I profili mancanti sono segnalati. Se il ramo semantico è indisponibile, Ibrida ripiega su Lessicale. L'anteprima verifica i valori della coppia confermata sullo stesso snapshot.

`POST /search-results` prepara una graduatoria in background. `GET /search-results` riceve ID, snapshot e pagina, segnala la preparazione in corso e, a completamento, restituisce 12 schede con il totale. Il servizio conserva i ranghi in un archivio SQLite temporaneo e legge i dettagli delle sole schede della pagina. L’archivio segue lo snapshot e scade dopo 30 minuti di inattività o al riavvio del servizio. I contratti top-k restano disponibili per gli altri chiamanti.

### Diagramma di attività della ricerca

```mermaid
flowchart TD
    Start((Avvio)) --> Entry{Ingresso}
    Entry -->|Testo nell'header| Text{Modalità}
    Text -->|Lessicale o Ibrida| BM25[Catalogo BM25 e spareggio per ID]
    BM25 --> KG{KG disponibile}
    KG -->|Sì| Rerank[Reranking KG]
    KG -->|No| CatalogFallback[Ordine BM25 e avviso]
    Text -->|Semantica o Ibrida| TableKNN[Vettore del testo e kNN sulle tabelle]
    Rerank --> TextOut{Modalità dell'header}
    CatalogFallback --> TextOut
    TextOut -->|Lessicale| Tables[Graduatoria di tabelle del catalogo]
    TextOut -->|Ibrida| TextFusion[RRF oppure ramo lessicale con avviso]
    TableKNN -->|Ibrida| TextFusion
    TableKNN -->|Semantica| Tables
    TextFusion --> Tables
    Entry -->|Trova colonne per un join esatto| Exact[MergeList su posting complete]
    Exact --> DF{Frequenze compatibili}
    DF -->|Sì| IDF[Overlap, somma IDF, ID colonna]
    DF -->|No| ColumnFallback[Overlap e ID colonna con avviso]
    IDF --> Columns[Graduatoria delle colonne candidate]
    ColumnFallback --> Columns
    Entry -->|Selezione di colonne o tabelle| Join{Modalità di join}
    Join -->|Lessicale o Ibrida| Coverage[MergeList e copertura media]
    Join -->|Semantica o Ibrida| ColumnKNN[kNN per sorgente e aggregazione per tabella]
    Coverage -->|Lessicale| Candidates[Tabelle candidate e colonne abbinate]
    ColumnKNN -->|Semantica| Candidates
    Coverage -->|Ibrida| JoinFusion[RRF oppure ramo esatto con avviso]
    ColumnKNN -->|Ibrida| JoinFusion
    JoinFusion --> Candidates
    Entry -->|Icona tabelle simili| Similar[Vettore sorgente e ricerca per affinità]
    Similar --> Tables
    Tables --> Pages[Graduatoria temporanea e pagine da 12]
    Columns --> Pages
    Candidates --> Pages
    Pages -->|Risultato di join| Evidence[Verifica dei valori condivisi]
```

Per la consegna il gruppo ha confermato il 5 dicembre 2026 l'uso di Elasticsearch, che incorpora Lucene. La scelta del modello semantico e il modo di combinare i segnali del catalogo si validano su richieste e coppie annotate, con misure di pertinenza, latenza e risorse.

## Profili semantici e recupero

### Profilazione offline con Qwen

Il worker offline legge il pacchetto Parquet V2 validato e chiama l'API locale di Ollama su una rete Docker dedicata in WSL 2. Il server ha due Xeon Gold da 32 core ciascuno, 100 GB di RAM dichiarati e una RTX 5000 Ada. La variante desktop ha 32 GB di VRAM. Il preflight rileva le risorse visibili e verifica la residenza del modello in GPU. Il candidato iniziale è Qwen2.5 1.5B Instruct Q4_K_M. Il confronto usa Qwen3 4B Instruct 2507 Q4_K_M, pubblicato nel catalogo Ollama. [Specifiche NVIDIA](https://www.nvidia.com/en-us/products/workstations/rtx-5000/) · [Ollama su Docker](https://docs.ollama.com/docker)

Prima dell'inferenza, il worker misura la copertura sull'intera griglia dichiarata, escludendo le posizioni di intestazione. Conta come mancanti le celle assenti, nulle, senza testo o vuote. Salta le tabelle senza dati e quelle con più del 50% di posizioni mancanti. Per le altre, ricava il tipo dai valori presenti, conserva l'indicazione di chiave dichiarata dalla fonte e calcola minimo e massimo sulle colonne di date o timestamp ISO omogenei. Normalizza in UTC i timestamp con offset. Identificatori numerici con zeri iniziali e date ambigue sono trattati come testo.

Il prompt usa contesto, intestazioni, tipi, flag di chiave, estremi temporali e fino a cinque righe d'esempio. Raggruppa al massimo quattro colonne per richiesta e limita il payload dei dati a 650 byte e l'output del modello a 96 token. Il worker associa il JSON restituito agli ID originali, aggiunge «chiave dichiarata» alle etichette pertinenti e integra nella descrizione le date o gli intervalli verificati di tutti i blocchi. Il Parquet `mentor-ollama-profile-v2` conserva questi attributi per colonna.

Il launcher avvia un worker Docker remoto via SSH. SQLite conserva i checkpoint per tabella. Il Parquet dei profili LLM viene pubblicato con rinomina atomica e comprende le sole descrizioni validate. Il report conserva identità, hash e conteggi distinti per descritte, saltate e pendenti. Per le saltate conserva anche il motivo e la misura di copertura. Una run è completa quando tutte le candidate sono descritte oppure saltate per copertura. Per gli embedding registrare anche l'identità dell'encoder e il fingerprint del profilo. Se l'indice usa profili da metadati, registrarli con origine esplicita.

Il manifest di selezione congela il full oppure il campione rappresentativo dimensionato dalla calibrazione e stratificato per righe, colonne e presenza di contesto. Nello sviluppo dell'indice semantico, usare gli ID di questa generazione come perimetro dei candidati e mostrarlo nella UI. [Procedura operativa](OPERATIONS_20261219.md#5-generare-le-descrizioni-con-ollama) · [Protocollo di validazione](VALIDATION.md#pilot-ollama-e-budget)

### Encoder e recupero ibrido

Il generatore Ollama produce i profili. L’encoder OpenAI `text-embedding-3-large` produce vettori da 256 dimensioni. La rappresentazione versionata usa descrizione, titolo e intestazioni per la tabella e, per la colonna, intestazione reale, etichetta, tipo e contesto. Le richieste Batch usano sequenze di token già contate localmente. Gli ID del catalogo, la provenienza e gli hash del profilo e dell’input sono conservati nei documenti locali.

SQLite registra i batch inviati e il loro stato. Ogni batch concluso, anche parzialmente, produce un frammento Parquet con vettori float32, ID e checksum. La pipeline può completare l’importazione di un frammento già scaricato dopo un riavvio. I due indici Elasticsearch sono fisici, versionati e separati per tabelle e colonne. La pubblicazione collega entrambi allo snapshot lessicale, all’encoder e all’export dei profili dopo verifica di conteggi, mapping e UUID e blocco in scrittura. [Procedura operativa](OPERATIONS_20261219.md#6-generare-gli-embedding-e-attivare-la-ricerca-semantica)

La Home avvia le ricerche testuali con `POST /search-results`. Lessicale recupera tutte le tabelle BM25 con PIT e `search_after`, riordina i primi 50 candidati tramite KG e conserva l’ordine BM25 per la coda. Semantica usa la finestra kNN di 50 candidati sull’indice vettoriale delle tabelle. Ibrida fonde con RRF il ramo lessicale completo con quello vettoriale, deduplicando per ID tabella. Se il ramo semantico è indisponibile, la risposta restituisce `effective_mode=catalog` e la causa in `fallback`. Le chiamate top-k a `GET /home` continuano a usare la finestra `max(50, 4 × limit)`.

La Home codifica la query con lo stesso modello. L’esplorazione a partire da una tabella o colonna usa il vettore indicizzato della sorgente. L’API fonde shortlist BM25 e coseno approssimato su `int8_hnsw` con *Reciprocal Rank Fusion* (RRF, costante 60 e parità risolta per ID). L’overlap viene misurato sui distinti locali per la coppia scelta. I conteggi dell’anteprima derivano dalle righe e dichiarano se la scansione è completa o campionata. [DeepJoin](https://www.vldb.org/pvldb/vol16/p2458-dong.pdf) · [WarpGate](https://www.vldb.org/cidrdb/papers/2023/p75-cong.pdf)

## Grafo delle fonti e ranking

### Grafo osservato del catalogo

`build-kg` legge i Parquet della generazione lessicale in batch e pubblica `metadata-kg.sqlite` dopo la verifica di integrità. L'artefatto registra versione, impronta del manifest lessicale, scope e conteggi. Le tabelle appartengono agli articoli ricavati da `source`, puntano ad articoli tramite i link delle celle e sono associate alle intestazioni normalizzate. Il grafo conserva la direzione e le coordinate di ogni link, gli `Href` anche quando irrisolti e il testo originale delle intestazioni. Un link può contribuire solo se l'articolo di destinazione ha almeno una tabella nello snapshot. Il conteggio delle intestazioni usa tabelle distinte.

### Contratto di reranking

1. Per una query testuale paginata, il KG confronta i primi 50 candidati BM25 con le prime cinque tabelle dell'ordine lessicale, escludendo l'autocollegamento. Nelle chiamate top-k la finestra può crescere fino a `max(50, 4 × limit)`. Valuta link verso l'articolo dell'altra tabella in entrambe le direzioni, articolo condiviso e intestazione condivisa presente in 2–50 tabelle dello snapshot.
2. Ogni evidenza distinta per tipo e nodo contribuisce una volta. I tre pesi iniziali sono rispettivamente 1, 0,5 e 0,25, divisi per `max(1, log2(grado))`. Il punteggio finale è `score lessicale / massimo lessicale + 0,15 × min(1, somma dei contributi)`. Con massimo nullo la base vale zero. I pari merito mantengono l'ordine lessicale. Il taglio a `limit` avviene dopo il riordino.
3. `/home` accetta `kg=true|false` e restituisce lo stato del contributo. Con KG attivo, ogni risultato del ramo lessicale riporta rango prima e dopo il reranking, bonus e relazioni con la tabella di riferimento. Se l'artefatto manca o non è utilizzabile, la ricerca restituisce l'ordine BM25.

Il recupero semantico usa profili e vettori per trovare candidati per significato. Il KG implementato riceve una lista ordinata con punteggi base e usa le relazioni osservate per riordinarla. Il suo ingresso attuale è il catalogo lessicale. Espansione dei candidati, archi inferiti e integrazione con il recupero semantico sono evoluzioni da valutare separatamente. [Protocollo di validazione](VALIDATION.md)

## Contratto di anteprima

La richiesta contiene un piano tipizzato con snapshot, ID delle due tabelle, coppie ordinate di colonne chiave e attributi confermati. Il servizio valida che gli ID appartengano alle tabelle e allo snapshot richiesto. Per una chiave composta, costruisce per ogni riga una tupla di componenti normalizzate secondo la baseline. Confronta tuple complete nello stesso ordine. Una componente mancante o vuota rende la chiave non abbinabile. Il left join conserva queste righe a sinistra e produce una riga di output per ogni abbinamento valido. Coppie aggiuntive sono scelte dall'utente dopo la ricerca a colonna singola.

La risposta contiene schema ordinato, esempi senza match, con match singolo e multiplo e diagnostica relativa al piano richiesto. Il servizio dichiara i limiti di scansione e il perimetro delle misure. L'anteprima si calcola con `POST /preview` direttamente sull'API locale, per esempio nelle prove di correttezza.

## Baseline V1 e V2 nelle prove storiche

| Area | Base esistente |
|---|---|
| Interfaccia e catalogo | L'[Explorer web](../../demo/web.py) chiama l'API locale. Il [lettore Parquet](../../src/tables/table_catalog.py) resta disponibile per le verifiche scientifiche V2. |
| Build | Il [builder Parquet V2](../../src/tables/full_tables.py) e l’[indicizzazione M3](../../src/index/m3.py) hanno ingressi separati. |
| Ricerca esatta | [Servizio di query](../../src/query/service.py), [MergeList](../../src/search/mergelist.py) e [Brute Force](../../src/search/brute_force.py). |
| Integrazione | [Piano left join](../../src/join/left_join.py) a chiave singola con iterazione, anteprima ed export CSV nel codice attuale. L'obiettivo è la sola anteprima con chiave singola o composta. |

Verificare offline con una fixture dichiarata: avvio da checkout pulito, riuso, archivio assente o corrotto, spazio insufficiente, indicizzazione interrotta e ripristino. Provare una ricerca seguita da un cambio di snapshot prima dell'anteprima. Verificare anche la navigazione con indice indisponibile e i casi di anteprima definiti nel PRD. Separare la prova sul full con servizi reali e misurare tempi, risorse e copertura. Conservare generazioni e configurazioni di riferimento per confrontare qualità, copertura e prestazioni delle rigenerazioni.

Verificare il ranking esatto con attesi manuali, pari merito e posting multipagina, confrontando le liste ordinate con l'oracolo. Eseguire i controlli live separatamente su un indice esplicitamente autorizzato. Nei confronti di efficienza usare le stesse query, corpus, k e ranking, dichiarare warm-up, ripetizioni, cache e ambiente e registrare latenza, volumi letti, memoria ed errori. Per l'efficacia fissare il protocollo prima della campagna e documentare giudizi mancanti e copertura delle annotazioni. [Verifica MergeList](../../results/validation/m4-summary.json) · [Preparazione campagna](../../results/validation/m5-preparation-summary.json)

## Implementazione della pipeline lessicale

La [build lessicale](../../src/lexical/generation.py) usa una lettura del JSONL per
produrre registro, catalogo, celle e distinti. La compattazione in DuckDB esclude
gli ID duplicati e calcola le frequenze nello stesso scope. Il registro conserva
linea, offset, digest e cause di scarto. Le celle sono ordinate per tabella
e blocchi di colonne e righe. SQLite contiene metadati scalari, locator dei
row group e frequenze. Parquet conserva la rappresentazione autorevole e il testo
integrale. L’audit opzionale confronta le celle persistite con i distinti derivati.
L’archivio, quando usato, richiede l’hash atteso esplicito.

La stessa generazione alimenta due [indici fisici](../../src/lexical/indexes.py).
L’indice esatto codifica i termini e usa il digest per quelli sovralimite, con
verifica di appartenenza sui distinti integrali. Durante la build si riconciliano
tutti i documenti caricati, il mapping e probe di posting per fasce di frequenza.
A runtime ogni posting richiesta si riconcilia con la frequenza della generazione.
L’indice della home usa BM25 sui campi testuali con indizi per campo. Mentor
fornisce contesto e fonte come descrittori quando manca un titolo esplicito.
L’indice lessicale copre il ramo testuale del recupero ibrido previsto dal PRD.

Il [backend](../../src/lexical/api.py) risolve la generazione attiva e dà HTTP 409 se
la richiesta porta uno snapshot superato o se la generazione cambia prima della risposta.
`GET /home` con `stats=true` restituisce
il totale esatto dei risultati testuali e i millisecondi di elaborazione. `GET /viewport`
accetta intervalli di righe e colonne oppure un elenco ordinato `column_indexes` di
posizioni fisiche. Le griglie dell’Explorer usano `data_rows=true` per numerare il corpo
senza le righe composte interamente da intestazioni. In questa modalità, offset e limite
si riferiscono alle righe visualizzate, `row_indexes` le associa alle coordinate originali
e `data_row_count` ne indica il numero. Le righe miste o sparse conservano celle e posizioni.
La vista a schermo intero usa `full_text=true` per ricevere il testo integrale delle celle
nella finestra. `GET /graph` apre l'intorno uscente di una tabella e
`GET /graph/article` sfoglia le tabelle dell'articolo. Entrambe le letture del grafo
verificano l'identità di `metadata-kg.sqlite` e limitano il numero di nodi restituiti.

`POST /matches` usa MergeList sullo stesso snapshot verificato per tutte le colonne
sorgenti. Esclude le tabelle selezionate, ricava il miglior overlap per colonna
sorgente e tabella candidata e ordina prima per media delle coperture dei distinti,
poi per numero di colonne abbinate, somma degli overlap e ID tabella. Una colonna
senza corrispondenza contribuisce zero alla media. La UI ammette 32 colonne con
dati per ricerca. `/exact` mantiene il contratto JOIN-1 per il ranking per colonna.
`POST /exact` aggiunge metadati della query e delle tabelle candidate, totale e durata.
`POST /preview` riceve coppie ordinate di posizioni fisiche e attributi, conta tuple
complete sulle righe e restituisce perimetro e limiti di scansione. Se la parte candidata
è incompleta, un match osservato singolo o nullo su una chiave completa resta indeterminato.

La [UI Explorer](../../demo/web.py) serve Home, Risultati, Knowledge Graph e Cluster. La pagina diagnostica resta accessibile direttamente su `/stato`.
Le schede di ricerca per colonna mostrano overlap ed esempi. Quelle di ricerca per tabella
mostrano copertura media, abbinamenti ed evidenze consultabili. Il proxy del sito inoltra
`POST /exact` e `POST /matches`. Il componente tabella riusa `/viewport`
per le schede, la proiezione della query e la vista a schermo intero.
La baseline V2 resta accessibile per i confronti. [Avvio e ripristino](OPERATIONS_20261219.md#7-avviare-la-pipeline-lessicale-e-lexplorer-via-http)

### Campione Cluster

La build pubblica due database SQLite immutabili, uno per versione di ciascuna vista, con un puntatore atomico per vista. Verifica gli input prima di attivare il puntatore. Il manifesto collega ogni database allo snapshot lessicale e al digest della sorgente. La vista semantica usa i frammenti locali già archiviati, con controllo di identità e integrità tramite il checkpoint Batch. La consultazione legge gli artefatti locali e verifica lo snapshot, la versione dell’artefatto e, per la mappa semantica, il digest della pubblicazione degli embedding.

`GET /clusters` restituisce copertura, prima mappa e una pagina dell’indice. Il parametro facoltativo `limit` controlla la lunghezza della pagina da 1 a 30. `GET /clusters/detail` aggiunge descrizione, termini, tabelle rappresentative e membri paginati. La scheda legge i membri in blocchi e li aggiunge alla stessa lista scorrevole. `GET /clusters/table` restituisce le colonne di una tabella del cluster semantico, con coordinate locali assenti se manca il vettore. Le pagine successive e le richieste di dettaglio includono l’identificatore della build osservata.

Leiden usa un grafo eterogeneo, con archi pesati verso articoli di origine, destinazioni risolte e intestazioni condivise. Il peso di un’intestazione decresce con il suo grado nel KG. MiniBatch K-Means usa i vettori di tabella normalizzati, con assegnazione ai centroidi secondo la similarità coseno. La proiezione PCA serve alla mappa degli embedding e al dettaglio locale delle colonne. Canvas gestisce il disegno e la fisica. La scheda overlay usa i dati descrittivi e comunica le azioni al controller della pagina.

### Derivato per le descrizioni Ollama

`description_inputs.parquet` è il sesto Parquet disponibile per uno snapshot
lessicale. Si genera su richiesta da catalogo, colonne e celle, in una directory
con manifest proprio. Ogni tabella ha un esito di copertura, un profilo tipizzato
per colonna e, quando idonea, esempi selezionati per blocco. Gli esempi conservano
la coordinata originale. Il riepilogo delle intestazioni copre l’intero schema.
Il worker serializza il prompt dal derivato e verifica snapshot e hash prima
dell’inferenza. I checkpoint sono legati al derivato e alla modalità di input.
La build lessicale ordinaria e il worker V2 restano utilizzabili indipendentemente.
