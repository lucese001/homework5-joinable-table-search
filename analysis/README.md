# Analisi del dataset corrente

Entrypoint unico: `python -m analysis.statistics.full_snapshot`.
Usa soltanto Parquet e indici verificati dello stesso snapshot.
[Risultati correnti](../results/analysis/analisi-full-02-20261211-r03/index.html)
· [procedura](../docs/DATA_ANALYSIS.md).

`deep_analysis.py`, `generate_statistics.py` e `render_overview.py` contengono
helper riutilizzati dall'entrypoint full, non campagne alternative.
