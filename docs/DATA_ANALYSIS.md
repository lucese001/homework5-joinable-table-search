# Dentro il dataset · Atlante di Mentor Tables

## Campagna corrente: rigenerazione completa

Full e deepening sono stati rigenerati insieme, esclusivamente dai sei Parquet e dai due
indici verificati di `analisi-full-02`. Destinazione unica:
`results/analysis/analisi-full-02-20261211-r03/`. Nessuna lettura di vecchi Parquet,
statistiche o report. Anche G01–G07 vengono ricalcolati. Manifest finale con
hash degli input e degli output, UUID degli indici, popolazioni e metodi.

[Apri i 20 grafici e gli aggregati della campagna](../results/analysis/analisi-full-02-20261211-r03/index.html).
[Manifest](../results/analysis/analisi-full-02-20261211-r03/manifest.json)
e [validazione](../results/analysis/analisi-full-02-20261211-r03/validation.json).
Il comando seguente descrive l'esecuzione; per ripeterla scegliere un output nuovo.

```powershell
.\.venv\Scripts\python.exe -m analysis.statistics.full_snapshot data/processed/lexical/analisi-full-02 --url http://127.0.0.1:9220 --output results/analysis/analisi-full-02-20261211-r03
```

Le descrittive sono full; le letture diagnostiche di singoli valori dagli
indici sono complete ma non costituiscono la campagna di latenza delle query.
Join verificati e valutazione AI restano subordinati alle relative evidenze.

L'atlante spiega come forma, qualità e contenuto del corpus condizionano la ricerca di colonne e l'anteprima del join. Le descrittive riguardano il full. I futuri probe di query saranno selezionati con un protocollo ripetibile. Gli esempi diagnostici hanno un'etichetta distinta.

## Domande a cui rispondono i grafici

Per la campagna corrente: [matrice dei grafici, comandi e stato](ANALYSIS_EVALUATION.md).
Le descrittive full sono pubblicate nella cartella unica della nuova generazione.
La futura campagna di query userà 10 query pilot e 50 finali con almeno
20 candidati esterni alla tabella sorgente. [Selezione e giudizi in chat](AI_EVALUATION.md)

| Domanda | Misura e denominatore | Grafico e lettura |
|---|---|---|
| **Che forma hanno le tabelle?** | Conteggi, media, mediana, p90, p95, p99 e massimo di righe e colonne per tabella accettata. Confrontare dimensioni dichiarate, coordinate osservate e celle dati presenti. La densità fisica usa coordinate osservate distinte divise per posizioni dichiarate, con denominatore positivo. | Istogrammi con intervalli espliciti e mappa di densità righe × colonne. Mostrare sia la forma tipica sia la coda. La densità aiuta a capire il costo di materializzare una griglia. |
| **Dove si perdono dati tra raw e indice?** | Record accettati e scartati per motivo sul totale letto. Colonne indicizzabili sul totale fisico delle tabelle accettate. Nella griglia distinguere posizioni assenti, header, testo mancante o nullo, vuoti dopo il trim e celle dati valide. Contare le posizioni osservate una sola volta. | Barre per passaggi con la stessa unità e barre impilate per stato. Annotare conteggio assoluto e denominatore. Se più motivi concorrono allo stesso scarto, distinguere categorie esclusive da conteggi per motivo. |
| **Quali colonne sembrano chiavi utili?** | Unicità = distinti diviso celle dati valide. Copertura = righe dati con valore diviso righe dati eleggibili. Le posizioni header della colonna non entrano nella popolazione delle righe eleggibili. Colonne vuote e denominatori zero hanno una categoria esplicita. | Mappa di densità copertura × unicità. Distinguere colonne costanti, quasi univoche e molto ripetitive. Dichiarare le soglie delle fasce. L'unicità è un indizio da verificare. |
| **Pochi valori dominano il lavoro?** | Frequenza di un valore = numero di colonne distinte che lo contengono. La quota cumulativa delle appartenenze è la somma delle frequenze dei primi valori divisa per la somma di tutte le frequenze. Il volume atteso per una query è la somma delle frequenze dei distinti interrogati. | Curva cumulativa di concentrazione e istogramma delle lunghezze delle posting. Per ogni probe, barre dei contributi principali al volume atteso. |
| **Una query breve può costare più di una lunga?** | Distinti della query, volume atteso e osservato delle posting, numero di candidati, overlap del primo risultato e latenza per regime di cache. L'unità è la query o la sua ripetizione, dichiarata nel grafico. | Dispersione posting lette × latenza, colore per fascia di cardinalità. Collegare i casi estremi alle misure del probe. La dispersione mostra un'associazione osservata. |
| **Overlap alto significa join utile?** | Copertura dei distinti = overlap diviso distinti della query. Quota di righe abbinate = righe sorgente con almeno un match diviso righe sorgente. Fattore di moltiplicazione = righe prodotte diviso righe sorgente. Contare i candidati a pari merito nel perimetro osservato. Separare le misure complete dalle misure sul campione. | Dispersione copertura × moltiplicazione sulle coppie verificate. Confronto affiancato tra chiave singola e composta quando entrambe sono confermate e misurate sulle stesse tabelle. |
| **Quanto contesto di provenienza abbiamo?** | Tabelle con articolo o link sul totale accettato, link risolti sul totale dei link osservati, tabelle per articolo. Nei probe semantici con giudizi, contare candidati pertinenti aggiunti e falsi positivi introdotti dal grafo. | Barre di copertura e distribuzione delle dimensioni dei gruppi per articolo. Mostrare separatamente disponibilità del segnale e utilità osservata. |

