# Source Discovery · avvio e stato

L'Explorer apre il catalogo Mentor, costruisce query da celle o colonne e mostra i candidati con un'anteprima del join.

- [Prodotto](PRD.md)
- [Dalla lezione al sito](SOURCE_DISCOVERY.md)
- [Architettura](ARCHITECTURE.md)
- [Protocollo di validazione](VALIDATION.md)
- [Dentro il dataset · analisi e pagina interattiva](DATA_ANALYSIS.md)
- [Analisi full, deepening e campagna AI: stato e comandi](ANALYSIS_EVALUATION.md)
- [Roadmap e milestone](ROADMAP.md)

## Stato verificato

L’11 dicembre 2026 il raw `data/raw/tables.json` è stato verificato integralmente
con SHA-256 e offset di ogni riga. I sei Parquet di
`data/processed/lexical/analisi-full-02/` sono validati: 550.271 tabelle,
2.469.387 colonne, 43.452.478 celle. Il sesto file è nel derivato
`description-inputs/`, con manifest separato. Anche gli indici `exact` e `catalog`
sono generati e verificati su Elasticsearch 8.19.0, porta `9220`; la generazione
non è attivata. [Report indici](../results/validation/analysis-index-summary-20261211.json).
[Report full](../results/validation/analysis-full-summary-20261211.json).

Full e deepening sono stati rigenerati da zero dai nuovi Parquet e indici:
[20 grafici, aggregati e manifest nella cartella unica](../results/analysis/analisi-full-02-20261211-r03/index.html).
Le descrittive coprono tutto il corpus; i quattro probe di valori sono diagnostici.

