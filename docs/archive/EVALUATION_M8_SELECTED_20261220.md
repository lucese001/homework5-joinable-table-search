# M8 · metriche scelte dal gruppo: Precision@10 e NDCG@10

Il gruppo sceglie **Precision@10 ordinaria** e **NDCG@10** come metriche
correnti, conservando gli esperimenti precedenti. L'esclusione richiesta
riguarda T07, North American Numbering Plan / Area codes, nella sola
Precision di joinabilità: circa 1,27 pertinenti attesi nel suo pool.
Restano 19 query e 190 posizioni. Precision semantica su tutte le venti:
T07 ha circa 102 pertinenti semantici attesi. NDCG su tutte le venti per
entrambe le rubriche. La scelta è successiva all'esame dei risultati.

Nessun pool, ranking, giudizio o probabilità è modificato. T07 resta
nell'universo di 8.000 coppie, nell'audit e nelle diagnostiche globali.
Il dominio della Precision viene pesato con le probabilità originali:
non si ricostruiscono gli strati dopo l'esclusione. Precision ha denominatore
fisso Q*10 e conta come zero le eventuali posizioni mancanti.

## Precision@10

Valori percentuali. PPI e HT sono punti raw; gli IC derivano dall'evento
umano originale. La precedente Precision PPI su venti query è nel JSON.

| Target | Motore | Query | LLM | PPI | HT | IC simultaneo 95% |
|---|---|---:|---:|---:|---:|---|
| Joinabilità | Lessicale | 19 | 91,58 | 69,57 | 67,93 | [34,21; 86,32] |
| Joinabilità | Semantico | 19 | 73,68 | 69,39 | 69,57 | [25,79; 81,05] |
| Joinabilità | Ibrido | 19 | 75,26 | 57,60 | 51,39 | [18,42; 75,26] |
| Semantica | Lessicale | 20 | 86,00 | 78,17 | 76,98 | [56,00; 88,50] |
| Semantica | Semantico | 20 | 93,50 | 88,26 | 88,69 | [55,50; 93,50] |
| Semantica | Ibrido | 20 | 79,00 | 76,81 | 72,24 | [48,00; 86,50] |

## NDCG@10

Nessuna esclusione: venti query. Valori percentuali. Il punto PPI raw di
joinabilità resta non definito per T08; non viene eliminata la query dalla
media. I punti proiettati sono descrittivi e possono introdurre bias.
La proiezione non modifica gli intervalli, tutti invariati dalla prima M8.

| Target | Motore | LLM | PPI raw | PPI proiettata | HT raw | IC simultaneo 95% |
|---|---|---:|---:|---:|---:|---|
| Joinabilità | Lessicale | 87,69 | n.d. | 67,60 | 65,11 | [21,89; 93,47] |
| Joinabilità | Semantico | 76,06 | n.d. | 70,19 | 77,15 | [27,18; 91,39] |
| Joinabilità | Ibrido | 73,87 | n.d. | 57,50 | 54,75 | [17,71; 84,88] |
| Semantica | Lessicale | 86,61 | 80,47 | 80,47 | 79,76 | [28,29; 92,30] |
| Semantica | Semantico | 94,55 | 88,59 | 88,12 | 95,46 | [39,89; 95,27] |
| Semantica | Ibrido | 79,42 | 78,23 | 78,23 | 74,83 | [28,92; 87,56] |

HT proiettata e flag di instabilità restano nel JSON/CSV completi.

## Errori dei giudici rispetto agli umani

L'audit globale resta di 420 coppie per rubrica, senza esclusioni.
I conteggi sono osservazioni reali, non estrapolazioni.

| Giudice / rubrica | TP | TN | FP | FN | Disaccordi | Errore osservato |
|---|---:|---:|---:|---:|---:|---:|
| Terra / joinabilità | 142 | 189 | 68 | 21 | 89/420 | 21,19% |
| Luna / semantica | 225 | 105 | 53 | 37 | 90/420 | 21,43% |

