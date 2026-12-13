# Note del relatore

## Slide 1 — Quando due colonne sono davvero collegabili?

La presentazione distingue tre livelli: caratteristiche dell’intero corpus, comportamento in un mondo sintetico controllato e risultati di un campione reale esplorativo. Il motore valutato è lessicale, non un modello semantico addestrato.

Fonte: Snapshot analisi-full-02 · esperimenti del 13 dicembre 2026

## Slide 2 — Un corpus ampio, con tabelle soprattutto piccole

Tutti i 550.271 record del raw sono accettati come tabelle; ciò non implica che ogni cella sia utilizzabile. Le 43.452.478 celle conservate includono header e blank. Le colonne non vuote sono quelle con almeno un valore dati valido dopo la normalizzazione.

Fonte: Analisi full r03 · full_summary.json e full_aggregates.json

## Slide 3 — La mediana racconta più della sola media

Le righe fisiche includono gli header. Mediana 10 righe e 4 colonne; p95 57 righe e 7 colonne. Le distribuzioni sono full e le barre usano come denominatore le 550.271 tabelle. Le tabelle estreme rendono la media meno rappresentativa della forma tipica.

Fonte: full_aggregates.json · classi aggregate senza campionamento

## Slide 4 — Conservare una cella e avere una chiave utile sono cose diverse

Il grafico riconcilia 46,267,921 posizioni fisiche: testo dati, blank, header e coordinate assenti. Il 14,59% è la quota pesata di blank più assenti su queste posizioni, non la media delle frazioni per tabella. Non usare il 14,59% come tasso di errore semantico. Le categorie di chiave sono proprietà osservate del testo, non certificazioni di chiavi relazionali.

Fonte: deepening_aggregates.json · stati fisici e key_categories

## Slide 5 — Il motore cerca valori condivisi e ne pesa la rarità

La normalizzazione elimina spazi iniziali e finali, mantiene maiuscole e minuscole e usa valori interi distinti. Si leggono posting complete anche con k piccolo. Il criterio primario è il numero di distinti condivisi, poi la somma log(N/df), con N numero di colonne non vuote dello stesso snapshot. L’ID interviene solo a parità di entrambi i punteggi. Negli esperimenti sono escluse tutte le colonne della stessa tabella sorgente.

Fonte: src/search/mergelist.py · produzione invariata

## Slide 6 — Un sintetico che mette alla prova anche i casi ordinari

Il benchmark ha 24 query, 1.176 colonne e 28.200 coppie esterne con gold esaustiva. Per query si definiscono 16 candidati direttamente compatibili e 8 alias con trasformazione biunivoca esplicita, oltre a collisioni e colonne estranee. Sei scenari con quattro repliche. Il ranking cerca nell’intero universo, con almeno 32 candidati esterni a overlap positivo e dieci risultati per query. La composizione degli scenari è controllata e non stima la prevalenza del reale. Il pilot precedente è conservato; r02 resta esplorativo.

Fonte: synthetic-rich-20261213-r02 · gold congelata prima della ricerca

## Slide 7 — Il lessicale funziona; le collisioni ne mostrano il confine

La P@10 macro è 75%, P@1 91,67%, MRR@10 95,14%, nDCG@10 78,83%. Il top-10 è sempre completo. P@10 operativa e semantica coincidono perché gli alias semanticamente positivi non hanno overlap e non sono recuperati. Nel solo sintetico, con gold esaustiva, recall@10 operativa 46,875% e semantica 31,25%. La recall non viene trasferita al reale. Il grafico mostra medie per scenario, quattro query ciascuno, non stime di accuratezza generale.

Fonte: synthetic-rich-20261213-r02/scores/metrics.json

## Slide 8 — Sul reale misuriamo un campione esplorativo selezionato

Si mantengono le 35 query testuali già congelate; non è un campione rappresentativo di tutte le colonne. Per lo più sono nomi o testi informativi con almeno 20 candidati. Le prime query conservano eccezioni esplicite. Zero coppie della stessa tabella, 19 della stessa pagina ma di tabelle distinte. Il pool unisce i top-10 di tre metodi: 420 coppie. I 350 giudizi precedenti sono ereditati invariati; 70 nuove schede sono lette senza rango o punteggio. Il giudice è nella stessa conversazione e non è indipendente. Le 75 seconde letture precedenti restano pendenti.

Fonte: lexical-ablation-20261213/pool · manifest e schede

## Slide 9 — Lo spareggio IDF aiuta qui; il campione non basta a generalizzare

Si confrontano overlap più IDF, overlap senza IDF e solo IDF senza priorità all’overlap. La nDCG è DCG/IDCG, con lo stesso ideale ricavato dall’unione giudicata dei tre top-10. Il vecchio ideale riordinava soltanto le dieci coppie del metodo: era una misura interna all’elenco, meno adatta al confronto fra recuperi diversi. I guadagni 2/1/0 sono preservati; l’incertezza con gain 1 è una convenzione, non rilevanza certificata. Senza IDF cambiano 70 membri e 187 posizioni su 24 query; delta P@10 -2,29 punti, intervallo bootstrap appaiato 95% da -6,29 a +0,86 punti. Solo IDF dà gli stessi ID nello stesso ordine su tutte le 35 query. Nessuna evidenza di superiorità stabile; bootstrap non misura il bias del giudice.

Fonte: lexical-ablation-20261213/scores-paired/metrics.json

## Slide 10 — Due valori spiegano il 60,5% del costo teorico

Turnout ha df 341.216 e Majority df 233.152. Se ogni colonna non vuota è usata come query una volta e si leggono posting complete, ciascun valore contribuisce df volte a query che leggono df posting: costo totale sum(df²) = 282,358,835,210. I due valori contribuiscono 170,788,213,760, pari al 60,486%. Le loro membership sono invece solo il 2,282% dell’indice. È un costo combinatorio di letture logiche, non una latenza misurata o traffico HTTP. Questo spiega perché una piccola parte del vocabolario può dominare il lavoro di recupero.

Fonte: deepening_aggregates.json · audit full delle frequenze

## Slide 11 — Una coppia rilevante può moltiplicare le righe

Le proprietà sono calcolate su tutte le celle delle colonne delle 350 coppie base, non sui dodici esempi mostrati al giudice. Header esclusi, uguaglianza trim case-sensitive, left join che mantiene le righe con chiave nulla o senza match. Dei 329 giudizi rilevanti, 151 producono più righe del left join rispetto alla sorgente. In totale 156 delle 350 coppie moltiplicano le righe e 203 hanno chiave candidata non unica. La copertura media delle righe sorgenti è 53,84%; l’espansione mediana è 1, il p95 3,96, massimo 174,57. Queste proprietà non rendono automaticamente negativo il giudizio semantico e non sono prevalenze del corpus.

Fonte: lexical-ablation-20261213/operational · conteggi completi delle celle

## Slide 12 — Tre conclusioni supportate dai dati

Il lessicale è una baseline valida per valori coerenti e non va giudicato solo su casi avversi. Il sintetico controllato ha 24 query e top-10 completi, con due gold distinte. Il reale suggerisce un effetto positivo dello spareggio IDF, ma il campione è selezionato e il suo intervallo include zero. Il solo IDF non cambia il ranking in questo campione. Una valutazione utile separa compatibilità semantica, copertura operativa e moltiplicazione. Restano aperti l’audit indipendente, un campione reale più ampio e un holdout indipendente. Non si dichiara recall del database, né una superiorità semantica non misurata.

Fonte: Manifest e note riproducibili allegati alla presentazione
