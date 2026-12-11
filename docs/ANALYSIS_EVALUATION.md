# Analisi e campagna AI · guida operativa

Perimetro: analisi Tables, progetto della ricerca iniziale e valutazione
lessicale. UI e motore lessicale restano invariati. [Progetto backend](INITIAL_SEARCH_DESIGN.md)
· [Protocollo AI e formato dei giudizi](AI_EVALUATION.md).

## Priorità corrente: tutte le statistiche da zero

La nuova campagna ricalcola full e deepening insieme, compresi G01–G07, in
`results/analysis/analisi-full-02-20261211-r02/`. Usa esclusivamente i Parquet e i
due indici di `analisi-full-02`: nessun aggregato precedente viene riutilizzato.

```powershell
.\.venv\Scripts\python.exe -m analysis.statistics.full_snapshot data/processed/lexical/analisi-full-02 --url http://127.0.0.1:9220 --output results/analysis/analisi-full-02-20261211-r02
```

La cartella raccoglie aggregati JSON, PNG/SVG, galleria e manifest con hash e
UUID. Le sezioni incrementali e le figure storiche sotto restano un archivio
del lavoro precedente, non la procedura della campagna corrente.

## Stato e milestone

[Roadmap corrente](ROADMAP.md): raw e hash sono verificati e il branch dedicato
è collegato alla storia remota. I sei Parquet di `analisi-full-02` sono validati,
con manifest separato del derivato. Anche gli indici `exact` e `catalog` sono
verificati su Elasticsearch 8.19.0, porta `9220`, senza attivazione.
[Report indici](../results/validation/analysis-index-summary-20261211.json).
[Report full](../results/validation/analysis-full-summary-20261211.json).
La tabella distingue gli strumenti disponibili dalle evidenze ancora da produrre.

| Milestone | Disponibile | Evidenza ancora necessaria |
|---|---|---|
| 1 · Input | Raw e hash verificati; branch dedicato; sei Parquet validati su fixture, campione e full recuperato con audit esatto. | Completata; indici separati verificati, generazione non attivata. |
| 2 · Analisi | Comando incrementale, tre nuove figure dai report storici e pipeline delle figure mancanti. | Descrittive della nuova generazione, probe misurati e chiavi confermate. |
| 3 · Backend iniziale | Diagnosi dei due percorsi, contratto proposto e confronti di adozione. | Implementazione futura del proprietario del backend e campagna della home. |
| 4 · Query e schede | Screening completo, 10 pilot/50 finali, pacchetti ciechi e importazione verificata. | Ricerca sul corpus e congelamento; indice full compatibile ora disponibile. |
| 5 · Valutazione | Metriche, audit, misure e grafici; fixture offline. | Giudizi dell'altra chat, audit ed esecuzioni sul corpus. |

## Matrice requisito → evidenza

| Richiesta di DATA_ANALYSIS | Già coperta in overview | Aggiunta senza rigenerare overview |
|---|---|---|
| Righe e colonne | G01, G02 | D04: mappa congiunta; statistiche esatte con p90/p99; D11: densità e dimensioni osservate. |
| Dati mancanti e riconciliazioni | G03 aggrega nulli | D01 storico / D09 snapshot: passaggi separati per unità; D06: stati esclusivi; motivi di scarto negli aggregati. |
| Distinti e unicità | G04, G05 | D05: copertura × unicità; categorie vuote/costanti/ripetitive/quasi uniche. |
| Frequenze e costo logico | G06, G07 | D02: concentrazione dei top-20 storici; D07: curva completa dello snapshot; P02: contributi per probe. |
| Costo osservato | Non coperto | P01: posting lette × latenza, da run misurati. |
| Effetto del join | Non coperto | P03: copertura × moltiplicazione; P04: singola/composta, solo se confermate sulle stesse tabelle. |
| Provenienza | Non coperta | D08: contesto e gruppi articolo; D10: link risolti offline nel corpus. Utilità del grafo rinviata alla valutazione futura. |

Le [tre nuove figure storiche](../results/figures/deepening-reports/index.html)
usano esclusivamente `m2-full.json`: nessun raw, Parquet o indice viene
rivalidato. D02 non ricostruisce la coda assente. Hash e input sono nel manifest.
Non combinare misure storiche e nuova generazione senza verificarne provenienza,
normalizzazione e popolazione.

Lettura dei report storici: 114.007 colonne vuote su 2.469.387 (**4,62%**);
i primi 20 valori sommano 1.644.318 appartenenze su 25.174.440 (**6,53%**).
Il solo `Turnout` compare in 341.216 colonne, il **14,49%** delle non vuote:
il costo di una query dipende dai valori interrogati oltre che dalla lunghezza.
Gli header dopo la prima riga riguardano il **14,19%** delle tabelle, gli
header su più righe il **14,00%** e l'assenza di header il **6,98%**. Sono
fenomeni sovrapposti, non scarti. Questi dati motivano controlli per cella e
stratificazione dei probe; non misurano pertinenza o latenza del motore.