Quattro coppie Luna erano nel prompt. Escludendole dal solo conteggio
di accordo: 90 disaccordi su 416, 21,63%. Questo non elimina la dipendenza
fra gli esempi e le altre predizioni. Le rubriche sono diverse: non si
confrontano i due tassi come graduatoria di modelli sullo stesso compito.

Stime sull'intero universo di 8.000 coppie, usando direttamente HT degli
indicatori di errore, con le probabilità originali:

| Giudice | FP stimati [IC] | FN stimati [IC] | Errori stimati [IC] | Tasso di errore [IC] |
|---|---|---|---|---|
| Terra | 1.128,20 [783; 1.505] | 315,42 [108; 702] | 1.443,63 [891; 2.207] | 18,05% [11,14%; 27,59%] |
| Luna | 1.065,39 [53; 2.505] | 803,64 [37; 2.725] | 1.869,03 [90; 5.230] | 23,36% [1,13%; 65,38%] |

La formula è `FP_hat=sum_S f*(1-Y)/rho`, `FN_hat=sum_S (1-f)*Y/rho`.
Si verifica indipendentemente l'identità:
`positivi LLM - FP_hat + FN_hat = totale PPI`.
Per Terra: 2.955 - 1.128,20 + 315,42 = 2.142,22.
Per Luna: 4.026 - 1.065,39 + 803,64 = 3.764,24.

Nel precedente riepilogo in chat, FP Luna era invece stimato come
`4.026 - HT(TP) = 801,80`, ottenendo un errore totale del 20,07%.
Questa è una diversa costruzione dello stimatore, non il conteggio HT
diretto dei falsi positivi. Si standardizza qui l'errore dei residui PPI,
per cui i FP Luna stimati sono 1.065,39 e il tasso è 23,36%.
I 53 FP e 37 FN osservati non cambiano. Il vecchio valore complementare
rimane nel JSON come `complement_of_ht_true_positives`.

Gli errori osservati e stimati nei top-10 di ogni motore sono esportati
separatamente in `errors.csv`. Usano lo stesso dominio della rispettiva
Precision: 190 posizioni per joinabilità, 200 per semantica.

## Verifiche e limiti

Gli IC riusano i quattro intervalli ipergeometrici umani per rubrica:
copertura simultanea almeno 95% separata, non congiunta sulle due.
Non dipendono dalla proiezione dei punti e non promettono intervalli
stretti. Restano le assunzioni sugli umani corretti rispetto alla rubrica
e sulla dipendenza trascurabile dai quattro esempi Luna per i punti PPI.
L'esclusione è post hoc e dichiarata; non si rivendica un protocollo
preregistrato né superiorità di un motore dagli intervalli ampi.

Undici nuovi test: esclusione dell'intera query, denominatore fisso con
ranking corto/vuoto, errori su dominio con probabilità originali,
distinzione HT diretto/complemento HT, censimento contro matrice indipendente,
enumerazione delle etichette compatibili per Precision ed errore.
La verifica indipendente conferma 182 valori con `Fraction` e conteggi
di dominio, senza chiamare gli stimatori. 102 input congelati invariati.
Riproduzione offline identica, escluse le date. Suite completa: **467 test
offline passati**, sette integrazioni deselezionate, 136,77 secondi; un
warning Starlette/httpx preesistente. Nessuna integrazione Elasticsearch
necessaria per questo ricalcolo offline. Hash nell'attestazione finale.

## Risultati

- [JSON](../../results/validation/evaluation-m8-selected-20261220/metrics.json),
  [CSV metriche](../../results/validation/evaluation-m8-selected-20261220/metrics.csv),
  [CSV errori](../../results/validation/evaluation-m8-selected-20261220/errors.csv),
  [verifica](../../results/validation/evaluation-m8-selected-20261220/verification.json),
  [attestazione](../../results/validation/evaluation-m8-selected-20261220/completion.json).
- Generazione privata `results/validation/local/evaluation/m8-selected-metrics-20261220/`.
- [Contratto corrente](../EVALUATION_DESIGN.md#decisione-corrente-precision10-e-ndcg10),
  [comandi](../README.md#m8--metriche-e-intervalli-conclusi).

Nessuna nuova annotazione, chiamata API, ablation o avvio M9.
