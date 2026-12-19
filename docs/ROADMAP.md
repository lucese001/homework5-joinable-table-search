# Roadmap del progetto · valutazione Joinable Table Search

Aggiornata il 19 dicembre 2026. Sostituisce `01_protocollo_joinable_table_search_v2_1.md`.
I contratti conservati e aggiornati sono in [EVALUATION_DESIGN.md](EVALUATION_DESIGN.md);
formule e dimostrazioni nello [storico matematico](archive/02_allegato_matematico_v2_1.md), da consultare per i task pertinenti.
Le cifre di pianificazione non sono risultati sperimentali. Configurazione approvata: [config/evaluation.json](../config/evaluation.json). Giudice unico **gpt-6.1-terra**, reasoning **low**. Si procede una milestone o parte alla volta, con riepilogo prima di proseguire.

## Stato e regole di avanzamento

Branch di setup: `setup/roadmap-valutazione`. Checkpoint M1b sul nuovo branch
`analisi-dataset`, creato da `80dad56`. Setup e checkpoint M1/M2a eseguiti senza
pull o merge. Il 19 dicembre il gruppo ha autorizzato l'integrazione con `main`
dopo la PR #6 di Forest; `analisi-dataset` riparte dalla base comune integrata.
Gli artefatti locali e le modifiche preesistenti restano separati dal lavoro di questa roadmap.
Sono stati trovati e considerati i **3** nuovi documenti confermati dal gruppo:
protocollo (sostituito), allegato matematico e guida di trasferimento (ora nello storico).

La documentazione corrente è limitata a README, roadmap, PRD e disegno della
valutazione. Lo storico e i file fuori da `docs/` non sono letture obbligatorie
generali: si consultano solo quando servono al task, secondo `AGENTS.md`.

Per ogni milestone aggiornare questa tabella e il registro in fondo nello stesso commit
del lavoro: stato, valori misurati rispetto ai criteri, dati/snapshot, comando, evidenze,
limiti e prossimo passo. Usare `da fare`, `in corso`, `completato`, `bloccato`.
Completare una fase solo con evidenze verificabili. Non confrontare una nuova baseline
con quella storica senza dichiarare il cambio di metodo.

