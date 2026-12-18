# Disegno della valutazione — contratti operativi

**Revisione del 18 dicembre 2026 · decisioni aggiornate del gruppo**

La sequenza esecutiva e lo stato sono in [ROADMAP.md](ROADMAP.md); il [diagramma Mermaid](EVALUATION_FLOW.md) precede l’implementazione. Questo documento conserva i contratti utili del protocollo fornito, sostituito dalla roadmap.

Questo documento riassume le decisioni concordate. Il documento separato `02_allegato_matematico_v2_1.md` contiene notazione, stimatori, dimostrazioni e intervalli. Le voci **DA DECIDERE** richiedono un'ispezione del dataset locale o il pilot; le cifre sono un piano iniziale, non risultati sperimentali. Non implementare ottimizzazioni statistiche ulteriori prima del primo benchmark.

## 1. Obiettivo e perimetro

Confrontare tre motori di ricerca di colonne utili per un join: **lessicale, semantico, ibrido**. L'unità di query è una colonna sorgente reale; l'unità di risultato e annotazione è una coppia (query_column_id, candidate_column_id). Una tabella con più colonne candidate genera più coppie; la stessa candidata recuperata da diversi motori per la stessa query si annota una sola volta per giudice. La stessa candidata per query diverse è un'altra coppia.

La valutazione di correttezza dell'overlap esatto (brute force contro indice invertito/Elasticsearch) è separata dalla valutazione di rilevanza; non usare l'overlap come gold semantica. Misurare **Precision@k, candidate-set Recall@k, F1@k e NDCG@k**, con k=5,10 e top-10 come confronto principale. Non aggiungere altre metriche di retrieval; i conteggi di ammissibilità sulle proposte manuali, i costi e gli errori del giudice sono diagnostica del protocollo.

La ground truth è unica e binaria per tutti i motori. Il target primario è il **pool esteso finito di circa 400 candidate per query**, non tutto il corpus. Ogni coppia del pool riceve un giudizio da GPT Sol; un audit umano probabilistico corregge le stime delle metriche. Le colonne fuori dal pool restano non giudicate: non vengono considerate nel denominatore della pooled recall e non si afferma che siano veramente irrilevanti. Nessuna inferenza sul corpus residuale. I giudizi umani di riferimento non rendono perfette le etichette automatiche non verificate. Gli intervalli sono condizionati ai pool e alle 20 query di test congelati.

## 2. Definizione dei motori e della rilevanza

1. Lessicale: ranking esatto per overlap dei valori normalizzati (eventuale tie-break informativo, da congelare). Brute force solo per verifica di correttezza.
2. Semantico: ranking di colonne basato esclusivamente sugli embedding (kNN/coseno). Non confondere `semantic/join` corrente con un ranking puro: `vector_index.retrieve()` combina ricerca testuale e vettoriale via RRF.
3. Ibrido: fusione dei segnali. **DA DECIDERE** se usare l'attuale RRF fra matching testuale dei metadati e kNN oppure una fusione fra overlap esatto e kNN; documentare precisamente la scelta. La seconda isola più chiaramente il contributo dei due motori di base. Fissare parametri, profondità e tie-break durante il pilot.

KG e cluster sono fonti ausiliarie per il secondo strato di esplorazione, non motori valutati separatamente. Il KG attuale riordina una shortlist testuale; per costruire il pool esteso utilizzare, ove possibile, vicinati/archi direttamente dal grafo, non soltanto il ranking prodotto dal reranker. I cluster sono principalmente di tabelle; associare ogni candidata al cluster della sua tabella, senza confonderlo con un clustering di colonne.

Stessa query, stesso snapshot, stessa popolazione di candidate, stessi criteri di esclusione: colonne non vuote, escludere l'intera tabella sorgente prima del top-k. Nel codice attuale `exact()` esclude la sola colonna sorgente, mentre la ricerca semantica esclude la tabella: uniformare. Non applicare un filtro globale che elimini le candidate prive di embedding: sono parte del corpus valutabile. Non sostituire risultati mancanti con risultati di altri motori o fallback non dichiarati. Un ranking deve contenere ID di colonne distinti; non mescolare output di tabelle e colonne.

### Rubrica comune (binaria)

