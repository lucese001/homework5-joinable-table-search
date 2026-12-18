# Guida alla repository · Source Discovery

## Dove iniziare

- [Avvio e stato](docs/README.md): ambiente Python 3.12, artefatti, Explorer e verifica offline.
- [Roadmap](docs/ROADMAP.md): obiettivi misurabili, stato della nuova valutazione e checkpoint Git. Seguire il [diagramma](docs/EVALUATION_FLOW.md) e i contratti aggiornati prima dell'implementazione.
- [PRD](docs/PRD.md) e [architettura](docs/ARCHITECTURE.md): requisiti, contratti e confine tra il codice disponibile e il sistema obiettivo.
- [Validazione](docs/VALIDATION.md) e [analisi del corpus](docs/DATA_ANALYSIS.md): fixture, campioni con seed, metriche ed evidenze.
- [Fonti didattiche](docs/SOURCE_DISCOVERY.md): collegamento fra funzionalità e consegna accademica.

## Dove fare le modifiche

Controlla `git status` prima di intervenire e preserva il lavoro locale. Tieni la presentazione in `demo/`, la logica riutilizzabile in `src/`, i comandi operativi in `scripts/`, le analisi in `analysis/` e le prove in `tests/` o `experiments/`. La UI chiama i casi d'uso attraverso interfacce esplicite. Tieni l'accesso a Parquet, Elasticsearch e modelli negli adattatori che implementano quei contratti.

## Contratti da preservare

- **Dati.** Elabora il raw in streaming e scrivi in batch con schemi espliciti. Conserva testo, coordinate, flag header e provenienza. Registra gli scarti con un motivo verificabile.
- **Ricerca esatta.** MergeList conta le appartenenze dei distinti normalizzati su posting complete. `k` limita il risultato, non le letture. Mantieni l'ordinamento deterministico e usa Brute Force come oracolo indipendente. Punteggi semantici e grafo appartengono ai flussi di scoperta.
- **Anteprima.** Usa le chiavi confermate e lo stesso snapshot della selezione. Distingui conteggi completi, stime e osservazioni sul campione. Una chiave composta abbina tutte le componenti sulla stessa coppia di righe.
- **Artefatti.** Mantieni separati fixture, campioni e full. Verifica manifest e identità dell'indice prima di combinare dati. Per una rigenerazione concorda scope e risorse, produci una generazione separata e validala prima di attivarla. Conserva raw, manifest, giudizi e risultati originali. Tieni segreti e dati privati fuori da Git.

## Come verificare

Parti da fixture con attesi indipendenti. Passa al campione riproducibile e poi al full quando le verifiche precedenti sono concluse. Per modifiche alla ricerca confronta i risultati ordinati con Brute Force. Esegui separatamente prove offline, integrazioni Elasticsearch e valutazioni umane. Usa la [guida operativa](docs/README.md#4-verifiche-offline) per il comando corrente.

Aggiorna il documento pertinente quando cambiano requisiti, contratti o procedure. Riporta cosa è stato verificato, con quali dati e con quali limiti. Concorda le modifiche al metodo prima di confrontare nuovi risultati con la baseline.

Per la nuova campagna aggiorna `docs/ROADMAP.md` nello stesso commit di ogni obiettivo concluso, con evidenze, limiti e prossimo passo; esegui il push del branch di progetto dopo le verifiche pertinenti. Durante il setup non fare pull né merge: la sincronizzazione e l'integrazione successive vanno concordate. Le query sono scelte manualmente dal gruppo, non generate o selezionate automaticamente.
