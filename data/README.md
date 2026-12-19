# Dove sono i dati

**Per aprire l'Explorer trasferire tutto `processed/v2/v1/full/`: `full_tables.parquet`, `catalog.parquet`, `manifest.json`, `validation.json`. I soli `columns.parquet` e `tables.parquet` M2 non bastano.** Per cercare candidati servono anche frequenze e indice full: [lista e avvio](../docs/README.md).

| Cartella | Cosa contiene | Quando serve |
|---|---|---|
| `raw/` | JSON Mentor originali, immutabili | Provenienza e audit; l'app non li carica |
| `processed/m2/v1/full/` | Colonne normalizzate e metadati V1 | Indicizzazione e riferimento scientifico |
| `processed/v2/v1/full/` | Tabelle complete e catalogo Parquet | Visualizzazione nell'Explorer attuale |
| `synthetic/` | Piccole fixture versionate | Test ripetibili senza corpus o Elasticsearch |
| `processed/archive/` | Output di sviluppo superati, separati da quelli correnti | Solo ricostruzione storica, mai caricati dall'app |

I file grandi sono locali e non arrivano con `git clone`. **Non spostare o rigenerare gli artefatti per avviare l'app**: i manifest mantengono percorsi, hash e provenienza. La struttura dei dati rimane stabile; viene riordinato il codice che li usa.

Le directory `sample`, `10k` e `fixture` sono scope di sviluppo. Non sono alternative automatiche al full. Il vecchio `full-interrupted` citato nei report storici non è presente al controllo corrente. La fixture iniziale è archiviata sotto `processed/archive/v2-fixture-initial/`. Inventario e disponibilità: [artefatti](../docs/archive/ARCHITECTURE.md). Non cancellare sorgenti o baseline scientifica come semplice pulizia della repo.
