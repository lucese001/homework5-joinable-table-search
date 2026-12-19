# Source Discovery · dalla lezione al sito

Le fonti sono *Ingegneria dei dati — Source Discovery* e *Homework 5*, Paolo Merialdo, Università Roma Tre. Le copie locali si trovano in `docs/references/course/` con i nomi `id-04-source-discovery.pptx` e `id-homework-5.pptx`. I numeri sotto si riferiscono alla lezione. Per gli obblighi della consegna si veda [Prodotto](../PRD.md).

## Trovare tabelle a partire dai dati · slide 2–11

Tabelle web, open data e data lake aziendali hanno formati e metadati disomogenei. Titoli e descrizioni possono essere incompleti. Partendo dai dati di una tabella, la join search cerca colonne compatibili con cui aggiungere attributi. La union search cerca tabelle compatibili con cui aggiungere righe. Per esempio, un elenco di comuni può acquisire la popolazione con un join oppure ampliare la copertura territoriale con un'union dopo l'allineamento delle colonne.

L'Explorer mostra le colonne e le tabelle candidate per il join. L'API locale calcola l'anteprima a partire da chiavi confermate. La union search resta un'estensione del progetto.

## Misurare una corrispondenza · slide 12–17

Una colonna è rappresentata come insieme di valori distinti. Per query Q e candidata X, l'overlap è |Q ∩ X|. Jaccard divide questo conteggio per |Q ∪ X|. Con Q = {Roma, Milano, Vienna} e X = {Roma, Milano, Torino}, l'overlap è 2 e Jaccard è 0,5. Il problema della lezione ordina le colonne per overlap e restituisce le prime k. Una copertura della query di 2/3 risponde a un'altra domanda, ossia quanti valori di partenza trovano corrispondenza.

Il sito può mostrare questi segnali con i rispettivi denominatori. L'anteprima del join deve poi lavorare sulle righe effettive: lo stesso overlap può nascondere cardinalità molto diverse quando una chiave si ripete.

## MergeList e costo delle posting · slide 18–27

L'indice invertito associa ogni valore alle colonne che lo contengono. Per ogni valore distinto della query, MergeList legge la lista completa e incrementa di uno il contatore di ogni colonna incontrata. Se la posting di Roma contiene A e B e quella di Milano contiene solo A, A ottiene 2 e B ottiene 1. La selezione delle prime k avviene a conteggi completi. Il lavoro di lettura cresce con la somma delle lunghezze delle posting dei valori cercati. Valori frequenti possono quindi rendere costosa anche una query breve.

Una vista di spiegazione può mostrare valori condivisi e contributi, mentre la diagnostica può misurare il volume letto per query. La correttezza si controlla contro una scansione indipendente.

## Ridurre il lavoro senza cambiare la risposta · slide 28–57

Il prefix filter sfrutta il fatto che, per raggiungere overlap almeno t, un candidato deve contenere almeno un valore di qualsiasi sottoinsieme di Q lungo |Q| − t + 1. Altrimenti potrebbe condividere al massimo t − 1 valori. Esaminare per primi i valori più rari può ridurre il costo. ProbeSet combina questo filtro con la verifica dei candidati e aggiorna la soglia man mano che migliora il top-k. JOSIE combina letture delle posting e verifiche degli insiemi, stimandone i costi per decidere come proseguire.

Prima di proporre questi metodi nel sito, confrontarli su query rare e frequenti e verificare la parità del top-k, compresi i pari merito. Misurare latenza, posting lette, accessi ai set e memoria.

## Significato delle tabelle · slide 58–67

Una sovrapposizione alta può essere accidentale, ad esempio tra identificativi numerici con significati diversi. DesJoin usa descrizioni e tipi semantici per ragionare sulla coppia di tabelle e proporre attributi compatibili. Il metodo può suggerire nuove corrispondenze, ma la valutazione dipende dalla qualità delle etichette e il costo cresce con le coppie esaminate.

Il progetto adotta la distinzione tra significato delle colonne e uguaglianza dei valori. Il sistema obiettivo genera profili offline e recupera colonne affini tramite embedding. Una ricerca da «paesi» può proporre una tabella con codici paese anche con overlap zero. L'esplorazione usa quell'affinità per far scoprire la fonte. L'anteprima del join usa una regola di uguaglianza esplicita.

I link tra tabelle e l'articolo di provenienza forniscono un ulteriore segnale. Il grafo dell'Explorer riordina i candidati del catalogo testuale e mostra il motivo del collegamento. Il protocollo per le evoluzioni valuta il contributo di descrizioni, embedding e grafo e verifica i casi in cui un legame editoriale suggerisce un risultato irrilevante. [Architettura](ARCHITECTURE.md) · [Validazione](VALIDATION.md)
