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
| 2 · Analisi | Full e deepening rigenerati: 20 grafici, aggregati e indici verificati. | Completata per il perimetro richiesto. |
| 3 · Backend iniziale | Diagnosi dei due percorsi, contratto proposto e confronti di adozione. | Completata come progetto; nessuna campagna home prevista. |
| 4 · Query e schede | Screening originario archiviato. Correnti 8 pilot/50 finali, top-10; revisione senza sostituzioni automatiche. | Due nuove query da scegliere con almeno 7 record validi e meno del 50% di distinti numerici. |
| 5 · Valutazione | Protocollo semantico v2, top-10, mini test sintetico e 30 giudizi reali; strumenti e misure separate. | 50 giudizi pilot e 500 finali, seconda lettura cieca e report di efficacia finale. |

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
| Latenza top-10 | Report v2 della milestone 5 | Richieste seriali, cache non controllata; utilità operativa del join fuori da questa valutazione. |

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

## 3. Query congelate e consegna

La campagna v1 della milestone 4 resta immutata. Per i nuovi giudizi usare
soltanto il **protocollo semantico v2, top-10**. I vecchi ZIP top-20 hanno una
rubrica diversa e non vanno inviati al giudice.

```powershell
$mentorSnapshot = 'data/processed/lexical/analisi-full-02'
$mentorV2 = 'results/benchmarks/raw/ai-chat/v2-20261213-r02'
$mentorEvaluation = "$mentorV2/evaluation"
$mentorPilotResponses = "$mentorV2/responses-pilot"
```

La valutazione v2 è già preparata. In `$mentorV2/handoff/`:

- `pilot-remaining-packets.zip`: 50 coppie ancora da giudicare; i 30
  giudizi mini sono già copiati in `responses-pilot/`, senza modificarli.
- `audit-mini-packets.zip`: 11 coppie da rileggere in un'altra chat cieca.
- `final-packets.zip`: 500 coppie, dopo il pilot.
- `response-template.json`, istruzioni e manifest con hash.

Una scheda alla volta, un JSON originale per risposta. Non inviare ranking,
report o giudizi già assegnati. Registrare sessioni diverse per le riletture.
Non copiare template vuoti nelle directory delle risposte.

La revisione corrente conserva tre query giudicate e due posti da completare.
Per le nuove selezioni la CLI `experiments.ai_campaign prepare` applica per default
la policy documentata: almeno 7 record validi e meno del 50% di distinti numerici.
Non rigenerare il benchmark dagli archivi precedenti: le query esistenti mantenute,
compresa Party, restano congelate; le nuove sorgenti devono rispettare la policy.

## 4. Importare e rileggere i giudizi

Aggiungere soltanto i 50 nuovi giudizi pilot a `responses-pilot/`, che contiene
già i JSON dei 30 giudizi mantenuti del mini test. Quindi usare output nuovi:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2 score $mentorEvaluation $mentorPilotResponses --split pilot --output "$mentorV2/pilot-score-r02"
.\.venv\Scripts\python.exe -m experiments.ai_v2 audit $mentorEvaluation $mentorPilotResponses --split pilot --output "$mentorV2/audit-pilot"
```

L'audit pilot completo si può generare solo dopo tutti gli 80 giudizi primari attualmente selezionati.
Le 11 risposte alla rilettura mini sono riutilizzabili nell'audit pilot se i
pair_id restano fra quelli assegnati: conservare i JSON originali e completare
le coppie ulteriori, evitando duplicati. Inviare solo le nuove schede ancora
senza seconda lettura, senza giudizi precedenti.

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2 score $mentorEvaluation $mentorPilotResponses --split pilot --audit "$mentorV2/audit-pilot" --audit-responses "$mentorV2/responses-audit-pilot" --output "$mentorV2/pilot-reviewed"
```

Per il finale usare `--split final` e `responses-final/`. `--adjudications`
accetta solo decisioni sui disaccordi, preservando entrambe le letture.
La v2 rifiuta JSON v1 e conversioni automatiche di etichette. Gli assenti
sono distinti dai non determinabili; un report incompleto resta provvisorio.