| ID | Obiettivo e dipendenze | Criteri misurabili di completamento | Evidenza prevista | Stato |
|---|---|---|---|---|
| M0 | Setup e disegno prima del codice | Branch dedicato; 3 documenti esaminati; roadmap, Mermaid e contratti coerenti; nessun pull | Questa roadmap, diagramma, diff Git; controllo screening e slide di metodo | completato |
| M1 | Verificare identità e copertura degli input (M1a + M1b) | Tutte le fonti usate riconciliate con snapshot/manifest/indici; ID colonna e tabella risolvibili; difetti bloccanti = 0 | [Attestazione M1](archive/EVALUATION_M1B_20261219.md), inventario e verifica live separata: zero difetti bloccanti | completato |
| M1a | Configurazione, contratti e inventario locale in sola lettura | Coerenza manifest/snapshot, conteggi Parquet/SQLite, riferimenti indici/KG/cluster/gerarchia; controlli su fixture prima dei dati reali | [Esito M1a](archive/EVALUATION_M1A_20261218.md): 49 controlli metadati passati, 16 test mirati passati | completato |
| M1b | Completare M1 prima di M2 | Hash completi, archivio embedding e risoluzione ID tra fonti verificati; identità UUID/mapping/conteggi live dei 4 indici attestata separatamente | [Esito M1b](archive/EVALUATION_M1B_20261219.md): 79 controlli full, 49 metadati ripetuti, 20 controlli live passati; 143 frammenti embedding verificati | completato |
| M2 | Cercare granularità ottimali di cluster e sottocluster, dopo M1 | Tutte le configurazioni della griglia confrontate con campione fisso, almeno 3 seed; report dimensioni e qualità per livello; scelta o rifiuto motivato per ogni padre | [M2a conclusa](archive/EVALUATION_M2A_20261219.md); M2b pronta ma bloccata dal preflight RAM | in corso |
| M2a | Studio su campione deterministico, senza attivazione | 6 k padri, 2–8 figli per padre quando ammissibili, 4 risoluzioni KG, 3 seed e tutte le coppie ARI; dimensioni/qualità/costi e rifiuti tracciati | [Piano](../analysis/M2_PLAN_20261219.md), [report](archive/EVALUATION_M2A_20261219.md), aggregato e grafici; 12 fixture passate | completato |
| M2b | Concordare ed eseguire lo studio full, dopo M2a | Perimetro/tempo/RAM/disco concordati; valutazione a ID fissi separata dal training con cap esplicito; generazione separata validata senza attivazione automatica | [Piano congelato](#piano-m2b-e-preflight): 8 GiB RSS, 2 ore, 2 GiB output, due thread; [preflight](../results/validation/evaluation-m2b-preflight-20261219.json) con 2,89 GiB RAM disponibile contro 10 richiesti | bloccato |
| M3 | Scelta manuale delle query e screening, dopo M2 | 6 pilot + 20 test disgiunte; 2 test numeriche; 5 query per fascia di hit 0 / 1–99 / 100–999 / ≥1000; ranking corti ammessi; unione fonti ≥430 ID validi distinti per query; tutte le proposte/scarti tracciati | Registro query, report screening | da fare |
| M4 | Allineare motori e costruire pool pilot | 3 motori definiti; esclusione intera tabella sorgente; lessicale ordinato uguale a Brute Force sulle fixture; 400 coppie/query; H0∩H1 vuoto; top-500 e strati H1 disgiunti 75/20/5; tutti i top-30 disponibili in H0 | Fixture, ranking e manifest pool | da fare |
| M4u | UI prima dei giudizi umani di pilot | App locale; Luca/Forest/Dragos; 2 colonne affiancate, tabelle apribili internamente, soli voti 0/1; salvataggio e ripresa verificati | Fixture e test UI/persistenza | da fare |
| M5 | Pilot Terra e congelamento, dopo M4 e M4u | 10 esempi (5+/5−) + 40 coppie disgiunte; confronto 0/10 few-shot; spesa totale ≤2 USD incluse ripetizioni; token/costo proiettati su 8000 coppie; scelta finale del gruppo e configurazione congelata | Manifest, report pilot e stima di capienza | da fare |
| M6 | Ranking e annotazioni di test, dopo M5 | 20 pool ×400 =8000 coppie; predizioni binarie complete al 100%; duplicati =0; ranking immutati; originali conservati | Runs, pool e giudizi LLM con checkpoint | da fare |
| M7 | Audit umano cieco, dopo M6 | 4 gruppi esaustivi/disgiunti; ogni gruppo non vuoto campionato o censito; quote congelate prima dei giudizi; 450 coppie, 150 a testa; massimo 500 atti totali incluso sviluppo; nessuna seconda lettura automatica | Manifest audit, probabilità di inclusione, giudizi originali/finali | da fare |
| M8 | Stime e verifica matematica | Censimento coincide con vero valore; casi zero/tutti successi; limiti pesati verificati per enumerazione sintetica; al massimo 4 IC di base; 3 motori ×4 metriche a k=5,10 | Test statistici e `metrics.json`, stime raw e IC simultanei | da fare |
| M9 | Report della campagna, dopo M8 | Confronti appaiati, pooled recall dichiarata; risultati per categorie descrittivi; 2 casi numerici discussi anche se non falliscono; costi/deficit/IC ampi riportati | Report con manifest e limiti | da fare |
| M9a | Ablation contesto, dopo valutazione principale | 6 query congelate prima dei giudizi (3 lessicali, 3 semantiche), almeno 10 risultati per i due motori di base; ranking nel medesimo pool da 400; titolo/descrizione esclusi solo dal ramo testuale; embedding e giudizi riusati | Metriche appaiate e IC con audit originale | da fare |
| M10 | PPT finale, ultimo passo dopo M9 e M9a | Slide su matematica, valutazione ed evidenze effettive; numeri rintracciabili; nessun risultato inventato | `demo/valutazione/valutazione.pptx` e sorgente riproducibile | da fare |
| M11 | Integrazione Git dopo verifica | Roadmap aggiornata; commit pertinenti; push branch verificato; successivo merge senza perdere modifiche locali | Commit e riferimento remoto | da fare |

## Processo di valutazione

Disegno approvato prima dell'implementazione · 18 dicembre 2026.
Le attività sono nella [roadmap](ROADMAP.md), con [configurazione Terra](../config/evaluation.json).

```mermaid
flowchart TD
    S[Branch dedicato e configurazione Terra] --> INPUTS[M1: identità e copertura degli input]
    INPUTS --> C[Studio iniziale di cluster e sottocluster]
    C --> C1[Confrontare granularità, dimensioni, separazione, stabilità e costi]
    C1 --> C2[Congelare configurazione motivata senza giudizi di test]
    C2 --> Q[Il gruppo sceglie manualmente 6 query pilot e 20 test diverse]
    Q --> N[5 query per fascia di hit e 2 numeriche nelle 20]
    N --> R[Lessicale, semantico puro, ibrido: stessa esclusione tabella sorgente]
    R --> V{Unione fonti e residuo almeno 430 ID validi distinti?}
    V -- No --> D[Registrare deficit o errore; nuova scelta manuale prima del freeze]
    D --> Q
    V -- Sì --> H0[H0: unione deduplicata dei top-30 dei tre motori]
    H0 --> H1[H1 fuori da H0: strati disgiunti, 75% motori, 20% ausiliarie, 5% residuo]
    H1 --> P[Pool comune di 400 coppie per query, top-10 tutti inclusi]
    P --> UI[UI locale Luca, Forest e Dragos, persistenza dei voti]
    UI --> PIL[Pilot Terra: 0 contro 10 few-shot sulle stesse 40 coppie umane]
    PIL --> COST[Token e costi entro 2 USD, proiezione su 8000 coppie]
    COST --> F[Scelta del gruppo e freeze di metodo, query, pool, prompt e ablation]
    F --> L[Unico giudice Terra: predizioni binarie su tutte le 8000 coppie]
    L --> G[Quattro gruppi: top-10 sì o no, predizione 1 o 0]
    G --> A[Audit cieco SRS senza reinserimento: 450 coppie, 150 a testa]
    A --> T[HT e correzione PPI per totali e somme pesate]
    T --> CI[Quattro IC ipergeometrici e Bonferroni: copertura simultanea almeno 95%]
    CI --> M[Precision, pooled Recall, F1 micro e NDCG macro a k 5 e 10]
    M --> REPORT[Report: stime raw e corrette, IC, costi, categorie e limiti]
    REPORT --> AB[Ablation contesto nel ramo testuale: 6 query e pool originale]
    AB --> PPT[PPT finale su matematica e valutazione con sole evidenze disponibili]
    PPT --> END[Verifica, push del branch e successiva integrazione concordata]
```

La soglia 430 riguarda l'unione delle fonti abilitate, dopo esclusioni e deduplicazione;
400 è il numero di coppie annotate per query. La presenza di 430 ID non garantisce
la rilevanza di nessuno di essi. H1 esclude un candidato presente nel top-30 anche
di un solo motore, qualunque sia la fonte che lo propone.

Ogni checkpoint aggiorna la roadmap nello stesso commit e viene pushato sul branch
dopo le verifiche pertinenti. Si procede una parte alla volta; pull e merge
si eseguono soltanto quando concordati, come nell'integrazione del 19 dicembre.

Le fasce di hit lessicali sono 0, 1–99, 100–999, ≥1000. Sono ammessi ranking corti
o vuoti validi: le posizioni mancanti contribuiscono zero senza risultati sostitutivi.
Un guasto non equivale a lista vuota. Il residuo è contabile ma ignoto per rilevanza.
Le probabilità di costruzione del pool non pesano le metriche: gli IC restano sul
pool congelato, con probabilità dell'audit. Le fonti possono cambiare l'ampiezza,
non richiedono ulteriori IC di base.

L'ablation usa 3 query lessicali e 3 semantiche scelte prima dei giudizi umani;
si esegue alla fine sulle stesse 400 candidate, riusando embedding, predizioni e
audit. Titolo e descrizione sono disattivati solo nel ramo testuale. Nessuna
rimozione dei valori e nessuna nuova annotazione.

Il diagramma rappresenta dipendenze: il pilot si conclude prima della costruzione
definitiva dei pool di test. Non si scelgono query o granularità dopo aver visto
le etichette di test. Query manuali e pool finiti limitano l'inferenza al benchmark
congelato. Nessuna fase di questo diagramma attesta esperimenti già eseguiti.

## Studio iniziale di cluster e sottocluster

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
deve precedere il test e non massimizzare i risultati di retrieval sulle etichette
di test. Eventuali affinamenti della griglia sono sviluppo e vanno registrati.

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
i checkpoint e scrive `RUN_INVALID.json`. M2 non è conclusa e M3 non è avviata.

## Query manuali: struttura e diversità

Il gruppo sceglie 6 sorgenti pilot e 20 test disgiunte. Le quote principali di test sono:

| Hit lessicali distinti completi | Query |
|---|---:|
| 0 | 5 |
| 1–99 (almeno un caso con 1–9) | 5 |
| 100–999 | 5 |
| ≥1000 | 5 |

Incrociare cardinalità 1–3, 4–15, 16–99, ≥100 distinti, lingue, namespace,
qualità header e temi (geografia, persone/enti, codici, domini, date, contesto
ambiguo). I temi sono tag, non quote rigide. Includere **2 query numeriche fra
le 20**: identificativo e misura quantitativa. Gli ID sono scelti dal gruppo,
mai generati automaticamente o sostituiti dopo i giudizi. Verificare prima
nell'inventario quali combinazioni esistono; segnalare quote impossibili.

Ranking corti o vuoti validi sono ammessi: posizioni mancanti con contributo 0,
denominatore Precision fisso Qk, nessun fallback. Guasti e artefatti incompatibili
sono errori da risolvere, non ranking vuoti. Le 6 query dell'ablation finale sono
scelte dal gruppo prima dei giudizi, 3 lessicali e 3 semantiche, con almeno 10
risultati per entrambi i motori di base; non coincidono necessariamente con le
6 query di pilot.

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

Pilot: 5 esempi positivi +5 negativi; confronto 0 contro 10 few-shot sulle
stesse 40 coppie umane disgiunte dagli esempi. Tetto **2 USD incluse ripetizioni**.
Registrare input/output/reasoning/cache, costi e proiezione su 8000 coppie;
il gruppo sceglie la configurazione finale prima del test. Tariffe Batch di
riferimento del 18 dicembre: 0,50 USD/M input e 2,50 USD/M output per richieste
entro 272000 token input; registrare le tariffe applicate e le altre componenti.
Chiave solo nel `.env` ignorato, mai in Git/log/report. Risposte invalide o
insufficienti non diventano 0.

UI locale prima del pilot umano: scelta Luca, Forest o Dragos; due colonne
affiancate e chiavi evidenziate; apertura interna di una tabella alla volta
in sola lettura; due voti a sinistra **1 Join rilevante, anche con conversioni**
e **0 Join non rilevante**. Nessun Rimanda, voto altrui o segnale LLM. Un errore
di caricamento blocca il voto. Salvataggio persistente atomico, ripresa e
protezione dai doppi invii. Audit: 450 coppie, 150 a testa, assegnate casualmente
e bilanciate fra gruppi; totale massimo 500 atti, inclusi 10+40 di sviluppo.

Ablation finale B: confrontare ramo testuale completo (header, label, tipo,
titolo, descrizione) con header/label/tipo. Mantenere query testuale, vettori,
punteggi vettoriali, boost rimanenti e RRF invariati. Ricalcolare entrambe le
configurazioni sulle stesse 400 candidate delle 6 query prescelte. Riutilizzare
giudizi/audit originali, senza rigenerazioni o nuove annotazioni. Riportare
Precision, pooled Recall, F1 e NDCG a k=5,10 e IC derivati dagli stessi quattro
gruppi; la conclusione riguarda il solo ramo testuale, non il contesto già
presente negli embedding. **Nessuna ablation sulla rimozione dei valori**.

## Checkpoint Git

Ogni obiettivo concluso comporta aggiornamento della roadmap, verifiche pertinenti,
commit dei soli file pertinenti e push del branch di progetto. Non usare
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
