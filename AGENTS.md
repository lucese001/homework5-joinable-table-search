# Guida alla repository · stato corrente

Inizia da [docs/README.md](docs/README.md), [architettura](docs/ARCHITECTURE.md),
[analisi](docs/DATA_ANALYSIS.md), [metriche](docs/AI_EVALUATION.md) e
[verifiche](docs/VALIDATION.md). Nessuna roadmap attiva.

Controlla `git status` e preserva il lavoro locale. Presentazione in `demo/`,
logica riutilizzabile in `src/`, comandi in `scripts/`, analisi in `analysis/`,
prove in `tests/` ed `experiments/`. Non introdurre modifiche estranee a UI o
motore durante il prossimo lavoro sulle metriche, per consentire il merge dei fork.

Unico dataset reale: `data/processed/lexical/analisi-full-02/`, sei Parquet
compreso il derivato con manifest separato. Mantieni raw, manifest, giudizi
originali e ultimi risultati. Elabora in streaming con schemi espliciti;
conserva testo, coordinate, header, provenienza e motivi degli scarti.

Unico ranking: overlap decrescente, poi somma `log(N/df)` dei distinti condivisi,
con frequenze dello stesso snapshot. ID solo se entrambi i punteggi sono pari.
Frequenze mancanti sono errore: nessun fallback al vecchio ranking. Posting
complete anche con `k` piccolo. Brute Force è un oracolo tecnico, non semantico.

Prima di combinare dati verifica manifest, hash e identità fisica degli indici.
Anteprime e selezione usano lo stesso snapshot; distingui conteggi, stime e campioni.
Per una rigenerazione concorda scope e risorse, produci una generazione separata
e validala prima di attivarla. Tieni segreti e dati privati fuori da Git.

Parti da fixture indipendenti, poi integrazioni isolate. Esegui separatamente
verifiche offline, Elasticsearch e giudizi AI. Aggiorna la documentazione
pertinente quando cambiano contratti o procedure; concorda modifiche al metodo
prima di confrontare nuovi risultati. Non recuperare gli scarti della quarantena
come input corrente.
