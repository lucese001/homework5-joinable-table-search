# Analisi del dataset corrente

Entrypoint unico: `python -m analysis.statistics.full_snapshot`.
Usa soltanto Parquet e indici verificati dello stesso snapshot.
[Risultati correnti](../results/analysis/analisi-full-02-20261211-r03/index.html)
· [procedura](../docs/DATA_ANALYSIS.md).

`deep_analysis.py`, `generate_statistics.py` e `render_overview.py` contengono
helper riutilizzati dall'entrypoint full, non campagne alternative.

## Presentazione dei risultati

[PowerPoint, 12 slide](../results/presentations/dataset-evaluation-20261213/dataset-evaluation.pptx)
· [note del relatore](../results/presentations/dataset-evaluation-20261213/speaker-notes.md).
Il testo è nativo e modificabile; i grafici sono disponibili anche come PNG/SVG.

`python -m pip install -r analysis/presentation-requirements.txt` installa la sola
dipendenza opzionale di authoring. Per rigenerare, scegliere una nuova cartella:

```powershell
python -m analysis.build_presentation --output results/presentations/nuova-presentazione
```

Il generatore verifica gli hash dei sei Parquet, degli output dell'analisi full
e dei bundle sperimentali prima di combinarli. Note, fatti numerici e manifest
accompagnano il file. L'audit indipendente dei giudizi resta pendente.
