# Architettura corrente

`demo/lexical_explorer.py` chiama `src/lexical/api.py`. L'adattatore
`src/lexical/indexes.py` verifica identità fisica e immutabilità dell'indice,
legge posting complete e risolve i digest contro il Parquet dello snapshot.
`src/lexical/store.py` gestisce catalogo, celle, lookup e anteprima del join.

Il motore unico è `src/search/mergelist.py`: normalizzazione trim case-sensitive,
overlap fra distinti, ordinamento per overlap decrescente e poi per
`sum(log(N/df))` dei distinti condivisi. `N` è il numero di colonne non vuote;
`df` viene dal Parquet `frequencies.parquet` dello stesso snapshot tramite
`src/search/frequencies.py`. L'ID risolve soltanto la parità su entrambi i
punteggi. Non esiste un percorso alternativo overlap→ID: frequenze mancanti
su una query non vuota causano errore. `k` limita i risultati, non le letture.

`src/search/brute_force.py` è l'oracolo tecnico indipendente su fixture;
non misura la rilevanza semantica. Lo spareggio informativo resta lessicale.

`src/lexical/generation.py` costruisce generazioni separate dal raw in streaming;
`src/lexical/__main__.py` offre build, indicizzazione e attivazione esplicite.
Le utilità condivise di scrittura, schema e riconciliazione sono in `src/data/`.
`src/semantic/description_inputs.py` e i relativi helper deterministici servono
solo a ricostruire il sesto Parquet; non costituiscono un motore semantico.

`analysis/statistics/full_snapshot.py` rigenera le analisi dai soli Parquet e
indici verificati. `experiments/ai_v2.py` importa e valuta giudizi a tre etichette;
`ai_v2_metrics.py` contiene le formule; `ai_v2_columns.py` pubblica l'HTML.
Il nome v2 indica il protocollo di giudizio, non un secondo motore di ricerca.

UI e contratti HTTP sono preservati. La prossima attività riguarda le metriche;
evitare modifiche estranee per facilitare il merge dei fork.
