# M2a · granularità su campione riproducibile

**M2a completata; M2 resta in corso prima del passaggio full.**
[Piano congelato](../../analysis/M2_PLAN_20261219.md) ·
[Configurazione](../../config/clustering_study.json) ·
[Report aggregato](../../results/validation/evaluation-m2a-20261219.json) ·
[Roadmap](../ROADMAP.md).

## Decisioni misurate

Nessun nuovo k padre Embedding soddisfa i vincoli fissati prima delle misure.
Il maggiore valore di silhouette, a k=32, non basta: la stabilità minima è
0,6202, sotto 0,70, e due seed producono gruppi sotto la taglia minima 25.
Le soglie non sono state modificate dopo aver osservato i risultati.

| k padre | Silhouette media | ARI minimo, tre coppie | Minimo delle taglie nei tre seed | Esito |
|---:|---:|---:|---|---|
| 8 | 0,0849 | 0,5719 | 594 / 669 / 100 | rifiutato: stabilità |
| 16 | 0,0893 | 0,5353 | 99 / 94 / 89 | rifiutato: stabilità |
| 24 | 0,0929 | 0,5540 | 104 / 104 / 94 | rifiutato: stabilità |
| 32 | 0,0981 | 0,6202 | 10 / 19 / 60 | rifiutato: taglia e stabilità |
| 48 | 0,0882 | 0,5258 | 1 / 1 / 1 | rifiutato: taglia, gruppi assenti in valutazione, stabilità |
| 64 | 0,0844 | 0,5304 | 5 / 1 / 1 | rifiutato: taglia, gruppi assenti in valutazione, stabilità |

Come previsto dal piano, lo studio dei figli è quindi **diagnostico e
condizionato ai 24 padri attivi**, senza raccomandare nuovamente quei padri.
Sono state esaminate 168 configurazioni figlie: 161 addestrate con tre seed,
7 non ammissibili per dimensione. Sette padri consentono uno split (2–4 figli);
17 restano indivisi. Tutti i candidati, le motivazioni e le distribuzioni per
seed sono nel JSON; le decisioni per padre sono nella tabella in fondo.

Per il KG tutte le quattro risoluzioni superano i vincoli sul campione. Vince
**resolution=1,0**, usando la modularità pesata alla risoluzione comune 1 come
criterio confrontabile. Non si confrontano fra loro soltanto funzioni obiettivo
con risoluzione diversa. Non si usa silhouette embedding per il KG.

| Risoluzione | Modularità media a 1 | ARI minimo | Gruppi di tabelle nei tre seed |
|---:|---:|---:|---|
| 0,5 | 0,88540 | 0,94079 | 144 / 146 / 144 |
| 1,0 | 0,89309 | 0,91843 | 183 / 175 / 184 |
| 1,5 | 0,89096 | 0,93748 | 182 / 192 / 189 |
| 2,0 | 0,88711 | 0,89539 | 203 / 198 / 195 |

La qualità del grafo non elimina lo sbilanciamento. Per resolution=1, seed 42:
minimo/p10/mediana/p90/massimo = **2 / 2 / 3 / 106 / 1.489** tabelle;
142/183 gruppi (**77,6%**) hanno meno di 25 tabelle, nessun gruppo è vuoto,
massimo/media = 34,66 e Gini = 0,8377. Il criterio congelato ammetteva gruppi
KG da 2 tabelle: questi numeri sono un limite da discutere prima del full,
senza cambiare retroattivamente il criterio di scelta del campione.

![Granularità, stabilità e scelte diagnostiche](../../results/figures/evaluation-m2a-20261219/overview.png)

![Distribuzioni delle taglie, seed 42](../../results/figures/evaluation-m2a-20261219/sizes.png)

## Dati, copertura e risorse

Snapshot `mentor-full-02`:
`c2ed2a4e222dca8813826d05ce9b3d2402146aef743cea6da93e6480397e66eb`.
Identità e checksum di catalogo/lookup, grafo, archivio e mappa padre sono stati
riconciliati con l'attestazione M1b (`dcec250`). Sono stati riletti e verificati
i 143 frammenti esistenti, senza generare embedding.