## 1. Generare e validare i sei Parquet

Usare l'ambiente Python 3.12. Prima della build serve un checkout Git valido:
il builder esistente registra la revisione. Il checkout corrente è stato
collegato alla storia remota preservando i file locali. Applicare la progressione fixture
→ campione → full di [VALIDATION](VALIDATION.md). Dopo quei controlli:

```powershell
git rev-parse --is-inside-work-tree
if ($LASTEXITCODE -ne 0) { throw 'Serve un checkout Git valido prima della build.' }
$mentorRawHash = (Get-Content results/statistics/discovery-full.json -Raw | ConvertFrom-Json).scan.source_sha256
.\.venv\Scripts\python.exe -m src.lexical --root data/processed/lexical build analisi-full-01 data/raw/tables.json --scope full --sha256 $mentorRawHash --audit --memory-limit 512MB --threads 2 --reserve-bytes 8589934592
$mentorSnapshot = 'data/processed/lexical/analisi-full-01'
.\.venv\Scripts\python.exe -m src.semantic.description_inputs $mentorSnapshot "$mentorSnapshot/description-inputs"
```

Il comando non indicizza né attiva. I primi cinque file sono registry, catalog,
columns, cells e frequencies; il sesto è nel derivato `description-inputs`,
con manifest proprio. Usare nomi nuovi per una nuova generazione. Se il raw
ha hash diverso, registrare la nuova provenienza senza aggirare il controllo.
Gli indici si preparano con il comando esistente `src.lexical index` sulla
generazione separata; non usare `activate` per queste analisi.

### Recupero dopo il limite di memoria

Il comando full con audit globale a 512 MB ha terminato con OutOfMemory durante
il confronto celle–distinti, dopo aver scritto la proiezione e compattato i dati.
`analisi-full-01` è conservata, senza manifest pubblicato e senza attivazione.
Non indicizzarla. Per questo run si recupera in `analisi-full-02`:

```powershell
.\.venv\Scripts\python.exe -m analysis.diagnostics.partitioned_generation data/raw/tables.json data/processed/lexical/analisi-full-01 --root data/processed/lexical --generation analisi-full-02 --sha256 $mentorRawHash --partitions 32
$mentorSnapshot = 'data/processed/lexical/analisi-full-02'
.\.venv\Scripts\python.exe -m src.semantic.description_inputs $mentorSnapshot "$mentorSnapshot/description-inputs"
```

Il recupero verifica SHA-256 e offset di **ogni riga** del raw contro il registro
temporaneo, usa il compattatore esistente e pubblica il nuovo manifest solo dopo
l'audit esatto di tutte le colonne. Un hash della tabella assegna ogni tabella
intera a una partizione; le collisioni combinano tabelle, senza frammentarne i
valori. Si verificano anche i conteggi delle copie partizionate. Budget invariato:
512 MB, due thread; cache di audit separata in `lexical/_analysis-audit/`.
Il manifest registra driver, partizioni e provenienza del recupero; il tempo
di recupero esclude la proiezione originale, la cui durata non viene inventata.
Non confrontare questi tempi come benchmark con la build globale precedente.

Solo dopo la validazione della generazione recuperata, quando servirà il
benchmark su Elasticsearch, il comando di indicizzazione sarà:

```powershell
.\.venv\Scripts\python.exe -m src.lexical --root data/processed/lexical --url http://127.0.0.1:9220 index analisi-full-02
```

## 2. Produrre le figure aggiuntive

```powershell
.\.venv\Scripts\python.exe -m analysis.statistics.deep_analysis snapshot $mentorSnapshot --descriptions "$mentorSnapshot/description-inputs" --output results/figures/deepening-analisi-full-02
```

DuckDB usa 512 MB e due thread. Gli output comprendono JSON, manifest, PNG,
SVG e galleria statica. Classi log2 `[2^b,2^(b+1))`; rapporti in classi di
ampiezza 0,1, ultima inclusiva di 1. Percentili con `quantile_cont` esatto.
Unicità = distinti / valori validi; copertura = valori validi / (righe fisiche
− posizioni header della colonna). Categorie esclusive, in ordine: vuote,
costanti, unicità ≥0,95, unicità ≤0,20, altre. Denominatori zero separati.

Negli stati fisici l'header ha precedenza sul testo e ogni coordinata conta
una volta. I link si risolvono su titoli DBpedia/Wikipedia normalizzati contro
gli articoli rappresentati nel catalogo; non si contatta Wikipedia. Occorrenze
di link e tabelle hanno denominatori distinti. Le proposte di screening negli
aggregati non sono ancora query ammissibili: serve il conteggio dei candidati.

