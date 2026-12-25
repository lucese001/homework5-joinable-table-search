# Evidenze analitiche conservate · 21 dicembre 2026

Questi otto JSON provengono dalle lavorazioni della presentazione eliminate su richiesta del gruppo.
I file sono conservati byte per byte: `manifest.json` registra percorso originario e SHA-256.
Le statistiche non sono ricalcolate e i vecchi percorsi nei payload sono provenienza storica.

- `dataset-enrichment.json`: distribuzioni del corpus, frequenze, collegamenti e fonti.
- `dataset-facts.json`: conteggi e fasce di articoli, righe e colonne.
- `dataset-examples.json`, `column-cells.json`, `native-table-extract.json`: celle originali con coordinate.
- `llm-deltas.json`: estratti delle colonne e incrementi rispetto alle metriche umane/PPI.
- `evaluation-derived.json`: conteggi per query, provenienze del pool, precision ideale e metriche.
- `recall-maximum.json`: massimo stimato della Recall nel pool e relativi intervalli.

Fonti principali conservate in `results/analysis/analisi-full-02-20261211-r03/`
e `results/validation/evaluation-after-top10-census-20261221/`.
Le note metodologiche sono in [docs/archive/evaluation-notes-20261221](../../../docs/archive/evaluation-notes-20261221/README.md).