`Y=1`: la candidata rappresenta una chiave compatibile con la sorgente e può produrre un join significativo, direttamente oppure mediante una trasformazione ammissibile e spiegabile. `Y=0`: incompatibile o non utile secondo la rubrica. Valutare significato, entità/namespace, granularità, fattibilità del join, contesto e valori. Una mera affinità tematica non basta. Overlap positivo non è sufficiente; overlap nullo non è necessariamente negativo.

| Esempio sorgente Country | Candidata | Giudizio atteso |
|---|---|---|
| Italy, France, Germany | Italy, France, Spain | 1 se chiave compatibile |
| Stessa sorgente | IT, FR, DE | 1 se mapping ISO ammesso |
| Stessa sorgente | Italy, France (nomi di imbarcazioni) | 0 |
| Stessa sorgente | Roma, Paris, Berlin | 0 per equivalenza di chiave paese |

**DA DECIDERE nel pilot:** trasformazioni consentite (traduzioni, formati, mapping, conversioni), soglia minima di utilità/compatibilità, come trattare domini disgiunti, valori generici, many-to-many, header assenti e `undetermined`. Non trasformare automaticamente `undetermined` o `unjudged` in 0; richiedere evidenza aggiuntiva/adjudication o riportare limiti di sensibilità (tutti 0/tutti 1). Fissare la rubrica prima del test. Non usare il medesimo profilo LLM del motore come unica evidenza di giudizio.

## 3. Query pilota e di test