## 3. Congelare la campagna lessicale

Usare l'Elasticsearch contenente l'indice della stessa generazione. Il comando
verifica UUID, mapping, provenienza e immutabilità. Lo screening legge posting
complete e può essere costoso; il limite iniziale esplicito è 600 fonti.

```powershell
$mentorCampaign = 'results/benchmarks/raw/ai-chat/campaign-01'
.\.venv\Scripts\python.exe -m experiments.ai_campaign prepare $mentorSnapshot --url http://127.0.0.1:9220 --screening-limit 600 --output $mentorCampaign
```

Inviare all'altra chat soltanto `packets/pilot-*.md` all'inizio. Salvare i JSON
di risposta in una directory distinta, un file per risposta; non duplicare
giudizi in file diversi. Dopo il pilot usare i pacchetti finali con la procedura
congelata. Le risposte finali non servono a scegliere la rubrica.

## 4. Importare e rileggere i giudizi

```powershell
$mentorResponses = 'results/benchmarks/raw/ai-chat/responses-pilot'
.\.venv\Scripts\python.exe -m experiments.ai_metrics score $mentorCampaign $mentorResponses --split pilot --output results/benchmarks/raw/ai-chat/score-pilot-provisional
.\.venv\Scripts\python.exe -m experiments.ai_metrics audit $mentorCampaign $mentorResponses --split pilot --output results/benchmarks/raw/ai-chat/audit-pilot
```

Inviare i pacchetti dell'audit a un'altra chat senza i giudizi precedenti. Poi:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_metrics score $mentorCampaign $mentorResponses --split pilot --audit results/benchmarks/raw/ai-chat/audit-pilot --audit-responses results/benchmarks/raw/ai-chat/responses-audit-pilot --output results/benchmarks/raw/ai-chat/score-pilot-reviewed
```

Usare directory nuove e `--split final` per le 50 finali. `--adjudications`
accetta decisioni sui soli disaccordi. Un import parziale produce ID pendenti
e limiti delle metriche senza dichiarare la campagna conclusa. L'audit richiede
prima tutti i giudizi primari della fase.

## 5. Misurare costo e join, poi produrre i grafici

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_campaign measure $mentorSnapshot --campaign $mentorCampaign --split pilot --url http://127.0.0.1:9220 --output results/benchmarks/raw/ai-chat/timing-pilot
.\.venv\Scripts\python.exe -m analysis.statistics.plot_ai_campaign $mentorCampaign --measurement results/benchmarks/raw/ai-chat/timing-pilot --output results/figures/ai-chat-timing-pilot
```

Default: un warm-up, 5 ripetizioni pilot e 20 finali. Si conservano errori e
contatori per ripetizione e si verifica l'oracolo fuori dal tempo di ricerca.
Non si dichiara cache fredda né una prova di carico concorrente.

Per il join preparare un JSON con `snapshot_sha256` uguale a quello registrato
nella campagna e `pairs`, array `[{"pair_id":"...","keys":[[0,0]]}]`.
Gli indici sono fisici. Per confrontare singola e composta inserire la stessa
coppia anche con `"keys":[[0,0],[1,1]]`, dopo aver confermato entrambe le chiavi:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_join $mentorSnapshot $mentorCampaign confirmed-keys.json --output results/benchmarks/raw/ai-chat/joins-01
.\.venv\Scripts\python.exe -m analysis.statistics.plot_ai_campaign $mentorCampaign --joins results/benchmarks/raw/ai-chat/joins-01 --output results/figures/ai-chat-joins-01
```

I comandi rifiutano di sovrascrivere output esistenti o scrivere sugli input.
Dati di campagna, schede e risposte rimangono nel percorso locale già escluso
da Git `results/benchmarks/raw/`.

## Verifiche

I nuovi test si eseguono anche nello ZIP senza `.git`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_ai_workflow.py -v
```

In un checkout Git completo eseguire anche i test offline ordinari della
[guida](README.md#4-verifiche-offline). Le integrazioni Elasticsearch restano
separate; i test offline non attestano disponibilità o latenza del full.

Verifica dell'11 dicembre 2026: **29 test mirati superati**, inclusa una campagna
fixture completa 10+50, il comando di analisi sui sei Parquet e i grafici dei
probe. Ambiente di prova temporaneo Python 3.12.10, DuckDB 1.5.6, PyArrow 23.0.1
e Matplotlib 3.11.2. La suite ordinaria si arresta nella fixture di provenienza
per assenza di `.git`. Confrontati anche 58 file originali di `src`, `demo` e
`overview`: nessuna modifica. [Verbale](../results/validation/analysis-ai-summary.json).
