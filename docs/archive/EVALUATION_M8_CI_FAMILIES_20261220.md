# M8 · famiglie esatte separate e sensibilita normale della Precision

Il gruppo approva, dopo aver esaminato i risultati, due modifiche agli IC.
I punti PPI/HT/LLM, le esclusioni e le metriche restano invariati:
Precision@10 ordinaria su 19 query per joinabilita (senza T07), su venti
per semantica; NDCG@10 su venti per entrambe. Universo: 8.000 coppie,
audit probabilistico: 420 coppie. Nessun nuovo giudizio o invio API.

## 1. IC esatti con famiglie separate

La Precision di ogni motore ha peso zero nei gruppi G3/G4, esterni
all'unione top-10. Si assegna quindi alpha=0,05 ai soli G1/G2:
alpha=0,025 per gruppo, IC ipergeometrici individuali al 97,5%.
La propagazione pesata conserva gli estremi compatibili con i totali
umani, senza assumere errori omogenei tra query o indipendenza tra IC.
Il campione di ogni strato rimane quello originale: non si condiziona
sui soli elementi top-10 del singolo motore e non si ricampiona T07.

La garanzia e **almeno 95% simultaneo sui tre motori della sola Precision,
per ciascuna rubrica separatamente**. NDCG conserva i quattro IC originali
G1-G4 (alpha=0,0125 per gruppo) e la propria garanzia simultanea al 95%.
Non si dichiara 95% congiunto su Precision e NDCG, sulle due rubriche,
ne sugli IC normali riportati accanto. Gli IC degli errori conservano
la famiglia originale di quattro gruppi e non sono ristretti.

Queste sono garanzie di disegno per i domini specificati; la scelta post hoc
di T07 e delle famiglie non fornisce copertura selettiva aggiuntiva rispetto
a tutte le possibili decisioni prese osservando i risultati.

## 2. IC normali marginali: analisi di sensibilita

Per ogni gruppo si usa il residuo `z_i = a_i*(Y_i-f_i)`, dove `a_i` indica
il dominio top-10 del motore e delle query ammesse. La varianza campionaria
`s_g^2` include **tutte le m_g osservazioni audit**, anche gli zeri fuori dominio.

```text
V_hat(T_PPI) = sum_g M_g^2 * (1-m_g/M_g) * s_g^2/m_g
SE(P_PPI) = sqrt(V_hat)/(10*Q)
IC normale marginale 95% = P_PPI +/- 1,959964 * SE
```

Il fattore `(1-m_g/M_g)` corregge il campionamento senza reinserimento.
Per predizioni fissate indipendentemente dal campione, la varianza stimata
e non distorta sotto il disegno SRSWOR stratificato;
questo **non rende esatta la copertura normale**. Sono necessarie condizioni
asintotiche per popolazioni finite (nessuna osservazione dominante, numerosita
e variabilita dei residui adeguate). Non si assumono uguali tassi di errore
fra query o strati. Audit umano corretto e disegno probabilistico restano
assunzioni; per Luna resta anche la dipendenza non quantificata dai quattro
esempi audit usati nel prompt. Nessun IC normale e applicato a NDCG.

Gli intervalli sono marginali, approssimati e non troncati artificialmente
a [0,1]. Non sostituiscono gli IC esatti come risultato principale.
L'allegato matematico vietava il loro uso ufficiale con varianza osservata
zero: qui si documenta una deroga limitata alla sensibilita richiesta.

## Precision@10: confronto percentuale

| Rubrica | Motore | PPI | IC esatto 95% precedente | IC esatto 95% separato | IC normale marginale 95% | SE (punti %) |
|---|---|---:|---|---|---|---:|
| Joinabilita | Lessicale | 69,57 | [34,21; 86,32] | [36,32; 86,32] | [60,13; 79,02] | 4,82 |
| Joinabilita | Semantico | 69,39 | [25,79; 81,05] | [26,32; 80,53] | [62,44; 76,33] | 3,54 |
| Joinabilita | Ibrido | 57,60 | [18,42; 75,26] | [20,53; 74,74] | [49,42; 65,78] | 4,17 |
| Rilevanza semantica | Lessicale | 78,17 | [56,00; 88,50] | [57,50; 88,50] | [72,09; 84,24] | 3,10 |
| Rilevanza semantica | Semantico | 88,26 | [55,50; 93,50] | [57,00; 93,50] | [82,27; 94,26] | 3,06 |
| Rilevanza semantica | Ibrido | 76,81 | [48,00; 86,50] | [49,50; 86,50] | [70,99; 82,64] | 2,97 |