Il campione contiene 8.192 tabelle del catalogo, delle quali **8.061 con vettore
e 131 senza** (copertura 98,4009%). Le mancanti non sono sostituite. Training:
6.046 tabelle; valutazione: 2.015 ID fissi e disgiunti dal training, stessi per
tutti i k/seed. I figli ereditano questo split; la valutazione seleziona modelli
di sviluppo e non è un test indipendente delle prestazioni di retrieval.

Il grafo campionato ha 7.862 tabelle connesse e 330 isolate: copertura sul
campione 95,9717%, copertura delle connesse 100%. Dopo il filtro delle ancore
pendenti: 18.650 vertici (10.788 ancore) e 56.441 archi. Il KG è transduttivo:
ARI su ID di valutazione fissi non equivale a predire comunità di nodi mai visti.
Non esiste una gerarchia KG in questa generazione.

Tempo totale dello studio: **45,61 s**. Picco RSS osservato ogni 50 ms:
**450,87 MiB**; massimo working set di processo fornito da Windows:
**455,53 MiB**. I picchi più brevi dell'intervallo di osservazione possono
sfuggire al monitor. Artefatti intermedi: circa **8,22 MiB**, oltre al report
finale. Rispetto dei limiti: 30 minuti, 1 GiB RSS, 256 MiB output, due thread.
I tempi sono di questo ambiente, senza previsione lineare sul full.

Il report include, per ogni candidato e seed, taglie complete, min/p10/mediana/
p90/max, frazione di piccoli gruppi, gruppi vuoti, copertura, massimo/media,
Gini, qualità, tutte le coppie ARI, tempo e RSS. Le tabelle sorgenti, gli ID
campionati, i vettori e le assegnazioni dettagliate restano nella directory
locale ignorata `data/processed/clusters/mentor-full-02/experiments/m2-20261219-sample/`.
Gli aggregati pubblici contengono hash di questi artefatti, non celle o vettori.

## Verifica e riproduzione

**12 fixture passate prima dello studio**: distribuzioni con vuoti/isolati e
Gini noto, tre coppie ARI con permutazione delle etichette, scelta/spareggi,
cluster sintetici separati con attesi indipendenti, rifiuto di setup con leakage
o seed insufficienti, vettori nulli, grafo a due componenti con modularità nota,
grafo senza archi, limite risorse e selezione dei soli vettori di tabella con
preservazione degli input. Suite offline: **319 passati, 7 deselezionati**,
58,28 s; warning Starlette/httpx preesistente.

