# Analisi e campagna AI · guida operativa

Perimetro: analisi Tables, progetto della ricerca iniziale e valutazione
lessicale. UI e motore lessicale restano invariati. [Progetto backend](INITIAL_SEARCH_DESIGN.md)
· [Protocollo AI e formato dei giudizi](AI_EVALUATION.md).

## Priorità corrente: tutte le statistiche da zero

La nuova campagna ha ricalcolato full e deepening insieme, compresi G01–G07, in
`results/analysis/analisi-full-02-20261211-r03/`. Usa esclusivamente i Parquet e i
due indici di `analisi-full-02`: nessun aggregato precedente viene riutilizzato.

```powershell
.\.venv\Scripts\python.exe -m analysis.statistics.full_snapshot data/processed/lexical/analisi-full-02 --url http://127.0.0.1:9220 --output results/analysis/analisi-full-02-20261211-r03
```

La cartella raccoglie 20 grafici PNG/SVG, aggregati JSON, galleria e manifest
con hash e UUID. [Apri i risultati](../results/analysis/analisi-full-02-20261211-r03/index.html).
Per ripetere il comando scegliere una cartella nuova.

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
| 2 · Analisi | Full e deepening rigenerati: 20 grafici, aggregati e indici verificati. | Campagna di latenza delle query e chiavi confermate per il join. |
| 3 · Backend iniziale | Diagnosi dei due percorsi, contratto proposto e confronti di adozione. | Implementazione futura del proprietario del backend e campagna della home. |
| 4 · Query e schede | Screening completo, 10 pilot/50 finali, pacchetti ciechi e importazione verificata. | Ricerca sul corpus e congelamento; indice full compatibile ora disponibile. |
| 5 · Valutazione | Metriche, audit, misure e grafici; fixture offline. | Giudizi dell'altra chat, audit ed esecuzioni sul corpus. |

## Matrice requisito → evidenza corrente

| Richiesta | Grafici nella cartella unica | Popolazione e limiti |
|---|---|---|
| Forma e dimensioni | G01, G02, D04, D11 | Tutte le tabelle accettate; coordinate complete. |
| Mancanti, header e riconciliazioni | G03, D01, D03, D06, D09 | Registro corrente, colonne e celle; nessuna rilettura raw. |
| Cardinalità e chiavi | G04, G05, D05 | Colonne full; vuote e rapporti indefiniti espliciti. |
| Frequenze e costo logico | G06, G07, D02, D07, D12 | Tutti i valori e tutte le appartenenze; suggerimenti non ancora eleggibili come query. |
| Indici | I01 e index_statistics.json | UUID, documenti, campi ignorati e store dei due indici correnti. |
| Provenienza | D08, D10 | Copertura, articoli e link del corpus corrente; risoluzione offline. |
| Posting osservate | index_statistics.json | Quattro valori diagnostici; letture complete, una passata, cache non controllata. |
| Latenza delle query e utilità del join | Da produrre dopo gli esperimenti | Servono query congelate e coppie confermate; nessuna stima sostitutiva. |

## Metodi e riconciliazioni

DuckDB usa 512 MB e due thread. Gli istogrammi conservano conteggi esatti:
classi log2 `[2^b,2^(b+1))`, rapporti in decimi e categoria separata per 1.
Percentili esatti `quantile_cont`, inclusi p90, p95 e p99.
Unicità = distinti / valori validi; copertura = valori validi / posizioni non header.
I denominatori nulli rimangono separati.

L'unicità delle coordinate è controllata su 32 partizioni complete per tabella.
I costi sono calcolati con partizioni complete prima per valore e poi per colonna;
numero delle appartenenze, vocabolario, colonne e somma dei costi `Σ df²` si
riconciliano. Nessun campionamento delle descrittive. I due tentativi incompleti
per memoria sono conservati come scratch; non sono input della pubblicazione.

La galleria legge soltanto gli aggregati della nuova analisi. I tempi delle
letture diagnostiche non sono benchmark della ricerca e non misurano ranking,
recall o pertinenza. I contatori esposti riguardano il trasporto effettivamente
misurato e le posting osservate.

## 3. Congelare la campagna lessicale

Usare l'Elasticsearch contenente l'indice della stessa generazione. Il comando
verifica UUID, mapping, provenienza e immutabilità. Lo screening legge posting
complete e può essere costoso; il limite iniziale esplicito è 600 fonti.

```powershell
$mentorCampaign = 'results/benchmarks/raw/ai-chat/campaign-01'
$mentorSnapshot = 'data/processed/lexical/analisi-full-02'
.\.venv\Scripts\python.exe -m experiments.ai_campaign prepare $mentorSnapshot --url http://127.0.0.1:9220 --screening-limit 600 --output $mentorCampaign
```

Inviare all'altra chat soltanto `packets/pilot-*.md` all'inizio. Salvare i JSON
di risposta in una directory distinta, un file per risposta; non duplicare
giudizi in file diversi. Dopo il pilot usare i pacchetti finali con la procedura
congelata. Le risposte finali non servono a scegliere la rubrica.

Per il full corrente usare i parametri e il checkpoint registrati in
[esecuzione milestone 4](AI_EVALUATION.md#esecuzione-milestone-4--12-dicembre-2026).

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
