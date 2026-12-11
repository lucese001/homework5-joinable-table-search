# Esplorazione e diagnosi

- `notebooks/`: esplorazione interattiva e lettura delle statistiche esistenti.
- `statistics/`: generazione storica M2 e rendering dei grafici. `render_overview` legge **solo aggregati JSON esistenti**; `generate_statistics` è un'elaborazione diversa, da non rilanciare per vedere i grafici.
- `diagnostics/`: controlli live e pilot di lookup/prestazioni; non sono l'app né la campagna scientifica M5.

I comandi operativi sono in `scripts/`, la valutazione in `experiments/`. Le prove concluse hanno già report: non rieseguirle per orientarsi. [Galleria spiegata](../results/figures/overview/index.html).

Per gli approfondimenti nuovi usare `statistics.deep_analysis`; per i probe
misurati `statistics.plot_ai_campaign`. [Input, matrice e comandi](../docs/ANALYSIS_EVALUATION.md).
Entrambi preservano `overview`; il primo legge report o un singolo snapshot
verificato, il secondo soltanto risultati sperimentali già congelati.
