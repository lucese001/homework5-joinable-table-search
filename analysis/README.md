# Esplorazione e diagnosi

- [TEST_QUERIES_20261219.md](TEST_QUERIES_20261219.md) e relativo CSV: unica lista corrente, le cinque query di test approvate dal gruppo. Le vecchie liste candidate sono state rimosse da questa cartella; la provenienza è conservata nello storico locale ignorato.
- M4 usa `python -m src.evaluation.build_pools --output <percorso-nuovo>`: ranking e pool su disco, senza rigenerare embedding o cluster. [Report conclusivo](../docs/archive/EVALUATION_M4_20261219.md).
- `notebooks/`: esplorazione interattiva e lettura delle statistiche esistenti.
- `statistics/`: generazione storica M2 e rendering dei grafici. `render_overview` legge **solo aggregati JSON esistenti**; `generate_statistics` è un'elaborazione diversa, da non rilanciare per vedere i grafici.
- `diagnostics/`: controlli live e pilot di lookup/prestazioni; non sono l'app né la campagna scientifica M5.
- `clustering_study.py`: studio M2a su campione, con piano congelato in [M2_PLAN_20261219.md](M2_PLAN_20261219.md), senza attivazione; `render_clustering_study.py` rigenera i grafici dai soli aggregati. Non avviare il full con questo comando.

I comandi operativi sono in `scripts/`, la valutazione in `experiments/`. Le prove concluse hanno già report: non rieseguirle per orientarsi. [Galleria spiegata](../results/figures/overview/index.html).
