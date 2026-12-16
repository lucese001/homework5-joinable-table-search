# Artefatti elaborati

**Pacchetto dell'app: `v2/v1/full/{full_tables.parquet,catalog.parquet,manifest.json,validation.json}`.** Un clone non lo include: ottenerlo dal gruppo, senza ricostruire o sostituirlo con M2. [Avvio Explorer](../../docs/README.md).

- `discovery/`: campioni/profili iniziali M1.
- `semantic/mentor-full-02/`: export Ollama della generazione una tantum sul server, associato allo snapshot lessicale omonimo. Git conserva `profiles.parquet` e `report.json` come risultati originali, utilizzabili direttamente senza rigenerare le descrizioni. [Verifica dell'export](../../analysis/MENTOR_DESCRIPTIONS_20261216.md).
- `m2/v1/`: baseline delle colonne, con scope sample/full. Usata dalla ricerca scientifica.
- `v2/v1/full/`: tabelle complete e catalogo correnti dell'Explorer.
- `v2/v1/10k/`: pilot reale conservato come evidenza.
- `v2/v1/fixture/` e `v2/fixture-reference/`: piccoli output sintetici di sviluppo.
- `archive/v2-fixture-initial/`: prima fixture, superata e fuori dai percorsi operativi.

Gli altri payload elencati sono locali e ignorati da Git. [Mappa dei dati](../README.md).
