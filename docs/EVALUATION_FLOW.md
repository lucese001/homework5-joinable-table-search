# Processo di valutazione

Disegno approvato prima dell'implementazione · 18 dicembre 2026.
Le attività sono nella [roadmap](ROADMAP.md), con [configurazione Terra](../config/evaluation.json).

```mermaid
flowchart TD
    S[Branch dedicato e configurazione Terra] --> I[M1: identità e copertura degli input]
    I --> C[Studio iniziale di cluster e sottocluster]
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
    T --> I[Quattro IC ipergeometrici e Bonferroni: copertura simultanea almeno 95%]
    I --> M[Precision, pooled Recall, F1 micro e NDCG macro a k 5 e 10]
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
dopo le verifiche pertinenti. Si procede una parte alla volta, senza pull o merge.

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
