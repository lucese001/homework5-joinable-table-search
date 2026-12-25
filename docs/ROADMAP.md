# Roadmap del progetto · valutazione Joinable Table Search

Aggiornata il 25 dicembre 2026. Sostituisce `01_protocollo_joinable_table_search_v2_1.md`.
I contratti conservati e aggiornati sono in [EVALUATION_DESIGN.md](EVALUATION_DESIGN.md);
formule e dimostrazioni nello [storico matematico](archive/02_allegato_matematico_v2_1.md), da consultare per i task pertinenti.
Le cifre di pianificazione non sono risultati sperimentali. Configurazione approvata: [config/evaluation.json](../config/evaluation.json). Giudice unico della joinabilità **gpt-6.1-terra**, reasoning **low**; l'estensione tematica Luna ha configurazione e artefatti separati. Si procede una milestone o parte alla volta, con riepilogo prima di proseguire.

## Stato e regole di avanzamento

**Consolidamento dei branch richiesto il 25 dicembre:** `main` integra la
versione autorevole `analisi-dataset` al checkpoint `4e97c50` e la cronologia
del vecchio `analysis/tables-ai-20261211` (`e6cd422`). I risultati di quel
branch erano già stati importati selettivamente dal commit `d80c8e4`:
il merge ne conserva tutti i commit senza ripristinare il vecchio codice,
ranking o protocollo. Gli altri branch locali e remoti sono già antenati
della versione di riferimento. Su successiva richiesta sono stati eliminati
i riferimenti dei vecchi branch, conservando tutti i commit in `main`.

**Versione e organizzazione confermate dal gruppo:** il codice applicativo
di `main` coincide con l'ultimo checkpoint `analisi-dataset`, `4e97c50`.
Streamlit era già presente in quel checkpoint e non è stato reintrodotto
dal merge. Il confronto riguarda i contenuti dei file: la cronologia resta
conservata. Le sole aggiunte operative riguardano l'export umano e i suoi test.

Su richiesta esplicita, l'[archivio umano](../results/validation/human-evaluations-20261225/README.md)
versiona i dati prima conservati soltanto in locale: 420 coppie audit più
270 top-10, disgiunte, con 1.380 etichette finali. Le sole due cartelle sono
`pilot/` e `finale/`: ciascuna contiene `valutazioni.json` e CSV con joinabilità
e semantica sulla stessa riga. Il pilot usa i 50 voti ripetuti a due rubriche;
i 50 voti di sviluppo originari, a sola joinabilità, restano nello storico.
I due `storico.json` conservano i nove snapshot completi, originali e revisioni,
incluse le copie precedenti a rettifiche, riavvio e importazione Forest.
Inclusi export Forest originale, ricevute, assegnazioni e manifest convertiti
in JSON. Nessun nuovo Parquet, database operativo, chiave API o risposta LLM.
I database locali sono letti senza modificarli. Verificati tutti i record
esportati, le catene delle revisioni, 424+271 ricevute sulle celle originali,
gli hash e la copertura umana di tutte le 481 coppie dell'unione top-10.
Suite offline dopo il riordino: 494 test passati, 7 integrazioni escluse e un
avviso Starlette/httpx preesistente. Cinque casi verificano lettura coerente
del WAL senza modifiche, conservazione di originali/revisioni, separazione
dagli store del corpus e associazione delle due etichette allo stesso evento.
Confrontati tutti i nove snapshot, gli allegati e le etichette finali con
l'archivio precedente: nessun dato perso. Verificati i due file JSON/CSV e
l'assenza di altre sottocartelle. Non è stata eseguita una verifica live Elasticsearch.
Non sono nuove annotazioni né un ricalcolo del metodo o delle metriche.
Prossimo passo: revisione dei risultati e della presentazione con il gruppo;
questo consolidamento non conclude M9/M10.

**Esempio di colonna mal formattata:** dopo la slide3 è stata inserita una
copia della stessa slide, con titolo e statistiche invariati. Su richiesta
successiva l'immagine è sostituita da una tabella nativa modificabile
bilanciata di6righe×6colonne:5proprietà e5elementi, intestazioni comprese.
L'estratto Lanthanide/Chemical element conserva36celle originali verificate.
[Fonte e verifica visiva](../demo/valutazione/bad-column-20261221/README.md).
Prossimo passo: revisione della presentazione con il gruppo.

**Revisione matematica dell'approfondimento IC:** la stessa slide nascosta
ora espone variabili binarie, inclusione casuale, Horvitz–Thompson,
correzione PPI, IC ipergeometrici, disuguaglianza di Bonferroni e
propagazione alla Recall. Formule LaTeX come immagine, note complete con
esempio numerico e limiti. Distinti modello binario delle etichette e
inferenza del disegno condizionata ai voti realizzati; metodo invariato.
[Asset e verifica visiva](../demo/valutazione/ci-hidden-20261221/README.md).
Prossimo passo: revisione della presentazione con il gruppo.

**Approfondimento IC aggiunto il 21 dicembre:** slide nascosta nell'appendice
Google Slides, subito dopo la derivazione gaussiana, con il percorso umano
→ ipergeometrica e Bonferroni → totale dei positivi → Recall lessicale.
Esempio join: P in [1.687; 2.811], Recall@10 6,95% con IC [5,41%; 9,01%].
Note del relatore con HT/PPI, non distorsione dei totali, limiti dei rapporti,
dipendenza dei quattro few-shot Luna e copertura separata per rubrica.
Verificati stato nascosto, contenuti e rendering; nessun nuovo esperimento.
[Ricevute e note](../demo/valutazione/ci-hidden-20261221/README.md).
Prossimo passo: revisione della presentazione con il gruppo.

**Esempi e incrementi LLM aggiornati il 21 dicembre:** la slide delle omissioni
top-10 mostra tre colonne native, French sorgente comune e Constellation di
Cosmic Call e Stargate (device), con quattro celle originali verificate e
rank conservati. La slide NDCG LLM-only mostra dodici incrementi verdi
preceduti da `+`, in punti percentuali rispetto ai corrispondenti punti
umani/PPI, calcolati prima dell'arrotondamento. Verifiche visive concluse;
[fonti e ricevute](../demo/valutazione/columns-llm-deltas-20261221/README.md).
Prossimo passo: revisione della presentazione con il gruppo.

**Revisione grafica Recall del 21 dicembre:** nelle due slide Google Slides
della Recall rimane solo @10. Sotto i tre motori compare il massimo stimato
del ranking ideale nel pool, comune ai motori: 8,8% join e 5,3% semantica.
La copia con intervalli conserva gli IC dei motori e aggiunge limiti
conservativi del massimo dallo stesso evento umano al 95% per rubrica.
[Fonti, formula e verifica visiva](../demo/valutazione/recall-top10-20261221/README.md).
Le metriche originali e gli export precedenti sono conservati; prossimo
passo: revisione della presentazione con il gruppo.

**Presentazione dei risultati preparata il 21 dicembre:** su richiesta del
gruppo esclusa l'ablation dal lavoro corrente e dalla presentazione. Sezione da
circa dieci minuti su diciassette slide consecutive e sette approfondimenti nascosti;
tre copie query con tabelle native di cinque valori (Naroa Agirre, Megacity,
Area codes), senza conteggi di distinti; grafico delle provenienze effettive
del pool; Precision e Recall in slide separate, con lo stesso confronto
@10/@20 e i pannelli Join/Semantica della NDCG; formule classiche TP/FP/FN
e copie consecutive che mostrano gli intervalli non degeneri;
slide PPI con tre punti sul metodo, articolo compatto e copia successiva
con le due colonne del falso positivo semantico senatori/fiori statali;
esempi verificati, PPI/FP/FN, NDCG prima metrica, IC presenti dove non nulli
e derivazione gaussiana con limiti. [Presentazione e verifiche](../demo/valutazione/README.md).
Il riferimento HW5 e il vecchio PowerPoint sono conservati; consegnate una
copia Google Slides integrata, ora di 49 slide, verificata anche tramite
rendering. L'ultima revisione aggiorna soltanto Google Slides; gli export
PowerPoint precedenti sono conservati. Nessun
nuovo esperimento o giudizio; questo non completa automaticamente M9/M10.

**Censimento top-10 e ricalcolo conclusi il 21 dicembre:** 270/270 nuove
coppie, una revisione conservata, 690 coppie umane complessive e 1.380
etichette finali. Le 481 coppie dell'unione top-10 sono ora tutte censite;
l'audit casuale originale della coda resta di 209 coppie. Precision@10
esatta per entrambe le rubriche; NDCG@10 semantica esatta. La NDCG@10
di joinabilità conserva l'incertezza dell'ideale per T07/T18/T19.
Ricalcolate le quattro metriche a k=10,20, mantenendo l'esclusione T07
dalla sola Precision di joinabilità. [CSV](../results/validation/evaluation-after-top10-census-20261221/metrics.csv),
[JSON e diagnostiche](../results/validation/evaluation-after-top10-census-20261221/metrics.json),
[attestazione](../results/validation/evaluation-after-top10-census-20261221/complete.json).
Le vecchie metriche restano conservate. G1/G2 sono censimenti (rho=1);
G3/G4 mantengono le probabilità M7 e hanno IC ipergeometrici al 97,5%
ciascuno, almeno 95% simultaneo separato per rubrica. Gli IC gaussiani
della Precision@20 hanno varianza residua osservata zero nella coda e
non sono usati come garanzia di certezza. Verificate 271 ricevute originali,
24 totali PPI indipendenti con frazioni e gli hash degli input invariati;
54 test pertinenti passati, quattro nuovi casi sul censimento e sull'IDCG.
Nessuna annotazione simulata sulla coda reale, chiamata LLM o ablation.
Prossimo passo: consolidare il report e rivedere la presentazione con il
gruppo. L'ablation del contesto non è più richiesta nel lavoro corrente.

