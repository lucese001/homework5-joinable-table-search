# Ablation lessicali

Stesse 35 query e snapshot. Escluse tutte le colonne della tabella sorgente.
IDCG comune: unione giudicata dei tre top-10. Nessuna recall del corpus reale.

| Metodo | P@1 | P@10 | MRR@10 | nDCG@10 pool comune |
|---|---:|---:|---:|---:|
| overlap_information | 0.9714 | 0.9400 | 0.9857 | 0.9784 |
| overlap_only | 0.9714 | 0.9171 | 0.9714 | 0.9673 |
| information_only | 0.9714 | 0.9400 | 0.9857 | 0.9784 |

Exploratory selected text queries; inherited and new primary AI labels, no independent audit. No corpus recall or F1.
Le ablation sono varianti sperimentali, non fallback del motore di produzione.
