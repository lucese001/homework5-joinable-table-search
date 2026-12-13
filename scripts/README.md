# Comandi correnti

- `Setup-Repo.ps1`: ambiente Python 3.12 e dipendenze.
- `data/Start-LexicalExplorer.ps1`: avvia API ed Explorer su `analisi-full-02`.
- `check.ps1`: verifiche offline e dipendenze.
- `setup_codex.sh`: ambiente isolato e verifiche su Linux.

Build e indicizzazione esplicite: `python -m src.lexical --help`.
Analisi: `python -m analysis.statistics.full_snapshot --help`.
Metriche: `python -m experiments.ai_v2 --help`.
