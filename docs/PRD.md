# PRD · Source Discovery

## Problema e obiettivo

Chi esplora un argomento vuole trovare tabelle pertinenti anche senza conoscerne i titoli. Chi lavora su un dataset vuole capire quali fonti possono arricchirlo. Source Discovery permette di trovare una tabella dalla Home e di cercare colonne o tabelle compatibili. La demo dell'Explorer mostra il catalogo testuale, il grafo dei metadati e le due ricerche esatte basate su MergeList.

Il catalogo deriva da Mentor Tables. Tutte le tabelle di partenza e candidate provengono dal corpus preprocessato. Il flusso web termina con candidati, abbinamenti ed esempi dei valori condivisi. La union resta un'estensione fuori dal nucleo da dimostrare. Import CSV, cataloghi personali, servizi esterni, download CSV e produzione della tabella integrata completa sono fuori perimetro.

## Requisiti funzionali

### Avviare il sito e capire cosa manca

- **OPS-1 · Avvio riproducibile.** Da un checkout Windows con i prerequisiti dichiarati, un comando prepara ambiente, corpus, artefatti e indici, avvia il sito e mostra URL ed esito. Un secondo avvio con stato compatibile riusa la generazione validata. L'operatore può rigenerare dal raw e riattivare una generazione precedente.
- **OPS-2 · Checklist.** La pagina diagnostica `/stato`, accessibile direttamente via URL, mostra lo stato di catalogo, ricerca testuale, ricerca esatta e grafo. Per ogni problema indica il prerequisito mancante, incompatibile o temporaneamente indisponibile e l'azione di ripristino. Se l'indice di ricerca manca e il catalogo è disponibile, l'analista può sfogliare le tabelle.

### Trovare una tabella dalla home

- **CAT-1 · Scorciatoie.** La home mostra una selezione di tabelle con titolo, intestazioni selezionabili e accesso a un campione di righe. Selezionare una colonna da una scorciatoia apre lo stesso flusso di join disponibile dai risultati di ricerca.
- **CAT-2 · Ricerca testuale.** Una richiesta coerente con il lessico dei metadati, per esempio «population» nel corpus Mentor, restituisce tabelle del catalogo. I risultati mostrano gli indizi disponibili nei titoli, nelle intestazioni o nel contesto. Ogni risultato consente di aprire la tabella, vedere intestazioni ed esempi e selezionare una colonna.
- **CAT-3 · Stati della ricerca.** Una query vuota mostra le scorciatoie. Per una query senza risultati, la pagina esplicita l'esito e consente di riformularla. Se la ricerca fallisce, mostra un errore distinto e permette di riprovare con la stessa richiesta.
- **CAT-4 · Reranking tramite metadati.** La home permette di confrontare l'ordine lessicale con quello riordinato dal grafo. Per i risultati che ricevono un bonus, mostra il rango lessicale e le evidenze di collegamento a una tabella di riferimento: link verso un articolo, articolo condiviso o intestazione condivisa. Se il grafo è indisponibile, la home restituisce l'ordine lessicale e indica lo stato del grafo.
- **CAT-5 · Cluster.** L’header apre una mappa interattiva delle comunità del grafo e dei gruppi semantici di tabelle. La mappa si può espandere a schermo intero. La scheda del cluster mostra termini ed esempi e consente di scorrere tutte le tabelle. Nella vista semantica, la selezione di una tabella mostra la posizione delle sue colonne e segnala eventuali colonne prive di embedding.

### Esplorare tabelle a partire da una colonna

- **NAV-1 · Ricerca dalla selezione.** Il pannello offre Lessicale, Semantica e Ibrida per trovare tabelle candidate per join. La selezione dell’intera tabella usa tutte le sue colonne valide. «Trova colonne per un join esatto» mostra la graduatoria da una singola colonna query. L’icona delle tabelle sovrapposte, accanto a quella del grafo, avvia «Cerca tabelle simili».
- **NAV-2 · Evidenze leggibili.** Le schede delle corrispondenze riportano nomi delle colonne e valori condivisi verificati. Le schede del catalogo riportano gli indizi testuali e le eventuali relazioni del grafo che hanno contribuito al riordino.

### Trovare candidati per un join

