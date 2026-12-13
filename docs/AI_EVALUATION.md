# Valutazione corrente: ripartenza per la prossima chat

Campagna corrente: `results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/`.
[HTML](../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/presentation/index.html#metriche)
· [metriche JSON](../results/benchmarks/raw/ai-chat/query5-regraded-35-20261213/scores/metrics.json).

Sono congelate **35 query con top-10: 350 coppie**, sul solo `analisi-full-02`
e il relativo indice esatto verificato. Ordinamento lessicale con spareggio
informativo. Query e ranking non sono stati rigenerati durante la pulizia.
Le nuove sorgenti hanno almeno 7 record validi, 6 distinti testuali informativi
e almeno 20 candidati esterni con overlap positivo; restano le eccezioni
esplicite delle prime query già conservate. La popolazione è esplorativa,
selezionata e non rappresentativa di tutte le colonne del corpus.

## Giudizi e rubriche

- `relevant`: dominio, ruolo e granularità consentono un collegamento sensato,
  anche dopo conversione, disambiguazione o completamento della chiave.
- `not_relevant`: evidenze sufficienti di incompatibilità. Affinità tematica
  e coincidenze casuali non bastano per un positivo.
- `undetermined`: le evidenze non permettono di scegliere fra le altre etichette.

I giudizi AI sono ground truth operativa, non verità certificata. Usare soltanto
le evidenze della scheda; motivazione e riferimenti sono obbligatori. Duplicati
e moltiplicazione delle righe non definiscono la rilevanza semantica.
Importazione stretta di protocollo, ID, hash, etichetta, motivazione e riferimenti;
risposte duplicate, mancanti o di protocolli diversi restano errori distinti.

Ultima revisione: rivalutata soltanto la query **5**, senza mostrare rango,
score o giudizi precedenti prima di salvare le decisioni. Risultato: **4 rilevanti
e 6 non determinabili**. Stessa conversazione, quindi non audit indipendente.
Gli altri **340 giudizi** sono invariati; otto correzioni dell'utente sulle altre
query restano attive. Totale: **329 rilevanti, 14 non rilevanti, 7 non determinabili**.
Decisioni, giudizi precedenti incorporati e motivazioni sono conservati nel bundle.

## Metriche da mantenere per ora

- P@1/5/10: rilevante=1, non determinabile=non rilevante=0; denominatore `k`.
- Success@1/5/10: almeno un rilevante entro `k`.
- MRR@10 standard: reciproco del rango del primo rilevante, zero se assente.
- nDCG@10: guadagni **lineari 2/1/0**; `DCG=Σ gain_i/log2(i+1)`.
  IDCG riordina le **stesse dieci coppie giudicate**, non l'intero corpus.
  Se IDCG=0, nDCG=0 e la query resta nella macro media.
- Completezza e quota non determinabile sono riportate separatamente.
  Annotazioni mancanti producono N/A; non sono non determinabili o negativi.

Politica: `strict-binary-graded-ndcg-v1`. Nessuna recall, F1 o recall nel pool
sul corpus reale. Non si pubblicano estremi ottimisti/pessimisti sulle etichette.
Report per query, macro e strato. Il supporto finale al bootstrap usa seed 42,
2.000 repliche per gruppo di provenienza; questi intervalli non misurano il bias
del giudice. Brute Force controlla solo overlap e ordine, non rilevanza.

La valutazione resta **provvisoria**: pendono **75 seconde letture**,
due per query con seed 42 più tutti i non determinabili, senza duplicati.
I pacchetti sono in `audit/packets/`. Una sessione diversa riceve solo le schede,
mai ranking o precedenti giudizi. I disaccordi restano non determinabili fino
a decisione esplicita, conservando entrambe le letture.

## Ricalcolo dalle risposte conservate

Usare una nuova destinazione. Non rigiudicare le coppie per ricalcolare metriche.

```powershell
$currentRun = 'results/benchmarks/raw/ai-chat/query5-regraded-35-20261213'
$newScores = 'results/benchmarks/raw/ai-chat/metriche-prossima-chat'
python -m experiments.ai_v2 score "$currentRun/evaluation" "$currentRun/evaluation/responses" --split mini --audit "$currentRun/audit" --audit-responses "$currentRun/audit-responses" --output "$newScores/scores"
python -m experiments.ai_v2_columns "$currentRun/evaluation" "$newScores/scores" --output "$newScores/presentation"
```

`mini` è il nome tecnico dello split corrente di 35 query, non un nuovo campione.
UI e motore non vanno modificati per il lavoro sulle metriche.

## Benchmark sintetico più ricco (13 dicembre 2026)

Risultati correnti: `results/benchmarks/synthetic-rich-20261213-r02/`.
Il generatore è `experiments.synthetic_rich`: 24 query, 1.176 colonne,
28.200 coppie esterne con gold esaustiva congelata prima della ricerca.
Sei scenari, quattro repliche: chiavi pulite, copertura parziale, rumore e
duplicati, valori comuni, collisioni numeriche, rappresentazioni alternative.
Per query ci sono 16 candidati direttamente compatibili e 8 alias con
biezione esplicita, oltre a collisioni incompatibili e colonne estranee.
Il ranking opera sull'intero universo sintetico, non su pool separati per query.
Il minimo osservato è 32 candidati esterni con overlap positivo; ogni top-10
è completo. ID opachi mescolati con seed 42, senza ordine legato ai giudizi.

Due obiettivi separati: compatibilità operativa dell'uguaglianza corrente e
compatibilità semantica anche dopo la trasformazione dichiarata. La gold deriva
dai namespace e dalle biezioni del mondo artificiale, non dal ranking o da un
giudice AI. Le metriche usano lo stesso ranking per entrambi gli obiettivi.
IDCG usa tutti i positivi esterni noti; la recall è pubblicata soltanto qui,
dove la gold è esaustiva. Nessuna inferenza sulla prevalenza nel corpus reale.

La prima generazione `synthetic-rich-20261213/` è conservata come pilot:
gli intervalli di overlap separavano eccessivamente positivi e negativi.
La revisione r02 introduce intervalli sovrapposti, congelati prima di ulteriori
confronti. Entrambe sono esplorative: r02 non è un holdout indipendente.
I quattro casi avversi storici restano separati in `experiments.ai_v2_synthetic`.

Brute Force verifica overlap esatto e punteggi con tolleranza 1e-12; la parità
degli ID è riportata separatamente. Una query presenta uno scambio tra somme
IDF matematicamente pari: `sum` compensata e accumulo incrementale differiscono
negli ultimi bit. Il ranking del motore è conservato senza correzioni nell'analisi.

```powershell
python -m experiments.synthetic_rich freeze --output <nuova-gold>
python -m experiments.synthetic_rich run --gold <nuova-gold> --output <nuovi-risultati>
```

## Ablation e proprietà operative sul reale (13 dicembre 2026)

Bundle: `results/benchmarks/lexical-ablation-20261213/`; risultati finali in
`scores-paired/`, proprietà dei join in `operational/`. I risultati precedenti
sono conservati. Le ablation sono isolate in `experiments.lexical_ablation`:
nessuna modifica a UI, motore, normalizzazione o indici di produzione.

Tutte le colonne della stessa **tabella** sorgente sono escluse. Le 350 coppie
precedenti già rispettavano questa regola: zero violazioni. Le 19 coppie della
stessa **pagina** provengono da tabelle fisicamente distinte e restano incluse.
Una scansione streaming delle 2.469.387 colonne riconcilia gli 839 df delle query
e le 2.355.380 colonne non vuote. Per tutte le 35 query ranking base e conteggio
dei candidati coincidono esattamente con il congelato; manifest, hash e UUID dei
due indici sono verificati prima e dopo, senza scritture Elasticsearch.

Varianti: overlap + IDF (corrente); overlap senza IDF; solo IDF senza priorità
all'overlap. A parità completa resta l'ID. Stessi candidati con overlap positivo,
stesse esclusioni e frequenze. Non sono nuovi fallback del motore.

L'unione dei tre top-10 contiene 420 coppie: 350 giudizi ereditati invariati e
70 nuove letture primarie (47 rilevanti, 9 non rilevanti, 14 non determinabili).
Le nuove decisioni sono in `experiments/queries/ablation-primary-20261213.json`,
legate all'hash delle schede randomizzate senza rango, score o metodo. La lettura
è nella stessa conversazione e non costituisce un audit indipendente. La gold
semantica resta provvisoria; le 75 seconde letture precedenti restano pendenti.

### nDCG: formula corretta, ideale comune per confrontare metodi

La nDCG è già `DCG / IDCG`, non si divide nuovamente per una nDCG ideale.
Il report precedente costruiva IDCG riordinando le sole dieci coppie recuperate:
un risultato rilevante al primo posto e nove negativi può così ottenere nDCG=1,
anche se un altro metodo trova altri rilevanti. Per le ablation l'ideale usa lo
**stesso pool giudicato** per tutti i metodi, mantenendo i guadagni 2/1/0 e i
denominatori delle altre metriche. Non richiede una recall nota dell'intero DB.
Resta una misura relativa al pool, che non è dichiarato esaustivo del corpus.
Giudizi mancanti sono N/A, mai negativi. I guadagni per i non determinabili sono
la convenzione preesistente, non una certificazione di rilevanza parziale.

Riferimenti: [Järvelin e Kekäläinen, 2002](https://researchportal.tuni.fi/en/publications/cumulated-gain-based-evaluation-of-ir-techniques/)
e [TREC: pooling e giudizi incompleti](https://trec.nist.gov/pubs/trec33/papers/overview_33.pdf).

| Variante | P@1 | P@10 | MRR@10 | nDCG@10, ideale comune |
|---|---:|---:|---:|---:|
| overlap + IDF | 0,9714 | 0,9400 | 0,9857 | 0,9784 |
| overlap senza IDF | 0,9714 | 0,9171 | 0,9714 | 0,9673 |
| solo IDF | 0,9714 | 0,9400 | 0,9857 | 0,9784 |

Senza IDF cambiano 187 posizioni e 70 membri dei top-10, su 24 query.
Il delta P@10 è -2,29 punti percentuali; bootstrap appaiato per provenienza,
seed 42, 2.000 repliche: intervallo 95% [-6,29; +0,86] punti. Include zero:
nessuna conclusione di superiorità stabile su questo campione. Solo IDF
restituisce gli stessi ID nello stesso ordine su tutte le 35 query.
Il passaggio della nDCG base da 0,9897 a 0,9784 cambia l'ideale di valutazione,
non il motore o i giudizi delle sue 350 coppie. Nessuna recall o F1 sul reale.

### Compatibilità semantica e join eseguibile sono misure separate

Sul sintetico esistono due gold esplicite. Sul reale la gold conservata è
semantica: non viene ricopiata in un'etichetta operativa inventata. Le proprietà
operative sono invece misurate sulle **celle complete** delle 350 coppie base,
con uguaglianza trim case-sensitive ed esclusione delle righe di header.
Sono conteggi completi delle colonne selezionate, non stime dal campione esempi.

- 203/350 chiavi candidate non sono uniche; 156/350 join moltiplicano le righe.
- 151/329 coppie semanticamente rilevanti moltiplicano le righe.
- Copertura media delle righe dati sorgenti: 53,84%; mediana: 58,58%.
- Espansione del left join: mediana 1, p95 3,96, massimo 174,57 volte.

La moltiplicazione non rende automaticamente una coppia semanticamente negativa:
misura un'altra proprietà. Sono evidenze sulle query testuali selezionate,
non percentuali generalizzabili a tutto il dataset.

Comandi riproducibili, con nuove destinazioni:

```powershell
python -m experiments.lexical_ablation prepare --campaign <campagna-corrente> --snapshot data/processed/lexical/analisi-full-02 --output <nuovo-pool>
python -m experiments.lexical_ablation import-decisions --pool <pool> --decisions experiments/queries/ablation-primary-20261213.json --output <annotazioni.json>
python -m experiments.lexical_ablation score --pool <pool> --annotations <annotazioni.json> --output <nuovi-score>
python -m experiments.lexical_ablation diagnose --pool <pool> --snapshot data/processed/lexical/analisi-full-02 --output <nuova-diagnostica>
```

## Controllo degli header a contributo zero

Esperimento `results/benchmarks/header-zero-20261213/`, eseguito con
`experiments.header_overlap_ablation`. Gli header restano visibili al giudice;
le coincidenze fra nomi di colonna non ricevono punteggio. Nessun nuovo giudizio
AI: si conserva la gold e l'ideale nDCG del pool comune già congelato.

Le 35 query sono ricostruite dalle celle originali delle colonne sorgenti,
escludendo le 35 celle marcate `is_header`. I distinti risultano identici a
quelli già usati: la pipeline corrente esclude gli header prima di costruire
le colonne di ricerca. Il nome della colonna non è una feature del ranking.
Le 193 coppie base con header non vuoti uguali non ricevono punti per quel
nome. Se un testo appare anche in una vera cella dati, la sua presenza nei
dati rimane valida: non si applica una blacklist globale delle parole degli header.

Scansione completa di 2.469.387 colonne, frequenze riconciliate per tutti gli
839 termini delle query; manifest, hash e identità dei due indici verificati.
Ranking, overlap, somma IDF e conteggi dei candidati coincidono per 35/35 query.
P@1=0,971429; P@5=0,965714; P@10=0,940000; MRR@10=0,985714;
nDCG@10 con ideale comune=0,978417. Tutti i delta sono zero.
È un controllo di esclusione già attiva, non un miglioramento o peggioramento
del motore. Non corregge header classificati erroneamente dal raw come dati.

```powershell
python -m experiments.header_overlap_ablation --pool results/benchmarks/lexical-ablation-20261213/pool --scores results/benchmarks/lexical-ablation-20261213/scores-paired --snapshot data/processed/lexical/analisi-full-02 --output <nuovo-report>
```
