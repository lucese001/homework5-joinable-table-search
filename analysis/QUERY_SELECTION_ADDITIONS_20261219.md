# Nuove query indicate dal gruppo

Scelte manuali ricevute dopo la conclusione di M6, 19 dicembre 2026.
Snapshot locale `mentor-full-02`. Il gruppo ha confermato **15 query aggiuntive, per 20 totali**: le quattro
qui registrate rientrano nelle 15; **le altre 11 sono state approvate dal gruppo**.
Questo registro non modifica configurazione, ranking, pool, freeze o giudizi
della campagna M3–M6 conclusa. L’estensione sperimentale usa la configurazione separata `config/evaluation_twenty.json`,
conservando la campagna iniziale.
Lo screening descritto qui non chiamava modelli. La successiva estensione dei pool e Terra è registrata nella roadmap.

## Colonne individuate

| ID provvisorio | Tabella | Colonna | Righe dati della tabella | Distinti normalizzati | Stato |
|---|---|---|---:|---:|---|
| N01 | Naroa Agirre | Notes | 23 | 11 | Scelta del gruppo; ID risolto |
| N02 | North American Numbering Plan | Area codes | 25 | 25 | Scelta del gruppo; ID risolto |
| N03 | Period 5 element | Chemical element | 18 | 18 | Scelta del gruppo; ID risolto |
| N04 | Cahiers du cinéma | Director | 10 | 9 | Scelta del gruppo; ID risolto sull’intera sequenza |

Le righe dati escludono gli header; i distinti sono valori interi di cella
normalizzati dal corpus, non il numero di singoli codici o persone estratti.

### N01 · Naroa Agirre · Notes

- ID colonna: `mentor:5a70a0f7c868a712fd74d6aa:2`.
- ID tabella: `5a70a0f7c868a712fd74d6aa`; indice colonna a base zero: `2`.
- Fonte: http://dbpedia.org/resource/Naroa_Agirre?dbpv=2016-10&nif=table&ref=1_2
- Contenuto: Misure di altezza in metri: 3.80 m–4.50 m. Confronto numerico con unità; intestazione generica.
- Primi valori distinti ordinati: '3.80 m', '4.05 m', '4.10 m', '4.15 m', '4.20 m'.
- SHA-256 della lista ordinata dei distinti (JSON UTF-8 compatto): `f49f48606bfe635af23d86f3a3e0123a94e5895563c686afba4ef999ed16551b`.

### N02 · North American Numbering Plan · Area codes

- ID colonna: `mentor:5a708d27c868a712fd72d0f0:1`.
- ID tabella: `5a708d27c868a712fd72d0f0`; indice colonna a base zero: `1`.
- Fonte: http://dbpedia.org/resource/North_American_Numbering_Plan?dbpv=2016-10&nif=table&ref=5_2
- Contenuto: Codici telefonici: alcune celle sono liste o intervalli abbreviati con ellissi. Conservare il testo originale, senza espandere i codici.
- Primi valori distinti ordinati: '201, 202, ... 989', '204, 226, ... 905', '242', '246', '264'.
- SHA-256 della lista ordinata dei distinti (JSON UTF-8 compatto): `6c1f72597fc13d78db30154b0b9d1d09a88f8394f64e825b1c05793814acc6e1`.

### N03 · Period 5 element · Chemical element

- ID colonna: `mentor:5a708c9dc868a712fd72c6ab:2`.
- ID tabella: `5a708c9dc868a712fd72c6ab`; indice colonna a base zero: `2`.
- Fonte: http://dbpedia.org/resource/Period_5_element?dbpv=2016-10&nif=table&ref=2_2
- Contenuto: Nomi inglesi degli elementi. Anche le colonne 0 (numero atomico) e 1 (simbolo) hanno lo stesso header; qui si registra la colonna 2 con i nomi.
- Primi valori distinti ordinati: 'Antimony', 'Cadmium', 'Indium', 'Iodine', 'Molybdenum'.
- SHA-256 della lista ordinata dei distinti (JSON UTF-8 compatto): `0d42bf9793e75f8d4cad59de65582f574d7837e0bab054afc99ab94667db69a0`.

