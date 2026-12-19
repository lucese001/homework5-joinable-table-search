# Le cinque query di test approvate

Decisione del gruppo del 19 dicembre 2026. Registro della campagna iniziale a cinque query, conservato per provenienza.
L’estensione approvata a venti è in [TEST_QUERIES_20_20261219.csv](TEST_QUERIES_20_20261219.csv); nessuna selezione automatica.

[Registro CSV con ID e hash dei valori](TEST_QUERIES_20261219.csv). Snapshot `mentor-full-02`.

| ID | Tabella e colonna | Righe dati | Distinti | Hit lessicali completi |
|---|---|---:|---:|---:|
| T01 | UEFA Champions League - Player | 11 | 11 | 191 |
| T02 | Seven Ages of Rock - Artist | 179 | 65 | 4741 |
| T03 | European Athletics U23 Championships · City | 4 | 4 | 471 |
| T04 | List of commonly available chemicals · Chemical name | 34 | 34 | 26 |
| T05 | ASEAN School Games · IOC-Code | 10 | 10 | 184 |

## Identificativi

- **T01**: `mentor:5a708b2cc868a712fd72b2de:0`; tabella `5a708b2cc868a712fd72b2de`.
- **T02**: `mentor:5a70a8c7c868a712fd7593b0:0`; tabella `5a70a8c7c868a712fd7593b0`.
- **T03**: `mentor:5a70980bc868a712fd73f858:1`; tabella `5a70980bc868a712fd73f858`.
- **T04**: `mentor:5a70a2c4c868a712fd75082f:0`; tabella `5a70a2c4c868a712fd75082f`.
- **T05**: `mentor:5a70ca36c868a712fd787141:1`; tabella `5a70ca36c868a712fd787141`.

## Contratto della campagna

- Cinque pool da 400 coppie: **2.000 coppie di test**.
- Le stesse cinque sorgenti sono usate per **50 coppie di sviluppo** (10 per query) esterne ai pool di test, come autorizzato dal gruppo.
- Le 179 entry Artist sono righe compilate; gli artisti distinti normalizzati sono 65.
- Tutte hanno top-10 lessicale e semantica; semantico/ibrido restituiscono 500 risultati entro la finestra dichiarata, non un totale completo di rilevanza.
- La scelta manuale sostituisce le vecchie quote di venti test e due numeriche. Queste cinque non includono casi numerici e non rappresentano il corpus.
- Ranking, pool e input sono identificati dalla generazione M4. Le vecchie liste candidate sono state rimosse da analysis e conservate soltanto nello storico locale di provenienza.
- La presenza delle query nel registro non costituisce un giudizio di rilevanza dei risultati. Nessuna etichetta è stata usata per sceglierle.
