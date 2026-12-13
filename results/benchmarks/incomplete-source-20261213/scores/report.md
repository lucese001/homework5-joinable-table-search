# Colonna sorgente incompleta

35 sorgenti, baseline completa e cinque maschere per livello (seed 42–46).
Campionamento dei distinti: floor(quota × n), almeno un valore. Maschere 50% incluse nelle maschere 75% dello stesso seed.
Indice, frequenze, esclusioni e significato della gold restano quelli dello snapshot originale.

| Valori nominali | Quota effettiva media | P@1 | P@5 | P@10 | MRR@10 | nDCG@10 pool comune |
|---|---:|---:|---:|---:|---:|---:|
| 100% | 100.00% | 0.9714 | 0.9657 | 0.9400 | 0.9857 | 0.9747 |
| 75% | 71.87% | 0.9657 | 0.9531 | 0.9291 | 0.9829 | 0.9627 |
| 50% | 48.46% | 0.9371 | 0.9349 | 0.9069 | 0.9583 | 0.9415 |

Pool: 798 coppie; 398 nuove letture; 0 giudizi mancanti.
Le medie sono prima calcolate sulle cinque maschere della stessa sorgente, poi sulle 35 sorgenti.
Top-10 corti e assenti restano nel denominatore; giudizi mancanti sono N/A, non negativi.
Le posting attese sono conteggi logici da df, non latenze misurate.

Exploratory selected sources; primary AI labels, no independent audit. Query masks are nested; five replicas are averaged per source, not 175 independent sources. No corpus recall or condition latency.
