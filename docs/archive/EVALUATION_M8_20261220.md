# M8 · metriche e verifica matematica · 20 dicembre 2026

M8 conclusa su 20 query manuali, 8.000 coppie di pool e 420 coppie umane
finali con due rubriche. Nessuna modifica a ranking, pool, probabilità,
assegnazioni, giudizi umani o predizioni Terra. M9 e ablation non avviate.

## Dove sono i risultati

- [Metriche JSON aggregate](../../results/validation/evaluation-m8-20261220/metrics.json):
  entrambe le rubriche, tre motori, k=5,10, LLM-only/PPI/HT, raw,
  proiezioni separate e intervalli simultanei.
- [CSV](../../results/validation/evaluation-m8-20261220/metrics.csv): 12 righe
  rubrica × motore × k, con le quattro metriche nelle colonne.
- [Verifica indipendente](../../results/validation/evaluation-m8-20261220/verification.json)
  e [attestazione di chiusura](../../results/validation/evaluation-m8-20261220/completion.json).
- Generazione privata completa:
  `results/validation/local/evaluation/m8-dual-metrics-20261220-v2/`.
  Contiene `metrics.json` con totali, DCG e NDCG per query, flag di instabilità,
  hash degli input, consolidato semantico Parquet/JSONL, ricevute di provenienza
  e `complete.json`. Il primo checkpoint senza suffisso è superato e conservato.
  La cartella con suffisso `-reproduction` conserva una ripetizione offline.

## Stime sul pool e precision a k=10

Queste quantità riguardano il pool delle query fissate, non l'intero corpus.

| Target | Positivi LLM | Totale PPI | Totale HT umano | IC simultaneo 95% sul totale |
|---|---:|---:|---:|---|
| Joinabilità | 2.955 | 2.142,22 | 2.142,22 | [1.558; 2.874] |
| Rilevanza semantica | 4.026 | 3.764,24 | 4.027,84 | [3.148; 4.895] |

Il totale joinabilità PPI coincide algebricamente con HT perché Terra è
costante entro ogni gruppo. Per Luna si applica la formula generica anche
al totale. La vicinanza fra totale HT e totale Luna non è una misura di accordo.

| Target | Motore | Precision PPI@10 | IC simultaneo 95% |
|---|---|---:|---|
| Joinabilità | Lessicale | 66,09% | [32,50%; 83,00%] |
| Joinabilità | Semantico | 65,55% | [25,00%; 77,50%] |
| Joinabilità | Ibrido | 54,35% | [18,00%; 72,00%] |
| Rilevanza semantica | Lessicale | 78,17% | [56,00%; 88,50%] |
| Rilevanza semantica | Semantico | 88,26% | [55,50%; 93,50%] |
| Rilevanza semantica | Ibrido | 76,81% | [48,00%; 86,50%] |

Gli IC sono ampi; questa tabella non attesta superiorità statistica di un
motore. Recall è micro sul candidate set, F1 è micro e NDCG è macro binaria;
precision ha denominatore fisso Qk, anche con posizioni mancanti.

## NDCG e instabilità conservate

A k=10 la NDCG PPI raw di joinabilità è `null` per tutti e tre i motori:
almeno un plug-in per query non è definito. Non vengono eliminate query
dalla media né sostituiti questi valori con zero. Le NDCG proiettate,
descrittive e potenzialmente distorte, sono 0,6760 lessicale, 0,7019
semantico e 0,5750 ibrido. Gli IC NDCG restano calcolabili dai limiti umani.

Per il target semantico le NDCG raw@10 sono rispettivamente 0,8047, 0,8859
e 0,7823; la proiezione semantica del motore semantico dà 0,8812.
Tutti i valori raw, i totali per query, le proiezioni e i flag restano nei
risultati, anche quando il punto è fuori dall'intervallo o dalla regione fisica.
Gli intervalli non vengono costruiti dai punti proiettati.

## Metodo e limiti

Gli stessi quattro gruppi globali M7 (top-10 uniti × Terra) e le loro
probabilità sono riusati per entrambe le rubriche. I campioni hanno quote
117/94/93/116, su popolazioni 357/124/2.598/4.921. Il campionamento è stato
riprodotto dal seed originale e riconciliato con il manifest.

Quattro intervalli ipergeometrici per rubrica, ciascuno al 98,75%, e
Bonferroni producono copertura simultanea almeno 95% **separatamente per
rubrica**, non 95% congiunto sulle due. Le somme pesate e tutte le metriche
derivano dallo stesso evento umano della rispettiva rubrica. Non si assume
un tasso di errore omogeneo fra query o motori. Gli intervalli dipendono
dalle etichette umane e dal disegno originale, senza residui Luna e senza
centrarli sulla PPI: la loro garanzia non richiede indipendenza da Luna.

La PPI semantica usa i quattro esempi scelti nell'audit, come autorizzato
dal gruppo. Per il **punto PPI** si assume trascurabile questa dipendenza;
non si dimostra né si rivendica la sua non distorsione design-based.
L'HT umano rimane disponibile come riferimento senza tale dipendenza.
Le quattro coppie restano marcate `used_as_fewshot` nel consolidato privato.

Le etichette umane sono assunte corrette rispetto alla rubrica. Non si
quantificano errori umani, selezione manuale delle query o rilevanti esterni
al pool. La semantica è un secondo target sperimentale, distinto dalla joinabilità.
Contratto aggiornato in [EVALUATION_DESIGN](../EVALUATION_DESIGN.md#estensione-m8-autorizzata-il-20-dicembre-2026).

## Validazione ed esecuzione

- 27 nuovi test matematici/parser: censimento contro oracolo indipendente,
  zero/tutti positivi, gruppi piccoli/vuoti/censiti, predittore perfetto,
  domini pesati, valori raw fuori range e denominatori nulli.
- Copertura ipergeometrica verificata su tutte le popolazioni fino a 14
  unità; limiti pesati confrontati con tutte le completazioni compatibili,
  incluse le trasformazioni nelle quattro metriche.
- 2.376 confronti indipendenti con aritmetica scalare e `Fraction`, leggendo
  pool, predizioni e SQLite originali senza chiamare gli stimatori M8.
- 434 test offline passati, sette integrazioni deselezionate; un warning
  preesistente Starlette/httpx. Nessuna integrazione Elasticsearch necessaria.
- 424 ricevute di evidenza ricalcolate; storia delle quattro revisioni e
  vista finale riconciliate. 97 file di input invariati prima/dopo.
- Ripetizione offline in una nuova generazione: rubriche, stime, intervalli,
  hash degli input e del codice identici, escluse le date di esecuzione.

Luna è stato consolidato da 1.600 risposte riuscite: un errore di trasporto
su cinque coppie è stato recuperato con una sola richiesta identica,
conservando errore e risposta separatamente. Sono 8.000 etichette uniche
binarie, nessun caso irrisolto. Usage riuscito: 13.060.938 input e 184.024
output; il preventivo Batch storico non è una fattura Responses. Endpoint
usato conforme alla [documentazione OpenAI Responses](https://developers.openai.com/api/reference/python/resources/responses/methods/create).
Questo è l'unico nuovo invio della milestone; il calcolo e la riproduzione
di M8 sono offline. Vedi [raccolta Luna](../LUNA_SEMANTIC.md).

Comandi riproducibili nella [guida operativa](../README.md#m8--metriche-e-intervalli-conclusi).
Prossimo passo M9, soltanto dopo il riepilogo al gruppo.