Gli IC esatti si restringono moderatamente; il grande restringimento
della colonna normale proviene dalle nuove assunzioni approssimate, non da
un aumento di informazione nei dati.

## Residui rari e limiti

| Rubrica | Motore | G1: FP / FN osservati nel dominio | G2: FP / FN osservati nel dominio |
|---|---|---:|---:|
| Joinabilita | Lessicale | 15 / 0 | 0 / 3 |
| Joinabilita | Semantico | 7 / 0 | 0 / 10 |
| Joinabilita | Ibrido | 11 / 0 | 0 / 0 |
| Rilevanza semantica | Lessicale | 6 / 0 | 2 / 4 |
| Rilevanza semantica | Semantico | 4 / 1 | 8 / 7 |
| Rilevanza semantica | Ibrido | 3 / 2 | 5 / 4 |

**Ibrido/joinabilita, G2: zero residui non nulli osservati.** La varianza
stimata del contributo e zero anche se restano elementi non osservati:
non significa assenza certa di errori. L'IC normale puo essere troppo stretto.
G3/G4 hanno invece peso strutturalmente zero nella Precision: il loro
contributo nullo non e una stima di assenza di errori nel pool.
Anche gli altri intervalli normali sono solo sensibilita: pochi errori
osservati non certificano la validita della normale.

Un test enumera tutti i 20 audit di tre elementi da una popolazione di sei
con un solo falso negativo. In dieci audit questo errore non viene visto,
la SE stimata e zero e l'IC non copre il vero valore. La copertura e 50%,
pur usando la formula corretta della varianza: controesempio esplicito
a una garanzia esatta del 95% per la normale.

## NDCG ed errori: invariati

NDCG conserva integralmente punti raw/proiettati, IC e instabilita del
[report precedente](EVALUATION_M8_SELECTED_20261220.md#ndcg10). In particolare,
PPI raw di joinabilita rimane non definito per T08; le proiezioni sono
descrittive e potenzialmente distorte. Gli errori globali rimangono:
Terra 89/420 disaccordi (21,19%), stima HT 18,05% [11,14; 27,59];
Luna 90/420 (21,43%), stima HT 23,36% [1,13; 65,38].
Gli errori osservati sono sul campione; HT e gli IC riguardano il pool.

## Evidenze e riproduzione

- [Metriche e diagnostiche JSON](../../results/validation/evaluation-m8-ci-families-20261220/metrics.json).
- [Confronto Precision CSV](../../results/validation/evaluation-m8-ci-families-20261220/precision.csv).
- [Verifica indipendente](../../results/validation/evaluation-m8-ci-families-20261220/verification.json).
- [Attestazione di chiusura](../../results/validation/evaluation-m8-ci-families-20261220/completion.json).

Nuova generazione privata: `results/validation/local/evaluation/m8-ci-families-20261220/`;
riproduzione con suffisso `-reproduction`, identica salvo timestamp.
90 confronti numerici indipendenti, inversione ipergeometrica combinatoria
senza SciPy, varianza calcolata con frazioni esatte e quantile normale
della libreria standard; 104 hash input invariati. Dodici nuovi test
verificano allocazione, limiti pesati, varianza, censimento, zeri strutturali
e controesempio di copertura. Suite offline: **479 passati**, sette
integrazioni deselezionate; warning Starlette/httpx preesistente.
Durata e hash JUnit in completion.json.

Le generazioni precedenti e tutti gli originali restano conservati.
M9 non avviata; nessuna ablation, nuova chiamata LLM o annotazione.

## Riferimenti

- [NIST: Bonferroni](https://itl.nist.gov/div898/handbook/prc/section4/prc473.htm): garanzia tramite unione degli eventi, senza indipendenza.
- [Angelopoulos et al., Prediction-Powered Inference, Appendice E.2](https://arxiv.org/html/2301.09633v4): approssimazione normale a popolazione finita e FPC.
- [Fisch et al., Stratified Prediction-Powered Inference, NeurIPS 2024](https://papers.nips.cc/paper_files/paper/2024/file/c9fcd02e6445c7dfbad6986abee53d0d-Paper-Conference.pdf): motivazione stratificata e garanzie asintotiche. La formula implementata e uno stimatore per differenza a popolazione finita, non una riproduzione integrale della procedura del paper.
- [Allegato matematico locale, varianza](02_allegato_matematico_v2_1.md#varianza-facoltativa-non-necessaria-agli-ic-esatti).
