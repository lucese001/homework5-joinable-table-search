# Mini test sintetico

16 tabelle, quattro query, 60 coppie annotate prima della ricerca.

| Misura macro | Valore |
|---|---:|
| p1_macro | 0 |
| p5_macro | 0.15 |
| p10_macro | 0.075 |
| success10_macro | 0.75 |
| mrr10_macro | 0.375 |
| recall10_macro_defined | 0.5 |
| recall10_defined_queries | 3 |

Overlap e ordine coincidono con attesi manuali e Brute Force. Tutti i primi risultati sono semanticamente non rilevanti: il primo rilevante compare secondo in tre query. Tre candidati rilevanti hanno overlap zero e non vengono recuperati. La quarta query non ha rilevanti: recall N/A. La recall usa tutte le 15 colonne esterne, non soltanto i risultati restituiti. La soglia corpus >=20 non è applicata alla fixture.