### N04 · Cahiers du cinéma · Director

- ID colonna: `mentor:5a708a8ec868a712fd72a8be:1`.
- ID tabella: `5a708a8ec868a712fd72a8be`; indice colonna a base zero: `1`.
- Fonte: http://dbpedia.org/resource/Cahiers_du_cinéma?dbpv=2016-10&nif=table&ref=2.2_5
- Identificazione univoca fra 51 tabelle: corrispondenza esatta dell’intera sequenza di dieci valori fornita dal gruppo, nello stesso ordine.
- Sequenza originale: Jean-Luc Godard; Alfred Hitchcock; Luis Buñuel; Jacques Rozier; Robert Bresson; Alain Resnais; Jerry Lewis; Jean-Luc Godard; Francesco Rosi; Federico Fellini.
- Dieci righe, nove distinti: Jean-Luc Godard compare due volte.
- SHA-256 della lista ordinata dei distinti (JSON UTF-8 compatto): `ce3aeebb168898bd1470c1e72747aa41ac2b38b4ac414ef8d71dc285419d861f`.

## Varietà e prossima scelta condivisa

- Cardinalità delle quattro scelte risolte: 11, 25, 18 e 9 distinti.
- Per ampliare la varietà, valutare insieme una colonna con almeno 100 distinti e, se si aggiungono più query, una con 2–5 distinti.
- Misure, codici telefonici, elementi e registi coprono quattro domini diversi. La prevalenza lessicale o semantica va verificata sui risultati dei motori; non si deduce soltanto dal titolo o dal tipo numerico.
- Lo screening di capienza, i conteggi lessicali e le finestre semantiche di queste nuove sorgenti non sono ancora misurati. Nessuna garanzia di 400 candidate o top-10 viene attribuita a questo registro.
- Obiettivo confermato: 15 aggiunte alle cinque già valutate, 20 totali. Le altre 11 sono state approvate dal gruppo; nessuna selezione automatica. Prima di nuovi pool o giudizi, aggiornare esplicitamente scope, budget umano e piano sperimentale, conservando gli originali M3–M6.

Verifica: lookup SQLite e celle/distinti Parquet esistenti in sola lettura;
risoluzione ID, intestazioni, cardinalità e contenuti. Nessuna lettura dei raw JSON
o rigenerazione di descrizioni/embedding.

## Altre undici · approvate dal gruppo

Screening live del 19 dicembre 2026 sullo stesso snapshot. Queste sono proposte
richieste dal gruppo e successivamente approvate esplicitamente. Le quattro scelte
N01–N04 con queste undici completano 20 query totali. ID T01–T20 e hash nel
[registro operativo](TEST_QUERIES_20_20261219.csv).

| Proposta | Tabella · colonna | Distinti | Hit lessicali completi | Orientamento da verificare |
|---|---|---:|---:|---|
| P01 | Aida · Voice type | 5 | 545 | Lessicale |
| P02 | Megacity · Continent | 5 | 698 | Lessicale |
| P12 | List of airports in Germany · IATA | 66 | 1623 | Lessicale |
| P04 | 88 modern constellations in different languages · French | 89 | 889 | Semantico |
| P05 | List of current United States Senators · State | 50 | 17712 | Lessicale |
| P06 | List of circulating currencies · Currency | 179 | 173 | Semantico |
| P07 | Countries in the International Organization for Standardization · Country name (English) | 198 | 14833 | Lessicale |
| P08 | List of languages by time of extinction · Language | 174 | 499 | Semantico |
| P09 | List of antibiotics · Generic name | Generic Name | 139 | 14 | Semantico |
| P10 | List of astronomers · Name | 844 | 525 | Semantico |
| P11 | List of terrestrial ecoregions (WWF) · Ecoregion | 868 | 31 | Semantico |

### Capienza e interpretazione

