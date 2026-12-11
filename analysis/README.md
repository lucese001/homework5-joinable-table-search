# Esplorazione e diagnosi

- `notebooks/`: esplorazione interattiva e lettura delle statistiche esistenti.
- `statistics/full_snapshot.py`: rigenerazione completa di statistiche full e deepening da un solo snapshot Parquet e dai suoi indici Elasticsearch verificati.
- Gli altri moduli in `statistics/` forniscono aggregazioni e rendering; i comandi storici non sono input della campagna corrente.
- `diagnostics/`: controlli live e pilot di lookup/prestazioni; non sono l'app né la campagna scientifica M5.

I comandi operativi sono in `scripts/`, la valutazione in `experiments/`.
[Galleria corrente: 20 grafici e aggregati](../results/analysis/analisi-full-02-20261211-r03/index.html).

```powershell
.\.venv\Scripts\python.exe -m analysis.statistics.full_snapshot data/processed/lexical/analisi-full-02 --url http://127.0.0.1:9220 --output results/analysis/<NUOVA_CARTELLA>
```

Il comando verifica hash e UUID, ricalcola tutte le distribuzioni e pubblica
PNG/SVG, aggregati, galleria e manifest in un'unica cartella. DuckDB usa 512 MB;
coordinate e costi sono controllati su partizioni complete. Nessun input da
precedenti Parquet o report. Non modifica UI, ricerca o attivazione.

Per i futuri probe di query usare `statistics.plot_ai_campaign` sui risultati
sperimentali congelati. [Input, matrice e comandi](../docs/ANALYSIS_EVALUATION.md).
