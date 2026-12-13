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