Per istogrammi e mappe dichiarare estremi delle classi, trattamento della coda e valori mancanti. Indicare il metodo dei percentili e se la misura è esatta, approssimata o campionaria. Visualizzare i rapporti con denominatore zero come non applicabili. Le risposte testuali descrivono i dati misurati e il segmento selezionato. Se i dati mancano, indicare ciò che serve per ottenere la misura.

## Produzione e riproducibilità

Le frequenze globali contano le appartenenze ai distinti normalizzati per colonna. Il volume atteso delle posting si basa su queste frequenze logiche. Nei probe con valori lunghi, distinguere appartenenze confermate e candidati grezzi da digest, che possono richiedere verifiche aggiuntive. Unicità e frequenze di riga hanno denominatori diversi. Per la moltiplicazione del join, calcolare le frequenze di riga sulle colonne delle sole coppie verificate e dichiarare il perimetro osservato. [Contratto dati e indici](ARCHITECTURE.md)

1. **Descrittive full.** Partire da una generazione validata. Usare scansioni streaming per le riconciliazioni con il raw e aggregazioni DuckDB sui Parquet per colonne, frequenze e segmenti. Conservare separatamente unità di tabella, colonna, cella, valore, query e coppia verificata.
2. **Probe reali.** Selezionare colonne con seed 42 per fasce dichiarate di cardinalità e costo atteso delle posting. Registrare snapshot, algoritmo di selezione, fasce e ID delle colonne. Usare il pilot per fissare il numero di query per fascia, k, ripetizioni e regime di cache. Congelare poi il manifest ed eseguire tutte le varianti confrontate sulle stesse query. I casi illustrativi vengono registrati separatamente. [Protocollo sperimentale](VALIDATION.md)
3. **Pubblicazione.** Un comando esplicito, dato uno snapshot validato e una configurazione, produce un manifest e aggregati versionati per KPI, distribuzioni, segmenti e probe. Registrare hash del raw, snapshot, revisione del codice, configurazione delle metriche e ambiente di misura. La UI e le figure statiche consumano gli stessi aggregati. Selezioni e aggregati deterministici si riconciliano a parità di input. Per latenza e risorse si riproduce la procedura di misura.

## Pagina interattiva

Organizzare la pagina in quattro capitoli: **Forma e qualità**, **Colonne e valori**, **Costo della ricerca**, **Effetto del join**. Inserire la provenienza nel capitolo in cui contribuisce alla lettura. Ogni grafico apre con una domanda e chiude con una risposta verificabile. Mostrare popolazione, unità, denominatore, snapshot e origine della misura.

I tooltip riportano conteggio e percentuale. I filtri per fasce di dimensione e cardinalità selezionano segmenti già aggregati. Le percentuali relative usano il totale del segmento, che rimane in vista. Le scale logaritmiche sono etichettate e gli zeri sono indicati a parte. Dai probe si può aprire la relativa tabella o colonna nello snapshot. La UI legge i dati tramite il backend e mostra come produrre gli aggregati mancanti.

## Verifiche prima del full

Usare fixture con attesi manuali per riconciliazioni, estremi delle classi, percentuali, casi vuoti e segmenti filtrati. Eseguire due selezioni con lo stesso seed e confrontare gli ID e l'ordine. Verificare che gli aggregati si riconcilino con il manifest e che figure e dashboard mostrino gli stessi valori. Controllare che filtri e navigazione sui grafici usino gli aggregati esistenti senza scansioni raw o nuove esecuzioni dei probe.
