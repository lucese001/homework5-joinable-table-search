# Source Discovery · avvio e stato

Documento conservato nello storico il 19 dicembre 2026. Per le milestone
usare il [README corrente](../README.md); queste procedure si consultano solo
per task specifici e non attestano nuove verifiche o autorizzazioni.

L'Explorer apre il catalogo Mentor e cerca colonne e tabelle candidate per arricchire i dati.

- [Roadmap del progetto e checkpoint misurabili](../ROADMAP.md)
- [M1 conclusa: integrità degli input e verifica live degli indici](EVALUATION_M1B_20261219.md), dopo [M1a](EVALUATION_M1A_20261218.md)
- [M2a: granularità su campione e proposta M2b full](EVALUATION_M2A_20261219.md)
- [Processo di valutazione (Mermaid)](../ROADMAP.md#processo-di-valutazione)
- [Disegno operativo della valutazione](../EVALUATION_DESIGN.md) e [allegato matematico](02_allegato_matematico_v2_1.md)
- [Prodotto](../PRD.md)
- [Dalla lezione al sito](SOURCE_DISCOVERY.md)
- [Architettura](ARCHITECTURE.md)
- [Protocollo di validazione](VALIDATION.md)
- [Statistiche del corpus e figure per la presentazione](VALIDATION.md#metriche-del-corpus)
- [Analisi e valutazioni lessicali del 13 dicembre 2026](ANALYSIS_RESULTS_20261213.md): risultati della branch di analisi e relativi limiti.

## Stato verificato

Nel checkout Windows del 9 dicembre 2026, .venv usa Python 3.12.2, requirements.txt è installato e pip check è riuscito. Il raw è in data/raw/tables.json (15.278.412.180 byte). Dimensione verificata dopo lo spostamento. Hash non ricalcolato.

Gli esiti della pipeline lessicale e le prove dei flussi web sono raccolti nella validazione. [Verifiche e traccia demo](VALIDATION.md)

## 1. Ambiente

### Task VS Code su Windows

Aprire la root in VS Code e scegliere **Terminale → Esegui attività** (`Tasks: Run Task`).

| Task | Cosa fa |
|---|---|
| **Mentor · Setup repository** | Crea o riusa `.venv` con Python 3.12, installa le dipendenze da `requirements.txt` ed esegue `pip check`. Richiede Python 3.12 con il launcher Windows `py` per creare l'ambiente. |
| **Mentor · Avvia progetto e apri Explorer** | Avvia Elasticsearch con Docker Compose, avvia o riusa API ed Explorer e apre `http://127.0.0.1:8503` quando risponde. |
| **Mentor · Genera artefatti full** | Usa la soglia configurata, assegna il prossimo nome progressivo e legge lo SHA-256 dall'inventario. Costruisce e verifica la generazione con le barre di avanzamento. |
| **Mentor · Attiva generazione verificata** | Seleziona il full numerato più recente con entrambi i manifest e verifica Parquet, indici e grafo prima di cambiare la generazione attiva. |
| **Mentor · Ferma container Elasticsearch** | Ferma il servizio Compose di questa repository e conserva il volume degli indici. |

Su un clone nuovo il launcher può creare `.venv` e installare le dipendenze. Per avviare Elasticsearch occorre Docker
con Compose in esecuzione. Le task usano Elasticsearch sulla porta `9220` e
l'API sulla `8511`. Per usare la ricerca in Explorer serve una generazione
lessicale attiva. La sezione [pipeline lessicale](#7-avviare-la-pipeline-lessicale-e-lexplorer-via-http)
descrive come prepararla anche da una fixture.

Usare `main` aggiornato e Python **3.12**. Dalla root, su Windows, creare `.venv` solo se assente:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Unico file dipendenze: `requirements.txt`, versioni esatte verificate su Windows. Su Linux usare un ambiente Python 3.12 e gli stessi requirements; l'installazione Linux non è stata verificata. Non reinstallare un ambiente già compatibile.

## 2. Trasferire gli artefatti esistenti

Per riusare l'Explorer web trasferire dal gruppo l'intera directory della generazione lessicale in `data/processed/lexical/` e gli indici fisici corrispondenti. Conservare il grafo insieme al manifest da cui è stato generato. Attivare la generazione con il comando di ripristino documentato più avanti. Se serve consultare una generazione già attiva durante un'interruzione di Elasticsearch, avviare l'Explorer e consultare **Stato**.

Per riprodurre le prove della baseline storica Streamlit usare gli artefatti V2 già prodotti:

| Operazione | File necessari |
|---|---|
| Cercare nel catalogo, aprire tabelle, selezionare celle | Tutti e quattro i file di `data/processed/v2/v1/full/`: **`full_tables.parquet`**, **`catalog.parquet`**, **`manifest.json`**, **`validation.json`** |
| Cercare candidati tramite le colonne selezionate | Quanto sopra, più `results/statistics/m2/full/values.parquet`, `results/statistics/m2/full/summary.json`, il manifest versionato `results/benchmarks/mentor-m3-full-v1-index.json` e l'indice Elasticsearch full già costruito e compatibile |

Il full Parquet delle celle occupa **740.751.135 byte** (circa 706 MiB); il catalogo **50.781.875 byte** (circa 48 MiB). Sono artefatti Explorer distinti da M2. Copiare l'intero pacchetto validato, senza rinominare i file o mescolare run.

**`columns.parquet` e `tables.parquet` M2 da soli non bastano e non sono richiesti dall'app in esecuzione.** Servono a pipeline e verifiche scientifiche. Il raw JSON non serve a visualizzare le tabelle. Nessun download, builder, audit full o reindex è un passo di installazione.

Se manca il pacchetto full: fermarsi e procurarsi il pacchetto dal gruppo. Se manca l'indice: catalogo e visualizzazione rimangono utilizzabili, ricerca candidati indisponibile. Avviare un container vuoto non ripristina l'indice; richiedere un trasferimento/ripristino concordato, senza avviare automaticamente una nuova indicizzazione. Configurazioni in `config/v2.yaml` e `config/settings.yaml`; non aggirare verifiche UUID, provenienza e immutabilità.

## 3. Avviare Explorer

Avviare **Mentor · Avvia progetto e apri Explorer** da VS Code, oppure eseguire il launcher della [pipeline lessicale](#7-avviare-la-pipeline-lessicale-e-lexplorer-via-http). L'interfaccia corrente è su <http://127.0.0.1:8503>.

Dopo un aggiornamento del codice, riavviare lo stesso task. Il launcher confronta le versioni di API ed Explorer e sostituisce i processi obsoleti avviati da questo checkout. In un browser con una ricerca salvata prima dell’aggiornamento, **Ripeti la ricerca** invita a ricalcolare la graduatoria. Le selezioni dello snapshot attivo restano disponibili.

- **Home.** Cerca tabelle per nome o argomento dall’header. Tieni premuto Ctrl (Cmd su Mac) per aggiungere colonne di altre tabelle. L’angolo della griglia seleziona la tabella intera. Il pannello **Cerca tabelle per join** offre Lessicale, Semantica e Ibrida.
- **Risultati.** **Trova colonne per un join esatto** ordina le colonne per valori distinti condivisi e usa l’IDF come spareggio. La scheda mostra la percentuale di copertura. Per un join da tabella intera, selezionala dall’angolo della griglia e scegli **Ibrida** nel pannello, fino a 32 colonne valide. I badge **L**, **S** e **L&S** indicano la provenienza delle proposte. Apri **Colonne abbinate** per vedere le coppie e verificare gli esempi.
- **Cluster.** Esplora le comunità del grafo e i gruppi di tabelle per affinità semantica. I controlli in alto a destra regolano lo zoom e aprono la mappa a schermo intero. Seleziona un’isola e scorri l’elenco della scheda per raggiungere tutte le sue tabelle. In **Embedding**, scegli una tabella per vedere le sue colonne nella mappa oppure usa il pulsante di espansione sulla voce per vedere la tabella a schermo intero.
- **Stato.** Apri direttamente <http://127.0.0.1:8503/stato> per controllare prerequisiti, azioni di ripristino e copertura del clustering per Grafo dei metadati ed Embedding. **Aggiorna stato** ripete le verifiche di disponibilità.
- **Grafo.** Apri un esempio dal menu, cerca una tabella o usa l'icona grafo su una scheda. Con **Grafo a schermo intero**, fai clic su una tabella per aggiungere i collegamenti alla mappa o su un articolo per aggiungere le sue tabelle. `Esc` torna alla pagina del grafo.
- **Espandi tabella.** L'icona di espansione apre una vista a schermo intero di sola lettura. Scorri in orizzontale e verticale. Trascina il bordo destro di un'intestazione per adattare la colonna al testo. Con la maniglia a fuoco puoi usare anche le frecce. Usa **Chiudi** o `Esc` per tornare alla pagina.

Per avviare la baseline storica V2 separatamente:

```powershell
.\.venv\Scripts\python.exe -m streamlit run demo/explorer.py --server.port 8502
```

Aprire <http://127.0.0.1:8502>. Compare **Table Explorer**, con **Cerca tabelle**. Aprire una tabella, selezionare colonne/celle o **Seleziona tutta la tabella**, poi **Avvia ricerca**.


Codespaces/devcontainer usa Python 3.12 e avvia lo stesso Explorer sulla porta 8502. Il corpus e il servizio del PC non diventano disponibili nel cloud: occorre trasferirli/configurarli separatamente; senza artefatti compare un avviso. La configurazione non attesta un'installazione Linux riuscita.

### Generare il campione Cluster

Con il KG e l’archivio locale degli embedding della generazione attiva, eseguire dalla root:

```powershell
.\.venv\Scripts\python.exe -m src.clustering.build mentor-full-02
```

Cambiare il nome se si usa un’altra generazione. Usare `--view kg` o `--view embedding` per ricostruire una sola mappa, `--embedding-work-dir` se i frammenti Parquet e il checkpoint degli embedding si trovano su un altro volume. La build legge gli artefatti esistenti in locale e pubblica il campione sotto `data/processed/clusters/<generazione>/`, con un report per vista. Ricaricare **Cluster** dopo la pubblicazione.

### Generare e attivare le mappe Cluster full

Eseguire i comandi seguenti dalla root del repository, ciascuno in un terminale PowerShell distinto.

```powershell
.\scripts\clustering\Build-FullKg.ps1 -Generation mentor-full-02
.\scripts\clustering\Build-FullEmbedding.ps1 -Generation mentor-full-02
```

Il KG considera tutte le tabelle del catalogo. La vista semantica usa gli embedding pubblicati e riporta tabelle assegnate, pendenti ed escluse. Entrambi leggono gli artefatti locali e scrivono candidati con report per fase in `data/processed/clusters/<generazione>/full/`. Usare `-PilotSize 50000` su entrambi i comandi per misurare un campione deterministico in `pilot-50000/`. Lo script semantico accetta anche `-EmbeddingWorkDir` per indicare un archivio su un altro volume. Se una build si interrompe, rilanciare il suo comando.

Su `mentor-full-02` il pilot in parallelo ha richiesto 34,89 secondi per il KG e 48,89 secondi per gli embedding, con picchi RSS rispettivamente di circa 262 e 535 MiB. La fase semantica di scansione ha già letto l’intero archivio. Il tempo della build full cresce anche con l’estrazione delle relazioni, le anteprime delle colonne e le scritture SQLite.

La build full verificata del KG ha richiesto 3 minuti e 59 secondi. Quella semantica ha richiesto 12 minuti e 54 secondi al rilancio, di cui 10 minuti e 27 secondi per scrivere le anteprime e pubblicare il candidato. Per ripetere entrambe sullo stesso PC, riservare indicativamente 13–17 minuti in parallelo. I tempi dipendono soprattutto dalla lettura e scrittura degli artefatti locali.

Dopo aver controllato i due report, passare gli ID stampati dai comandi all’attivazione congiunta.

```powershell
.\.venv\Scripts\python.exe -m src.clustering.activate mentor-full-02 --kg-build <id-kg> --embedding-build <id-embedding>
```

L’attivazione verifica entrambi i candidati prima di aggiornare la selezione dell’Explorer. Ricaricare **Cluster** e verificare la copertura in **Stato**. Il comando seguente ripristina il campione.

```powershell
.\.venv\Scripts\python.exe -m src.clustering.activate mentor-full-02 --sample
```

### Preparare i sottocluster Embedding

Con una mappa Embedding full attiva, avviare lo script dalla root del repository.

```powershell
.\scripts\clustering\Build-EmbeddingSubclusters.ps1 -Generation mentor-full-02
```

La build prova da 2 a 8 sottocluster per gruppo e valuta separazione, stabilità tra due addestramenti e dimensione minima dei figli. Salva il report per gruppo in `data/processed/clusters/<generazione>/full/` e attiva la gerarchia dopo aver verificato la copertura e l'identità della mappa padre. Usare `-EmbeddingWorkDir` per un archivio su un altro volume.

Su `mentor-full-02` la build ha impiegato circa 1 minuto e 47 secondi e ha prodotto 64 sottocluster in 18 dei 24 gruppi, per 387.509 tabelle.

Nella vista **Embedding**, il clic su un gruppo suddiviso apre la mappa dei figli. **Tutte le tabelle** apre l’elenco del gruppo padre. Per tornare alla navigazione a un livello, eseguire il comando seguente e ricaricare la pagina.

```powershell
.\scripts\clustering\Build-EmbeddingSubclusters.ps1 -Generation mentor-full-02 -Disable
```

## 4. Verifiche offline

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration" --tb=short
```

Le fixture servono ai test, non sono il dataset dell'app. Questi test non avviano servizi e non attestano disponibilità dell'indice o prestazioni del full. Per ripetere una verifica locale completa usare `scripts/check.ps1`; per elaborazioni lunghe concordare prima il comando.

## 5. Generare le descrizioni con Ollama

Sul server predisporre WSL 2 con accesso SSH diretto, Docker Compose e il pacchetto Parquet completo della sezione 2. Conservare modello e output sul filesystem Linux di WSL. Per il server Ada verificare `nvidia-smi` dalla distribuzione e l'accesso GPU da Docker.

Per preparare lo ZIP per il collega, eseguire `scripts/semantic/New-Pacchetto.ps1 -Destination .\mentor-descrizioni.zip`. Estrarre la cartella `Mentor-Descrizioni` sulla chiavetta ed eseguire `Avvia.cmd` dal terminale del collega. Il primo avvio crea `server.json`. Compilare host e porta SSH e percorsi WSL, quindi rilanciare il comando. Il launcher trasferisce automaticamente il worker, usa l'accesso SSH del collega e avvia Ollama sul server. Il modello viene scaricato e mantenuto sul server. Dal checkout si può avviare anche con:

```powershell
.\scripts\semantic\Genera-Descrizioni.ps1 -Config .\server.json
```

Il primo avvio scarica immagine e modello se assenti. Il terminale riporta velocità, ETA e percorso remoto. Lo stesso comando segue una run attiva o riprende una run incompleta. La ripresa mantiene la selezione e usa una nuova finestra di esecuzione. L'esempio fissa il digest di Qwen2.5. Per provare l'altro modello, cambiare `model`, lasciare `modelDigest` vuoto durante il pilot e riportare nell'impostazione il digest ottenuto prima della produzione. Usare un output distinto per un altro modello o snapshot. Per includere gli ID dei casi annotati, collocare un array JSON di stringhe in `required-ids.json` nella directory di output prima della prima esecuzione.

In WSL sul PC locale si può usare lo stesso worker, anche su CPU, senza SSH. Dalla root della repository, valorizzare `mentor_input` con il percorso Linux del pacchetto validato ed eseguire:

```bash
mentor_input=/percorso/al/pacchetto/v2
mentor_package="$(mktemp -d)"
mentor_output="$HOME/mentor-pilot-qwen25"
cp scripts/semantic/{compose.yml,gpu.yml,Dockerfile,run.sh} src/semantic/descriptions.py "$mentor_package/"
(
  cd "$mentor_package"
  tr -d '\r' < run.sh | bash -s -- "$mentor_input" "$mentor_output" \
    ollama/ollama:0.12.11 qwen2.5:1.5b-instruct-q4_K_M - cpu pilot
)
```

Ripetere con `qwen3:4b-instruct-2507-q4_K_M` e un altro output. Per riprodurre la sola prova locale, preparare una fixture sintetica dalla root del checkout e usare la cartella risultante come `mentor_input` nel comando WSL qui sopra:

```powershell
.\.venv\Scripts\python.exe -c "import runpy; from pathlib import Path; runpy.run_path('tests/test_semantic_descriptions.py')['fixture_catalog'](Path('data/processed/mentor-fixture-input'))"
```

Il comando di prova lavora soltanto sulla fixture se `mentor_input` punta a quella cartella. Per i futuri artefatti finali, avviare dal proprio PC con le credenziali SSH immesse dal collega e attendere che il worker abbia iniziato a scrivere il log prima di disconnettersi. Il giorno dopo si può rilanciare lo stesso comando per leggere lo stato o riprendere la run.

A fine lavoro, `selection.json` elenca le candidate, `profiles.parquet` contiene le descrizioni validate e `report.json` distingue descritte, saltate per copertura e pendenti. Le pendenti producono un codice di uscita diverso da zero. Usare un output nuovo per il formato `mentor-ollama-profile-v2`. [Protocollo di validazione](VALIDATION.md#pilot-ollama-e-budget)

## 6. Generare gli embedding e attivare la ricerca semantica

Usa Python 3.12 con le dipendenze in `requirements.txt`, lo snapshot lessicale attivo e i corrispondenti `profiles.parquet` e `report.json` in `data/processed/semantic/<generazione>/`. Il comando legge il catalogo SQLite dello snapshot. Il raw JSON serve alla pipeline lessicale. Avvia l’istanza Elasticsearch 8.19 dell’Explorer, sulla porta 9220 nella configurazione VS Code.

Dalla root del checkout, esegui il controllo di copertura, costo e spazio stimati.

```powershell
.\.venv\Scripts\python.exe -m src.semantic.embeddings --elastic-url http://127.0.0.1:9220 --dry-run
```

Il controllo su `mentor-full-02` ha contato **106.982.193 token**, **541.945 tabelle** e **2.301.650 colonne**, per una stima Batch di **$6,95** alla tariffa di **$0,065 per milione di token** al netto di imposte. Ci sono 7.501 tabelle escluse per copertura e 825 pendenti. [Modello OpenAI](https://developers.openai.com/api/docs/models/text-embedding-3-large) · [Batch API](https://developers.openai.com/api/docs/guides/batch)

Inserisci `OPENAI_API_KEY` nel `.env` della root. Una variabile d’ambiente omonima ha precedenza. Usa un progetto OpenAI con credito e quota Batch. Dopo il preflight il comando genera, archivia, indicizza e pubblica gli embedding.

```powershell
.\.venv\Scripts\python.exe -m src.semantic.embeddings --elastic-url http://127.0.0.1:9220
```

- Il tetto locale predefinito è **$8,50** prima di imposte. `--budget-usd` imposta un altro tetto. `--queue-tokens` controlla i token contemporaneamente in coda, con un default di 15 milioni. Una finestra Batch può durare fino a 24 ore e la generazione può richiedere più finestre.
- Il preflight controlla le riserve disco su host e cluster. Sul full stima **3,7 GiB per piano e archivio** e **15,4 GiB per indici e margine di indicizzazione**, più 1 GiB di riserva locale se condividono il volume. Usa `--work-dir 'D:\Mentor\embeddings-full-02'` se hai un altro volume per l’archivio. Se hai spostato il disco dati di Docker Desktop, specifica la sua directory con `--elastic-storage-dir`. Il volume Elasticsearch deve avere spazio anche sopra la propria soglia di allocazione. La pubblicazione e lo stato restano nella directory semantica della generazione.
- Per interrompere, usa Ctrl+C. I job già accettati continuano in OpenAI. Ripeti il comando **con la stessa directory di lavoro, generazione, URL Elastic e progetto OpenAI** per scaricare i job conclusi e continuare. I risultati Batch remoti sono richiesti con scadenza a 30 giorni. I frammenti locali archiviati restano disponibili. In caso di timeout durante l’invio, il comando cerca il job per file e metadati. Se il progetto conferma che l’invio non è stato accettato, aggiungi il `--retry-unconfirmed` e l’ID riportato nel messaggio.
- Conserva insieme `plan/`, `fragments/` e `checkpoint.sqlite` dalla directory di lavoro, a generazione ferma. Per ricostruire gli indici dal solo archivio, usa lo stesso comando con `--index-only`. Elasticsearch pubblica una nuova coppia di indici dopo la verifica.
- Usa una nuova `--work-dir` se parti da un export di profili aggiornato per lo stesso snapshot.

Se la generazione attiva ha già un manifest `embeddings.json` compatibile e gli indici pubblicati, configura `OPENAI_API_KEY` per usare gli embedding esistenti dalla Home. Per **Ibrida** e **Semantica**, l’API OpenAI riceve il solo testo della query e genera un vettore da 256 dimensioni alla tariffa sincrona. Le ricerche da tabella o colonna usano i vettori salvati.

Nella Home, scrivi il nome o l’argomento che cerchi. La ricerca parte in modalità **Ibrida**, che combina parole e significato. Sopra l’elenco, **Lessicale** cerca per parole nel catalogo e **Semantica** cerca per affinità con lo stesso testo tra le tabelle con embedding. Se la ricerca per significato è indisponibile, la modalità Ibrida mostra i risultati lessicali e un avviso.

Le ricerche dall’header, i join e **Cerca tabelle simili** mostrano 12 risultati per pagina. Usa **Precedente** e **Successiva** sotto la griglia. Il conteggio include tutte le corrispondenze lessicali o esatte e, dove richiesto, i candidati restituiti dal recupero semantico. Puoi ricaricare la stessa pagina finché la graduatoria temporanea è disponibile.

Per scegliere la modalità già dal campo di ricerca, aggiungi il tag come parola separata. Per esempio, `/semantic elezioni comunali` cerca per significato e `elezioni comunali /lexical` cerca per parole. Il tag viene rimosso dal testo prima della ricerca. Se usi entrambi i tag, vale l’ultimo.

L’icona delle tabelle sovrapposte accanto al grafo avvia **Cerca tabelle simili** dalla tabella della scheda. Nel pannello della selezione, **Semantica** propone coppie per significato che puoi verificare in **Colonne abbinate**. **Stato** mostra la copertura, il lavoro archiviato, i batch attivi e la disponibilità della ricerca. Nella ricerca testuale Lessicale le frecce indicano i posti guadagnati o persi per il KG. Nell’Ibrida i badge **L**, **S** e **L&S** indicano i rami che hanno proposto ciascuna tabella.

## 7. Avviare la pipeline lessicale e l’Explorer via HTTP

Da PowerShell, il launcher prepara l'ambiente se necessario, costruisce Parquet, indici
e grafo, attiva la generazione e avvia API ed Explorer. Per le porte della configurazione
VS Code, usare Elasticsearch 8.19 sulla 9220, API sulla 8511 ed Explorer sulla 8503.

```powershell
.\scripts\data\Start-LexicalExplorer.ps1 -Scope fixture -ElasticPort 9220 -Audit
.\scripts\data\Start-LexicalExplorer.ps1 -ElasticPort 9220
```

Ripetere il primo comando per verificare e riusare gli artefatti compatibili. Il secondo
avvia il sito sulla generazione già attiva. Per selezionare un diverso server locale
già in esecuzione specificare `-UseRunningElastic -ElasticPort <porta>`. I log di avvio sono
in `data/processed/lexical/logs/`. Per una prova isolata, specificare `-Root`, `-ApiPort`,
`-ExplorerPort` e un'istanza Elasticsearch dedicata. L’avvio storico sulla porta 8502 continua a servire
la baseline V2. La porta 8503 usa esclusivamente l’API.

Per produrre un campione uniforme riproducibile, usare il comando seguente passandogli l’hash
raw verificato nell’inventario. Sono previsti anche casi mirati tramite `--targets`, un JSON con
`line_number`, `reason` e, quando noto, `table_id` per ogni caso.

```powershell
.\.venv\Scripts\python.exe -m src.lexical sample data/raw/tables.json data/processed/lexical-sample --sha256 <RAW_SHA256>
.\scripts\data\Start-LexicalExplorer.ps1 -Generation lessicale-campione -Scope sample -Source data/processed/lexical-sample/sample.jsonl -Selection data/processed/lexical-sample/selection.json -RawSha256 <SAMPLE_SHA256> -ElasticPort 9220 -Audit
```

La selezione produce `selection.json` con hash, righe e offset nel raw originale. Per
un archivio locale indicare `-Archive` e `-ArchiveSha256`. Il full standard usa lo
SHA-256 raw dell'inventario versionato. Per fixture, campioni o un corpus full diverso,
fornire `-RawSha256` insieme all'archivio. L’hash dell’archivio deve provenire dalla distribuzione concordata. Per il full, fissare prima
criteri di qualità e prestazioni sul campione e concordare lo spazio disponibile. Poi
usare la modalità full descritta qui sotto e verificare la soglia configurata.
Una build o un indice interrotto rimangono isolati.

### Generare gli artefatti lessicali full

Con il corpus locale e le risorse concordate, avviare da checkout con
`-Scope full -ElasticPort 9220`. La modalità riusa il full attivo compatibile
oppure costruisce, valida e attiva una nuova generazione prima di aprire il sito.
Per rigenerare esplicitamente dal raw usare `-Scope full -Rebuild -ElasticPort 9220`.
Per preparare Parquet, indici e grafo prima dell'attivazione, usare il comando seguente.
Il launcher assegna il prossimo nome disponibile nella sequenza `mentor-full-01`,
`mentor-full-02` e successive, tenendo conto anche delle directory di build interrotte.
Prima di avviare Elasticsearch controlla posizione e dimensione di `data/raw/tables.json`.
Durante la lettura verifica lo SHA-256 contro `results/statistics/discovery-full.json`.
Il launcher avvia Elasticsearch con Docker Compose
sulla porta indicata. Con `-UseRunningElastic` riusa un servizio locale 8.19.x
già accessibile su quella porta.

```powershell
.\scripts\data\Start-LexicalExplorer.ps1 -BuildOnly -Scope full -ElasticPort 9220
```

La soglia iniziale di spazio libero è **8 GiB**. Per cambiarla in modo persistente,
modificare `reserve_bytes` in [config/lexical-full.json](../../config/lexical-full.json).
Per una singola esecuzione aggiungere, per esempio, `-ReserveBytes 12884901888`
(12 GiB). La soglia è un controllo preliminare sul disco dei Parquet. Il fabbisogno
effettivo del full resta da misurare e va considerato anche lo spazio del volume Docker.

Il terminale mostra le barre per lettura raw in byte, generazione Parquet per
passaggi completati, caricamento e verifica dei documenti per entrambi gli
indici (`exact` e `catalog`). I passaggi Parquet possono avere durate diverse.
`-Audit` aggiunge il confronto completo tra celle persistite e valori normalizzati.
La build pubblica i manifest e gli artefatti in `data/processed/lexical/` sotto il nome
indicato nel terminale. La task di attivazione usa il full numerato più recente
con manifest Parquet, manifest degli indici e grafo. Da PowerShell si può usare `--latest-full` oppure passare
il nome esplicito di una generazione.

```powershell
.\.venv\Scripts\python.exe -m src.lexical --url http://127.0.0.1:9220 activate --require-graph --latest-full
```

Per ripristinare una generazione validata usare il comando seguente. Il backend rileva
il cambio e l’Explorer richiede di riconfermare le selezioni.

```powershell
.\scripts\data\Start-LexicalExplorer.ps1 -Rollback <GENERAZIONE> -ElasticPort 9220
```

Con Elasticsearch indisponibile, l'avvio ordinario usa i Parquet della generazione attiva.
La Home propone scorciatoie e **Stato** mostra quali ricerche richiedono un ripristino.
Per avviare i due processi separatamente usare i comandi seguenti.

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.lexical.api:app --factory --host 127.0.0.1 --port 8511
```

```powershell
$env:MENTOR_EXPLORER_API = 'http://127.0.0.1:8511'
.\.venv\Scripts\python.exe -m uvicorn demo.web:app --factory --host 127.0.0.1 --port 8503
```

### Costruire il grafo dei metadati

Per una generazione lessicale già costruita, usare il suo nome nel comando seguente.

```powershell
.\.venv\Scripts\python.exe -m src.lexical build-kg <GENERAZIONE>
```

Il comando verifica gli hash dei Parquet e degli altri artefatti lessicali, costruisce
`metadata-kg.sqlite` nella directory della generazione e stampa identità e conteggi.
Per radici alternative, passare `--root` prima di `build-kg`. Il grafo diventa
disponibile alle nuove ricerche se quella generazione è attiva. In Explorer usare
«Ordine testuale» e «Con grafo» per confrontare l'ordine con la baseline
lessicale. La ricerca testuale richiede l'indice Elasticsearch del catalogo. Il
grafo si costruisce offline. Sul full, concordare spazio e tempo di scansione prima
di eseguire il comando. [Contratto del grafo](ARCHITECTURE.md#grafo-delle-fonti-e-ranking)

### Preparare gli input per Ollama da una generazione lessicale

```powershell
$mentorSnapshot = 'data/processed/lexical/<GENERAZIONE>'
.\.venv\Scripts\python.exe -m src.semantic.description_inputs $mentorSnapshot "$mentorSnapshot/description-inputs"
```

Per il launcher Docker o SSH, trasferire insieme il manifest dello snapshot e
la directory `description-inputs`. Impostare `input` sul percorso dello
snapshot e `inputMode` su `curated` o `equivalent` nel file di configurazione.
Il launcher si aspetta il derivato nella sottodirectory `description-inputs`.
Per una prova accoppiata, mettere un JSON con l’array degli ID in
`fixed-ids.json` in ciascuna directory di output. Il launcher usa concorrenza 1
in questo caso. La modalità predefinita resta `legacy` fino alla valutazione.

Con un servizio Ollama già avviato si può usare direttamente il worker:

```powershell
.\.venv\Scripts\python.exe -m src.semantic.descriptions --input $mentorSnapshot --prepared-input "$mentorSnapshot/description-inputs" --input-mode curated --output data/processed/description-pilot-curated --url http://127.0.0.1:11434 --fixed-selection pilot-ids.json --parallel 1
```


## README precedente della repository

# Source Discovery · Homework 5

Un sistema per trovare tabelle da cui arricchire i propri dati. L'Explorer usa MergeList ed Elasticsearch per cercare singole colonne oppure ordinare le tabelle candidate rispetto a una selezione di colonne del corpus Mentor Tables.

Consegna del 13 dicembre 2026, ore 18:00. [Requisiti e visione di prodotto](../PRD.md)

Per configurare l'ambiente, trasferire gli artefatti e aprire l'Explorer, segui [avvio e stato](../README.md).
