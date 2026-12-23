# Colonne degli esempi e incrementi LLM

Revisione del 21 dicembre 2026 alla presentazione Google Slides
`1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8`.

- `eval_07`: tre colonne native, French sorgente comune, Constellation di
  Cosmic Call e Stargate (device), quattro celle per colonna. Righe di
  esempio indipendenti, non abbinate né presentate come traduzioni.
  Rank e giudizi dei due casi conservati.
- `eval_ndcg_llm_ground_truth` (slide 26 alla richiesta): dodici differenze
  LLM-only meno corrispondente punto umano/PPI, in punti percentuali,
  arrotondate a una cifra solo dopo la sottrazione. Valori verdi con `+`
  accanto a ogni punteggio. Nessun incremento relativo percentuale o test.

`verify_sources.py` legge le celle originali dal Parquet del medesimo
snapshot `mentor-full-02` e le metriche congelate del censimento top-10.
`source-data.json` conserva le coordinate e i valori verificati, con i
dodici delta non arrotondati. Per French si omette la cella dati
`constellation`, già esclusa dalla selezione di esempi nella slide precedente.
Le celle mostrate esistono tutte nella colonna originale: non vengono
generate traduzioni, nuovi giudizi o nuovi ranking.

Richieste applicate in `applied-requests.json`; readback in `raw-final.json`.
La prima richiesta è stata respinta senza effetti per un nome di campo
non valido nelle proprietà delle colonne, corretto prima del salvataggio.
Riparazioni visive: spazio per i valori numerici, colonne sopra i rank,
dimensione locale dell'intestazione Semantico a sinistra.
Rendering finale delle omissioni in `final-omissions.png`, della slide LLM
in `final-1.png`: ispezionati senza sovrapposizioni o cifre a capo.
Il controllo strutturale dopo la costruzione non riporta problemi.
Le modifiche concorrenti alle altre slide sono preservate.