La verifica finale ha controllato hash di sorgenti/configurazione, tutti gli
artefatti locali, completezza delle griglie e tre seed/tre coppie per ogni
configurazione addestrata. Dimensioni e timestamp degli input di studio sono
rimasti invariati. I byte sono verificati dai checksum e dai test di lettura.
Le mappe e la gerarchia attive rimangono originali. Nessun pull, merge, query
scelta automaticamente, chiamata a pagamento o modifica alla baseline.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_clustering_study.py -q --tb=short
.\.venv\Scripts\python.exe -m analysis.clustering_study --output data/processed/clusters/mentor-full-02/experiments/m2-nuova-verifica-sample
.\.venv\Scripts\python.exe -m analysis.render_clustering_study results/validation/evaluation-m2a-20261219.json --output results/figures/m2-nuovo-rendering
.\.venv\Scripts\python.exe -m pytest -m "not integration" --tb=short -q
```

Usare directory nuove: i comandi non sovrascrivono un checkpoint. Lo studio
rifiuta un campione oltre 8.192 o una configurazione autorizzata full: M2b avrà
un piano separato. I grafici leggono soltanto il report aggregato.

## Proposta concreta per M2b, da concordare

Il campione non dimostra l'ottimalità sul corpus completo e non autorizza una
nuova attivazione. M2 resta in corso. La roadmap richiede prima del full di
«concordare griglia, scope, tempo, RAM e disco».

Proposta: stesso snapshot, tutte le **541.945 tabelle con vettore** per
Embedding e le **550.271 tabelle del KG**; griglie e tre seed invariati;
stesse soglie, con minimi dimensionali calcolati sulla popolazione full.
Silhouette su ID fissi separati dal training, con tetto **2.048 tabelle per
il livello padre e 1.024 per ciascun padre nello studio dei figli**, scelti
prima della rispettiva griglia. Il tetto evita matrici quadratiche sul full;
questo cambiamento di scala dovrà essere congelato nel piano M2b prima delle
misure. Nessuna etichetta di test o selezione di query.

Budget proposto: **due thread, massimo 8 GiB RSS, 2 ore e 2 GiB di nuovi
artefatti**, in una generazione sperimentale separata, senza attivazione.
Sono limiti operativi, non tempi o RAM già misurati sul full. Preflight:
almeno **10 GiB di RAM libera**, con interruzione e checkpoint conservati se
il budget viene superato. Prima di M2a erano liberi circa 2,7 GiB: non si
chiudono programmi dell'utente per liberare memoria. Serve concordare questo
perimetro prima di implementare/eseguire il passaggio full. M3 non è avviata.

## Decisioni per ciascun padre attivo

La numerazione corrisponde al grafico; ID e ordine provengono dalla mappa M1b.
Per i padri indivisi si riportano i motivi presenti fra i candidati rifiutati;
ogni singolo candidato conserva i propri motivi nel JSON. I sette split sono
risultati sul campione condizionati alla mappa esistente, non mappe pubblicate.
I codici indicano: `minimum_size` = taglia sotto soglia;
`stability` = ARI minimo sotto 0,70; `silhouette` = separazione sotto soglia;
`missing_evaluation_groups` = gruppi non rappresentati negli ID di valutazione;
`insufficient_training_evaluation_or_size` = k non ammissibile prima del fit.

| # | Padre | Tabelle campione | Figli | Silhouette media / ARI minimo scelti | Motivi del rifiuto se indiviso |
|---:|---|---:|---:|---|---|
| 1 | `embedding-f20c4fd72937e695` | 623 | 2 | 0.0969 / 0.8088 | -- |
| 2 | `embedding-d8cabd25da07c03d` | 541 | 1 | -- | silhouette, stability |
| 3 | `embedding-59ead5fedb56f3f1` | 535 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 4 | `embedding-fda607861f139ce7` | 504 | 3 | 0.1730 / 1.0000 | -- |
| 5 | `embedding-6aa6a73cc7f7979d` | 447 | 3 | 0.2319 / 0.8907 | -- |
| 6 | `embedding-bffbb8a168397c51` | 452 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 7 | `embedding-9a41023663c210ac` | 377 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 8 | `embedding-57c847454c18d72e` | 376 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 9 | `embedding-0af123facb84acbe` | 333 | 2 | 0.1424 / 0.8263 | -- |
| 10 | `embedding-2d8b405b638628ab` | 303 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 11 | `embedding-17304bcdc6cda270` | 329 | 1 | -- | minimum_size, stability |
| 12 | `embedding-8524479fca9d1f49` | 360 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 13 | `embedding-7fc89b19e0fc3fcb` | 312 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 14 | `embedding-06a218e809e3eb69` | 300 | 2 | 0.1680 / 1.0000 | -- |
| 15 | `embedding-1e63921ab1f51473` | 269 | 2 | 0.1284 / 1.0000 | -- |
| 16 | `embedding-30418dd22c386757` | 277 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 17 | `embedding-74d3f1c2dbe65d72` | 243 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 18 | `embedding-2291d87c3f7c6b2e` | 245 | 1 | -- | minimum_size, stability |
| 19 | `embedding-441908850bee873e` | 235 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 20 | `embedding-24b76fb7b57914d6` | 259 | 1 | -- | minimum_size, missing_evaluation_groups, silhouette, stability |
| 21 | `embedding-b39706a4555a240a` | 237 | 1 | -- | minimum_size, missing_evaluation_groups, stability |
| 22 | `embedding-e20c7385c874eba7` | 240 | 4 | 0.1344 / 0.7520 | -- |
| 23 | `embedding-c449355ae84ef168` | 167 | 1 | -- | insufficient_training_evaluation_or_size, minimum_size, missing_evaluation_groups, silhouette, stability |
| 24 | `embedding-8041ed1fe00640d1` | 97 | 1 | -- | insufficient_training_evaluation_or_size, minimum_size, stability |
