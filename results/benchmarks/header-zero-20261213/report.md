# Header visibili, contributo all’overlap pari a zero

35 query reali, stesso snapshot e pool giudicato. Tutte le colonne della tabella sorgente sono escluse.
I nomi delle colonne rimangono nelle evidenze del giudice. Nessun nuovo giudizio AI.

| Misura | Baseline | Header a zero | Delta |
|---|---:|---:|---:|
| P@1 | 0.971429 | 0.971429 | +0.000000 |
| P@5 | 0.965714 | 0.965714 | +0.000000 |
| P@10 | 0.940000 | 0.940000 | +0.000000 |
| Success@10 | 1.000000 | 1.000000 | +0.000000 |
| MRR@10 | 0.985714 | 0.985714 | +0.000000 |
| nDCG@10 pool comune | 0.978417 | 0.978417 | +0.000000 |

Header esclusi dalle query: 35 celle.
Query con valori cambiati: 0/35.
Ranking e punteggi identici: 35/35.

La pipeline corrente esclude già gli header marcati prima di costruire i distinti.
Il ranking non usa la somiglianza tra nomi di colonna: l’azzeramento esplicito è quindi un controllo della pipeline, non una nuova feature.
Un testo presente anche in una vera cella dati resta un valore dati valido; non viene eliminato solo perché appare in un header.

35 selected exploratory real queries; original AI judgments provisional; no corpus recall. Header classification errors in the raw are not inferred or repaired.
