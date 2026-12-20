# M8 · ricalcolo normalizzato richiesto dal gruppo

La valutazione ora affianca alla baseline ordinaria la **Capped Recall@k
macro**, equivalente alla precision normalizzata al massimo ottenibile.
Il cambiamento è stato richiesto dopo la lettura dei risultati M8: non è
descritto come protocollo preregistrato. Nessun ranking, voto o campione è
stato modificato; nessun nuovo invio API o giudizio umano.

## Definizione e universo

L'universo è costituito dalle 8.000 coppie congelate: ogni query ha il suo
pool di 400 candidate. Per ciascuna query con almeno un pertinente:

`S_qk = T_qk / min(k,R_q)`; risultato aggregato = media a pari peso delle query.

Precision ordinaria `T/k`, divisa per il massimo ottenibile `min(k,R)/k`,
dà la stessa formula. **Precision normalizzata = Capped Recall = loro F1
normalizzata**: tre alias, una sola misura. La F1 micro ordinaria rimane
nei risultati storici. NDCG è conservata con gli stessi punti e IC di M8.
Riferimento: [Thakur et al., BEIR, NeurIPS 2021, appendice G](https://arxiv.org/html/2104.08663v4#A7).

Un unico pertinente disponibile e recuperato vale 100%, anche al rank 10;
dieci recuperati su duecento disponibili valgono 100%. NDCG distingue invece
la posizione del pertinente. Sono stati verificati entrambi i casi su
fixture con verità completa indipendente.

Tutte le venti query hanno almeno un positivo umano in ciascuna rubrica:
nessuna esclusione dalla media corrente. In generale le query certificate
senza pertinenti sono riportate separatamente; se la loro positività è
incerta si considerano conservativamente le possibili appartenenze alla
media. Un insieme interamente privo di pertinenti dà misura non definita.

## Risultati normalizzati

Valori percentuali. Le colonne raw mantengono le stime originali, anche
instabili. I punti proiettati limitano R, poi T, alla regione fisica coerente
con i positivi/negativi umani osservati dentro e fuori dal top-k. Non si
arrotondano i totali frazionari, non si creano etichette. La proiezione è
descrittiva, può introdurre bias e non viene usata per gli intervalli.

| Target | Motore | k | LLM | PPI raw | PPI proiettata | HT raw | HT proiettata | IC simultaneo 95% |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Joinabilità | Lessicale | 10 | 87,00 | n.d. | 66,34 | 64,53 | 56,54 | [32,50; 96,79] |
| Joinabilità | Semantico | 10 | 71,67 | n.d. | 68,46 | 71,10 | 62,40 | [25,00; 94,06] |
| Joinabilità | Ibrido | 10 | 73,17 | n.d. | 57,26 | 53,82 | 51,83 | [18,00; 88,24] |
| Joinabilità | Lessicale | 5 | 87,00 | 62,59 | 64,74 | 57,97 | 47,36 | [19,00; 85,75] |
| Joinabilità | Semantico | 5 | 75,67 | 67,24 | 71,84 | 74,35 | 54,74 | [26,00; 86,00] |
| Joinabilità | Ibrido | 5 | 76,67 | 57,76 | 63,95 | 57,97 | 40,31 | [19,00; 76,50] |
| Semantica | Lessicale | 10 | 86,00 | 78,17 | 78,01 | 76,98 | 63,81 | [56,00; 92,22] |
| Semantica | Semantico | 10 | 93,50 | 88,26 | 87,63 | 88,69 | 77,24 | [55,50; 95,50] |
| Semantica | Ibrido | 10 | 79,00 | 76,81 | 76,95 | 72,24 | 66,08 | [48,00; 88,30] |
| Semantica | Lessicale | 5 | 88,00 | 83,22 | 82,58 | 78,51 | 63,00 | [28,00; 89,00] |
| Semantica | Semantico | 5 | 94,00 | 89,63 | 87,99 | 91,29 | 69,86 | [39,00; 94,00] |
| Semantica | Ibrido | 5 | 79,00 | 80,73 | 80,00 | 76,36 | 54,69 | [29,00; 86,00] |

A k=10 il raw PPI di joinabilità non è definito per tutti i motori a causa
del totale raw negativo stimato per T08, nonostante nove positivi umani
osservati. La query rimane nella media: non viene eliminata e il valore
raw aggregato resta `null`. Il punto proiettato e il suo conteggio di
rettifiche numeriche sono espliciti. Non sono revisioni dei voti umani.

## NDCG conservata

| Target | Motore | k | PPI proiettata | IC simultaneo 95% |
|---|---|---:|---:|---|
| Joinabilità | Lessicale | 10 | 67,60 | [21,89; 93,47] |
| Joinabilità | Semantico | 10 | 70,19 | [27,18; 91,39] |
| Joinabilità | Ibrido | 10 | 57,50 | [17,71; 84,88] |
| Joinabilità | Lessicale | 5 | 66,82 | [20,35; 84,26] |
| Joinabilità | Semantico | 5 | 74,22 | [28,85; 85,12] |
| Joinabilità | Ibrido | 5 | 65,83 | [19,71; 76,75] |
| Semantica | Lessicale | 10 | 80,47 | [28,29; 92,30] |
| Semantica | Semantico | 10 | 88,12 | [39,89; 95,27] |
| Semantica | Ibrido | 10 | 78,23 | [28,92; 87,56] |
| Semantica | Lessicale | 5 | 84,40 | [29,09; 90,38] |
| Semantica | Semantico | 5 | 88,06 | [40,48; 94,44] |
| Semantica | Ibrido | 5 | 80,83 | [29,61; 86,26] |

Punti NDCG raw, LLM e HT, proiezioni e baseline ordinaria sono nei file
completi. Il ricalcolo non modifica i totali di rilevanti o i disaccordi
LLM/uomo: cambia la definizione delle metriche di retrieval.

## Intervalli, verifiche e limiti

Si riusano esattamente i quattro IC umani ipergeometrici per rubrica, otto
totali. I limiti dei conteggi di query/top-k sono propagati al rapporto
con denominatore capped, poi alla media macro. I limiti vengono rafforzati
con la precision macro ordinaria e con il conteggio aggregato delle query
che hanno almeno k positivi. Nessun nuovo test, bootstrap o normalità.
Copertura simultanea almeno 95% separatamente per rubrica, non congiunta
sulle due. Gli IC sono ampi e non attestano superiorità di un motore.

Rimane l'assunzione sulla dipendenza dai quattro esempi del prompt Luna
per i punti semantici PPI. Gli IC del disegno umano non usano Luna.
Le etichette umane sono assunte corrette rispetto alla rubrica.

22 nuovi test passati: esempi della definizione, censimento, positivi rari,
query vuote/certamente o possibilmente positive, popolazioni interamente
vuote, proiezione, raw non definito, enumerazione di tutte le completazioni
compatibili e verifica della media con appartenenza incerta. Il caso con
tutte le query note avere almeno k positivi restituisce esattamente i
limiti della precision ordinaria.

La verifica indipendente, senza chiamare gli stimatori, conferma **5.928
valori** con aritmetica `Fraction` e conteggi di dominio. **102 input
invariati**, inclusa la baseline privata M8 e tutte le evidenze congelate.
La ripetizione offline in una generazione separata restituisce risultati
identici, escluse le date. **456 test offline passati**, sette integrazioni
deselezionate, 179,90 secondi; un warning Starlette/httpx preesistente.
Nessuna integrazione Elasticsearch necessaria per questo ricalcolo offline.
Hash e riepilogo nell'attestazione finale.

## Artefatti

- [JSON aggregato](../../results/validation/evaluation-m8-normalized-20261220/metrics.json),
  [CSV](../../results/validation/evaluation-m8-normalized-20261220/metrics.csv),
  [verifica indipendente](../../results/validation/evaluation-m8-normalized-20261220/verification.json),
  [attestazione](../../results/validation/evaluation-m8-normalized-20261220/completion.json).
- Generazione privata completa:
  `results/validation/local/evaluation/m8-normalized-20261220-v2/`.
  Include tutte le quantità per query, raw/proiettate, vincoli osservati,
  hash e provenienza. Il primo checkpoint senza suffisso è conservato.
- Ripetizione: `results/validation/local/evaluation/m8-normalized-20261220-reproduction/`.
- [Baseline originale M8](EVALUATION_M8_20261220.md), conservata integralmente.
- [Contratto](../EVALUATION_DESIGN.md#ricalcolo-normalizzato-richiesto-dal-gruppo-dopo-m8)
  e [comandi](../README.md#m8--metriche-e-intervalli-conclusi).

Nessun avvio M9, nessuna ablation, rigenerazione, nuova annotazione o modello.