Verifica corrente: **311 test offline superati**, più **1 integrazione lessicale
superata** su Elasticsearch (eseguita separatamente);
Python 3.12.10 nell’ambiente temporaneo `mentor-analysis-20261211`.
Milestone 4 completata: **10 query pilot, 50 finali e 1.200 coppie** congelate
sul full. [Schede per l’altra chat](AI_EVALUATION.md#campagna-full-congelata--12-dicembre-2026)
· [Report](../results/validation/ai-milestone4-summary-20261212.json).
Milestone 5: protocollo semantico v2, top-10; [due mini report e misure](../results/evaluations/semantic-v2-20261213/README.md).
[Visualizza colonne, top-10 e motivazioni](../results/benchmarks/raw/ai-chat/v2-20261213/presentation-mini/index.html)
nel report HTML locale del mini test.
Annotate 50 coppie reali; restano 50 giudizi pilot, 500 finali e le riletture cieche.
La precedente verifica
del 9 dicembre (248 test) resta nel [verbale storico](../results/validation/v2-only-summary.json).

## 1. Ambiente

### Task VS Code su Windows

Aprire la root in VS Code e scegliere **Terminale → Esegui attività** (`Tasks: Run Task`).

| Task | Cosa fa |
|---|---|
| **Mentor · Setup repository** | Crea o riusa `.venv` con Python 3.12, installa le dipendenze da `requirements.txt` ed esegue `pip check`. Richiede Python 3.12 con il launcher Windows `py` per creare l'ambiente. |
| **Mentor · Avvia progetto e apri Explorer** | Avvia Elasticsearch con Docker Compose, avvia o riusa API ed Explorer e apre `http://127.0.0.1:8503` quando risponde. |
| **Mentor · Genera artefatti full** | Usa la soglia configurata, assegna il prossimo nome progressivo e legge lo SHA-256 dall'inventario. Costruisce e verifica la generazione con le barre di avanzamento. |
| **Mentor · Attiva generazione verificata** | Seleziona il full numerato più recente con entrambi i manifest e verifica Parquet e indici prima di cambiare la generazione attiva. |
| **Mentor · Ferma container Elasticsearch** | Ferma il servizio Compose di questa repository e conserva il volume degli indici. |

Su un clone nuovo partire dal setup. Per avviare Elasticsearch occorre Docker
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

**Git contiene il codice, non il dataset né l'indice.** Chiedere al gruppo una copia degli artefatti già prodotti e conservare questi percorsi relativi alla root:

| Operazione | File necessari |
|---|---|
| Cercare nel catalogo, aprire tabelle, selezionare celle | Tutti e quattro i file di `data/processed/v2/v1/full/`: **`full_tables.parquet`**, **`catalog.parquet`**, **`manifest.json`**, **`validation.json`** |
| Cercare candidati tramite le colonne selezionate | Quanto sopra, più `results/statistics/m2/full/values.parquet`, `results/statistics/m2/full/summary.json`, il manifest versionato `results/benchmarks/mentor-m3-full-v1-index.json` e l'indice Elasticsearch full già costruito e compatibile |

Il full Parquet delle celle occupa **740.751.135 byte** (circa 706 MiB); il catalogo **50.781.875 byte** (circa 48 MiB). Sono artefatti Explorer distinti da M2. Copiare l'intero pacchetto validato, senza rinominare i file o mescolare run.

**`columns.parquet` e `tables.parquet` M2 da soli non bastano e non sono richiesti dall'app in esecuzione.** Servono a pipeline e verifiche scientifiche. Il raw JSON non serve a visualizzare le tabelle. Nessun download, builder, audit full o reindex è un passo di installazione.

Se manca il pacchetto full: fermarsi e procurarsi il pacchetto dal gruppo. Se manca l'indice: catalogo e visualizzazione rimangono utilizzabili, ricerca candidati indisponibile. Avviare un container vuoto non ripristina l'indice; richiedere un trasferimento/ripristino concordato, senza avviare automaticamente una nuova indicizzazione. Configurazioni in `config/v2.yaml` e `config/settings.yaml`; non aggirare verifiche UUID, provenienza e immutabilità.

## 3. Avviare l'unica interfaccia

```powershell
.\.venv\Scripts\python.exe -m streamlit run demo/explorer.py --server.port 8502
```

Aprire <http://127.0.0.1:8502>. Compare **Table Explorer**, con **Cerca tabelle**. Aprire una tabella, selezionare colonne/celle o **Seleziona tutta la tabella**, poi **Avvia ricerca**.


Codespaces/devcontainer usa Python 3.12 e avvia lo stesso Explorer sulla porta 8502. Il corpus e il servizio del PC non diventano disponibili nel cloud: occorre trasferirli/configurarli separatamente; senza artefatti compare un avviso. La configurazione non attesta un'installazione Linux riuscita.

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

## 7. Avviare la pipeline lessicale e l’Explorer via HTTP

Da PowerShell, una fixture locale prepara i Parquet, costruisce e verifica entrambi gli indici,
attiva la generazione e avvia API ed Explorer. Il launcher usa Elasticsearch 8.19 del Compose,
l’API sulla porta 8511 e l’Explorer sulla 8503.

```powershell
.\scripts\data\Start-LexicalExplorer.ps1 -Generation lessicale-fixture -Audit
.\scripts\data\Start-LexicalExplorer.ps1
```

Il secondo comando parte dalla generazione attiva. Per selezionare un diverso server locale
già in esecuzione specificare `-UseRunningElastic -ElasticPort <porta>`. I log di avvio sono
in `data/processed/lexical/logs/`. L’avvio storico sulla porta 8502 continua a servire
la baseline V2. La porta 8503 usa esclusivamente l’API.

Per produrre un campione uniforme riproducibile, usare il comando seguente passandogli l’hash
raw verificato nell’inventario. Sono previsti anche casi mirati tramite `--targets`, un JSON con
`line_number`, `reason` e, quando noto, `table_id` per ogni caso.

```powershell
.\.venv\Scripts\python.exe -m src.lexical sample data/raw/tables.json data/processed/lexical-sample --sha256 <RAW_SHA256>
.\scripts\data\Start-LexicalExplorer.ps1 -Generation lessicale-campione -Scope sample -Source data/processed/lexical-sample/sample.jsonl -Selection data/processed/lexical-sample/selection.json -RawSha256 <SAMPLE_SHA256> -Audit
```

La selezione produce `selection.json` con hash, righe e offset nel raw originale. Per
un archivio locale indicare `-Archive`, `-ArchiveSha256` e `-RawSha256`. L’hash
dell’archivio deve provenire dalla distribuzione concordata. Per il full, fissare prima
criteri di qualità e prestazioni sul campione e concordare lo spazio disponibile. Poi
usare la modalità full descritta qui sotto e verificare la soglia configurata.
Una build o un indice interrotto rimangono isolati.

### Generare gli artefatti lessicali full

Da PowerShell, nella root, eseguire il comando qui sotto.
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
modificare `reserve_bytes` in [config/lexical-full.json](../config/lexical-full.json).
Per una singola esecuzione aggiungere, per esempio, `-ReserveBytes 12884901888`
(12 GiB). La soglia è un controllo preliminare sul disco dei Parquet. Il fabbisogno
effettivo del full resta da misurare e va considerato anche lo spazio del volume Docker.

Il terminale mostra le barre per lettura raw in byte, generazione Parquet per
passaggi completati, caricamento e verifica dei documenti per entrambi gli
indici (`exact` e `catalog`). I passaggi Parquet possono avere durate diverse.
`-Audit` aggiunge il confronto completo tra celle persistite e valori normalizzati.
La build pubblica i manifest e gli artefatti in `data/processed/lexical/` sotto il nome
indicato nel terminale. La task di attivazione usa il full numerato più recente
con entrambi i manifest. Da PowerShell si può usare `--latest-full` oppure passare
il nome esplicito di una generazione.

```powershell
.\.venv\Scripts\python.exe -m src.lexical --url http://127.0.0.1:9220 activate --latest-full
```

Per ripristinare una generazione validata usare il comando seguente. Il backend rileva
il cambio e l’Explorer richiede di riconfermare le selezioni.

```powershell
.\.venv\Scripts\python.exe -m src.lexical rollback <GENERAZIONE>
```

In caso di Elasticsearch indisponibile, è possibile avviare API ed Explorer sui Parquet
già attivi con i comandi separati. La home propone scorciatoie e l’apertura delle tabelle
funziona dai Parquet. Le due ricerche indicizzate mostrano il relativo stato.

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.lexical.api:app --factory --host 127.0.0.1 --port 8511
```

```powershell
$env:MENTOR_EXPLORER_API = 'http://127.0.0.1:8511'
.\.venv\Scripts\python.exe -m streamlit run demo/explorer.py --server.address 127.0.0.1 --server.port 8503
```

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