Dopo aver prodotto gli score pilot e finali con le rispettive riletture,
pubblicare il report di efficacia completo con output nuovo:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2_report effectiveness $mentorEvaluation --pilot-score "$mentorV2/pilot-reviewed" --final-score "$mentorV2/final-reviewed" --output results/evaluations/semantic-v2-reviewed
```

Il report può essere generato anche da score parziali, ma rimane esplicitamente
provvisorio. Pubblica metriche per query e strato, intervalli bootstrap finali,
matrici di accordo e riferimenti ai giudizi originali, senza richiedere nuove inferenze.

## 5. Due mini test e misura separata

Già eseguiti: [sintetico](../results/evaluations/semantic-v2-20261213-r02/synthetic.md)
e [reale](../results/evaluations/semantic-v2-20261213-r02/mini-real.md).
Per riprodurre il sintetico, congelare prima tutti i giudizi e usare output nuovi:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2_synthetic freeze --output results/benchmarks/raw/ai-chat/v2-reproduction/synthetic-gold
.\.venv\Scripts\python.exe -m experiments.ai_v2_synthetic run --gold results/benchmarks/raw/ai-chat/v2-reproduction/synthetic-gold --output results/benchmarks/raw/ai-chat/v2-reproduction/synthetic-report
```

I 30 giudizi reali mantenuti sono risposte originali dell'assistente: per riprodurre il
calcolo si importano quei JSON; una nuova inferenza non è necessariamente identica.

La [vista delle colonne e dei giudizi](../results/benchmarks/raw/ai-chat/v2-20261213-r02/presentation-mini/index.html)
affianca ogni query ai dieci risultati ordinati. Mostra header, gli stessi record
delle schede e motivazioni originali, comprese quelle dei rifiuti e dei casi non
determinabili. Nessuna nuova valutazione. Per rigenerarla usare un output nuovo:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2_columns $mentorEvaluation "$mentorV2/mini-score" --output "$mentorV2/presentation-mini-r02"
```

Aprire `index.html` nel browser. Il file è autonomo e funziona senza server;
record e giudizi rimangono nel percorso locale ignorato da Git. I report precedenti
e i relativi manifest restano immutati.

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2 measure $mentorEvaluation --snapshot $mentorSnapshot --split pilot --url http://127.0.0.1:9220 --output "$mentorV2/efficiency-pilot-r02"
.\.venv\Scripts\python.exe -m experiments.ai_v2 measure $mentorEvaluation --snapshot $mentorSnapshot --split final --url http://127.0.0.1:9220 --output "$mentorV2/efficiency-final-r02"
```

La revisione riusa le misure già raccolte limitandole alle 58 query mantenute:
40 ripetizioni pilot e 1.000 finali, 58 warm-up esclusi, nessuna nuova ricerca.
Per future misure: un warm-up escluso, cinque ripetizioni pilot e venti finali; richieste top-10,
posting complete, configurazione e indice congelati. Nessuna scansione Brute
Force del corpus full. p50 mediana; p95 nearest rank. Cache non controllata,
seriale, nessuna prova di carico concorrente. Gli errori e i denominatori
sono conservati; gli snapshot risorse non misurano il picco del container ES.

[Report e figure](../results/evaluations/semantic-v2-20261213-r02/README.md).
Per rigenerare il report con gli stessi input, scegliere un output nuovo:

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_v2_report build --evaluation $mentorEvaluation --synthetic-gold "$mentorV2/synthetic-gold" --synthetic-report "$mentorV2/synthetic-report" --mini-score "$mentorV2/mini-score" --timing-pilot "$mentorV2/efficiency-pilot" --timing-final "$mentorV2/efficiency-final" --output results/evaluations/semantic-v2-reproduction
```

Gli strumenti rifiutano sovrascritture e output sugli input. Dati, schede,
risposte e misure dettagliate restano locali in `results/benchmarks/raw/`,
ignorato da Git. Nessuna recall, F1 o nDCG reale; effetto del join fuori perimetro.

## Verifiche

I test v2 mirati si eseguono anche nello ZIP senza `.git`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_ai_v2.py -v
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
