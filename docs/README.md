# Avvio e stato corrente

La repository mantiene un solo dataset reale, `analisi-full-02`, il motore
lessicale con spareggio informativo e la valutazione corrente. Nessuna roadmap.

Nuovi esperimenti del 13 dicembre: [sintetico bilanciato](../results/benchmarks/synthetic-rich-20261213-r02/scores/report.md)
e [due ablation lessicali](../results/benchmarks/lexical-ablation-20261213/scores-paired/report.md).
La [diagnostica operativa](../results/benchmarks/lexical-ablation-20261213/operational/summary.json)
separa copertura e moltiplicazione delle righe dalla rilevanza semantica.
[PowerPoint dei risultati, 12 slide](../results/presentations/dataset-evaluation-20261213/dataset-evaluation.pptx)
con [note e fonti](../results/presentations/dataset-evaluation-20261213/speaker-notes.md).

- [Analisi del dataset: 20 grafici e aggregati](../results/analysis/analisi-full-02-20261211-r03/index.html).
- [Metriche e colonne delle 35 query](../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/presentation/index.html#metriche).
- [Metriche JSON](../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/scores/metrics.json).
- [Protocollo di valutazione](AI_EVALUATION.md), [analisi](DATA_ANALYSIS.md),
  [architettura](ARCHITECTURE.md), [verifiche](VALIDATION.md).

## Ambiente e avvio

Python 3.12. Dalla root in PowerShell:

```powershell
.\scripts\Setup-Repo.ps1
.\scripts\data\Start-LexicalExplorer.ps1 -UseRunningElastic -OpenBrowser
```

Il launcher usa `analisi-full-02`, Elasticsearch `http://127.0.0.1:9220`,
API sulla porta 8511 ed Explorer su [localhost:8503](http://127.0.0.1:8503).
Senza `-UseRunningElastic` avvia il servizio Compose. Non rigenera dati o indici.
Per un altro ambiente Python passare `-Python <percorso-python.exe>` oppure
impostare `MENTOR_PYTHON`. I report HTML si aprono direttamente, senza server.
Log: `data/processed/lexical/logs/`.

## Artefatti conservati

- Ultimo campione reale: [10 colonne casuali e relativi candidati](../results/benchmarks/random-queries-20261213/scores/report.md)
  e [metriche](../results/benchmarks/random-queries-20261213/scores/metrics.json).
- Ultima ablation reale: [sorgente incompleta, report](../results/benchmarks/incomplete-source-20261213/scores/report.md)
  e [metriche](../results/benchmarks/incomplete-source-20261213/scores/metrics.json).

- Raw originale `data/raw/tables.json`, utile per provenienza e ricostruzione.
- `data/processed/lexical/analisi-full-02/`: cinque Parquet, lookup SQLite,
  manifest e identità dei due indici. Il sesto Parquet è in `description-inputs/`
  con manifest separato.
- `results/analysis/analisi-full-02-20261211-r03/`: unica analisi pubblicata.
- `results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/`: query, evidenze,
  risposte originali, giudizi, metriche, audit pendente e presentazione.

## Verifiche offline

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration" --tb=short
```

Le fixture minime sono in `tests/fixtures/`; i test generano gli altri dati
temporaneamente. Le integrazioni Elasticsearch sono separate.

Gli scarti della pulizia sono fuori dal checkout in
`C:\development\universita\data_engineering\homework5-cleanup-quarantine-20261213`:
la cancellazione in blocco è stata rifiutata dalla policy dello strumento,
quindi sono stati spostati in modo reversibile. Non sono input correnti.
