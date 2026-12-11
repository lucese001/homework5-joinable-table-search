# Ricerca iniziale: diagnosi e progetto

Stato: proposta, 11 dicembre 2026. Nessuna modifica a UI, motore lessicale,
mapping, indici o generazioni attive. Il raw sarà fornito dall'utente; il futuro
pacchetto comprende i cinque Parquet lessicali e il derivato delle descrizioni,
con manifest separato. Non è stato eseguito un benchmark di pertinenza.

## Quale ricerca stiamo riprogettando

La home cerca **tabelle da testo**. MergeList cerca **colonne da valori**.
Una ground truth su coppie di colonne valuta il secondo compito; non può
dimostrare la qualità della home. Le due campagne condividono snapshot e
provenienza, ma hanno query, unità di giudizio e metriche separate.

Nel checkout ci sono due implementazioni di home:

| Percorso verificato nel codice | Punti deboli | Effetto atteso, da misurare |
|---|---|---|
| `demo/explorer.py` → `TableCatalog.search_tables` in `src/tables/table_catalog.py` | Cerca l'intera stringa con `contains(lower(...))` in contesto, fonte o header; ordina per contesto/fonte e ID. Una query deve comparire contigua in almeno un campo. | «city population» non trova header separati «City» e «Population»; una corrispondenza debole può precedere una forte. Una scansione del catalogo per richiesta limita la scala. |
| `demo/lexical_explorer.py` → `Explorer.home` in `src/lexical/api.py`, percorso del launcher HTTP | Usa già `multi_match` con `title^3`, `headers^2`, `context`, `source` e ordinamento score/ID. `catalog_documents` in `src/lexical/indexes.py` scrive sempre `title=None`. Analyzer `standard`, header appiattiti e nessuna espansione per parafrasi. | Il boost del titolo è inerte. Token frequenti o URL possono dare risultati poco utili; non si conserva il ruolo della singola colonna nella selezione iniziale. |

Il default di `multi_match` è `best_fields`, con combinazione per campo:
richiedere semplicemente tutti i termini può perdere una query distribuita
su più campi. È un'ipotesi da confrontare sul pilot, non una diagnosi derivata
dai log. [Documentazione Elastic 8.19](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/query-dsl-multi-match-query.html)

In entrambi i percorsi manca una campagna congelata di richieste della home.
Non ci sono qui evidenze sufficienti per attribuire il problema a pesi,
analyzer o copertura dei metadati in proporzioni numeriche. Prima verifica:
annotare per ogni insuccesso se il documento manca, non entra nei candidati,
entra troppo in basso oppure ha un indizio testuale ambiguo.

## Architettura proposta

Introdurre in futuro un caso d'uso `InitialTableSearch.search(request)` con
adattatori di recupero intercambiabili. Confine previsto:

```text
richiesta testo + snapshot + limit + cursore
  → validazione e preparazione query
  → recupero candidati da uno o più adattatori
  → deduplicazione per table_id e fusione dei ranking
  → verifica esistenza nello stesso catalogo
  → metadati ed evidenze → risposta
```

Il DTO proposto contiene `table_id`, rango, evidenze per campo e colonna,
snapshot, configurazione, tempi per fase e stato completo/degradato.
Il cursore lega query, snapshot e configurazione e preserva score/ID in caso
di parità. L'API esistente resta il contratto di compatibilità per una futura
integrazione; questa proposta non richiede una nuova schermata.
Query vuota: scorciatoie deterministiche. Zero hit: esito completo vuoto.
Timeout, errore o snapshot incompatibile: errore esplicito, non lista vuota.

| Priorità | Soluzione proposta | Verifica che ne decide l'adozione |
|---|---|---|
| P0 | Congelare i due percorsi come baseline distinte e registrare candidati, campi effettivamente popolati e query fallite. | Identità degli artefatti, esistenza di tutti gli ID e ripetibilità dei ranghi. |
| P1 | Recupero a token su campi espliciti, combinazione tra header e contesto, bonus di frase; fonte URI in campo distinto. Confrontare OR, copertura minima dei termini e gestione delle query brevi. | Recall nel pool a profondità 50, nDCG@10 e P@10 su richieste annotate della home. Pesi, profondità e analyzer scelti solo sul pilot. |
| P1 | Documento di tabella con colonne identificate, contesto originale e articolo estratto dall'URI con regola versionata. Non inventare un titolo. Dati mancanti restano espliciti. | Copertura per campo e provenienza verificabile; casi di header generico e tabelle molto larghe. |
| P2 | Adattatore semantico su metadati e, separatamente, descrizioni validate; recupero anche con zero overlap di parole. | Ablazione metadati / descrizioni sulle stesse richieste, con copertura dei fallback e costo incrementale. |
| P2 | Fusione per rango (RRF) di liste deduplicate; nessuna somma diretta tra BM25 e cosine. Contributi del grafo solo come variante successiva. | Parametri e finestre congelati sul pilot; guadagno accoppiato di nDCG e pertinenti aggiunti rispetto alla baseline. |
| P3 | Cache per query/configurazione/snapshot; indice dedicato, recupero limitato e lookup metadati dopo la shortlist. | p50/p95 per fase, errori, RAM e disco; prove a cache dichiarata e carico concorrente controllato. |

La nuova normalizzazione testuale serve solo alla scoperta. I valori originali,
la normalizzazione del join e le posting complete di MergeList restano sotto
il contratto attuale. Le proposte P1 che richiedono cambi al motore lessicale
sono da assegnare al suo proprietario dopo l'accordo fra i fork.

## Dati e passaggio al nuovo backend

Usare `catalog.parquet` per fonti e contesto, `columns.parquet` per header e
ID, `cells.parquet` per esempi verificabili, `registry.parquet` per scarti e
`frequencies.parquet` per i costi della ricerca esatta. Il sesto file,
`description_inputs.parquet`, è un **input tipizzato**, non contiene embedding
né giudizi o necessariamente descrizioni generate. Non sostituisce le celle.
Le descrizioni generate e l'indice vettoriale saranno derivati successivi.

Ogni adattatore dichiara hash del manifest sorgente, generazione, schema e
configurazione. Vietare join fra ID appartenenti a snapshot incompatibili.
Costruire eventuali nuovi indici in generazioni separate, validarli e solo
successivamente concordarne l'attivazione. Nessuna ricostruzione automatica.

Prima dell'implementazione servono un pacchetto validato, il pilot della home
e un accordo sulle interfacce con i colleghi. Conservare query e risultati
originali; le varianti future non riscrivono la baseline.

## Campagna specifica della home

La campagna della home sarà distinta dalle 10 query pilot e 50 finali del join.
Separare pilot e finale per argomento/articolo. Coprire termini singoli, più attributi,
parafrasi, query italiane su corpus inglese, metadati scarsi, query ambigue
e nessuna tabella pertinente. Un giudice valuta la pertinenza della tabella
alla richiesta (0/1/2/incerto), senza vedere sistema, score o rango.
Il pool unisce i top-50 delle varianti e candidati di controllo separati.
Richiedere copertura del giudizio al 100% nei top-10 prima di confrontare
P@10, Success@10 e nDCG@10 sul pool; riportare anche MRR@10 e tasso zero hit.
La recall del pool non è recall del corpus. Misurare separatamente latenza
e tasso d'errore. Nessuna soglia di miglioramento è già dimostrata.

L'algoritmo RRF combina ranghi; la disponibilità dell'implementazione nativa
dipende dal deployment. Un adattatore applicativo evita questa dipendenza.
[RRF in Elastic](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/rrf.html)

Per il compito di join, usare invece il [protocollo AI](AI_EVALUATION.md).
