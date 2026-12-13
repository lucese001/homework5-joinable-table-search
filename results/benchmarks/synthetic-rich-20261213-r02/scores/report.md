# Benchmark sintetico controllato

24 query, 1176 colonne, sei scenari con quattro repliche.
Gold esaustiva congelata prima della ricerca; 16 positivi diretti e 8 alias per query.
Gli alias hanno una conversione biunivoca dichiarata. Le collisioni appartengono a namespace incompatibili.
Ogni query ha almeno 20 candidati esterni con overlap positivo; nessun top-10 incompleto.

| Scenario | P@10 operativo | P@10 semantico | nDCG@10 operativo |
|---|---:|---:|---:|
| clean_keys | 1.000 | 1.000 | 1.000 |
| partial_coverage | 0.625 | 0.625 | 0.684 |
| noise_and_duplicates | 0.675 | 0.675 | 0.742 |
| common_tokens | 0.700 | 0.700 | 0.794 |
| numeric_collisions | 0.500 | 0.500 | 0.509 |
| format_variants | 1.000 | 1.000 | 1.000 |

P@10 uguali tra obiettivi sono possibili: gli alias senza overlap non sono recuperabili dal motore esatto.
La recall sintetica espone questo limite senza inventare una recall del corpus reale.
I quattro casi avversi storici restano in experiments.ai_v2_synthetic come diagnostica separata.
