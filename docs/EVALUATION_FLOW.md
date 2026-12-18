# Processo di valutazione

Disegno definito prima dell'implementazione · 18 dicembre 2026.
Le attività e i criteri di completamento sono nella [roadmap](ROADMAP.md).

```mermaid
flowchart TD
    S[Branch dedicato, inventario e identità snapshot] --> C[Studio iniziale di cluster e sottocluster]
    C --> C1[Confrontare granularità, dimensioni, separazione, stabilità e costi]
    C1 --> C2[Congelare configurazione motivata senza giudizi di test]
    C2 --> Q[Il gruppo sceglie manualmente 6 query pilot e 20 test diverse]
    Q --> N[Includere esattamente 2 query numeriche nel test]
    N --> R[Lessicale, semantico puro, ibrido: stessa esclusione tabella sorgente]
    R --> V{Ogni motore ha almeno 10 risultati e unione fonti almeno 430 ID distinti?}
    V -- No --> D[Registrare deficit o errore; nuova scelta manuale prima del freeze]
    D --> Q
    V -- Sì --> H0[H0: unione deduplicata dei top-30 dei tre motori]
    H0 --> H1[H1: espansione da ranking profondi, KG, cluster e sottocluster fuori da tutto H0]
    H1 --> P[Pool comune di 400 coppie per query, top-10 tutti inclusi]
    P --> PIL[Pilot: rubrica binaria, evidenza, 10 few-shot e 40 giudizi umani]
    PIL --> F[Congelare metodo, motori, query test, pool, prompt e budget]
    F --> L[Unico giudice Sol: predizioni binarie su tutte le 8000 coppie]
    L --> G[Quattro gruppi: top-10 sì o no, predizione 1 o 0]
    G --> A[Audit umano cieco SRS senza reinserimento: fino a 450 atti]
    A --> T[HT e correzione PPI per totali e somme pesate]
    T --> I[Quattro IC ipergeometrici e Bonferroni: copertura simultanea almeno 95%]
    I --> M[Precision, pooled Recall, F1 micro e NDCG macro a k 5 e 10]
    M --> REPORT[Report: stime raw e corrette, IC, costi, categorie e limiti]
    REPORT --> PPT[PPT finale su matematica e valutazione con sole evidenze disponibili]
    PPT --> END[Verifica, push del branch e successiva integrazione concordata]
```

La soglia 430 riguarda l'unione delle fonti abilitate, dopo esclusioni e deduplicazione;
400 è il numero di coppie annotate per query. La presenza di 430 ID non garantisce
la rilevanza di nessuno di essi. H1 esclude un candidato presente nel top-30 anche
di un solo motore, qualunque sia la fonte che lo propone.

Il diagramma rappresenta dipendenze: il pilot si conclude prima della costruzione
definitiva dei pool di test. Non si scelgono query o granularità dopo aver visto
le etichette di test. Query manuali e pool finiti limitano l'inferenza al benchmark
congelato. Nessuna fase di questo diagramma attesta esperimenti già eseguiti.