**Completamento umano delle top-10 richiesto dal gruppo il 20 dicembre:**
preparata e poi completata una coda supplementare con le 270 coppie mancanti, tutte assegnate
a Luca. L'unione dei tre ranking contiene 481 coppie distinte per
`(query_id, candidate_column_id)`, 211 già coperte dai giudizi finali M7.
Le 270 nuove coppie hanno entrambi i voti dal 21 dicembre. Coda e manifest separati in
`results/validation/local/evaluation/top10-completion-20261220/`;
[avvio e controlli](README.md#completamento-umano-delle-top-10).
L'audit probabilistico originale e le metriche M8 restano conservati.
Questa estensione censisce la testa: non aggiunge estrazioni SRSWOR ai
quattro gruppi originali. Nessun ricalcolo M8 o avvio dell'ablation in questo task.
Preparazione verificata: 600 posizioni di ranking, 481 coppie uniche,
270 mancanti disgiunte dai 420 giudizi finali; hash audit originale invariato,
evidenze e API a doppia rubrica su porta 8506 funzionanti. Sei nuovi test;
suite offline **485 passati**, sette integrazioni deselezionate. Nessun voto
reale scritto dai controlli, nessuna chiamata a modelli o modifica agli indici.

**Aggiornamento IC M8 concluso:** famiglie esatte separate per Precision
(G1/G2) e NDCG (G1-G4), almeno 95% sui tre motori entro ciascuna
metrica/rubrica, senza copertura congiunta tra famiglie. Sensibilità
normale marginale solo per Precision, approssimata e con avviso per
varianza residua osservata zero in G2 ibrido/joinabilità. Punti, NDCG e
errori invariati; IC storici conservati. [Report corrente](archive/EVALUATION_M8_CI_FAMILIES_20261220.md),
[CSV](../results/validation/evaluation-m8-ci-families-20261220/precision.csv).
Dodici nuovi test, 90 confronti numerici indipendenti, 104 input invariati
e riproduzione identica. **479 test offline passati**, sette integrazioni
deselezionate. Nessun avvio M9, nuova annotazione o chiamata API.

**Decisione M8 corrente:** Precision@10 ordinaria e NDCG@10. T07 esclusa
dalla sola Precision di joinabilità (19 query, 190 posizioni); Precision
semantica e NDCG di entrambe le rubriche sulle venti query. Gli errori
globali restano sull'intero audit di 420 coppie, con FP/FN HT diretti
coerenti con la correzione PPI. [Report](archive/EVALUATION_M8_SELECTED_20261220.md),
[metriche](../results/validation/evaluation-m8-selected-20261220/metrics.csv),
[errori](../results/validation/evaluation-m8-selected-20261220/errors.csv).
Le normalizzazioni precedenti sono conservate come storico. M9 non avviata.
467 test offline passati, sette integrazioni deselezionate; undici nuovi
test, 182 confronti indipendenti, 102 input invariati e riproduzione
identica. Nessuna chiamata API o nuova annotazione.

**Ricalcolo normalizzato M8 concluso su richiesta del gruppo:** universo
di 8.000 coppie, 400 candidate/query; Capped Recall macro e precision
normalizzata coincidono, così come la loro F1. NDCG invariata. Generazione
separata con punti raw/proiettati, IC e baseline ordinaria conservata.
[Report](archive/EVALUATION_M8_NORMALIZED_20261220.md),
[JSON](../results/validation/evaluation-m8-normalized-20261220/metrics.json),
[CSV](../results/validation/evaluation-m8-normalized-20261220/metrics.csv).
22 nuovi test mirati, **456 test offline passati**, sette integrazioni
deselezionate, 5.928 confronti indipendenti e 102 input invariati;
ripetizione offline identica. Nessuna nuova chiamata a modelli o
annotazione. M9 non avviata.

**M8 conclusa il 20 dicembre:** entrambe le rubriche, tre motori e quattro
metriche a k=5,10; stime LLM-only/PPI/HT, raw, proiezioni esplicite e IC
simultanei separati per rubrica. [Risultati JSON](../results/validation/evaluation-m8-20261220/metrics.json),
[CSV](../results/validation/evaluation-m8-20261220/metrics.csv) e
[report di chiusura](archive/EVALUATION_M8_20261220.md).
434 test offline passati, 2.376 confronti indipendenti, 97 input invariati
e ripetizione offline identica. Prossimo passo M9, non avviato.

**M7 conclusa il 20 dicembre:** 420/420 coppie, 140 per annotatore, ognuna
con joinabilità e rilevanza semantica binarie. Importati i 140 originali e
la revisione di Forest; tre revisioni locali e tutti gli originali di Luca
e Dragos conservati. [Report di chiusura](archive/EVALUATION_M7_COMPLETE_20261220.md)
e [attestazione aggregata](../results/validation/evaluation-m7-completion-20261220.json).
407 test offline passati, 424 ricevute delle evidenze e 50 artefatti congelati
verificati; la ripetizione dell'importazione non aggiunge righe.

La ripetizione del pilot a due dimensioni è conclusa, 50/50 coppie
(Luca 17, Forest 17, Dragos 16). Task e avvio dedicati ritirati; database
e voti restano locali. Questi 50 invii aggiuntivi portano il massimo
cumulativo da 604 a 654 senza modificare la calibrazione M5. La coda M7
conserva il proprio registro: 581 atti su 604; includendo il pilot ripetuto
sono 631 su 654, con la stessa riserva residua di 23 correzioni.

**M7 riavviata su richiesta del gruppo:** stessa coda di 420 assegnazioni,
zero voti attivi iniziali; due etichette indipendenti per coppia (joinabilità
e rilevanza semantica). I precedenti 101 voti M7 e 3 revisioni sono archiviati
localmente ed esclusi dal riferimento corrente. Terra e pilot M5 conservati;
Luna tematico mantiene output locali validati e consolidati durante M8:
[pacchetto e verifiche](LUNA_SEMANTIC.md).
Le [evidenze aggregate](../results/validation/evaluation-luna-semantic-preparation-20261219.json)
attestano la preparazione originaria di 8.000 coppie, quattro esempi e zero
chiamate API a quel checkpoint; non attestano gli output successivi.
Il riavvio sostituisce il vecchio limite
di 500 con un massimo cumulativo di 604 invii di coppia, inclusi storico,
nuova raccolta e 27 correzioni. Dettagli nel disegno, sezione 6.
Evidenze del riavvio e delle verifiche: [attestazione](../results/validation/evaluation-m7-human-restart-20261219.json).

Branch di setup: `setup/roadmap-valutazione`. Checkpoint M1b sul nuovo branch
`analisi-dataset`, creato da `80dad56`. Setup e checkpoint M1/M2a eseguiti senza
pull o merge. Il 19 dicembre il gruppo ha autorizzato l'integrazione con `main`
dopo la PR #6 di Forest; `analisi-dataset` riparte dalla base comune integrata.
Gli artefatti locali e le modifiche preesistenti restano separati dal lavoro di questa roadmap.
Le [quattro nuove query indicate dopo M6](../analysis/QUERY_SELECTION_ADDITIONS_20261219.md)
e le undici proposte successive sono approvate: **20 query totali** nel
[registro operativo](../analysis/TEST_QUERIES_20_20261219.csv). Gli originali
della campagna conclusa rimangono congelati; l’estensione riusa ranking, pool
e predizioni delle prime cinque. Il gruppo ha confermato Terra prima
dell’audit; nessun passaggio al campionamento pre-Terra.
Sono stati trovati e considerati i **3** nuovi documenti confermati dal gruppo:
protocollo (sostituito), allegato matematico e guida di trasferimento (ora nello storico).

La documentazione corrente è limitata a README, roadmap, PRD e disegno della
valutazione. Lo storico e i file fuori da `docs/` non sono letture obbligatorie
generali: si consultano solo quando servono al task, secondo `AGENTS.md`.

Per ogni milestone aggiornare questa tabella e il registro in fondo nello stesso commit
del lavoro: stato, valori misurati rispetto ai criteri, dati/snapshot, comando, evidenze,
limiti e prossimo passo. Usare `da fare`, `in corso`, `completato`, `bloccato`;
`opzionale differito` per gli extra finali.
Completare una fase solo con evidenze verificabili. Non confrontare una nuova baseline
con quella storica senza dichiarare il cambio di metodo.

| ID | Obiettivo e dipendenze | Criteri misurabili di completamento | Evidenza prevista | Stato |
|---|---|---|---|---|
| M0 | Setup e disegno prima del codice | Branch dedicato; 3 documenti esaminati; roadmap, Mermaid e contratti coerenti; nessun pull | Questa roadmap, diagramma, diff Git; controllo screening e slide di metodo | completato |
| M1 | Verificare identità e copertura degli input (M1a + M1b) | Tutte le fonti usate riconciliate con snapshot/manifest/indici; ID colonna e tabella risolvibili; difetti bloccanti = 0 | [Attestazione M1](archive/EVALUATION_M1B_20261219.md), inventario e verifica live separata: zero difetti bloccanti | completato |
| M1a | Configurazione, contratti e inventario locale in sola lettura | Coerenza manifest/snapshot, conteggi Parquet/SQLite, riferimenti indici/KG/cluster/gerarchia; controlli su fixture prima dei dati reali | [Esito M1a](archive/EVALUATION_M1A_20261218.md): 49 controlli metadati passati, 16 test mirati passati | completato |
| M1b | Completare M1 prima di M2 | Hash completi, archivio embedding e risoluzione ID tra fonti verificati; identità UUID/mapping/conteggi live dei 4 indici attestata separatamente | [Esito M1b](archive/EVALUATION_M1B_20261219.md): 79 controlli full, 49 metadati ripetuti, 20 controlli live passati; 143 frammenti embedding verificati | completato |
| M2 | Studio delle configurazioni di cluster e KG, extra opzionale finale | Tutte le configurazioni della griglia confrontate con campione fisso, almeno 3 seed; report dimensioni e qualità per livello; scelta o rifiuto motivato per ogni padre | [M2a conclusa](archive/EVALUATION_M2A_20261219.md); M2b differita dopo la campagna principale, senza bloccare M3 | opzionale differito |
| M2a | Studio su campione deterministico, senza attivazione | 6 k padri, 2–8 figli per padre quando ammissibili, 4 risoluzioni KG, 3 seed e tutte le coppie ARI; dimensioni/qualità/costi e rifiuti tracciati | [Piano](../analysis/M2_PLAN_20261219.md), [report](archive/EVALUATION_M2A_20261219.md), aggregato e grafici; 12 fixture passate | completato |
| M2b | Studio full opzionale, dopo la campagna principale e M2a | Perimetro/tempo/RAM/disco concordati; valutazione a ID fissi separata dal training con cap esplicito; generazione separata validata senza attivazione automatica | [Piano congelato](#piano-m2b-e-preflight) e [preflight storico](../results/validation/evaluation-m2b-preflight-20261219.json); risorse da rivalutare prima dell'extra | opzionale differito |
| M3 | Scelta manuale iniziale delle query e screening, dopo M1 | 5 test approvate; sviluppo sulle stesse sorgenti con coppie disgiunte; quote precedenti sostituite dalla scelta del gruppo; unione fonti ≥430 ID validi distinti per query; tutte le proposte/scarti tracciati | [Registro definitivo delle cinque query](../analysis/TEST_QUERIES_20261219.md); capienza e top-10 verificate | completato |
| M4 | Campagna iniziale: allineare motori, costruire 5 pool test e sviluppo separato | 3 motori definiti; 2.000 coppie test + 50 sviluppo disgiunte; esclusione intera tabella sorgente; lessicale ordinato uguale a Brute Force sulle fixture; 400 coppie/query; H0∩H1 vuoto; top-500 e strati H1 disgiunti 75/20/5; tutti i top-30 disponibili in H0 | [Report M4](archive/EVALUATION_M4_20261219.md), [attestazione](../results/validation/evaluation-m4-20261219.json), 346 test offline | completato |
| M4u | UI prima dei giudizi umani di pilot | App locale; Luca/Forest/Dragos; 2 colonne affiancate, tabelle apribili internamente, soli voti 0/1; salvataggio e ripresa verificati | [Report M4u](archive/EVALUATION_M4U_20261219.md), fixture e browser su copia isolata; coda 50 coppie, zero giudizi reali al checkpoint | completato |
| M5 | Pilot Terra e congelamento, dopo M4 e M4u | Confronto iniziale 0/10, poi quattro esempi 2+/2− richiesti dal gruppo sulle stesse 40 coppie; spesa totale ≤2 USD incluse ripetizioni; proiezione su 2.000 coppie; configurazione finale congelata | [Report M5](archive/EVALUATION_M5_20261219.md): 36/40 accordi con quattro esempi, costo pilot cumulativo 0,1080245 USD, freeze a 4 | completato |
| M6 | Campagna iniziale: ranking e annotazioni di test, dopo M5 | 5 pool ×400 =2.000 coppie; predizioni binarie complete al 100%; duplicati =0; ranking immutati; originali conservati | [Report M6](archive/EVALUATION_M6_20261219.md), [attestazione](../results/validation/evaluation-m6-20261219.json); 982 positivi/1.018 negativi automatici, 1,5289 USD, 368 test offline | completato |
| M3–M6 estensione | Aggiungere le 15 query approvate conservando la baseline | 20 pool da 400, 6.000 nuove predizioni, riuso esatto delle 2.000 precedenti; zero duplicati/irrisolti | [Report](archive/EVALUATION_M7_20261219.md): 24 job Batch, costo aggiuntivo 4,548068 USD, 375 test offline | completato |
| M7 | Audit umano cieco sulle 20 query, dopo Terra completo | 4 gruppi esaustivi/disgiunti; quote e assegnazioni conservate; 420 coppie, 140 a testa, ciascuna con joinabilità e rilevanza semantica; originali e revisioni append-only, budget verificato | [Chiusura](archive/EVALUATION_M7_COMPLETE_20261220.md), [attestazione](../results/validation/evaluation-m7-completion-20261220.json): 420/420 coppie, 840 etichette binarie, quattro revisioni; 424 ricevute, 50 artefatti congelati e idempotenza verificati; 407 test offline | completato |
| M8 | Stime e verifica matematica, entrambe le rubriche | Precision@10 ordinaria, T07 esclusa solo per joinabilità; NDCG@10 su venti query. IC esatti separati G1/G2 per Precision, G1-G4 per NDCG, ciascuna famiglia almeno 95%; sensibilità normale marginale della sola Precision con cautela sui residui rari. Errori FP/FN HT diretti invariati; baseline conservate | [Report corrente](archive/EVALUATION_M8_CI_FAMILIES_20261220.md), [metriche](../results/validation/evaluation-m8-ci-families-20261220/metrics.json), [protocollo metriche](archive/EVALUATION_M8_SELECTED_20261220.md), [baseline](archive/EVALUATION_M8_20261220.md) | completato |
| M9 | Report della campagna, dopo M8 | Confronti appaiati, pooled recall dichiarata; risultati per categorie descrittivi; selezione manuale e unica query di misura numerica dichiarate come limiti; costi/deficit/IC ampi riportati | Report con manifest e limiti | da fare |
| M9a | Ablation contesto, dopo valutazione principale | 20 query approvate prima dei rispettivi giudizi, almeno 10 risultati per i due motori di base; ranking nel medesimo pool da 400; titolo/descrizione esclusi solo dal ramo testuale; embedding e giudizi riusati | Metriche appaiate e IC con audit originale | da fare |
| M10 | PPT finale, ultimo passo dopo M9 e M9a | Slide su matematica, valutazione ed evidenze effettive; numeri rintracciabili; nessun risultato inventato | `demo/valutazione/valutazione.pptx` e sorgente riproducibile | da fare |
| M11 | Integrazione Git dopo verifica | Roadmap aggiornata; commit pertinenti; push branch verificato; successivo merge senza perdere modifiche locali | Commit e riferimento remoto | da fare |

## Processo di valutazione

Disegno approvato prima dell'implementazione · 18 dicembre 2026.
Le attività sono nella [roadmap](ROADMAP.md), con [configurazione Terra](../config/evaluation.json).

```mermaid
flowchart TD
    S[Branch dedicato e configurazione Terra] --> INPUTS[M1: identità e copertura degli input]
    INPUTS --> BASE[Registrare versioni esistenti di cluster e KG per la campagna]
    BASE --> Q[Il gruppo sceglie manualmente 5 query test approvate, sviluppo sulle stesse sorgenti]
    Q --> N[Registrare cardinalita, hit e assenza di query numeriche]
    N --> R[Lessicale, semantico puro, ibrido: stessa esclusione tabella sorgente]
    R --> V{Unione fonti e residuo almeno 430 ID validi distinti?}
    V -- No --> D[Registrare deficit o errore; nuova scelta manuale prima del freeze]
    D --> Q
    V -- Sì --> H0[H0: unione deduplicata dei top-30 dei tre motori]
    H0 --> H1[H1 fuori da H0: strati disgiunti, 75% motori, 20% ausiliarie, 5% residuo]
    H1 --> P[Pool comune di 400 coppie per query, top-10 tutti inclusi]
    P --> UI[UI locale Luca, Forest e Dragos, persistenza dei voti]
    UI --> PIL[Pilot Terra: 0 e 10, poi 4 esempi sulle stesse 40 coppie umane]
    PIL --> COST[Token e costi entro 2 USD, proiezione su 2.000 coppie]
    COST --> F[Scelta del gruppo e freeze di metodo, query, pool, prompt e ablation]
    F --> L[Unico giudice Terra: predizioni binarie sulle 2.000 coppie test]
    L --> EXT[Il gruppo approva 15 aggiunte: riuso immutato delle prime cinque]
    EXT --> EP[Pool esteso: 20 query, 8.000 coppie, stesso metodo]
    EP --> EL[Terra sulle sole 6.000 nuove coppie, prompt M5 congelato]
    EL --> G[Quattro gruppi su 8.000 coppie: top-10 sì o no, predizione 1 o 0]
    G --> A[Audit cieco SRS: 420 coppie, 140 a testa, 27 correzioni di riserva]
    A --> LUNA[Luna semantico: 8.000 etichette; quattro esempi audit, dipendenza assunta trascurabile per il punto PPI]
    LUNA --> T[HT e PPI per entrambe le rubriche, gruppi Terra originali]
    T --> CI[Quattro IC umani ipergeometrici per rubrica e Bonferroni: almeno 95% simultaneo separatamente]
    CI --> M[Precision a 10: joinabilita su 19 query senza T07, semantica su 20; NDCG a 10 su tutte le query; baseline conservate]
    M --> REPORT[Report: stime raw e corrette, IC, costi, categorie e limiti]
    REPORT --> AB[Ablation contesto nel ramo testuale: 20 query e pool esteso]
    AB --> PPT[PPT finale su matematica e valutazione con sole evidenze disponibili]
    PPT --> END[Verifica, push del branch e successiva integrazione concordata]
    END -. Extra opzionale .-> EXTRA[M2b: studio delle configurazioni di cluster e KG separato dalla campagna]
```

La soglia 430 riguarda l'unione delle fonti abilitate, dopo esclusioni e deduplicazione;
400 è il numero di coppie annotate per query. La presenza di 430 ID non garantisce
la rilevanza di nessuno di essi. H1 esclude un candidato presente nel top-30 anche
di un solo motore, qualunque sia la fonte che lo propone.

Ogni checkpoint aggiorna la roadmap nello stesso commit. Il push avviene soltanto
alla conclusione della milestone, dopo le verifiche pertinenti, mai per sottotask.
Si procede una parte alla volta; pull e merge
si eseguono soltanto quando concordati, come nell'integrazione del 19 dicembre.

Le fasce di hit lessicali sono 0, 1–99, 100–999, ≥1000. Sono ammessi ranking corti
o vuoti validi: le posizioni mancanti contribuiscono zero senza risultati sostitutivi.
Un guasto non equivale a lista vuota. Il residuo è contabile ma ignoto per rilevanza.
Le probabilità di costruzione del pool non pesano le metriche: gli IC restano sul
pool congelato, con probabilità dell'audit. Le fonti possono cambiare l'ampiezza,
non richiedono ulteriori IC di base.

L'ablation usa le venti query approvate prima dei rispettivi giudizi di test;
si esegue alla fine sulle stesse 400 candidate, riusando embedding, predizioni e
audit. Titolo e descrizione sono disattivati solo nel ramo testuale. Nessuna
rimozione dei valori e nessuna nuova annotazione.

Il diagramma rappresenta dipendenze: ranking e pool sono congelati in M4;
il pilot si conclude prima delle predizioni sulle coppie di test. Non si scelgono query o versioni delle fonti ausiliarie
in base alle etichette di test. Lo studio opzionale finale non modifica
retroattivamente ranking, pool o metriche. Query manuali e pool finiti limitano l'inferenza al benchmark
congelato. Nessuna fase di questo diagramma attesta esperimenti già eseguiti.

## Studio iniziale di cluster e sottocluster

**Decisione del gruppo del 19 dicembre:** M2a resta un risultato concluso;
M2b passa alla fine come extra opzionale e non è più un prerequisito di M3.
La campagna usa mappe e KG esistenti, con versioni e hash registrati prima dello
screening e congelati con i pool. Nessuna ottimizzazione o attivazione durante
la campagna. Le misure finali useranno criteri di sviluppo dichiarati, senza
ottimizzare sui giudizi della campagna; ogni nuovo confronto sarà separato.
Il piano seguente è conservato per l'extra e non autorizza un'esecuzione ora.

L'«ottimo» è relativo a una griglia e a vincoli dichiarati, non una proprietà già
dimostrata dei 24 gruppi attuali. Misurare sia **numero di gruppi** sia **numero di
tabelle per gruppo** (minimo, p10, mediana, p90, massimo, frazione di piccoli gruppi,
gruppi vuoti, copertura e sbilanciamento). I cluster sono di tabelle, non di colonne.

Prima fase: analisi riproducibile su campione deterministico, distinta dal full e
senza riattivare mappe. Riutilizzare gli embedding esistenti, senza rigenerarli.
Per ogni configurazione misurare silhouette coseno su ID di valutazione fissi,
stabilità ARI fra almeno 3 seed, copertura, tempi e picco RAM. Tenere separati
training e valutazione come già avviene nello studio dei sottocluster.

Griglia proposta per Embedding: k = 8, 16, 24, 32, 48, 64, limitata dalle dimensioni
del campione; include il confronto storico 16/24/32. Per ogni padre provare k figli
da 2 a 8 quando ammissibili, includendo **nessuna suddivisione**. Per i figli usare
inizialmente i vincoli già presenti: almeno `max(25, ceil(n_padre/100))` tabelle
per figlio, silhouette ≥0,08 e ARI minimo fra seed ≥0,70. Per i padri proporre
e congelare nel piano sperimentale vincoli su taglia minima, copertura e stabilità
prima di misurare la griglia. Non attribuire all'attuale codice il confronto a 3 seed.

Fra configurazioni ammissibili massimizzare la silhouette media, poi stabilità
minima, poi minor numero di gruppi come spareggio deterministico. Se nessuna
suddivisione supera i vincoli mantenere il padre indiviso e registrarne il motivo.
Riportare anche configurazioni scartate e distribuzioni delle taglie: ottimizzare
solo k senza misurare le dimensioni effettive non soddisfa M2.

Per il KG confrontare la granularità delle comunità ottenibili dall'algoritmo
esistente, documentando se dispone di un parametro di risoluzione e quali valori
sono supportati. Misurare dimensioni, copertura, stabilità e qualità del grafo;
non applicare silhouette embedding a un grafo privo di vettori. Se non esiste una
gerarchia KG, dichiararlo: lo studio dei sottocluster riguarda Embedding.

Prima del passaggio full concordare griglia, scope, tempo, RAM e disco. Produrre
una generazione separata e validarla prima di qualsiasi attivazione. La scelta
non deve massimizzare i risultati di retrieval sulle etichette di test.
Le versioni delle fonti usate nella campagna devono precedere il test.
Eventuali affinamenti della griglia sono sviluppo e vanno registrati.

### Piano M2b e preflight

Stesso snapshot `mentor-full-02`: 541.945 tabelle con vettore per Embedding e
550.271 tabelle per KG. Griglia padri 8/16/24/32/48/64, figli 2–8 quando
ammissibili, KG resolution 0,5/1/1,5/2, seed 42/43/44. Soglie invariate e
taglie minime calcolate sulla popolazione full. Silhouette su ID fissi esclusi
dal training: massimo 2.048 al livello padre e 1.024 per ciascun padre nello
studio dei figli, selezionati prima della rispettiva griglia. Questi cap sono
congelati in `config/clustering_study_full.json` prima delle misure. Per ogni
padre il full usa una separazione indipendente training/valutazione con seed 42;
M2a ereditava la separazione globale del campione. È valutazione di sviluppo
condizionata al padre, non una misura di efficacia retrieval o un test indipendente.

La richiesta di eseguire la prossima milestone autorizza il perimetro proposto:
due thread, massimo 8 GiB RSS, 2 ore e 2 GiB di nuovi artefatti; preflight di
almeno 10 GiB di RAM disponibile e 3 GiB di disco libero.
Sono limiti operativi, non costi già misurati sul full. Generazione sperimentale
separata, nessuna attivazione automatica e nessuna nuova query o etichetta.
Se si supera il budget, interrompere conservando i checkpoint. Non chiudere
programmi dell'utente per liberare risorse.

Il 19 dicembre il preflight reale ha rilevato 3.103.260.672 byte di RAM disponibile
(2,89 GiB) e 622.887.923.712 byte di disco libero: blocco per sola RAM. Nessun
worker full avviato e nessuna generazione creata. Comando e condizioni di ripresa
nel [README](README.md#m2--studiare-cluster-e-sottocluster). Il controller osserva
RSS dell'albero del worker, tempo e output ogni 0,2 s; non è un limite imposto
dal sistema operativo e può intervenire dopo un breve superamento. Per validare
il full servono report completo e monitor passato; in caso di errore conserva
i checkpoint e scrive `RUN_INVALID.json`. Il blocco riguarda soltanto l'extra
M2b e non impedisce l'avvio di M3.

## Query manuali: struttura e diversità

Nella campagna iniziale il gruppo ha approvato le **cinque query di test** del
[registro unico](../analysis/TEST_QUERIES_20261219.md), con ID, conteggi e hash
dei valori. Sostituiscono il piano iniziale di venti test e due numeriche:
non si applicano più quote per fascia. Le fasce osservate sono 0 / 1 / 3 / 1
per hit 0 / 1–99 / 100–999 / ≥1000. Cardinalità 4–65, nessuna query numerica.
Queste sono cinque scelte manuali, non un campione rappresentativo del corpus.

Il pilot usa le stesse cinque sorgenti e 50 coppie disgiunte dai 2.000 test,
come autorizzato dal gruppo: 10 per query dall'unione dei motori fuori dal pool.
In M5 sono state usate le dieci coppie proposte al gruppo prima dell'avvio,
bilanciate 5+/5− fra i 50 casi di sviluppo; i quaranta rimanenti sono serviti
al confronto 0/10 few-shot. Questa scelta usa
etichette di sviluppo: non dichiarare indipendenza fra query o test del giudice
su nuove sorgenti. Se il bilanciamento non è possibile, fermarsi prima di nuove
etichette/chiamate e concordare una variazione nel budget umano.

Le liste candidate superate sono fuori da analysis, conservate nello storico
locale ignorato. Ranking corti e vuoti restano ammessi, senza fallback; le
venti scelte attuali hanno almeno dieci risultati in entrambi i motori di base.
Il registro operativo esteso aggiunge quindici scelte manualmente approvate:
cardinalità da 5 a 868 nelle aggiunte, una misura numerica con unità. Le fasce
restano descrittori e non quote di popolazione. L’ablation finale riusa tutte
le venti query, senza la vecchia quota 3+3.


## Pool e probabilità

Congelare fino a 500 risultati per motore. H0 unisce i top-30 disponibili;
H1 è esterno a tutta H0 e completa le 400 coppie. Quote H1: **75% motori ai
rank 31–500, 20% grafo/cluster esterni all'unione dei top-500, 5% residuo**.
Le categorie sono disgiunte: 7 combinazioni di appartenenza ai motori,
3 combinazioni grafo/cluster, residuo. Conservare tutte le provenienze.

Le sorgenti ausiliarie enumerano vicinati diretti completi del grafo e il
sottocluster Embedding della sorgente, oppure il padre se non suddiviso.
Il residuo comprende tutte le altre colonne non vuote esterne alla tabella
sorgente: ignoto per rilevanza, non per identità o numerosità.

Estrarre direttamente colonne, uniformemente senza reinserimento. Registrare
N_h, n_h, π_h=n_h/N_h, seed e snapshot. Ripartire uniformemente entro i gruppi
fra strati non vuoti, arrotondare ai maggiori resti; redistribuire carenze prima
nel gruppo e poi fra gruppi secondo 75/20/5, dichiarando ogni scostamento.
Richiedere almeno 430 ID validi distinti disponibili; verificare separatamente
che le quote consentano il pool da 400. Nessuna etichetta entra nel campionamento.

Il target inferenziale resta il pool congelato. π_h descrive l'estrazione del
pool; non pesa le metriche e non si moltiplica per ρ_i dell'audit. Restano 4
gruppi globali, HT/PPI e IC ipergeometrici simultanei ≥95% con Bonferroni.
Le fonti possono cambiare l'ampiezza degli IC, non questa procedura.

## Terra, evidenze, UI e ablation

Unico giudice **gpt-6.1-terra**, Batch API, reasoning **low**; nessuna azione
esterna del modello. File evidenze separato da ranking/audit: sorgente,
candidate, rubrica, titoli/header, statistiche e fino a 20 righe deterministiche
con due colonne vicine alla chiave. JSONL fino a 10 candidate della stessa query
per richiesta. Motori, rank, strati, punteggi e giudizi umani esclusi.

Pilot iniziale: 5 esempi positivi +5 negativi; confronto 0 contro 10 few-shot.
Il gruppo richiede poi quattro esempi (2+/2−), sottoinsieme dei dieci originali,
sulle stesse 40 coppie umane disgiunte da tutti gli esempi. I sei esclusi restano
riservati; esiti 0/10 riusati senza nuovi invii. Tetto cumulativo **2 USD incluse ripetizioni**.
Registrare input/output/reasoning/cache, costi e proiezione su 2.000 coppie;
il gruppo sceglie la configurazione finale prima del test. Tariffe Batch di
riferimento del 18 dicembre: 0,50 USD/M input e 2,50 USD/M output per richieste
entro 272000 token input; registrare le tariffe applicate e le altre componenti.
Chiave solo nel `.env` ignorato, mai in Git/log/report. Risposte invalide o
insufficienti non diventano 0.

UI locale prima del pilot umano: scelta Luca, Forest o Dragos; due colonne
affiancate e chiavi evidenziate; apertura interna di una tabella alla volta
in sola lettura; due voti a sinistra **1 Join rilevante, anche con conversioni**
e **0 Join non rilevante**. Nella sessione M7 corrente si aggiungono due pulsanti
0/1 per campi diversi o simili/correlati e un salvataggio esplicito di entrambi
i voti. Nessun Rimanda, voto altrui o segnale LLM. Un errore
di caricamento blocca il voto. Salvataggio persistente atomico, ripresa e
protezione dai doppi invii. Audit: 420 coppie, 140 a testa, assegnate casualmente;
27 atti di riserva per le revisioni richieste nella UI, con originali conservati
e storico append-only. Il limite storico di 500 è sostituito dopo il riavvio
da 604 invii cumulativi: 53 di sviluppo, 104 M7 scartati, 420 nuove coppie
con due etichette e 27 correzioni. Output Terra senza spiegazioni del join,
come richiesto dal gruppo prima dell'invio M5.

Ablation finale B: confrontare ramo testuale completo (header, label, tipo,
titolo, descrizione) con header/label/tipo. Mantenere query testuale, vettori,
punteggi vettoriali, boost rimanenti e RRF invariati. Ricalcolare entrambe le
configurazioni sulle stesse 400 candidate delle venti query approvate. Riutilizzare
giudizi/audit originali, senza rigenerazioni o nuove annotazioni. Riportare
Precision, pooled Recall, F1 e NDCG a k=5,10 e IC derivati dagli stessi quattro
gruppi; la conclusione riguarda il solo ramo testuale, non il contesto già
presente negli embedding. **Nessuna ablation sulla rimozione dei valori**.

## Checkpoint Git

Ogni obiettivo concluso comporta aggiornamento della roadmap, verifiche pertinenti
e commit dei soli file pertinenti. Il push del branch di progetto avviene soltanto
alla conclusione della milestone, mai per preparazioni o sottotask. Non usare
`git add .` con il lavoro locale preesistente. Conservare segreti, artefatti e
giudizi privati fuori da Git; versionare schemi, script, manifest pubblicabili e
report aggregati. Annotare comando, esito del push e SHA nel registro al checkpoint
successivo, senza creare un ciclo di commit solo per includere il proprio hash.

Durante il setup non fare pull. Prima del merge successivo verificare divergenze
e modifiche locali; eventuale aggiornamento remoto e integrazione si fanno quando
il gruppo decide di riprendere la sincronizzazione. Nessun merge automatico ora.

## Registro di avanzamento

| Data | Fase | Cosa è disponibile | Verifica e limiti | Prossimo passo |
|---|---|---|---|---|
| 2026-12-18 | M0 | Branch, Mermaid prima del codice, migrazione protocollo in roadmap/disegno, allegato aggiornato | 3 documenti confermati; 430 disponibili e 400 annotati confermati; nessun pull, nessun batch o rebuild | Completare controllo documentale e strumenti di screening; M1/M2 prima della scelta definitiva delle query |
| 2026-12-18 | M0 concluso | Controllo puro `src/evaluation/screening.py` su liste già filtrate; 6 fixture indipendenti; 11 slide modificabili con note in `demo/valutazione/` | 6 test screening passati; link documentali e integrità PPTX verificati; nessun rendering slide. Controllo non ancora collegato ai motori: identità, esclusioni e recupero restano responsabilità degli adattatori futuri | M1, poi studio M2; aggiornare le slide con risultati reali solo dopo M9 |
| 2026-12-18 | Verifica setup | Suite offline: `.venv/Scripts/python.exe -m pytest -m "not integration" --tb=short -q` | 277 passati, 7 deselezionati, 1 warning di deprecazione Starlette/httpx; nessuna integrazione Elasticsearch o esecuzione full. Commit e push sul branch di setup dopo queste verifiche; SHA/esito da registrare al checkpoint successivo | Integrazione e studio sui dati ancora da eseguire |
| 2026-12-18 | Checkpoint Git precedente | Commit `4aebb0c` del setup | Push riuscito su `origin/setup/roadmap-valutazione`; nessun pull o merge | Conservare il lavoro preesistente |
| 2026-12-18 | M1a completata | Configurazione Terra approvata, roadmap/diagramma/contratti aggiornati, screening con ranking corti, chiave solo locale; inventario riproducibile in sola lettura | [Report](archive/EVALUATION_M1A_20261218.md): 16 test sintetici mirati e 49 controlli metadati passati su mentor-full-02; nessuna chiamata a pagamento o modifica dei dati. M1 resta aperta | M1b: checksum/integrità/ID e archivio embedding; integrazione Elasticsearch separata prima di M2 |
| 2026-12-18 | Verifica M1a | Suite offline completa, link documentali, corrispondenza hash sorgente/configurazione/report e `.env` ignorato/non tracciato | 287 test passati, 7 deselezionati, 1 warning Starlette/httpx preesistente; `git diff --check` superato. Commit e push sul branch dopo questi controlli; esito/SHA da riportare al prossimo checkpoint | Fermarsi a M1a, senza avviare M1b o ulteriori milestone in questo step |
| 2026-12-19 | Checkpoint M1a | Commit base `80dad56`; nuovo branch `analisi-dataset` per M1b | Lavoro locale preesistente preservato; nessun pull o merge | Completare esclusivamente M1b in questo step |
| 2026-12-19 | M1b completata, M1 chiusa | [Report](archive/EVALUATION_M1B_20261219.md) e [attestazione](../results/validation/evaluation-m1b-20261219.json) su mentor-full-02, snapshot `c2ed2a4e222dca8813826d05ce9b3d2402146aef743cea6da93e6480397e66eb` | 79 controlli full e 49 metadati ripetuti passati: hash completi di 156 artefatti, integrità SQLite, 143 frammenti/2.843.595 vettori, ID e appartenenze riconciliati; 20 controlli live sui quattro indici passati con UUID/mapping/conteggi attesi. Zero difetti bloccanti; input locali invariati. Nessun rebuild, modello o selezione query | Fermarsi a M1b; M2 solo in uno step successivo |
| 2026-12-19 | Verifica M1b e checkpoint Git | Comandi riproducibili nel report; 36 test mirati e suite offline `.venv/Scripts/python.exe -m pytest -m "not integration" --tb=short -q` | 307 passati, 7 deselezionati, un warning Starlette/httpx preesistente; live separato con `--es-url http://127.0.0.1:9220`. Integrità/ID non dimostrano rilevanza; nessuna nuova ingestione raw o confronto di efficacia. Commit dei soli file pertinenti e push `git push -u origin analisi-dataset` dopo verifica; SHA/esito da registrare al checkpoint successivo | Nessun pull o merge; conservare report e lavoro locale originale |
| 2026-12-19 | Checkpoint Git M1b | Commit `dcec250`, push verificato su `origin/analisi-dataset` con SHA remoto uguale al locale | Solo cinque file M1b/roadmap; lavoro locale originale escluso; nessun pull o merge | M2a su campione prima di concordare M2b full |
| 2026-12-19 | M2a completata, M2 in corso | [Piano congelato](../analysis/M2_PLAN_20261219.md), configurazione, driver, metriche, [report](archive/EVALUATION_M2A_20261219.md), JSON e due grafici riproducibili | 8.192 tabelle, 8.061 vettori e 131 mancanti; 6 k padri rifiutati per stabilità (ARI min 0,5258–0,6202), 161 configurazioni figlie a tre seed e 7 escluse per dimensione; 7/24 padri attivi suddivisibili solo come diagnostica. KG resolution=1 scelta sul campione, modularità media a 1 di 0,89309; nessuna gerarchia KG. 45,61 s, picco RSS osservato 450,87 MiB; input invariati, mappe originali, nessuna query o chiamata a pagamento | M2b: concordare proposta full e risorse; nessuna attivazione e nessun passaggio a M3 |
| 2026-12-19 | Verifica M2a | 12 fixture indipendenti prima delle misure; controllo di hash, griglie, tre seed/tre coppie per candidato, artefatti e grafici | Suite offline: 319 passati, 7 deselezionati, 58,28 s; warning Starlette/httpx preesistente. Campione di sviluppo, non prova di ottimalità full o efficacia. Commit e push su `analisi-dataset` dopo verifiche; SHA/esito al checkpoint successivo | Fermarsi al confine full richiesto dalla roadmap finché scope e risorse non sono concordati |
| 2026-12-19 | Checkpoint Git M2a | Commit `d8c7097`, push verificato su `origin/analisi-dataset` con SHA remoto uguale al locale | Studio campionario concluso; M2 resta in corso, nessuna autorizzazione full implicita | Integrazione esplicitamente richiesta dal gruppo prima di proseguire |
| 2026-12-19 | Integrazione autorizzata con Forest | Unione di `analisi-dataset` (`d8c7097`) e `origin/main` (`3501eb3`, PR #6, paginazione e card dei join); merge automatico senza conflitti | 322 test offline passati, 7 deselezionati, 100,40 s, warning Starlette/httpx preesistente; 20 controlli live Elasticsearch passati separatamente. Sei file locali preesistenti con hash e timestamp invariati. Nessun rebuild, nuovo studio o scelta di query. Push atomico di `main` e `analisi-dataset` sulla stessa base dopo verifica; SHA/esito al checkpoint successivo | Riprendere il lavoro da `analisi-dataset` allineato; M2b full resta da concordare |
| 2026-12-19 | Proposta di pulizia documentale | [Revisione di docs](../analysis/DOCS_REVIEW_20261219.md): tre file da assorbire e quattro report da archiviare; otto documenti operativi proposti | Nessun documento eliminato/spostato e nessun file locale incluso; preservare contenuti unici, evidenze, formule e legami con la consegna. Aggiornati solo i riferimenti allo stato M1/M2a in README e VALIDATION | Attuare la pulizia soltanto dopo la scelta del gruppo |
| 2026-12-19 | Checkpoint Git integrazione | Commit `d159178`, push atomico e SHA verificati uguali per `origin/main` e `origin/analisi-dataset`; entrambi i branch locali allineati | 322 test offline e 20 controlli live passati; lavoro locale preservato. I nuovi task ripartono da questa base | Riorganizzazione documentale approvata dal gruppo |
| 2026-12-19 | Pulizia e consultazione documentale | `AGENTS.md` aggiornato: nessuna lettura generale obbligatoria fuori da docs, storico solo per task pertinenti. Quattro documenti correnti: README, roadmap con Mermaid, PRD e disegno | Archiviati architettura, validazione, fonti, matematica e tutti i report conclusi; metriche del corpus assorbite nella validazione storica, trasferimento nel README con dettagli conservati nello storico. Vecchi README operativi preservati; risultati originali invariati. Controllo di testi, percorsi/ancore Markdown e 2 test bootstrap passati; nessuna nuova esecuzione scientifica | Riprendere le milestone dal README; M2b full resta da concordare. Commit e push su analisi-dataset dopo verifica, SHA/esito al checkpoint successivo |
| 2026-12-19 | Checkpoint Git documentazione | Commit `9cdbde0`, push verificato su `origin/analisi-dataset` | Base della preparazione M2b; nessun ulteriore pull o merge | Eseguire esclusivamente la prossima milestone richiesta |
| 2026-12-19 | M2b preparata, bloccata per risorse | Configurazione full congelata, driver con copertura full e heldout limitato, controller con preflight e monitor indipendente del worker; [checkpoint reale](../results/validation/evaluation-m2b-preflight-20261219.json) | 2,89 GiB RAM disponibile contro 10 richiesti, disco sufficiente: worker non avviato, nessuna generazione creata. Otto nuovi casi sintetici su soglie, split, monitor, blocco e driver full; 20 test mirati passati. La fixture di due tabelle verifica il percorso e la conservazione degli input, non qualità o prestazioni full | Liberare risorse fino ad almeno 10 GiB di RAM disponibile, poi rilanciare il comando README con percorsi nuovi e gli stessi vincoli; M2 resta aperta, M3 non avviata |
| 2026-12-19 | Verifica preparazione M2b | Suite offline: `.venv/Scripts/python.exe -m pytest -m "not integration" --tb=short -q` | 330 passati, 7 deselezionati, 100,64 s; warning Starlette/httpx preesistente. Link dei due documenti correnti modificati e `git diff --check` verificati; hash dei cinque file locali originali invariati. Nessun servizio, modello, rebuild o attivazione. Commit dei soli file M2b e push su `analisi-dataset` dopo verifica; SHA/esito al checkpoint successivo | Fermarsi al riepilogo del blocco; non ridurre automaticamente le soglie né chiudere applicazioni dell'utente |
| 2026-12-19 | Cambio di sequenza autorizzato dal gruppo | M2b diventa extra opzionale finale; M3 parte dopo M1 usando cluster e KG esistenti, con versioni registrate prima dello screening e congelate con i pool. Diagramma, disegno, README e regole Git aggiornati | Il checkpoint preparatorio precedente `6a28bd8` era stato pushato: da questa decisione i push avvengono soltanto alla conclusione di una milestone. Nessuna ottimizzazione, attivazione o misura full avviata; risultati M2a e preflight preservati | Proseguire la selezione delle query, senza attendere RAM per M2b |
| 2026-12-19 | M3: 50 proposte pilot richieste dal gruppo | `PILOT_CANDIDATES_20261219.md` (lista superata, storico locale), `PILOT_CANDIDATES_20261219.csv` (lista superata, storico locale) e script riproducibile: 50 colonne di 50 tabelle, sette aree tematiche; descrizioni preesistenti e valori letti dai Parquet | Scansione in batch di 541.945 profili; 50 ID/conteggi riconciliati col lookup, distinti 3–2.000, esempi e descrizioni presenti. Annotazioni di tipo/chiave non certificate; quattro note di revisione su contesti ambigui. Otto test screening passati; percorsi dei link e diff verificati, hash dei cinque file locali preesistenti invariati. Nessun vettore, modello, ranking o giudizio letto; screening dei motori e soglia 430 ancora da verificare | Scelta manuale delle sei pilot dal gruppo, poi screening e venti test disgiunte. M3 in corso; nessun commit/push di questo sottotask |
| 2026-12-19 | M3: shortlist ridotta a 20 e capienza verificata su richiesta | `PILOT_SHORTLIST_20_20261219.md` (lista superata, storico locale), CSV, adapter di misura e driver; 20 ID distinti su 20 tabelle, 18 cardinalità diverse tra 4 e 119 | Conteggi lessicali completi da 0 a 25.508, inclusi casi a 471 e 484; semantico puro e RRF restituiscono ciascuno 500 risultati entro finestra dichiarata. Unione osservata S/H da 696 a 750 ID: tutte superano 400 in almeno un motore e 430 sull'unione. UUID/mapping/blocco scrittura verificati prima/dopo; input invariati. Conteggi C01/C12/C19 uguali a MergeList su posting complete. Checkpoint originali in `results/validation/local/evaluation/pilot20-counts-20261219/` | Scegliere manualmente sei pilot; predisporre ranking lessicale ordinato e quote del pool, poi venti test disgiunte. Le 20 proposte non sono le 20 test; nessun giudizio usato o modello chiamato, nessun push |
| 2026-12-19 | Verifica riduzione M3 | 10 nuovi casi sintetici, 18 test mirati con screening; suite offline completa | 340 passati, 7 deselezionati, 111,97 s; warning Starlette/httpx preesistente. Checkpoint/CSV, ID, deduplicazione/unioni, hash degli originali e percorsi documentali verificati; controlli Elasticsearch eseguiti separatamente. Le finestre kNN/RRF non rappresentano conteggi completi o rilevanza; capienza non certifica le quote del pool | M3 resta in corso; lavoro locale e lista originale preservati; nessun commit/push del sottotask |
| 2026-12-19 | M3: due query indicate manualmente dal gruppo | `PILOT_MANUAL_SELECTION_20261219.md` (lista superata, storico locale) e CSV: Q1 Player di UEFA Champions League, Q2 Artist di Seven Ages of Rock | Q1 identificata dall'uguaglianza esatta con gli 11 nomi forniti: 191 hit lessicali; Q2 identificata dalle 179 righe compilate, 65 distinti: 4.741 hit lessicali. Entrambe con 500 risultati semantici e 500 ibridi, unione osservata 746 ID. Indici fisici verificati prima/dopo; nessuna chiamata a modelli o modifica dati | Tre proposte aggiuntive, una lessicale e due semantiche, restano da accettare manualmente |
| 2026-12-19 | M3: proposte ristrette e top-10 effettive | C01 City degli Europei U23 (4 distinti, 471 hit lessicali), C16 Chemical name (34, 26), C20 IOC-Code (10, 184); tutte con 500 semantici e 500 ibridi | Per tutte e cinque le colonne estratte top-10 lessicali su posting complete con tie-break IDF/ID e top-10 semantiche reali; esclusa l'intera tabella sorgente. Totali del ranking uguali ai conteggi OR, senza etichette di rilevanza. Checkpoint locali in `results/validation/local/evaluation/pilot-manual-20261219/`. C09/C15 escluse perché prive di dieci hit lessicali | Due scelte più tre proposte formano cinque colonne: definire la sesta o concordare il cambio di numerosità prima del freeze; M3 resta in corso, nessun commit/push |
| 2026-12-19 | M3 conclusa: cinque test approvate | [Registro unico](../analysis/TEST_QUERIES_20261219.md) e CSV; il gruppo approva tutte e cinque come test e lo sviluppo sulle stesse sorgenti con coppie separate | Sostituiti venti test, sei pilot distinti e quote numeriche/per fascia: 5×400=2.000 test + 50 sviluppo. Otto liste/script candidati ridondanti fuori da analysis, originali nello storico locale ignorato. Nessuna selezione automatica finale o etichetta usata | M4, ranking e pool senza cambiare cluster o descrizioni |
| 2026-12-19 | M4 completata | [Report](archive/EVALUATION_M4_20261219.md), [attestazione](../results/validation/evaluation-m4-20261219.json), 6.372 righe di ranking, 2.000 coppie test e 50 sviluppo disgiunte nella generazione locale `m4-five-query-20261219-v2` | H0 per query 70/74/75/69/73; H1 330/326/325/331/327. Tre motori allineati, posting completi, top-30 preservati; 75/20/5 senza deficit fra gruppi; frame KG/figli/residuo completi su disco. Hash/UUID/mapping/input invariati; provenienze di tutte le 2.000 coppie ricontrollate sui database originali. 137,18 s, picco Windows 231,71 MiB | Fermarsi a M4; prossima milestone M4u per UI e persistenza, prima dei giudizi umani |
| 2026-12-19 | Verifica M3/M4 e checkpoint Git | 24 test mirati, suite offline completa e validazione separata dei risultati reali | 346 passati, 7 deselezionati, 67,06 s; warning Starlette/httpx preesistente. ID, hash artefatti, disgiunzioni, quote e probabilità verificati; nessun rebuild, modello o giudizio letto. Commit dei soli file pertinenti e push `analisi-dataset` solo ora che le milestone sono concluse; SHA/esito al checkpoint successivo | Conservare il lavoro locale originale; nessun pull o merge, nessun avvio M4u/M5 in questo step |
| 2026-12-19 | Checkpoint Git M3/M4 | Commit `77e6f6e`, push verificato su `origin/analisi-dataset` | Base invariata di M4u; nessun pull o merge | Implementare soltanto M4u |
| 2026-12-19 | M4u completata | [UI locale e guida](README.md#m4u--giudizi-umani-di-sviluppo), [report](archive/EVALUATION_M4U_20261219.md), [attestazione](../results/validation/evaluation-m4u-20261219.json); 50 coppie sviluppo assegnate Luca/Forest/Dragos 17/17/16 con seed 44 | Celle originali da Parquet, colonne affiancate e chiavi evidenziate, tabella interna paginata in sola lettura; voti 0/1 ciechi, salvataggio atomico e ripresa, invii simultanei/idempotenti e caricamenti falliti verificati. Coda reale con zero giudizi; nessuna assegnazione audit o chiamata a modelli | Il gruppo annota le 50 coppie di sviluppo, poi M5; fermarsi qui al riepilogo |
| 2026-12-19 | Verifica M4u e checkpoint Git | 7 fixture/test mirati, browser Edge 159 su copia temporanea isolata e suite offline finale | 353 passati, 7 deselezionati, 122,55 s; warning Starlette/httpx preesistente. Doppio click, ripresa e blocco su errore provati nel browser; un voto simulato solo nella copia. Tutte le 50 assegnazioni riconciliate con M4, 15 artefatti M4 e 5 file locali originali invariati; integrità database e link verificati. Commit dei soli file pertinenti e push a milestone conclusa; SHA/esito al checkpoint successivo | M5 non avviata; conservare il database originale dei giudizi fuori da Git |
| 2026-12-19 | Checkpoint Git M4u | Commit `1b6d6d2`, push verificato su `origin/analisi-dataset` | Base della raccolta dei 50 giudizi e di M5; nessun pull o merge | Avviare soltanto il pilot M5 richiesto |
| 2026-12-19 | Rettifiche e pilot M5 iniziale | Tre correzioni 1→0 autorizzate dal gruppo, originali e backup preservati; riferimento effettivo 29+/21−. Prompt senza spiegazioni, 10 esempi 5+/5− e confronto sulle altre 40 coppie | Terra Batch low, 80 predizioni, 35/40 accordi per entrambi i bracci 0/10, stessi cinque disaccordi. Costo 0,074548 USD; nessun retry. Conteggio prudenziale 53 atti umani, audit residuo 447 (149 a testa) | Scelta finale sospesa su richiesta del gruppo per stimare i costi |
| 2026-12-19 | M5 conclusa con quattro esempi richiesti | [Report](archive/EVALUATION_M5_20261219.md), [attestazione](../results/validation/evaluation-m5-20261219.json), [prompt](../prompts/evaluation/judge_it_v1.txt), selezione 2+/2− e freeze nella generazione locale `m5-terra-20261219-fourshot` | Un solo nuovo Batch, 40 predizioni aggiuntive, 36/40 accordi (TP20/TN16/FP0/FN4), zero irrisolti. Stesse 40 coppie, sei esempi esclusi riservati; esiti 0/10 riusati senza nuovi invii. Costo aggiuntivo 0,0334765 USD, pilot cumulativo 0,1080245 USD; proiezione test 1,673825 USD e totale con tutti i pilot 1,7818495 USD. Configurazione finale a quattro esempi registrata sulla richiesta del gruppo | Fermarsi a M5; M6 sulle 2.000 coppie resta il prossimo passo |
| 2026-12-19 | Verifica M5 e checkpoint Git | 7 test mirati e suite offline finale: 360 passati, 7 deselezionati, 61,08 s; warning Starlette/httpx preesistente. Controllo separato di tutte le 120 predizioni e costi ricalcolati dall'usage raw | Due Batch Responses, 15 richieste, nessun retry; quattro esempi bilanciati, schema senza spiegazioni, riferimenti e hash del freeze verificati. Originali dei 50 voti, 15 artefatti M4 e 5 file locali preesistenti invariati. Confronto di sviluppo adattivo, nessuna prova di superiorità generale o correttezza perfetta dei giudizi umani. Commit e push solo ora a milestone conclusa; SHA/esito al checkpoint successivo | Nessuna chiamata M6 o audit M7; conservare evidenze e giudizi originali fuori da Git |
| 2026-12-19 | Checkpoint Git M5 | Commit `372c0e3`, push verificato su `origin/analisi-dataset`; freeze quattro esempi confermato dal gruppo | Base immutata delle 2.000 valutazioni M6 | Nessun pull o merge |
| 2026-12-19 | M6 conclusa | [Report](archive/EVALUATION_M6_20261219.md), [attestazione](../results/validation/evaluation-m6-20261219.json), generazione locale `m6-terra-fourshot-20261219` | 2.000/2.000 predizioni binarie, 982 positive e 1.018 negative, zero duplicati/irrisolti. Terra Batch con quattro esempi; nove job elaborati, due rifiuti preliminari di capacità. Un job annullato conservando gli output: ritentate soltanto dieci coppie mancanti e una insufficiente. Costo M6 1,5289 USD, cumulativo M5+M6 1,6369245 USD | Fermarsi a M6; prossimo passo M7, audit umano di 447 coppie |
| 2026-12-19 | Verifica M6 e checkpoint Git | 15 test mirati; suite offline 368 passati, 7 deselezionati, 118,43 s, warning Starlette/httpx preesistente. Riconciliazione indipendente di tutte le predizioni raw, export Parquet/JSONL, evidenze e costi | Pool e ranking M4, freeze M5, 50 voti umani originali con tre sole rettifiche e cinque file locali preesistenti invariati. Predizioni automatiche, nessuna misura di accuratezza o efficacia dei motori. Commit dei soli file M6 e push `analisi-dataset` a milestone conclusa; SHA/esito al checkpoint successivo | Nessun avvio M7, pull, merge o rigenerazione; originali conservati fuori da Git |
| 2026-12-19 | Checkpoint Git M6 | Commit `4fea6a9`, push verificato su `origin/analisi-dataset`; originali delle 2.000 predizioni e freeze M5 invariati | Base della successiva estensione autorizzata a venti query | Nessun pull o merge |
| 2026-12-19 | Estensione M3–M6 conclusa e coda M7 caricata | [Registro venti query](../analysis/TEST_QUERIES_20_20261219.csv), [report](archive/EVALUATION_M7_20261219.md), [attestazione](../results/validation/evaluation-m7-20261219.json) | 8.000 coppie, riuso esatto di 2.000; Terra sulle 6.000 nuove con 24 job e 600 richieste, zero retry/irrisolti; 4,548068 USD aggiuntivi, 6,1849925 USD cumulativi con M5. Audit nei quattro gruppi: 117/94/93/116, 140 coppie per Luca/Forest/Dragos; 27 correzioni di riserva, massimo 500 atti | Preparazione conclusa, M7 resta in corso fino alle 420 annotazioni umane reali; non avviare M8 |
| 2026-12-19 | Verifica e push richiesto | 375 test offline passati, 7 deselezionati, 133,32 s; warning Starlette/httpx preesistente. Browser Edge su fixture per storico/correzione/ripresa; lettura live separata dei tre annotatori sulla coda reale | Riconciliate indipendentemente tutte le 8.000 risposte, evidenze, costi, pool e probabilità; originali umani e lavoro locale preservati. UI su localhost:8504, zero voti reali scritti dai controlli. Push dei soli file pertinenti come richiesto; SHA/esito al prossimo checkpoint | Nessuna etichetta umana inventata, nessun pull/merge, originali e risposte raw fuori da Git |
| 2026-12-19 | Riavvio M7 a due dimensioni richiesto dal gruppo | [Attestazione](../results/validation/evaluation-m7-human-restart-20261219.json): 101 giudizi e 3 revisioni esclusi dalla raccolta attiva, backup SQLite verificato; stesse 420 assegnazioni e probabilità, inizialmente 0/140 per annotatore. UI con quattro pulsanti e salvataggio atomico di joinabilità e rilevanza semantica, storico e revisioni per entrambe | 13 test mirati; 376 offline passati, 7 deselezionati, 156,71 s, warning Starlette preesistente. Browser Edge su fixture: selezione obbligatoria di entrambi i voti, salvataggio, precedente, correzione solo semantica, originale e ripresa. Quattro hash sorgente Terra e manifest audit invariati, nessun voto reale scritto dai controlli. Vecchio budget 500 sostituito dal riavvio con 604 invii cumulativi | M7 in corso, Luna non avviato; nessun pull/merge. Commit e push esplicitamente richiesti per questo task; SHA/esito al checkpoint successivo |
| 2026-12-19 | Preparazione offline Luna tematico autorizzata, invio rinviato al prossimo prompt | [Pacchetto](LUNA_SEMANTIC.md), [attestazione](../results/validation/evaluation-luna-semantic-preparation-20261219.json): 8.000 coppie/20 query, 2+/2− esempi umani semantici da 3 righe, contesti fino a 30 righe e tutte le colonne. 1.600 richieste, cinque candidate della stessa query per richiesta, 16 file JSONL; nessuna chiamata API o unione dei giudizi | 22 test mirati passati, 73,68 s, warning Starlette preesistente. Tutti gli ID e le prime 2.000 coppie riconciliati; 18.132 posizioni di cella in 30 tabelle verificate indipendentemente sui Parquet, quattro hash Terra invariati. 53 tabelle senza riassunto indicate esplicitamente, 18 con righe ridotte, fino a 1.000 colonne conservate. Preventivo con riserva 20% 1,019721 USD; consumo RAM osservato circa 357 MiB. Quattro casi few-shot marcati come già visti | Preparazione conclusa, M7 resta in corso; invio Luna soltanto al prossimo prompt. Nessun pull/merge o push del sottotask |
| 2026-12-20 | M7 conclusa: importazione dei giudizi Forest a due dimensioni | [Report](archive/EVALUATION_M7_COMPLETE_20261220.md), [attestazione](../results/validation/evaluation-m7-completion-20261220.json); export originale e backup SQLite coerente locali fuori da Git | 140 originali e una revisione Forest integrati in transazione; ID rimappati, timestamp e due etichette conservati. Totale 420 coppie/840 etichette, 140 per annotatore e quattro revisioni. Tutte le 424 ricevute e 50 file congelati verificati; originali Luca/Dragos e report semantico locale invariati. Importazione ripetuta senza nuove righe. 407 test offline passati, 7 integrazioni deselezionate; registro coda 581/604, cumulativo con pilot ripetuto 631/654 | Fermarsi prima di M8; metriche e intervalli non calcolati. Nessun pull/merge, chiamata a modelli o modifica ai ranking. Commit con roadmap ed evidenze; push a milestone conclusa |
| 2026-12-20 | M8 conclusa: joinabilità e rilevanza semantica | [Report](archive/EVALUATION_M8_20261220.md), [JSON](../results/validation/evaluation-m8-20261220/metrics.json), [CSV](../results/validation/evaluation-m8-20261220/metrics.csv), [attestazione](../results/validation/evaluation-m8-20261220/completion.json) | 8.000 coppie, 420 audit finali; tre motori, quattro metriche a k=5,10; LLM-only/PPI/HT raw e proiezioni separate. Quattro IC umani per rubrica, copertura simultanea almeno 95% separata; PPI semantica con assunzione esplicita sui quattro esempi. Luna consolidato dopo un solo recupero Responses di cinque coppie. 27 nuovi test, 434 offline passati, sette integrazioni deselezionate; 2.376 confronti indipendenti, 424 ricevute e 97 input invariati; riproduzione offline identica | Fermarsi prima di M9. IC ampi e instabilità NDCG conservati; niente ablation, nuove annotazioni, rigenerazioni, pull o merge. Commit e push della milestone verificata |
| 2026-12-20 | Ricalcolo normalizzato M8 concluso su richiesta esplicita | [Report](archive/EVALUATION_M8_NORMALIZED_20261220.md), [JSON](../results/validation/evaluation-m8-normalized-20261220/metrics.json), [CSV](../results/validation/evaluation-m8-normalized-20261220/metrics.csv), [attestazione](../results/validation/evaluation-m8-normalized-20261220/completion.json) | Universo 8.000 coppie; Capped Recall macro a k=5,10 uguale a precision normalizzata e loro F1; NDCG e baseline ordinaria conservate. Raw/proiezioni separate, quattro IC originali per rubrica; nessuna query esclusa nelle due rubriche. 22 nuovi test, 456 offline passati, sette integrazioni deselezionate; 5.928 confronti indipendenti, 102 input invariati, riproduzione identica | Modifica di misura dichiarata successiva ai risultati, nessuna nuova annotazione/API/ablation. IC ampi e punto raw PPI joinabilità@10 non definito conservati. Fermarsi prima di M9; commit e push della milestone verificata |
| 2026-12-20 | Decisione finale M8: Precision@10 e NDCG@10 | [Report](archive/EVALUATION_M8_SELECTED_20261220.md), [metriche](../results/validation/evaluation-m8-selected-20261220/metrics.csv), [errori](../results/validation/evaluation-m8-selected-20261220/errors.csv), [attestazione](../results/validation/evaluation-m8-selected-20261220/completion.json) | Precision ordinaria: joinabilita su 19 query senza T07, semantica su venti; NDCG invariata su venti. Errori FP/FN HT diretti verificati contro residui PPI; stima alternativa Luna precedente documentata. Undici nuovi test, 467 offline passati, sette integrazioni deselezionate, 182 confronti indipendenti, 102 input invariati e riproduzione identica | Scelta post hoc esplicita, baseline conservate; nessuna annotazione/API/ablation. Raw NDCG non definito e proiezioni separate dichiarati. Fermarsi prima di M9; commit e push della milestone verificata |
| 2026-12-20 | Aggiornamento IC M8 approvato: opzioni 1+2 | [Report](archive/EVALUATION_M8_CI_FAMILIES_20261220.md), [CSV](../results/validation/evaluation-m8-ci-families-20261220/precision.csv), [attestazione](../results/validation/evaluation-m8-ci-families-20261220/completion.json) | Famiglie esatte separate per Precision G1/G2 e NDCG G1-G4, almeno 95% entro metrica/rubrica; sensibilita normale marginale della sola Precision con varianza stratificata e FPC. Punti, NDCG, errori, audit e probabilita invariati. Dodici nuovi test, 479 offline passati, sette integrazioni deselezionate; warning Starlette preesistente. 90 confronti numerici indipendenti, 104 input invariati e riproduzione identica | Scelta post hoc esplicita, nessuna copertura congiunta tra famiglie o garanzia esatta per la normale. Residui rari e G2 ibrido/joinabilita a varianza osservata zero dichiarati; controesempio di copertura al 50%. Fermarsi prima di M9, nessuna API/annotazione/ablation. Commit e push della milestone verificata |
<!-- Aggiornamento presentazione richiesto il 21 dicembre 2026 -->
La slide nascosta degli intervalli presenta ora l'indipendenza delle estrazioni
G3/G4 al posto di Bonferroni: copertura congiunta almeno `0.975² = 0.950625`,
poi somma degli estremi e aggiunta della testa censita. Conservati gli IC
marginali al 97,5% e i risultati congelati, senza ricalcoli del metodo.
Evidenze e rendering verificato in
[demo/valutazione/ci-hidden-20261221](../demo/valutazione/ci-hidden-20261221/README.md).
Modificata soltanto la slide matematica; resta nascosta. Nessuna nuova campagna
o milestone scientifica avviata.

<!-- Checkpoint Git richiesto il 23 dicembre 2026 -->
**Chiusura dello stato locale di `analisi-dataset`:** consolidati codice,
risultati analizzati del censimento top-10, documentazione e materiali della
presentazione. Verifica offline: 489 test passati, 7 integrazioni escluse;
un avviso Starlette/httpx preesistente. Hash del codice di ricalcolo e dei
file metrics JSON/CSV coerenti con `complete.json`. Il controllo dei file
pubblicabili non ha rilevato credenziali; nessun nuovo Parquet incluso,
Parquet storico invariato e file temporanei Office esclusi. Nessuna prova
live Elasticsearch, nuova analisi, chiamata a modelli, pull o merge.
Prossimo passo: revisione dei risultati e della presentazione con il gruppo;
M9/M10 non sono dichiarate concluse da questo checkpoint.
