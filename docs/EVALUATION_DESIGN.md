# Disegno della valutazione — contratti operativi

**Revisione del 19 dicembre 2026 · decisioni aggiornate del gruppo**

La sequenza esecutiva e lo stato sono in [ROADMAP.md](ROADMAP.md); il [diagramma Mermaid](ROADMAP.md#processo-di-valutazione) precede l’implementazione. Questo documento conserva i contratti utili del protocollo fornito, sostituito dalla roadmap.

Questo documento riassume le decisioni concordate. Per task statistici, l'[allegato nello storico](archive/02_allegato_matematico_v2_1.md) conserva notazione, stimatori, dimostrazioni e intervalli; non è una lettura obbligatoria generale. Le voci **DA DECIDERE** richiedono un'ispezione del dataset locale o il pilot; le cifre sono un piano iniziale, non risultati sperimentali. Non implementare ottimizzazioni statistiche ulteriori prima del primo benchmark.

## 1. Obiettivo e perimetro

Confrontare tre motori di ricerca di colonne utili per un join: **lessicale, semantico, ibrido**. L'unità di query è una colonna sorgente reale; l'unità di risultato e annotazione è una coppia (query_column_id, candidate_column_id). Una tabella con più colonne candidate genera più coppie; la stessa candidata recuperata da diversi motori per la stessa query si annota una sola volta per giudice. La stessa candidata per query diverse è un'altra coppia.

La valutazione di correttezza dell'overlap esatto (brute force contro indice invertito/Elasticsearch) è separata dalla valutazione di rilevanza; non usare l'overlap come gold semantica. Misurare **Precision@k, candidate-set Recall@k, F1@k e NDCG@k**, con k=5,10 e top-10 come confronto principale. Non aggiungere altre metriche di retrieval; i conteggi di ammissibilità sulle proposte manuali, i costi e gli errori del giudice sono diagnostica del protocollo.

La ground truth è unica e binaria per tutti i motori. Il target primario è il **pool esteso finito di circa 400 candidate per query**, non tutto il corpus. Ogni coppia del pool riceve un giudizio da GPT Terra; un audit umano probabilistico corregge le stime delle metriche. Le colonne fuori dal pool restano non giudicate: non vengono considerate nel denominatore della pooled recall e non si afferma che siano veramente irrilevanti. Nessuna inferenza sul corpus residuale. I giudizi umani di riferimento non rendono perfette le etichette automatiche non verificate. Gli intervalli sono condizionati ai pool e alle cinque query di test congelati.

## 2. Definizione dei motori e della rilevanza

1. Lessicale: ranking esatto per overlap dei valori normalizzati (eventuale tie-break informativo, da congelare). Brute force solo per verifica di correttezza.
2. Semantico: ranking di colonne basato esclusivamente sugli embedding (kNN/coseno). Non confondere `semantic/join` corrente con un ranking puro: `vector_index.retrieve()` combina ricerca testuale e vettoriale via RRF.
3. Ibrido: attuale RRF (costante 60) fra matching testuale dei metadati e kNN. Il lessicale esatto resta il primo motore separato. Campi, boost, profondità e tie-break sono fissati in M4 prima dei giudizi; l'ablation riguarda titolo/descrizione nel solo ramo testuale.

Lo studio delle configurazioni di cluster e KG (M2b) è un extra opzionale finale,
non un prerequisito della selezione delle query. La campagna riusa le versioni
esistenti, registrate prima dello screening e congelate con i pool. Lo studio
finale non cambia retroattivamente pool, ranking o risultati e non usa i giudizi
di test per scegliere configurazioni. M2a resta evidenza storica.

KG e cluster sono fonti ausiliarie per il secondo strato di esplorazione, non motori valutati separatamente. Il KG attuale riordina una shortlist testuale; per costruire il pool esteso utilizzare, ove possibile, vicinati/archi direttamente dal grafo, non soltanto il ranking prodotto dal reranker. I cluster sono principalmente di tabelle; associare ogni candidata al cluster della sua tabella, senza confonderlo con un clustering di colonne.

Stessa query, stesso snapshot, stessa popolazione di candidate, stessi criteri di esclusione: colonne non vuote, escludere l'intera tabella sorgente prima del top-k. Gli adattatori di valutazione escludono tutte le colonne della sorgente prima dei conteggi e del top-k; l’endpoint Explorer storico non definisce il benchmark. Non applicare un filtro globale che elimini le candidate prive di embedding: sono parte del corpus valutabile. Non sostituire risultati mancanti con risultati di altri motori o fallback non dichiarati. Un ranking deve contenere ID di colonne distinti; non mescolare output di tabelle e colonne.

### Rubrica comune (binaria)

`Y=1`: la candidata rappresenta una chiave compatibile con la sorgente e può produrre un join significativo, direttamente oppure mediante una trasformazione ammissibile e spiegabile. `Y=0`: incompatibile o non utile secondo la rubrica. Valutare significato, entità/namespace, granularità, fattibilità del join, contesto e valori. Una mera affinità tematica non basta. Overlap positivo non è sufficiente; overlap nullo non è necessariamente negativo.

| Esempio sorgente Country | Candidata | Giudizio atteso |
|---|---|---|
| Italy, France, Germany | Italy, France, Spain | 1 se chiave compatibile |
| Stessa sorgente | IT, FR, DE | 1 se mapping ISO ammesso |
| Stessa sorgente | Italy, France (nomi di imbarcazioni) | 0 |
| Stessa sorgente | Roma, Paris, Berlin | 0 per equivalenza di chiave paese |

**DA DECIDERE nel pilot:** trasformazioni consentite (traduzioni, formati, mapping, conversioni), soglia minima di utilità/compatibilità, come trattare domini disgiunti, valori generici, many-to-many, header assenti e `undetermined`. Non trasformare automaticamente `undetermined` o `unjudged` in 0; richiedere evidenza aggiuntiva/adjudication o riportare limiti di sensibilità (tutti 0/tutti 1). Fissare la rubrica prima del test. Non usare il medesimo profilo LLM del motore come unica evidenza di giudizio.

## 3. Cinque query di test e sviluppo sulle stesse sorgenti

Il 19 dicembre il gruppo ha approvato le sole cinque query del
[registro](../analysis/TEST_QUERIES_20261219.md), con ID e hash dei distinti.
La decisione sostituisce venti query, quote di cinque per fascia e due query
numeriche. Ora le fasce di hit/cardinalità sono descrittori osservati, non quote
né pesi di popolazione; non ci sono query numeriche. Non sostituire le sorgenti
dopo aver visto giudizi. Le inferenze restano condizionate a queste cinque
sorgenti manuali e ai loro pool, senza generalizzazione a nuove query.

Il gruppo ha inoltre autorizzato **le stesse cinque query per lo sviluppo**, con
coppie separate dal test. Si riservano 10 coppie/query dall'unione dei top-500
dei motori esterna al pool di test: 50 coppie di sviluppo, disgiunte dalle
5×400=2.000 coppie ufficiali. La disgiunzione riguarda la coppia (query, candidata),
non impone di eliminare una candidata da tutte le query diverse.

Il pilot resta sviluppo sulla stessa selezione di sorgenti, non una validazione
su query indipendenti. Le 50 etichette umane permetteranno al gruppo di scegliere
10 esempi (5+/5−) e 40 altre coppie per il confronto 0/10 few-shot. Nessuna
predizione di test o etichetta di audit entra nella scelta del prompt. Se i 50
casi non permettono il bilanciamento richiesto, fermare M5 e concordare una
variazione prima di nuove etichette o chiamate; non superare 500 atti umani.
La scelta dei dieci usa le etichette di sviluppo e va dichiarata nel report.

Su richiesta successiva del gruppo si aggiunge il braccio con **quattro esempi,
due positivi e due negativi**, scelti fra quei dieci per ridurre i costi.
Le 40 coppie di confronto restano identiche; i sei esempi esclusi rimangono
riservati, senza riciclarli nella validazione. Non si raccolgono altri giudizi.
La scelta del braccio aggiuntivo avviene dopo il primo pilot e va dichiarata
come sviluppo adattivo, senza sostenere indipendenza del confronto.
Il gruppo sceglie quattro esempi come configurazione finale: artisti e
sostanze/CAS positivi; città/club e codici IOC/PCI Express negativi.
Gli ID esatti sono in `config/evaluation_pilot.json`, chiave `fourshot_pairs`.
Il freeze M5 conserva il prompt senza spiegazioni e il riferimento alla
generazione a quattro esempi; non avvia automaticamente M6.

La lista candidata iniziale è stata eliminata da analysis dopo la scelta del
gruppo; registri originali e checkpoint sono conservati localmente per provenienza.


### Estensione approvata a venti query dopo M6

Il gruppo ha approvato 15 aggiunte alle cinque già valutate: quattro indicate
manualmente e undici proposte dal corpus e poi approvate. Il registro corrente
è [TEST_QUERIES_20_20261219.csv](../analysis/TEST_QUERIES_20_20261219.csv),
con [contenuti e motivazioni](../analysis/QUERY_SELECTION_ADDITIONS_20261219.md).
La configurazione separata è [evaluation_twenty.json](../config/evaluation_twenty.json).
T01–T05 conservano esattamente ranking, pool e 2.000 predizioni originali;
T06–T20 aggiungono 6.000 coppie, per **20×400=8.000**. Notes di Naroa Agirre
introduce un caso di misura numerica con unità. Le fasce restano descrittive.

Prompt, quattro esempi e modello restano quelli congelati in M5; nessun
nuovo sviluppo del prompt e nessun giudizio di audit usato per tuning.
Le 150 coppie di sviluppo esterne dei nuovi pool sono solo riservate, non
assegnate né annotate; le 50 originali e le tre rettifiche restano immutate.
Prima di M7 il gruppo ha confermato l'esecuzione di Terra sulle sole 6.000
coppie nuove, riusando le 2.000 esistenti: si mantengono i quattro gruppi di
audit incrociati con la predizione, senza passare a un audit pre-Terra.
Le inferenze successive saranno condizionate alle venti sorgenti e ai loro
pool congelati; la selezione estesa avviene dopo il pilot e M6 delle prime
cinque, senza sostenere indipendenza o rappresentatività del corpus.

### Screening prima del congelamento

Applicare la [configurazione approvata](../config/evaluation.json) e le quote
strutturali della [roadmap](ROADMAP.md#query-manuali-struttura-e-diversità).
Le fasce di cardinalità descrittive sono 1–3, 4–15, 16–99, ≥100.

Richiedere ranking espliciti dei tre motori, fino a 500 risultati ciascuno.
Sono validi anche ranking di 0–9 risultati; una chiave motore mancante o un
guasto non equivale a lista vuota. Nessun fallback. Escludere colonne vuote
e l'intera tabella sorgente prima dei conteggi. Registrare proposte, errori,
conteggi e scarti; eventuali sostitute sono scelte manualmente prima dei giudizi.

Definire U_q come unione degli ID validi di tutte le fonti, residuo incluso.
Richiedere **|U_q|≥430** dopo deduplicazione, mai la somma delle lunghezze.
Salvare profondità, sovrapposizioni e snapshot. Un deficit blocca il pool;
superare 430 non garantisce di rispettare le quote di espansione.

## 4. Pool e strati disgiunti

Target corrente: **20×400=8.000 coppie di test**, con 200 coppie di sviluppo esterne riservate (solo le 50 originali già annotate). La baseline a cinque query resta conservata. H0 è l'unione dei top-30 disponibili dei tre
motori, al massimo 90. H1 esclude tutta H0 e contiene 400−|H0| coppie:

| Gruppo H1 | Quota | Frame |
|---|---:|---|
| Motori profondi | 75% | Rank 31–500 dei tre motori, esclusa tutta H0 |
| Ausiliarie | 20% | Grafo/cluster esterni all'unione dei top-500 |
| Residuo | 5% | Colonne eleggibili esterne ai top-500 e alle fonti ausiliarie |

Costruire 7 strati per le combinazioni non vuote dei 3 motori, 3 strati
solo-grafo/solo-cluster/entrambi e uno residuale. Le provenienze rimangono
multiple, l'appartenenza allo strato è unica. Le fonti ausiliarie enumerano
vicinati diretti completi del grafo e il sottocluster Embedding della sorgente,
oppure il padre se non suddiviso; non usare le anteprime troncate dell'Explorer.


Nel KG, il vicinato completo attraversa una sola ancora osservata:
tabella→articolo sorgente/link→tabella oppure tabella→header normalizzato→tabella.
Non si usano LIMIT, cut-off di grado o espansioni ricorsive. Per Embedding si
prende il figlio della sorgente quando il padre è suddiviso; altrimenti il padre
intero. Il residuo include anche colonne senza vettore. I bit di provenienza
sono 1=lessicale, 2=semantico, 4=ibrido, 8=KG, 16=cluster.

L'allocazione intera usa i maggiori resti, con spareggio alfabetico delle chiavi;
i limiti di capacità redistribuiscono prima dentro il gruppo e poi fra gruppi.
Le estrazioni sono SRS senza reinserimento con reservoir indipendenti per strato,
seed 42 derivato da query e strato, su ID ordinati. Lo sviluppo usa seed 43.

Ripartire uniformemente entro i gruppi tra strati non vuoti; arrotondare ai
maggiori resti e redistribuire le carenze prima nel gruppo poi fra gruppi
secondo 75/20/5, registrando gli scostamenti. Estrarre **colonne** uniformemente
senza reinserimento, con seed. Salvare N_h, n_h e π_h=n_h/N_h. Il residuo è
ignoto per rilevanza ma noto e contabile come insieme. Se non si completano
400 coppie bloccare il pool; non inventare ID o duplicati.

Deduplicare per (query_id, candidate_column_id), conservando rank e tutte le
provenienze. C_q=H0∪H1 è il target, censito dal giudice automatico. Le π_h
documentano la costruzione: **non** pesano le metriche, non si moltiplicano per
ρ_i dell'audit e non danno inferenza sul corpus. Gli IC rimangono condizionati
al pool congelato. Rispetto alle fonti può cambiare la loro ampiezza, non la
procedura con 4 intervalli ipergeometrici e Bonferroni.

## 5. Unico giudice automatico: GPT Terra via Batch API

Scelta definitiva: **GPT-6.1 Terra, un solo giudice**. Non usare Gemini, Luna, secondo giudice, voto o adjudication automatica fra modelli. Nessun fine-tuning. Utilizzare OpenAI Batch API; verificare ID API esatto, prezzo, supporto per output strutturato, limiti e parametri sul listino/documentazione prima dell'esecuzione. Impostare reasoning `low` identico nei due bracci del pilot, output breve e deterministico quanto consentito, salvando i parametri. Il modello non deve eseguire azioni o interrogare fonti esterne per giudicare.

### Few-shot e pilot

- 10 esempi umani di sviluppo, esattamente 5 positivi e 5 negativi; includere overlap accidentale, equivalenza senza overlap, codici con namespace diverso, granularità e affinità tematica senza join utile. Inserirli nel prompt, non addestrare pesi.
- 40 altre coppie umane di validazione, disgiunte dai 10 esempi e dalle 2.000 coppie di test. Usare le stesse cinque sorgenti approvate, come concordato dal gruppo. Il pilot valuta la rubrica, il formato, gli errori (in particolare falsi negativi), costo effettivo e qualità dell'evidenza; non è una dimostrazione di superiorità del giudice.
- Congelare prompt, esempi, versione del modello, evidenza, parametri e formato prima dell'audit di test. Se si modifica il prompt in base ai 40 esempi, dichiararli dati di sviluppo, non test indipendente del giudice. Non usare le etichette di audit per tuning.

Confronto iniziale 0 contro 10 esempi sulle stesse 40 coppie umane, a evidenza
e parametri invariati. Il gruppo richiede poi il braccio con quattro esempi
(2+/2−): si riusano esiti precedenti ed evidenze originali, pagando soltanto
le nuove 40 predizioni. Il tetto di 2 USD è cumulativo, inclusi tutti i bracci
e gli eventuali retry. I 40 casi rimangono sviluppo.

### Payload e pipeline

Creare un archivio dedicato alle evidenze, separato da ranking e audit; esportare JSONL Batch con fino a 10 candidate della stessa query per richiesta, condividendo prompt e colonna sorgente. Mostrare intestazioni e valori originali, titolo/contesto, due colonne vicine alla chiave e fino a 20 righe campionate deterministicamente; preferire valori distinti completi per le colonne piccole e campionamento deterministico documentato per le grandi. Non usare solo descrizioni LLM dei profili semantici. Trattare testi delle celle come dati non attendibili, non istruzioni. Il giudice non vede motore, rank, strato, punteggi, giudizi umani. Randomizzare l'ordine delle candidate con seed registrato. Mostrare eventuale troncamento dell'evidenza.

Output richiesto dal gruppo il 19 dicembre: JSON con un elemento per candidata,
solo `candidate_column_id`, `status` e `relevant`; nessuna spiegazione o motivazione
del join. Per `judged`, relevant è 0 o 1; per `insufficient_evidence`, è null.
Evidenze insufficienti o risposte invalide non diventano 0: un solo retry,
con evidenza più ricca e stesso prompt/braccio, poi arresto se restano irrisolte.
Per il pilot M5 sono congelati massimo 20 righe, due colonne vicine, valori
distinti completi fino a 100 (200 nel retry) e testo delle celle fino a 512
caratteri (1.024 nel retry), con troncamenti dichiarati. Le righe sono distribuite
uniformemente fra inizio e fine della tabella, senza usare giudizi per sceglierle.
Per l'inferenza definitiva occorre una predizione binaria per ciascuna coppia;
non presentare una valutazione incompleta come censimento automatico.

### Budget automatico

Pilot completo (entrambi i bracci e retry): **massimo 2 USD**. Modello
`gpt-6.1-terra`, reasoning `low`, Batch su `/v1/responses`. Riferimento verificato
il 18 dicembre 2026: 0,50 USD/M input, 0,025 USD/M input cached, 2,50 USD/M
output fino a 272000 token input per richiesta. Registrare tariffe e componenti
effettivamente applicate, compresi eventuali costi cache/sovrapprezzi.
[Modello](https://developers.openai.com/api/docs/models/gpt-6.1-terra) ·
[Prezzi](https://developers.openai.com/api/docs/pricing)

Misurare usage input/output/reasoning/cache, retry e costo per entrambi i bracci;
proiettare il consumo sulle 2.000 coppie, includendo prompt/evidenza e overhead
per richiesta. Il consumo output non coincide con i soli caratteri visibili.
Non riciclare la vecchia stima Sol come preventivo Terra. Test definitivo solo
dopo configurazione finale congelata e verifica di capienza. Chiave nel `.env`
locale ignorato, mai in log, manifest o commit.

## 6. Audit umano: quattro strati globali

### Estensione autorizzata: censimento delle top-10 mancanti

**Conclusione del 21 dicembre:** 270 coppie completate, con una revisione;
690 coppie umane distinte, 481 nella testa censita e 209 nell'audit di coda.
Il ricalcolo separato usa il contributo umano esatto di G1/G2 e mantiene
SRSWOR e probabilità originali di G3/G4. Per questi due gruppi non censiti
si assegna alpha=0,025 ciascuno, con copertura almeno 95% simultanea per
rubrica. Si riportano le quattro metriche a k=10,20; l'esclusione T07
rimane limitata alla Precision di joinabilità. Nessun aggiornamento dei
vecchi risultati. Le diagnostiche gaussiane della Precision@20 non sono
intervalli principali: tutti i residui osservati nel dominio non censito
sono zero e non consentono di attestare una varianza di popolazione nulla.
Precision@10 è identificata; l'IDCG@10 semantico è identificato per tutte
le query, mentre per joinabilità rimane incerto su T07, T18 e T19.

Il 20 dicembre il gruppo richiede il giudizio umano di tutte le coppie
dell'unione top-10 dei tre motori. Sono 481 coppie distinte per query e
candidata: 211 hanno già entrambi i voti finali M7; le restanti 270 entrano
in una coda supplementare separata, assegnata a Luca con ordine casuale
fissato prima dei nuovi voti. Si mantengono le due rubriche, lo snapshot,
le query, i ranking, gli originali e le revisioni M7. Nessun voto viene
copiato come nuova annotazione e nessuna etichetta è inventata.

Questo è un censimento complementare della testa, non una nuova estrazione
SRSWOR: le probabilità e i risultati storici M8 non cambiano. Quando la
raccolta sarà completa, il dominio top-10 sarà osservato integralmente;
il futuro ricalcolo dovrà distinguere questa certezza dai totali di pool
ancora stimati sulla coda. Non attribuire automaticamente certezza a IDCG
per query con meno di dieci positivi accertati. Il ricalcolo non fa parte
della sola preparazione della UI. Avvio e budget nella guida operativa.

### Sessione corrente: riavvio a due dimensioni autorizzato il 19 dicembre

Il gruppo ha scartato tutti i voti della raccolta M7 precedente e richiesto
di rifarla sulle stesse 420 coppie, con le stesse assegnazioni e probabilità.
La sessione attiva riparte da zero: 101 giudizi e 3 revisioni sono esclusi
dall'analisi corrente e conservati soltanto nel backup locale
`queue-before-dual-labels-20261219.sqlite`. I giudizi storici di sviluppo,
il freeze M5 e tutte le 8.000 predizioni Terra restano originali storici.

Per ogni coppia si registrano **due etichette binarie indipendenti**:
`label` per la joinabilità secondo la rubrica esistente e `semantic_label`
per una relazione tematica concreta e utile tra le colonne nel contesto
delle tabelle. La seconda può essere 1 anche senza join o valori comuni;
stessa lingua, parole comuni o un dominio troppo generico non bastano.
I quattro pulsanti selezionano i due voti; **Salva entrambi i giudizi**
li registra atomicamente. Nessun avanzamento con un solo voto. Storico,
correzioni append-only e controllo di concorrenza si applicano a entrambi.
`final_judgments` espone le due etichette correnti senza sovrascrivere gli
originali. Una correzione cambia una o entrambe nella stessa transazione.

Il vecchio tetto cumulativo di 500 atti è superato dalla richiesta di
rifare la raccolta: 53 atti storici di sviluppo + 104 atti M7 scartati +
420 nuove coppie + 27 correzioni di riserva = **604 invii di coppia**.
Ogni invio corrente contiene due etichette; non va presentato come 500
singoli giudizi binari. I consumi precedenti non vengono azzerati dalla
cancellazione della raccolta attiva. Le quote restano 117/94/93/116,
140 coppie per annotatore. M7 richiede 420 coppie con entrambi i voti.

La futura etichetta tematica di Luna resta separata dalle predizioni Terra;
non è ancora calcolata né visibile agli annotatori. La preparazione offline
è autorizzata come eccezione circoscritta al protocollo precedente: quattro
esempi semantici umani (2+/2−) scelti dalla nuova raccolta M7, fino a tre righe
per esempio; fino a 30 righe e tutte le colonne per le 8.000 coppie, riassunti
preesistenti quando disponibili. Gli stessi quattro casi sono già visti dal
modello e vanno distinti nelle diagnostiche di accordo indipendente. Il divieto
precedente di un secondo giudice riguarda la joinabilità; Luna giudica una
rubrica diversa. Non si autorizzano consenso fra modelli o sostituzione dei
voti Terra. Payload e preflight sono descritti in [LUNA_SEMANTIC.md](LUNA_SEMANTIC.md).
Le stime principali di
joinabilità continuano a usare `label`; `semantic_label` non può sostituirla
nelle analisi o essere confrontata come se avesse la stessa rubrica.

### Campionamento congelato e protocollo precedente

Le quote e i gruppi qui sotto restano invariati. I riferimenti ai due soli
pulsanti e al budget di 500 descrivono la sessione precedente e sono
sostituiti dalle regole correnti sopra riportate.

Dopo aver congelato pool, ranking e predizioni binarie, costruire un unico frame delle coppie di test, aggregando le venti query. Sia A(q) l'unione dei top-10 dei tre motori, **non** l'intero H0 (che contiene i top-30). I quattro strati di audit sono:

| Gruppo | Appartenenza | Predizione Terra | Quota umana iniziale |
|---|---|---:|---:|
| G1 | A(q), top-10 di almeno un motore | 1 | 117 |
| G2 | A(q), top-10 di almeno un motore | 0 | 94 |
| G3 | C(q) fuori A(q) (include rank 11–30 e H1) | 1 | 93 |
| G4 | C(q) fuori A(q) | 0 | 116 |
| Totale | | | 420 |

UI locale disponibile prima dei giudizi di pilot: selezione Luca/Forest/Dragos, due colonne affiancate evidenziate, apertura interna di una tabella alla volta in sola lettura; soli voti 1 Join rilevante (anche con conversioni) e 0 Join non rilevante. Nessun Rimanda, voto altrui o segnale LLM; errori di caricamento bloccano il voto. Salvataggio persistente atomico, ripresa e doppi invii controllati. Distribuire le 420 coppie di audit casualmente: **140 a testa**. Le assegnazioni sono fissate prima dei voti; i gruppi restano ciechi.

Budget umano massimo: **500 atti di giudizio**. Il gruppo ha autorizzato tre
rettifiche 1→0 per confusione fra tabella e colonna: originali conservati,
correzioni append-only e riferimento effettivo 29 positivi/21 negativi.
Contarle prudenzialmente come tre atti aggiuntivi. Per consentire le correzioni
richieste nella UI, il budget corrente è **53 atti già consumati + 420 coppie
nuove + 27 correzioni di riserva = 500**. Le quote iniziali 117/94/93/116
sono ottenute riscalando i pesi 124/100/99/124 con maggiori resti; capacità e
redistribuzioni effettive sono congelate nel manifest M7 prima dei giudizi.
Non spendere automaticamente la riserva in nuove coppie. Tornare indietro
mostra soltanto i propri voti; una modifica effettiva aggiunge una revisione
immutabile e consuma un atto, un retry identico o la riconferma dello stesso
voto non duplicano l'atto. Gli originali rimangono in `judgments`, la storia
in `revisions`, il valore corrente in `final_judgments`. Nessun aggiornamento
retroattivo dei giudizi di sviluppo o del freeze M5. Non modificare voti in
base alle predizioni Terra. La chiusura M7 richiede la raccolta umana reale;
una coda caricata attesta solo la preparazione, non 420 giudizi completati.
Il modello matematico assume
etichette umane finali corrette rispetto alla rubrica; non stima il bias umano.
Annotatori ciechi a predizioni/rank/provenienza; stesso materiale originale e
stessa rubrica. Nessuna scelta manuale dei casi di audit perché interessanti.

Le quote sono indicative. Se un gruppo contiene meno unità della quota, censirlo e redistribuire l'eccedenza fra gli altri gruppi secondo una regola fissata prima dei giudizi umani di test. Saltare solo gruppi vuoti. Garantire almeno una estrazione (preferibilmente molte di più) per gruppo non vuoto. Se l'allocazione cambia, registrare le quote effettive. Estrazione SRSWOR indipendente nei quattro gruppi globali con seed riproducibile, non campionamento separato per ciascuna query. Probabilità di inclusione umana ρ_i = m_g/M_g, dove M_g è il numero di coppie nel gruppo e m_g il campione umano effettivo. Non assumere omogeneità degli errori tra query, fonti o motori. Non sostituire i giudizi non auditati con una pseudo-etichetta corretta.

## 7. Stime, intervalli e report

### Aggiornamento IC approvato: famiglie separate e sensibilità normale

La Precision@10 usa ora una famiglia esatta separata per rubrica: solo
G1/G2 hanno peso non nullo, quindi alpha=0,05 viene ripartito in due
(0,025 per gruppo). I limiti ipergeometrici pesati garantiscono almeno
95% simultaneo sui tre motori di questa metrica. NDCG mantiene la famiglia
originale G1-G4, con una propria copertura almeno 95%. Non si dichiara
95% congiunto sulle due metriche o sulle due rubriche. Gli IC degli errori
mantengono la famiglia originale; gli IC precedenti restano nel JSON.
La modifica è approvata dopo l'esame dei risultati, senza garanzia
selettiva rispetto ad altre possibili scelte post hoc.

Solo per Precision si affianca una sensibilità **normale marginale
approssimata al 95%**, con residui `z_i=a_i*(Y_i-f_i)` e varianza
`sum_g M_g^2*(1-m_g/M_g)*s_g^2/m_g`, divisa per `(Q*10)^2`.
`s_g^2` include tutte le osservazioni audit dello strato, anche gli zeri
fuori dominio. Punti, denominatori, audit e probabilità restano invariati.
Servono condizioni asintotiche per popolazioni finite e residui adeguati;
non si assumono errori omogenei tra query. Non è una copertura esatta o
simultanea. In G2 dell'ibrido/joinabilità i residui osservati sono tutti
zero: l'IC normale può sottostimare l'incertezza. È una deroga limitata
alla sensibilità rispetto alla cautela dell'allegato matematico; gli IC
esatti rimangono principali. Nessuna approssimazione normale su NDCG.

[Report e fonti](archive/EVALUATION_M8_CI_FAMILIES_20261220.md),
[confronto CSV](../results/validation/evaluation-m8-ci-families-20261220/precision.csv).

### Decisione corrente: Precision@10 e NDCG@10

Il gruppo sceglie come metriche correnti **Precision@10 ordinaria** e
**NDCG@10 macro binaria**. Le normalizzazioni precedenti restano archiviate,
senza essere presentate come metriche principali.

Per la Precision di **joinabilità** si esclude esplicitamente la query
T07 (North American Numbering Plan, Area codes), con circa un candidato
joinabile atteso: 19 query, denominatore fisso 190. L'esclusione riguarda
l'intera query e tutte le sue dieci posizioni, non un singolo candidato.
Per la Precision **semantica** restano 20 query e 200 posizioni: T07 non è
scarsa secondo questa rubrica. NDCG resta sulle 20 query per entrambe.
Il pool di 8.000 coppie, gli audit, i gruppi, le probabilità e i voti non
cambiano; non si restringono o ricampionano gli strati dopo l'esclusione.
È una scelta esplicita successiva all'esame dei risultati, non preregistrata.
Il confronto con la Precision sulle venti query rimane negli artefatti.

La Precision si calcola con lo stimatore per differenza sul dominio top-10
delle query ammesse, diviso per Q*10. I suoi IC usano ora i limiti pesati
della famiglia G1/G2 descritta sopra. NDCG conserva punti raw, proiezioni separate e
IC originali; per joinabilità il PPI raw rimane non definito a causa di T08,
mentre il punto proiettato è descrittivo e potenzialmente distorto.

Gli errori dei giudici vengono riportati come FP/FN osservati nell'audit
e come stime dirette HT degli indicatori di errore sul pool:
`FP_hat=sum_S f*(1-Y)/rho`, `FN_hat=sum_S (1-f)*Y/rho`.
La relazione `sum_C f - FP_hat + FN_hat = R_hat_PPI` viene verificata.
Gli errori globali mantengono tutte le 420 osservazioni; sono salvati
separatamente anche quelli nel dominio della Precision di ogni motore.
Gli IC FP/FN derivano dagli stessi quattro IC umani per rubrica.
Per Luna questa scelta differisce dal precedente riepilogo in chat, che
stimava FP come `sum_C f - HT(sum f*Y)`: è uno stimatore alternativo,
non il conteggio HT diretto dei residui PPI. Si conserva la distinzione.

### Ricalcolo normalizzato richiesto dal gruppo dopo M8

Il gruppo richiede di valutare il massimo recuperabile nei primi k posti,
considerando le 8.000 coppie come intero universo sperimentale, con 400
candidate per query. La misura principale aggiunta è la **Capped Recall@k
macro** di BEIR (Thakur et al., NeurIPS 2021, [appendice G](https://arxiv.org/html/2104.08663v4#A7)):
`S_qk = T_qk / min(k,R_q)`, media a pari peso sulle query con R_q>0.
Normalizzando Precision@k rispetto al suo massimo `min(k,R_q)/k` si ottiene
la stessa formula. Precision normalizzata, capped recall e la loro media
armonica F1 sono quindi **alias della stessa quantità**, non tre metriche
indipendenti. NDCG e i risultati ordinari M8 rimangono disponibili invariati.
Questo è un cambiamento di misura autorizzato dopo l'esame dei risultati;
non viene descritto come protocollo preregistrato.

Si riusano totali additivi PPI/HT per query e top-k, senza nuove etichette
o modifiche ai gruppi. Le stime raw sono conservate, anche negative,
fuori range o non definite. Per un punto descrittivo fisicamente coerente,
prima si limita R_q a `[positivi osservati, 400-negativi osservati]`, poi
T_q alla regione compatibile con R_q, risultati effettivi e positivi/negativi
osservati dentro e fuori dal top-k. I conteggi restano frazionari, senza
arrotondamento; la proiezione può introdurre bias e non genera pseudo-voti.
Il censimento LLM-only usa le sue etichette senza proiezione umana.
Quando il limite umano inferiore certifica R_q>=k, il denominatore è noto
essere k anche se il totale raw stimato è inferiore: non si ristima una
quantità già identificata sull'evento simultaneo.

Gli IC riusano lo stesso evento simultaneo umano M8: nessun nuovo test
ipergeometrico. Da T_q in [L_T,U_T], R_q in [L_R,U_R], per R_q>0:
`[L_T/min(k,U_R), min(1,U_T/min(k,max(1,L_R)))]`. Il massimo con 1 usa il
vincolo intero R_q>=1, senza arrotondare le stime puntuali. Se tutte le query
sono note positive si mediano gli estremi. Query certificate R_q=0 sono
escluse e riportate separatamente; se la positività è incerta, si prende
un inviluppo conservativo sulle possibili appartenenze alla media macro.
Un insieme interamente privo di pertinenti dà misura non definita, mai 100%.
Le stime raw non definite per query incluse non vengono eliminate dalla media.
Nel dataset corrente entrambe le rubriche hanno almeno un positivo umano
in ognuna delle venti query: nessuna esclusione è necessaria.
Si rafforzano inoltre i limiti con `capped recall macro >= precision macro`
e, per le query note avere almeno k positivi, con i conteggi aggregati del
loro top-k: il denominatore è esattamente k. Sono conseguenze deterministiche
dello stesso evento, utili per non perdere informazione aggregando per query.

### Estensione M8 autorizzata il 20 dicembre 2026

Questa sezione conserva il protocollo originale M8. La separazione
successiva delle famiglie e l'analisi normale di sensibilità sono
descritte nell'aggiornamento IC all'inizio della sezione 7.

Si valutano separatamente joinabilità (`label`, predittore Terra) e rilevanza
semantica (`semantic_label`, predittore Luna), con gli stessi pool, ranking,
420 giudizi finali e probabilità M7. Per entrambe si conservano stime LLM-only,
HT umano e PPI per differenza. I gruppi restano quelli originali incrociati con
Terra: **non si ricampiona né si riclassifica l'audit in base a Luna**.
Il totale PPI di joinabilità coincide con HT; per Luna, non costante entro
gruppo, anche il totale del pool richiede la formula PPI generica.

Quattro esempi nel prompt Luna provengono dall'audit corrente. Il gruppo ha
autorizzato la PPI semantica assumendo trascurabile questa dipendenza: non è
una proprietà dimostrata e non si rivendica non distorsione design-based per
quel punto stimato. Non vengono rimossi casi dall'audit, alterate le probabilità
o inventate nuove etichette. I quattro casi restano marcati `used_as_fewshot`.

Gli intervalli implementati sono costruiti esclusivamente sulle **etichette
umane e sul disegno SRSWOR originale**, senza residui Luna e senza centrarli
sulla stima PPI. Si costruiscono quattro IC ipergeometrici per rubrica,
Bonferroni separato con α=0,05, e si propagano i limiti pesati a tutte le
metriche. La copertura simultanea almeno 95% riguarda ciascuna rubrica
separatamente e resta una garanzia del disegno umano anche per il target
semantico; non dipende dall'indipendenza del predittore Luna. Non si dichiara
95% congiunto sulle due rubriche, né una garanzia di non distorsione dei
rapporti plug-in. Un punto PPI non deve necessariamente appartenere al suo IC.

La prescrizione storica «al massimo quattro IC» si applica quindi a ciascuna
rubrica, per otto IC di base totali. Le sezioni seguenti descrivono il target
primario di joinabilità, salvo questa estensione esplicita. Per NDCG si
conservano il valore raw (anche `null` se il plug-in non è definito), i totali
per query, gli indicatori di instabilità e una proiezione descrittiva separata
secondo l'allegato matematico. `null` non diventa zero nella media raw.

Riferimento per l'implementazione statistica: [allegato matematico](archive/02_allegato_matematico_v2_1.md). Una sola formula di stima per differenza (HT + PPI) a popolazione finita per totali additivi. Per il totale dei rilevanti, dato che f è costante entro ogni gruppo, coincide con HT stratificato sulle vere etichette umane. Per top-10, DCG e altri domini utilizzare la formula pesata generica, senza applicare un unico tasso di errore a ciascuna query.

Costruire **quattro intervalli ipergeometrici di base** sui veri rilevanti dei gruppi G1–G4 (meno se gruppi vuoti/censiti). Bonferroni con α=0,05, distribuito fra i gruppi non censiti, per una copertura simultanea ≥95%. Per derivare limiti su top-k, query e DCG, utilizzare i conteggi veri già auditati, il minimo/massimo di rilevanti ancora sconosciuti e i pesi di appartenenza/posizione. Non generare centinaia di intervalli separati né assumere errori costanti all'interno dei gruppi. Le formule esatte e lo pseudocodice sono nell'allegato. Nessun secondo passaggio ipergeometrico per risalire al corpus, niente bootstrap, niente inferenza bayesiana.

Metriche ufficiali principali a k=10, secondariamente k=5: Precision macro con denominatore fisso Qk (coincide con la precision sulle Qk posizioni, contando mancanti come 0), **candidate-set Recall micro**, F1 micro, NDCG macro binaria. Il top-30 permette di esplorare più candidati e, facoltativamente, calcolare k=20,30 solo se i ranking sono sufficientemente lunghi o si fissa una convenzione per le posizioni mancanti. Non rendere obbligatorio k=30. A k=5,10 le posizioni mancanti contribuiscono 0, senza candidati fittizi o sostituzioni; recall/F1/NDCG usano i soli risultati effettivi nel pool comune. Fissare prima del test la convenzione per R_q=0 (NDCG=0 e recall=0 se riportata per query; micro recall non definita se totale R=0). Per NDCG stimare DCG e IDCG per query, mai usare l'ideale del singolo ranking. Segnalare instabilità/denominatori nulli e non nascondere eventuali stime additive fuori range; distinguere stime raw e versioni vincolate se usate. Intervalli condizionati alle venti query e ai pool congelati: non includono variabilità di selezione delle query o mancati rilevanti fuori C. Non si promettono intervalli stretti; l'ampiezza è un risultato del benchmark.

Report principale: tre motori × quattro metriche, stime LLM-only, stime corrette, IC 95% simultanei, conteggi di scarto delle proposte manuali, dimensioni pool, conteggi di audit, costi e limiti. I confronti sono appaiati sulle stesse query. Non chiamare la pooled recall recall globale: per un top-k interamente in C, la vera pooled recall è ≥ recall globale (quando definite); la stima corretta non è automaticamente un limite superiore certo. L'eventuale curva di saturazione del pool è diagnostica facoltativa, non prova di completezza.

### Ablation finale B: contesto della tabella

Dopo la valutazione principale usare tutte le venti query approvate prima dei rispettivi giudizi, ciascuna con almeno 10 risultati nei due motori di base; la vecchia quota 3+3 è sostituita dalla selezione manuale corrente. Ricalcolare nel medesimo pool da 400 il ramo testuale completo `header^3,label^3,type,title,description` e quello `header^3,label^3,type`. Mantenere query testuale, embedding, punteggi vettoriali, boost rimanenti e RRF=60. Riutilizzare predizioni e audit; applicare HT/PPI generico e i limiti pesati ai nuovi ranking senza ricostruire i gruppi. Precision, pooled Recall, F1 e NDCG a k=5,10; IC derivati dallo stesso evento simultaneo, potenzialmente ampi. Nessun nuovo giudizio o embedding. La conclusione riguarda il ramo testuale: i vettori conservano il contesto originario. Nessuna ablation sulla rimozione dei valori.

## 8. Implementazione minima e artefatti

Integrare nel repository, riutilizzando lettura Parquet, indici e manifest esistenti. Moduli suggeriti: `experiments/pooling.py`, `llm_judge.py`, `human_audit.py`, `estimators.py`, `metrics.py`; configurazione YAML. Nessuna modifica ai motori se non necessaria al confronto coerente (puro semantico, esclusioni, ranking). Conservare:

- `manifest.json`: snapshot, commit effettivo, versioni indici/KG/cluster, configurazione, seed, hash prompt/evidenza, split pilot/test, quote e budget, criterio di scelta manuale e riferimenti alle mappe esistenti; eventuale studio opzionale della granularità separato.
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
| Costruzione del secondo strato H1 | Definita: top-500, strati disgiunti, quote 75/20/5 e conteggi N_h/n_h |
| Parquet locali, ID e copertura degli indici | Verificati in M1; input riattestati per M4 senza rigenerazioni |
| Ibrido | RRF testuale+vettoriale; parametri fissati in M4; rubrica e payload da congelare nel pilot |
| Terra | gpt-6.1-terra, low; pilot ≤2 USD; costo effettivo/retry/token da misurare |
| Quote umane effettive | Adattare solo a dimensioni note e budget prima dell'audit |
| Query di test, target 400, top-30 | Venti sorgenti approvate, una misura numerica con unità; almeno 430 ID distinti; H1 fuori da tutto H0; sviluppo su coppie esterne ai 2.000 test |
| Cluster e sottocluster | Mappe esistenti registrate prima dello screening e congelate con i pool; studio M2b opzionale finale |
| Unico GPT Terra, 10 few-shot, 500 giudizi umani | Concordati |
| Recall globale, residuale, inferenza su nuove query | Fuori scope |
| Due giudici, consenso, fine-tuning, Neyman, HT a due fasi, MCMC, bootstrap | Eliminati dal protocollo minimo |

## 10. Riferimenti scientifici (PDF originali)

Tre riferimenti da allegare alla nuova chat, con due precedenti aggiuntivi opzionali. I link sono quelli già discussi; i PDF non sono incorporati in questo Markdown.

1. Fisch et al. (2024), *Stratified Prediction-Powered Inference for Hybrid Language Model Evaluation*, NeurIPS: https://arxiv.org/pdf/2406.04291 — correzione PPI e stratificazione. Le formule di questo progetto sono l'adattamento a popolazione finita, non gli IC asintotici del paper.
2. Oosterhuis et al. (2024), *Reliable Confidence Intervals for Information Retrieval Evaluation Using Generative A.I.*, KDD: https://arxiv.org/pdf/2407.02464 — correzione di metriche IR tramite valutazione umana; impostazione diversa dai nostri audit di coppie.
3. *LakeBench: A Benchmark for Discovering Joinable and Unionable Tables in Data Lakes*, PVLDB (2024): https://www.vldb.org/pvldb/vol17/p1925-chai.pdf — contesto benchmark e pooling di fonti.

Opzionali: *Overview of the TREC 2010 Legal Track*, https://trec.nist.gov/pubs/trec19/papers/LEGAL10.OVERVIEW.pdf (pooling e campionamento); *Assessor Error in Stratified Evaluation*, https://user.eng.umd.edu/~oard/pdf/cikm10.pdf (audit di annotatori inaffidabili). Non affermare che i paper dimostrino la completezza del nostro pool o utilizzino esattamente il nostro IC finito-campionario.