Le query sono **scelte manualmente dal gruppo**, non estratte casualmente. Il piano mantiene 6 query pilot e 20 test disgiunte. Gli ID sono lasciati al gruppo; le categorie e le quote proposte sono nella [roadmap](ROADMAP.md#categorie-delle-query). Nel test includere esattamente **2 query numeriche** per analizzare i limiti del modello, senza presumere che debba fallire.

Prima di osservare etichette di test registrare per ogni proposta ID colonna/tabella, split, categoria primaria, dominio, lingua, tipo, cardinalità, ragione della scelta e caratteristiche trasversali. Cercare diversità anche fra tabelle sorgenti. Le fasce 1–3, 4–15, 16+ distinti rimangono descrittori, non strati casuali né pesi di popolazione. Non sostituire una query dopo averne visto i giudizi. Gli intervalli restano condizionati a queste query manuali, senza inferenza su nuove query o sul corpus.

### Screening obbligatorio prima del congelamento

1. Eseguire i tre motori con esclusioni identiche, ID colonna distinti e nessun fallback: almeno 10 risultati per motore. Registrare errori tecnici e ritentarli secondo una regola prestabilita.
2. Recuperare le liste delle fonti abilitate (ranking profondi lessicale, semantico, ibrido, KG, cluster e sottocluster); applicare prima l'esclusione dell'intera tabella sorgente e delle colonne vuote. Definire `U_q` come unione degli ID candidati validi di tutte queste liste.
3. Richiedere **`len(U_q) >= 430`**: non sommare le lunghezze delle liste. Una candidata presente in più ricerche conta una sola volta per query. Salvare conteggi grezzi, validi e distinti per fonte, unione, sovrapposizioni, profondità e identità degli artefatti. La soglia è disponibilità di candidati, non di rilevanti.
4. Se `len(U_q) < 430`, bloccare il congelamento con motivo `insufficient_distinct_candidates`, numero disponibile e deficit `430 - len(U_q)`. Le ricerche troncate attestano solo disponibilità osservata: aumentare la profondità secondo regola pilot o dichiarare insufficienza, senza inventare ID. Anche con 430 ID resta necessario completare H1 secondo le quote congelate.
5. Registrare tutte le proposte non ammesse e le motivazioni. Il gruppo sceglie eventuali sostitute nella stessa categoria prima del freeze. Non sostituire automaticamente le query né usare le etichette per selezionarle. Riportare conteggi di screening sulle proposte manuali, non un tasso di ammissibilità della popolazione.

Il target da annotare resta **400 coppie per query**, anche quando sono disponibili almeno 430 ID. Congelare selezione manuale, regola di espansione, configurazione dei motori e snapshot dopo il pilot e prima del test.

## 4. Costruzione del pool: due strati di esplorazione

**Decisione consolidata:** 20 query × 400 coppie distinte = 8.000 giudizi automatici di test (target). Non confondere gli strati di costruzione del pool con i quattro strati dell’audit umano (§6).

Per ogni query q, sia Ω(q) il corpus delle colonne non vuote esterne alla tabella sorgente. Costruire due insiemi disgiunti:

| Strato di esplorazione | Definizione | Numerosità |
|---|---|---:|
| H0 — pool prioritario | Unione deduplicata dei top-30 dei motori lessicale, semantico e ibrido | Al massimo 90; indicativamente 50–70 |
| H1 — espansione | Candidati ulteriori, selezionati dalle fonti ausiliarie, escluso H0 | 400 meno la cardinalità di H0 (indicativamente 330–350) |

H0 comprende tutti i risultati disponibili fino al rank 30. **H1 esclude l’intera unione H0**, anche se una fonte ausiliaria propone di nuovo quella colonna. Per le fonti basate sui motori usare rank >30 e poi sottrarre H0; rank >30 in un motore non basta se il candidato è top-30 in un altro. L'ammissibilità obbligatoria resta almeno 10 risultati per ciascun motore; non scartare query con 10–29 risultati, salvo scelta esplicita prima del test. Congelare i ranking, non riordinarli dopo le annotazioni. Deduplicare per `(query_id, candidate_column_id)`, conservando appartenenza e rank originale in ciascun motore. Un ID comune a tutti e tre conta come una sola coppia da annotare. Non deduplicare globalmente fra query diverse. Con H0 = 63, servono 337 ulteriori candidate distinte.

### DA DECIDERE — costruzione del secondo strato H1

La costruzione del secondo strato **non è ancora definita**. Prima di implementarla, ispezionare Parquet, indici, cluster, vicinati KG e distribuzioni dei punteggi. Valutare:

- candidati lessicali oltre i top-30 (overlap esatto, eventuale ponderazione informativa);
- vicini nello spazio degli embedding (ranking vettoriale più profondo);
- vicini nel knowledge graph (archi/prossimità, non solo il reranking di una lista lessicale);
- colonne di tabelle nei cluster e sottocluster della sorgente (considerare la granularità table-level del clustering).

**DA DECIDERE:** insieme di eleggibilità per ciascuna fonte, soglie, profondità, quote relative, combinazione di ranking e campionamento casuale senza reinserimento, scelta di colonne nelle tabelle vicine, eventuale componente esplorativa casuale, ordine di deduplicazione e regola di redistribuzione quando una fonte è esaurita o si sovrappone alle altre. Non imporre adesso numeri arbitrari per le singole fonti. Registrare provenienze multiple, punteggi, seed, conteggi prima/dopo dedup. Nel pilot verificare disponibilità e resa delle fonti, poi congelare la regola per tutte le query di test. Non scegliere candidate sulla base delle etichette umane di test.

Il pool finale è C(q) = H0(q) ∪ H1(q). Tutte le sue unità sono annotate automaticamente: non servono probabilità di inclusione per l'espansione H1 ai fini dell'inferenza, perché il target è **C(q) stesso**. Il resto di Ω(q) non è un terzo strato di inferenza. Se non si riesce a raggiungere 400 unità rispettando le regole H0/H1, bloccare il pool e registrare il deficit anche se lo screening 430 era superato. Definire nel pilot eventuali redistribuzioni; nessun fallback silenzioso, duplicato o rilevanza inventata. Se i costi reali superano il budget, ridimensionare uniformemente i pool prima del test, documentando la modifica.

## 5. Unico giudice automatico: GPT Sol via Batch API

Scelta definitiva: **GPT-6.2 Sol, un solo giudice**. Non usare Gemini, Luna, secondo giudice, voto o adjudication automatica fra modelli. Nessun fine-tuning. Utilizzare OpenAI Batch API; verificare ID API esatto, prezzo, supporto per output strutturato, limiti e parametri sul listino/documentazione prima dell'esecuzione. Impostare reasoning `none` se supportato, output breve e deterministico quanto consentito, salvando i parametri. Il modello non deve eseguire azioni o interrogare fonti esterne per giudicare.

### Few-shot e pilot

- 10 esempi umani di sviluppo, indicativamente 5 positivi e 5 negativi; includere overlap accidentale, equivalenza senza overlap, codici con namespace diverso, granularità e affinità tematica senza join utile. Inserirli nel prompt, non addestrare pesi.
- 40 altre coppie umane di validazione, disgiunte dai 10 esempi e dalle 20 query di test. Usare le sei query pilota, coprendo i casi più informativi. Il pilot valuta la rubrica, il formato, gli errori (in particolare falsi negativi), costo effettivo e qualità dell'evidenza; non è una dimostrazione di superiorità del giudice.
- Congelare prompt, esempi, versione del modello, evidenza, parametri e formato prima dell'audit di test. Se si modifica il prompt in base ai 40 esempi, dichiararli dati di sviluppo, non test indipendente del giudice. Non usare le 450 etichette di audit per tuning.

### Payload e pipeline

Raggruppare circa 10 candidate della stessa query per richiesta, condividendo prompt e colonna sorgente. Mostrare intestazioni e valori originali, titolo/contesto, altre colonne e righe rappresentative; preferire valori distinti completi per le colonne piccole e campionamento deterministico documentato per le grandi. Non usare solo descrizioni LLM dei profili semantici. Trattare testi delle celle come dati non attendibili, non istruzioni. Il giudice non vede motore, rank, strato, punteggi, giudizi umani. Randomizzare l'ordine delle candidate con seed registrato. Mostrare eventuale troncamento dell'evidenza.

Output minimo: JSON con un elemento per candidata (`candidate_column_id`, `relevant`: 0 o 1, `reason`: breve se utile). Evidenze insufficienti o risposta invalida devono essere segnalate, ritentate secondo una regola fissa ed eventualmente risolte con evidenza più ricca. Non imputare automaticamente a 0 e non eliminare selettivamente coppie. Per l'inferenza definitiva occorre una predizione binaria per ciascuna coppia. Se non si riesce a completare il pool, dichiarare il problema e definire una procedura prima di procedere; non presentare una valutazione incompleta come censimento automatico.

### Budget automatico

Target: 8.000 giudizi definitivi in circa 800 richieste da 10 candidate. Ipotesi di pianificazione già discussa: 750 token input e 30 token output per coppia (incluso overhead dei 10 esempi), cioè 6M input e 0,24M output. Con l'ipotesi di tariffa Batch Sol già discussa ($1,00/M input e $5,00/M output), il test costa $7,20 prima di imposte. Queste sono **stime di pianificazione**, non un listino verificato in questa revisione. Ricalcolare con l'ID e il prezzo effettivi e misurare token fatturati nel pilot, incluse eventuali ripetizioni/reasoning. Il precedente obiettivo di €5 non è compatibile con queste ipotesi di consumo e tariffa. **DA VERIFICARE/DECIDERE nel pilot:** costo effettivo, eventuale aumento del budget oppure riduzione dei token per coppia; mantenere il target di 8.000 coppie salvo decisione esplicita. Pilot, retry, ricarica minima e imposte possono aumentare l'esborso. Non lanciare il batch definitivo senza verifica di capienza. Non spendere il budget per annotare due volte la stessa coppia.

## 6. Audit umano: quattro strati globali

Dopo aver congelato pool, ranking e predizioni binarie, costruire un unico frame delle coppie di test, aggregando le 20 query. Sia A(q) l'unione dei top-10 dei tre motori, **non** l'intero H0 (che contiene i top-30). I quattro strati di audit sono:

| Gruppo | Appartenenza | Predizione Sol | Quota umana iniziale |
|---|---|---:|---:|
| G1 | A(q), top-10 di almeno un motore | 1 | 125 |
| G2 | A(q), top-10 di almeno un motore | 0 | 100 |
| G3 | C(q) fuori A(q) (include rank 11–30 e H1) | 1 | 100 |
| G4 | C(q) fuori A(q) | 0 | 125 |
| Totale | | | 450 |

Budget umano massimo: **500 atti di giudizio**, 10 few-shot + 40 validazione/pilot + 450 audit. Se servono seconde letture/adjudication, conteggiarle nel limite e fissare la numerosità finale dell'audit prima di estrarre; non aggiungerle oltre il budget. Il modello matematico assume etichette umane finali corrette rispetto alla rubrica; non stima il bias umano. Annotatori ciechi a predizioni/rank/provenienza; stesso materiale originale e stessa rubrica. Nessuna scelta manuale dei casi di audit perché interessanti.

Le quote sono indicative. Se un gruppo contiene meno unità della quota, censirlo e redistribuire l'eccedenza fra gli altri gruppi secondo una regola fissata prima dei giudizi umani di test. Saltare solo gruppi vuoti. Garantire almeno una estrazione (preferibilmente molte di più) per gruppo non vuoto. Se l'allocazione cambia, registrare le quote effettive. Estrazione SRSWOR indipendente nei quattro gruppi globali con seed riproducibile, non campionamento separato per ciascuna query. Probabilità di inclusione umana ρ_i = m_g/M_g, dove M_g è il numero di coppie nel gruppo e m_g il campione umano effettivo. Non assumere omogeneità degli errori tra query, fonti o motori. Non sostituire i giudizi non auditati con una pseudo-etichetta corretta.

## 7. Stime, intervalli e report

Riferimento matematico: `02_allegato_matematico_v2_1.md`. Una sola formula di stima per differenza (HT + PPI) a popolazione finita per totali additivi. Per il totale dei rilevanti, dato che f è costante entro ogni gruppo, coincide con HT stratificato sulle vere etichette umane. Per top-10, DCG e altri domini utilizzare la formula pesata generica, senza applicare un unico tasso di errore a ciascuna query.

Costruire **quattro intervalli ipergeometrici di base** sui veri rilevanti dei gruppi G1–G4 (meno se gruppi vuoti/censiti). Bonferroni con α=0,05, distribuito fra i gruppi non censiti, per una copertura simultanea ≥95%. Per derivare limiti su top-k, query e DCG, utilizzare i conteggi veri già auditati, il minimo/massimo di rilevanti ancora sconosciuti e i pesi di appartenenza/posizione. Non generare centinaia di intervalli separati né assumere errori costanti all'interno dei gruppi. Le formule esatte e lo pseudocodice sono nell'allegato. Nessun secondo passaggio ipergeometrico per risalire al corpus, niente bootstrap, niente inferenza bayesiana.

Metriche ufficiali principali a k=10, secondariamente k=5: Precision macro (coincide con micro se tutte le query hanno k risultati), **candidate-set Recall micro**, F1 micro, NDCG macro binaria. Il top-30 permette di esplorare più candidati e, facoltativamente, calcolare k=20,30 solo se i ranking sono sufficientemente lunghi o si fissa una convenzione per le posizioni mancanti. Non rendere obbligatorio k=30. Fissare prima del test la convenzione per R_q=0 (NDCG=0 e recall=0 se riportata per query; micro recall non definita se totale R=0). Per NDCG stimare DCG e IDCG per query, mai usare l'ideale del singolo ranking. Segnalare instabilità/denominatori nulli e non nascondere eventuali stime additive fuori range; distinguere stime raw e versioni vincolate se usate. Intervalli condizionati alle 20 query e ai pool congelati: non includono variabilità di selezione delle query o mancati rilevanti fuori C. Non si promettono intervalli stretti; l'ampiezza è un risultato del benchmark.

Report principale: tre motori × quattro metriche, stime LLM-only, stime corrette, IC 95% simultanei, conteggi di scarto delle proposte manuali, dimensioni pool, conteggi di audit, costi e limiti. I confronti sono appaiati sulle stesse query. Non chiamare la pooled recall recall globale: per un top-k interamente in C, la vera pooled recall è ≥ recall globale (quando definite); la stima corretta non è automaticamente un limite superiore certo. L'eventuale curva di saturazione del pool è diagnostica facoltativa, non prova di completezza.

## 8. Implementazione minima e artefatti

Integrare nel repository, riutilizzando lettura Parquet, indici e manifest esistenti. Moduli suggeriti: `experiments/pooling.py`, `llm_judge.py`, `human_audit.py`, `estimators.py`, `metrics.py`; configurazione YAML. Nessuna modifica ai motori se non necessaria al confronto coerente (puro semantico, esclusioni, ranking). Conservare:

- `manifest.json`: snapshot, commit effettivo, versioni indici/KG/cluster, configurazione, seed, hash prompt/evidenza, split pilot/test, quote e budget, criterio di scelta manuale e report di selezione della granularità dei cluster.
- `queries.parquet`/JSONL: ID, table_id, cardinalità, fascia, ordine, split, ammissibilità, conteggi e motivi per motore, incluse respinte.
- `runs.parquet`: query_id, engine, candidate_column_id, rank, score; ranking originali congelati.
- `pool.parquet`: una riga per coppia, exploration_layer (H0/H1), provenienze, rank di ogni motore, membership top-10; `pool_manifest` con conteggi e regole di espansione/dedup, seed.
- `judgments_llm.jsonl`: f_i, modello/versione, output raw, evidenza/prompt hash, status, token, request ID; checkpoint per retry/idempotenza. Non mettere chiavi API nel repository.
- `audit_manifest`: gruppo g, M_g, m_g, ρ_i, ID estratti, seed; `judgments_human.jsonl`: etichetta finale e motivazione, eventuali seconde letture; pacchetti ciechi per annotatori.
- `metrics.json` e report: quantità additive, raw/corrette, IC, convenzioni, limiti, micro/macro, costi effettivi. Salvare anche eventuali stime plug-in instabili.

Controlli: pool senza duplicati, tutti i top-10 in H0, inclusione dei top-30 disponibili, H0∩H1 vuoto, esattamente 400 coppie/query, almeno 430 candidate disponibili distinte nello screening, H1 esterno all’unione dei top-30, stessa esclusione tabella sorgente per tutti i motori, tutte le predizioni binarie presenti, gruppi audit disgiunti/esaustivi nel pool, ρ positive, audit casuale riproducibile, limite umano rispettato, test di censimento totale e zero successi. Verificare che gli IC sulle somme pesate contengano tutte le assegnazioni compatibili su piccoli casi sintetici. Nessuna probabilità HT per colonne esterne al pool.

## 9. Decisioni ancora aperte / fuori scope

| Voce | Stato |
|---|---|
| Costruzione del secondo strato H1 | **DA DECIDERE**: fonti, cutoff, quote, campionamento, dedup/redistribuzione |
| Parquet locali, ID e copertura degli indici | **DA VERIFICARE** |
| Definizione esatta del motore ibrido, rubrica e evidenza | **DA CONGELARE nel pilot** |
| ID/versione Sol, costo reale, retry e token | **DA VERIFICARE nel pilot** |
| Quote umane effettive | Adattare solo a dimensioni note e budget prima dell'audit |
| Query di test, target 400, top-30 | Scelta manuale del gruppo, 2 numeriche; disponibilità ≥430 distinta; H1 fuori da tutto H0 |
| Cluster e sottocluster | Studio iniziale obbligatorio; selezione motivata prima del pilot |
| Unico GPT Sol, 10 few-shot, 500 giudizi umani | Concordati |
| Recall globale, residuale, inferenza su nuove query | Fuori scope |
| Due giudici, consenso, fine-tuning, Neyman, HT a due fasi, MCMC, bootstrap | Eliminati dal protocollo minimo |

## 10. Riferimenti scientifici (PDF originali)

Tre riferimenti da allegare alla nuova chat, con due precedenti aggiuntivi opzionali. I link sono quelli già discussi; i PDF non sono incorporati in questo Markdown.

1. Fisch et al. (2024), *Stratified Prediction-Powered Inference for Hybrid Language Model Evaluation*, NeurIPS: https://arxiv.org/pdf/2406.04291 — correzione PPI e stratificazione. Le formule di questo progetto sono l'adattamento a popolazione finita, non gli IC asintotici del paper.
2. Oosterhuis et al. (2024), *Reliable Confidence Intervals for Information Retrieval Evaluation Using Generative A.I.*, KDD: https://arxiv.org/pdf/2407.02464 — correzione di metriche IR tramite valutazione umana; impostazione diversa dai nostri audit di coppie.
3. *LakeBench: A Benchmark for Discovering Joinable and Unionable Tables in Data Lakes*, PVLDB (2024): https://www.vldb.org/pvldb/vol17/p1925-chai.pdf — contesto benchmark e pooling di fonti.

Opzionali: *Overview of the TREC 2010 Legal Track*, https://trec.nist.gov/pubs/trec19/papers/LEGAL10.OVERVIEW.pdf (pooling e campionamento); *Assessor Error in Stratified Evaluation*, https://user.eng.umd.edu/~oard/pdf/cikm10.pdf (audit di annotatori inaffidabili). Non affermare che i paper dimostrino la completezza del nostro pool o utilizzino esattamente il nostro IC finito-campionario.
