# Fixture sintetiche

## Inventario attuale

`join_demo.jsonl` contiene tre tabelle sintetiche per la demo web e per la verifica dell'API locale. Da **City population** a
**City services**, `City` da sola produce 9 righe, con un caso senza match, due singoli e due
multipli. Con `City` e `Province` il risultato ha 6 righe, con tre casi senza match, uno
singolo e uno multiplo. Il record incompleto resta a sinistra. `Reference` nella tabella
**Survey reference** permette di mostrare una ricerca esatta valida senza candidati.

`v2_tables.jsonl` è la fixture dell'Explorer: tre tabelle accettate e una con coordinate duplicate da escludere secondo le regole del corpus. Copre celle disordinate, testo originale con spazi/newline, righe miste, header tardivi, testo assente/null/blank, colonna fisica completamente assente, contesto mancante, chiave euristica fuori intervallo e metadati/link duplicati. Gli attesi manuali sono in `tests/test_full_tables.py`; una fixture generata nel test copre 22 righe e 28.999 colonne senza densificare la griglia. Il riferimento M2 sintetico viene creato soltanto in cartelle temporanee, senza rigenerare gli artefatti M2 reali. Comandi e limiti nella [guida Explorer](../../docs/README.md).

`mentor_schema_cases.jsonl` contiene quattro tabelle costruite manualmente dopo l'ispezione M1 delle coordinate reali `row`/`column`. Sono dati sintetici, non estratti del corpus.

1. Due colonne con header non posizionali in `headersCleaned`, duplicati, valore multi-parola, `0`, `NA`, JSON null, campo testo assente, stringa vuota e coordinata mancante. Conteggi attesi: prima colonna 3 non nulli, 2 distinti, 1 nullo; seconda 1 non nullo, 1 distinto, 3 nulli; un header per colonna.
2. Colonna senza header con `-`, `null` letterale e stringa vuota: 2 distinti e 1 nullo.
3. Header alla prima e alla terza riga: l'unico valore di ricerca è `New York`.
4. Coordinate duplicate con valori in conflitto: diagnostica esplicita, senza scegliere arbitrariamente un valore.

I risultati sono verificati in `tests/test_discovery.py`, `tests/test_pipeline.py` e, attraverso Parquet e ricerca, `tests/test_m4_correctness.py`.

`m3_search_columns.json` contiene cinque colonne manuali per gli smoke M3: quattro non vuote, una vuota, 11 appartenenze valore-colonna. Non contiene osservazioni reali.

`m4_ground_truth.json` separa sei colonne sintetiche da 11 query con risultati e numero di posting attesi scritti a mano. Copre pareggi al confine k, esclusione della sola colonna sorgente o esplicita dell'intera tabella, matching multi-parola esatto, maiuscole, letterali `0`/`2026`/`NA`/`null`/`—`, header escluso, query vuota e assente. I risultati attesi non vengono generati da MergeList o Brute Force.

La fixture `m4_large_columns` in `tests/conftest.py` genera in modo deterministico 10.020 colonne sintetiche senza salvare un corpus voluminoso: tutte contengono `common`, le prime due anche `New York`, la prima un valore di 10.922 simboli euro (32.766 byte UTF-8). Le posting sono verificate sia offline sia su un nuovo indice Elasticsearch isolato. Dettagli e limiti in `docs/archive/ARCHITECTURE.md`.

## Corpus di riferimento da costruire

Il corpus di riferimento sarà un piccolo JSONL Mentor scritto a mano, accompagnato da un catalogo degli scenari e da attesi manuali separati. Assegnare ID stabili a tabelle e colonne e collegare ogni scenario alle righe che lo riproducono. Lo stesso corpus entra nella pipeline dal raw, passa per Parquet e indice e arriva alla ricerca e all'anteprima. Gli attesi dichiarano i punti osservabili e provengono dal ragionamento sui dati della fixture.

| Famiglia | Casi da preservare o introdurre | Attesi |
|---|---|---|
| Struttura raw | Da `v2_tables.jsonl` e `mentor_schema_cases.jsonl`: header tardivi, celle sparse o disordinate, testo assente, null, vuoti, letterali validi, coordinate duplicate. Aggiungere record con ID duplicato e record non leggibile. | Record accettati e scartati con motivi, coordinate conservate, colonne fisiche, distinti normalizzati e documenti dell'indice. |
| MergeList | Da `m3_search_columns.json` e `m4_ground_truth.json`: posting note, match esatto di stringhe multi parola, maiuscole, autoesclusione e pari merito al confine di k. Includere query vuota e query valida senza risultati. | Posting e frequenze attese, ranking completo per le query di riferimento, top-k e distinzione fra input invalido e zero candidati. |
| Semantica e grafo | Nomi di paesi contro codici, link risolvibile, link irrisolto e fonte collegata ma fuori tema. Usare profili e vettori controllati nelle prove offline. | Candidati recuperati senza overlap, relazione mostrata, priorità tra candidati ed evidenza distinta sull'uguaglianza dei valori. |
| Join composto | Omonimi con province diverse, componenti presenti su righe diverse, chiavi incomplete e duplicati su entrambi i lati. | Righe attese per chiave singola e composta, righe sorgente senza match e cardinalità risultante. |

I generatori di stress restano separati. Coprono posting oltre una pagina con `k=1`, griglie sparse molto larghe e moltiplicazione delle righe. Registrare versione, seed e parametri. I file precedenti possono essere sostituiti quando i test che li usano passano sui nuovi dati e la matrice dimostra la copertura trasferita. [Protocollo di validazione](../../docs/archive/VALIDATION.md)
