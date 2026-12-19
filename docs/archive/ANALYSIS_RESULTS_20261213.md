# Analisi del dataset e valutazioni lessicali · 13 dicembre 2026

Questa pubblicazione conserva i risultati della branch
[`analysis/tables-ai-20261211`](https://github.com/lucese001/homework5-joinable-table-search/tree/analysis/tables-ai-20261211),
congelata al commit
[`e6cd422`](https://github.com/lucese001/homework5-joinable-table-search/commit/e6cd42236418ff100ea4d2b7ae8c44d88899d43c).
Il trasferimento aggiunge artefatti e documentazione al `main` di base
[`e9e38dc`](https://github.com/lucese001/homework5-joinable-table-search/commit/e9e38dc2025c25ee3cfe3b86ef2f4cec9648a27f),
preservando codice, UI, API, script, dipendenze, test e guide operative dei colleghi.

**Le metriche riguardano il motore della branch di analisi.** Il ranking valutato
ordina per overlap decrescente, poi per somma `log(N/df)` dei distinti condivisi,
poi per ID. Le frequenze appartengono allo stesso snapshot; `N` conta le colonne
non vuote. Il `main` di base ordina invece per overlap e poi ID: questi risultati
non attestano le prestazioni della sua versione del motore.

## Risultati consultabili

| Evidenza | Report | Dati e provenienza |
|---|---|---|
| Analisi completa del corpus, 20 grafici | [HTML](../../results/analysis/analisi-full-02-20261211-r03/index.html) | [Manifest](../../results/analysis/analisi-full-02-20261211-r03/manifest.json), [aggregati](../../results/analysis/analisi-full-02-20261211-r03/full_aggregates.json), [approfondimenti](../../results/analysis/analisi-full-02-20261211-r03/deepening_aggregates.json), [validazione](../../results/analysis/analisi-full-02-20261211-r03/validation.json) |
| Campagna esplorativa, 35 query e 350 coppie | [Colonne, giudizi e metriche](../../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/presentation/index.html#metriche) | [Metriche](../../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/scores/metrics.json), [query](../../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/evaluation/queries.json), [coppie](../../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/evaluation/pairs.json), [giudizi originali](../../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/scores/judgments-original.json) |
| Ablation del ranking, pool comune di 420 coppie | [Report appaiato](../../results/benchmarks/lexical-ablation-20261213/scores-paired/report.md) | [Metriche](../../results/benchmarks/lexical-ablation-20261213/scores-paired/metrics.json), [annotazioni](../../results/benchmarks/lexical-ablation-20261213/annotations.json), [diagnostica dei join](../../results/benchmarks/lexical-ablation-20261213/operational/summary.json) |
| Sorgente incompleta, 385 ricerche e 798 coppie nel pool | [Report](../../results/benchmarks/incomplete-source-20261213/scores/report.md) | [Metriche](../../results/benchmarks/incomplete-source-20261213/scores/metrics.json), [singole ricerche](../../results/benchmarks/incomplete-source-20261213/scores/per-run.json), [annotazioni](../../results/benchmarks/incomplete-source-20261213/annotations.json) |
| Dieci colonne casuali complete, 91 coppie | [Report con motivazioni](../../results/benchmarks/random-queries-20261213/scores/report.md) | [Metriche](../../results/benchmarks/random-queries-20261213/scores/metrics.json), [query](../../results/benchmarks/random-queries-20261213/pool/queries.json), [annotazioni](../../results/benchmarks/random-queries-20261213/annotations.json) |
| Sintetico bilanciato r02, 24 query e gold esaustiva | [Report](../../results/benchmarks/synthetic-rich-20261213-r02/scores/report.md) | [Metriche](../../results/benchmarks/synthetic-rich-20261213-r02/scores/metrics.json), [manifest della gold](../../results/benchmarks/synthetic-rich-20261213-r02/gold/manifest.json) |
| Primo sintetico, conservato come pilot | [Report storico](../../results/benchmarks/synthetic-rich-20261213/scores/report.md) | [Manifest della gold](../../results/benchmarks/synthetic-rich-20261213/gold/manifest.json) |

La campagna delle 35 query include risposte originali, revisione della query 5,
giudizi ereditati, rubriche, schede di audit e manifest. Sono inclusi esplicitamente
i suoi 35 file, prima ignorati da Git. Le altre cartelle ignorate restano escluse.
Le directory HTML chiamate `presentation` fanno parte dei report di valutazione;
il PowerPoint e il suo bundle separato non sono inclusi.

## Snapshot e analisi del corpus

L'unico dataset reale analizzato è `analisi-full-02`: 550.271 tabelle,
2.469.387 colonne, di cui 2.355.380 non vuote, e 43.452.478 celle conservate.
SHA-256 del manifest dello snapshot:
`5377e27c4add04255d81616bd55fc19e2b965e3489ca6ebc0bf23e1235b0f3bd`.
L'analisi originale verifica sei Parquet, compreso il derivato con manifest
separato, e l'identità fisica dei due indici Elasticsearch. Questa pubblicazione
non legge quei dati e non costituisce una nuova verifica degli indici.

Grafici e aggregati descrivono dimensioni, null, cardinalità, unicità, posting,
concentrazione, provenienza e costi logici. Il costo teorico `sum(df(v)^2)` è
282.358.835.210 posting logiche: `Turnout` e `Majority` ne rappresentano il 60,49%,
pur costituendo il 2,28% delle membership valore-colonna. Non è una misura di
latenza, I/O fisico o traffico HTTP.

I manifest mantengono hash, coordinate di provenienza, percorsi originari e
identità degli indici. Raw, Parquet, lookup, indici, configurazioni locali e
quarantena non vengono pubblicati né modificati.

## Metodo e limiti delle valutazioni

- I giudizi distinguono `relevant`, `not_relevant` e `undetermined`. La rilevanza
  ammette conversione, disambiguazione o completamento della chiave; non garantisce
  un join direttamente eseguibile. Duplicati ed espansione delle righe sono
  proprietà operative separate.
- P@1/5/10 e Success@1/5/10 usano solo i rilevanti come positivi. La precisione
  mantiene denominatore `k`, anche con top-k corte. MRR@10 usa il primo rilevante.
  I giudizi mancanti producono N/A e non diventano negativi.
- nDCG usa guadagni lineari 2/1/0 e sconto `log2(rango+1)`. La campagna delle
  35 query e il campione casuale costruiscono l'ideale dalle rispettive top-10.
  Le ablation usano invece un pool comune per sorgente: 420 coppie nel confronto
  dei ranking e 798 nella sorgente incompleta. Non confrontare direttamente nDCG
  con ideali diversi. Non si pubblicano recall o F1 del corpus reale.
- Le 35 query sono una selezione testuale esplorativa: 329 coppie rilevanti,
  14 non rilevanti e 7 non determinabili. Restano pendenti 75 seconde letture.
  Le nuove letture delle ablation e del campione casuale provengono dalla stessa
  conversazione; nessun audit indipendente è dichiarato completato.
- Senza IDF la P@10 del campione delle 35 query passa da 0,9400 a 0,9171.
  L'intervallo bootstrap appaiato del delta include zero: non dimostra una
  superiorità stabile. La variante solo IDF restituisce gli stessi ID nello
  stesso ordine della baseline su tutte queste query.
- La sorgente incompleta conserva il 75% o il 50% nominale dei distinti della
  sola query, con cinque seed e maschere annidate. Dataset, candidati e frequenze
  globali restano fissi; il giudice vede la sorgente originale completa.
  P@10 è 0,9400 / 0,9291 / 0,9069 nelle tre condizioni.
- Le dieci colonne casuali sono estratte uniformemente senza rimpiazzo dalle
  2.355.380 colonne non vuote, seed 42, senza filtri né sostituzioni. P@1 è 0,80,
  P@10 è 0,64 e MRR@10 è 0,80. Il campione è piccolo e non è un confronto
  appaiato con le 35 query. La nDCG locale va letta insieme a precisione e
  completezza; non misura il recupero rispetto a tutti i rilevanti del corpus.
- Il sintetico r02 ha gold esaustiva fissata prima della ricerca e separa
  compatibilità operativa e semantica. La recall è disponibile solo qui.
  Pilot e r02 sono esplorativi; r02 non è un holdout indipendente.
  Brute Force è un oracolo tecnico e non certifica la rilevanza semantica.

## Provenienza e riproduzione

Il codice scientifico rimane nella branch originale. Le descrizioni complete
del [protocollo](https://github.com/lucese001/homework5-joinable-table-search/blob/e6cd42236418ff100ea4d2b7ae8c44d88899d43c/docs/AI_EVALUATION.md),
dell'[analisi](https://github.com/lucese001/homework5-joinable-table-search/blob/e6cd42236418ff100ea4d2b7ae8c44d88899d43c/docs/DATA_ANALYSIS.md)
e delle [verifiche storiche](https://github.com/lucese001/homework5-joinable-table-search/blob/e6cd42236418ff100ea4d2b7ae8c44d88899d43c/docs/VALIDATION.md)
sono consultabili al commit congelato. I singoli manifest conservano i commit
e gli hash del codice registrati durante ciascuna esecuzione: possono precedere
il commit finale che ha salvato i risultati.

Per riprodurre usare un checkout separato della versione scientifica, i suoi
comandi documentati e gli input della stessa generazione, verificandone manifest,
hash e identità fisica. La campagna delle 35 query è ora disponibile in questo
`main`; copiarla nel checkout scientifico mantenendo il percorso relativo e i
byte. Usare nuove destinazioni per gli output. Non eseguire i comandi scientifici
con il codice di `main` e non rigenerare giudizi per un semplice ricalcolo.

La pubblicazione non ha rigenerato dati, ranking, metriche o giudizi, né avviato
Elasticsearch. I riepiloghi originali di validazione sono conservati come
evidenze storiche della branch di analisi, comprese le verifiche di pulizia e
della presentazione esclusa. Le loro dichiarazioni di test, rimozioni o stato
operativo non descrivono il checkout corrente di `main`.

Il [manifest del trasferimento](../../results/validation/analysis-results-publication-20261213.json)
elenca SHA-256 e dimensione complessiva dei 146 file importati e i controlli
effettuati per questa pubblicazione.