- Tutte: 500 risultati semantici e 500 ibridi nella finestra top-500; almeno dieci risultati lessicali completi.
- Unione osservata dei soli semantico/ibrido: da 586 a 750 ID distinti, quindi almeno 430 senza dover assumere candidate ausiliarie da KG/cluster.
- Fuori dall’unione dei top-30 dei tre motori ci sono almeno 496 ID per ogni proposta: limite prudente ottenuto sottraendo 90 all’unione osservata. È sufficiente per completare 400 coppie, ma non verifica ancora le quote dei singoli strati ausiliari M4.
- La tabella riporta hit lessicali con overlap positivo di valori interi normalizzati; sono esclusi tutti i campi della tabella sorgente. I conteggi semantici/ibridi sono finestre osservate, non totali di rilevanza.
- Orientamento proposto: cinque lessicali e sei di interesse semantico. È una motivazione di selezione, non una misura di superiorità o rilevanza. Il confronto delle rappresentazioni deve rispettare la rubrica approvata; una semplice affinità tematica non basta.
- Due query da 2–5 distinti, tre da 50–100, quattro da 101–300, due oltre 300. Domini nuovi: opera, geografia, aviazione, astronomia, economia, lingue, farmaci ed ecologia.
- ICAO (stessa tabella aeroporti, colonna 2, 100 distinti) esclusa dalla proposta: due soli hit lessicali. Sostituita da IATA, 66 distinti e 1.623 hit. Il checkpoint originale P03 resta conservato localmente.

### Identificativi e motivazioni

| Proposta | ID colonna | Righe dati della tabella | Perché includerla |
|---|---|---:|---|
| P01 | `mentor:5a708b17c868a712fd72b155:0` | 8 | Categorie vocali brevi, ripetute; basso numero di distinti. |
| P02 | `mentor:5a708b44c868a712fd72b478:2` | 37 | Categorie geografiche comuni e poche modalità. |
| P12 | `mentor:5a708f39c868a712fd72f8f0:3` | 102 | Codici aeroportuali IATA, namespace esplicito. |
| P04 | `mentor:5a70d51ac868a712fd796f0b:7` | 89 | Costellazioni in francese: confronto di lingua e denominazioni. |
| P05 | `mentor:5a708aeac868a712fd72aeb8:0` | 100 | Nomi standard degli Stati USA, molte ripetizioni e molti hit. |
| P06 | `mentor:5a7093fbc868a712fd7367b5:1` | 282 | Valute: denominazioni complete e varianti; pochi hit esatti. |
| P07 | `mentor:5a70a54cc868a712fd754b3a:2` | 198 | Nomi inglesi dei paesi in un registro ISO, dominio chiaro. |
| P08 | `mentor:5a70bb46c868a712fd7725fe:0` | 174 | Lingue estinte: nomi specialistici e varianti; capienza lessicale appena sotto 500. |
| P09 | `mentor:5a70b301c868a712fd768a5d:0` | 141 | Nomi generici di antibiotici, confronto con varianti e marchi; nessun giudizio clinico. |
| P10 | `mentor:5a708babc868a712fd72bb9e:0` | 854 | Nomi di astronomi: iniziali e varianti, grande cardinalità con hit poco sopra 500. |
| P11 | `mentor:5a70c160c868a712fd77abac:2` | 1647 | Ecoregioni con denominazioni composte: dominio ecologico, alta cardinalità. |

Checkpoint locali: `results/validation/local/evaluation/query-extension-proposals-20261219`.
Dodici screening conservati (undici proposte e uno scarto), con ID delle candidate,
punteggi, esempi di valori e metadati. UUID fisici, mapping, snapshot e blocco in
scrittura degli indici verificati prima delle ricerche. Embedding esistenti riusati;
nessuna chiamata a modelli, generazione di descrizioni, modifica degli indici o
creazione di pool. Non sono stati letti giudizi per scegliere le proposte.

Diagnostica aggiuntiva nei checkpoint: conteggio dei primi dieci risultati
semantici privi di overlap esatto con la sorgente. Indica differenze fra i motori;
non attesta che quei risultati siano join utili o che la semantica sia corretta.