- **JOIN-1 · Modalità esatta.** Dalla colonna selezionata l'analista ottiene le colonne con overlap positivo, in ordine di overlap decrescente, somma decrescente degli IDF dei valori condivisi e ID crescente. Se le frequenze della generazione sono indisponibili, una parità di overlap si risolve per ID. La colonna interrogata è esclusa. Ogni candidato identifica tabella e colonna e mostra la percentuale di valori distinti sorgente coperti, con esempi di valori condivisi e assenti. Una ricerca interrotta è un errore, distinto dall'esito senza candidati.
- **JOIN-1b · Ricerca per tabella.** L'Explorer consente una query con colonne di più fonti, anche selezionando una tabella intera. Ordina le candidate per copertura media dei valori distinti esatti sulle colonne sorgenti. Mostra la query per fonte, posizione, totale, durata e abbinamenti per colonna. Il limite interattivo è di 32 colonne con valori validi.
### Anteprima nell'API locale

- **JOIN-3 · Anteprima.** L'API locale riceve le chiavi e gli attributi già selezionati. Restituisce lo schema del left join, la regola di uguaglianza e, quando osservabili, esempi con match singolo, multiplo e senza match.
- **JOIN-4 · Chiave composta.** Un match richiede che tutte le componenti coincidano nella stessa coppia di righe. Una componente mancante o vuota impedisce l'abbinamento. Il left join conserva le righe sorgente senza match. L'API dichiara il perimetro della scansione e rifiuta i piani con snapshot superato. [Contratto di anteprima](archive/ARCHITECTURE.md#contratto-di-anteprima)

## Evoluzione semantica

La Home apre le ricerche testuali in modalità Ibrida e permette di passare a Lessicale o Semantica dalla stessa pagina dei risultati. Il menu nell’header regola quante tabelle mostrare. Ibrida combina parole e significato, Lessicale cerca nel catalogo e Semantica restituisce le tabelle affini al testo digitato. La copertura degli embedding è consultabile nella pagina Stato.

La pubblicazione degli embedding abilita anche «Esplora tabelle simili», la modalità di join per significato e i relativi stati nella checklist. La generazione usa i profili validati e mostra il perimetro di copertura. Ogni batch riuscito viene archiviato con riferimenti allo snapshot e può alimentare una ricostruzione dell’indice. Le proposte espongono intestazioni, tipi o descrizioni e possono includere colonne affini con overlap basso o nullo. La conferma della coppia precede il join, che verifica l'uguaglianza dichiarata anche in casi come nomi di paesi e codici. La pertinenza si verifica su parafrasi e coppie annotate, inclusi falsi positivi con valori simili e significati diversi. L'estensione del grafo ai flussi da colonna richiede una valutazione dedicata.

## Come valutiamo il prodotto

| Flusso | Evidenza di accettazione |
|---|---|
| Catalogo | Provare richieste con e senza corrispondenze e ripetere una richiesta fallita. Verificare che ogni risultato esista nel corpus, riporti un indizio e permetta di selezionare una colonna. Confrontare ordine testuale e grafo. |
| Avvio e ripristino | Verificare avvio da checkout pulito, riuso, errori di archivio e di spazio, indicizzazione interrotta e ripristino. Il comando indica la fase e l'azione utile. La checklist riflette le capacità effettivamente disponibili. |
| Join esatto | Verificare il top-k contro Brute Force, inclusi i pari merito. Provare chiavi duplicate, zero match e limiti raggiunti. Verificare esempi, schema e perimetro dichiarato dei conteggi. |
| Join composto | Confrontare l'anteprima a chiave singola e composta su un caso con omonimi. Verificare che match su righe diverse non formino una coppia valida. Coprire chiavi incomplete, duplicati e righe senza match. |

Registrare le misure con corpus, configurazione e modalità di ricerca dichiarati. Le soglie quantitative si stabiliscono quando esistono misure di riferimento o vincoli espliciti. [Protocollo di validazione](archive/VALIDATION.md)

## Requisiti accademici

L'Homework 5 richiede MergeList per Joinable Table Search con Apache Lucene, verifica su tabelle costruite appositamente e valutazione di efficacia ed efficienza su Mentor Tables (slide 2). La presentazione di circa 20 minuti e la demo live illustrano corpus, scelte tecniche e metodologiche, obiettivi e metriche degli esperimenti (slide 3). Le statistiche includono conteggi, medie, valori nulli e distribuzioni di righe, colonne e distinti per colonna (slide 4). La relazione è prevista per il **13 dicembre 2026 alle 18:00** secondo le istruzioni della slide 5.

Il flusso esatto è il riferimento per la valutazione di MergeList. Le statistiche e le figure del corpus alimentano la presentazione. [Analisi del corpus](archive/VALIDATION.md#metriche-del-corpus) · [Fonti didattiche](archive/SOURCE_DISCOVERY.md) · [Architettura](archive/ARCHITECTURE.md)
