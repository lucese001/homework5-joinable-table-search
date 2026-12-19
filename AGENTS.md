# Guida alla repository · Source Discovery

## Regole di consultazione

Questo file stabilisce le regole del progetto. Per un task sulle milestone,
consulta [README](docs/README.md) e la parte pertinente della [roadmap](docs/ROADMAP.md),
che contiene anche il diagramma. Leggi il [disegno della valutazione](docs/EVALUATION_DESIGN.md)
quando il task riguarda metodo o contratti sperimentali; il [PRD](docs/PRD.md)
quando riguarda requisiti del prodotto.

Non esiste un obbligo generale di leggere documenti fuori da `docs/`.
Codice, test, configurazioni, piani in `analysis/` e altre fonti esterne a
`docs/` si consultano soltanto quando necessari al task specifico. Un link
o una citazione non rende il file una lettura obbligatoria.

`docs/archive/` conserva documentazione storica e di approfondimento:
architettura, validazione, fonti didattiche, matematica e report conclusi.
Non leggerla come prerequisito automatico; consulta soltanto i documenti
necessari alla richiesta corrente, per esempio l'allegato matematico per M8
o un report per verificare una misura precedente. Non rileggere fonti già
esaminate nella sessione se non sono cambiate e non servono nuovi dettagli.

## Dove fare le modifiche

Controlla `git status` prima di intervenire e preserva il lavoro locale. Tieni la presentazione in `demo/`, la logica riutilizzabile in `src/`, i comandi operativi in `scripts/`, le analisi in `analysis/` e le prove in `tests/` o `experiments/`. La UI chiama i casi d'uso attraverso interfacce esplicite. Tieni l'accesso a Parquet, Elasticsearch e modelli negli adattatori che implementano quei contratti.

## Contratti da preservare

- **Dati.** Elabora il raw in streaming e scrivi in batch con schemi espliciti. Conserva testo, coordinate, flag header e provenienza. Registra gli scarti con un motivo verificabile.
- **Ricerca esatta.** MergeList conta le appartenenze dei distinti normalizzati su posting complete. `k` limita il risultato, non le letture. Mantieni l'ordinamento deterministico e usa Brute Force come oracolo indipendente. Punteggi semantici e grafo appartengono ai flussi di scoperta.
- **Anteprima.** Usa le chiavi confermate e lo stesso snapshot della selezione. Distingui conteggi completi, stime e osservazioni sul campione. Una chiave composta abbina tutte le componenti sulla stessa coppia di righe.
- **Artefatti.** Mantieni separati fixture, campioni e full. Verifica manifest e identità dell'indice prima di combinare dati. Per una rigenerazione concorda scope e risorse, produci una generazione separata e validala prima di attivarla. Conserva raw, manifest, giudizi e risultati originali. Tieni segreti e dati privati fuori da Git.

## Come verificare

Parti da fixture con attesi indipendenti. Passa al campione riproducibile e poi al full quando le verifiche precedenti sono concluse. Per modifiche alla ricerca confronta i risultati ordinati con Brute Force. Esegui separatamente prove offline, integrazioni Elasticsearch e valutazioni umane. Usa la [guida operativa](docs/README.md#verifiche) per il comando corrente.

Aggiorna il documento pertinente quando cambiano requisiti, contratti o procedure. Riporta cosa è stato verificato, con quali dati e con quali limiti. Concorda le modifiche al metodo prima di confrontare nuovi risultati con la baseline.

Per la nuova campagna aggiorna `docs/ROADMAP.md` nello stesso commit di ogni obiettivo concluso, con evidenze, limiti e prossimo passo; esegui il push del branch di progetto solo alla conclusione di una milestone, dopo le verifiche pertinenti, mai per preparazioni o sottotask. Durante il setup non fare pull né merge: la sincronizzazione e l'integrazione successive vanno concordate. Le query finali sono scelte manualmente dal gruppo; soltanto su richiesta esplicita si preparano liste di proposte dal corpus, senza accettarle o congelarle automaticamente.
