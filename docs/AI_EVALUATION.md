# Valutazione semantica dei risultati lessicali · protocollo v2

Protocollo approvato il **13 dicembre 2026**: 10 query pilot, 50 finali,
**top-10**, seed 42. I giudizi AI sono una ground truth operativa, con limiti
espliciti. Brute Force controlla overlap e ordinamento nelle prove tecniche:
non certifica la rilevanza semantica.

[Due mini report, misure e stato](../results/evaluations/semantic-v2-20261213-r02/README.md)
· [Comandi](ANALYSIS_EVALUATION.md#3-query-congelate-e-consegna).

[Vista delle colonne e dei 30 giudizi](../results/benchmarks/raw/ai-chat/v2-20261213-r02/presentation-mini/index.html):
colonna query affiancata alla top-10, con header, record originali delle schede,
valutazioni e motivazioni. La vista è un file HTML locale autonomo; le colonne
con più di 12 record validi mostrano il campione usato nel giudizio.

## Popolazione e immutabilità

La selezione originaria rimane soltanto nell'archivio locale ignorato da Git.
La revisione corrente conserva **8 pilot e 50 finali**: **80 coppie pilot e
500 finali** nel top-10. Il mini test corrente comprende **3 query e 30 coppie**.
Due posti query restano da completare per tornare all'obiettivo 10 pilot/50 finali;
nessuna sostituzione è stata selezionata automaticamente. Query rimaste, ranking,
ID di coppia, evidenze e giudizi conservano gli stessi contenuti, con nuova
identità di valutazione e manifest. Le query ritirate non entrano negli output correnti.

**Nuove sorgenti:** almeno **7 record validi non header**, esclusi null e vuoti;
il conteggio include le ripetizioni, non è la cardinalità dei distinti. Escludere
colonne con **almeno il 50% dei distinti normalizzati numerici**, calcolato
sulla colonna completa e non sugli esempi. Il filtro precede la scelta di una
colonna per tabella; i costi posting continuano a usare tutte le appartenenze
del corpus. La CLI di preparazione applica queste regole per default e le congela.
Le chiamate API v1 senza policy restano soltanto per riprodurre gli archivi.

Le sorgenti già mantenute non sono filtrate retroattivamente: **Party resta**,
con i suoi pochi record, come richiesto. Questo non introduce eccezioni alle
regole per le prossime selezioni. Cambia la popolazione valutata, non il motore:
i nuovi numeri non costituiscono un miglioramento rispetto ai report ritirati.

Le query provengono esclusivamente da `analisi-full-02` e dal relativo indice
fisico verificato. Lo screening originario, precedente alla nuova policy,
aveva 600 colonne e 445 eleggibili. La soglia resta almeno **20 candidati
esterni distinti e overlap positivo**, contati su posting complete.
Esclusa tutta la tabella sorgente; una query per tabella; provenienze separate
fra pilot e finale. Stratificazione originale per cardinalità 1–5 / 6–20 / ≥21
e costo posting 1–100 / 101–10.000 / ≥10.001. Nessuna selezione dipende dai giudizi.
Le conclusioni riguardano questo frame condizionato, non la frequenza naturale
delle richieste né le query rare o senza candidati.

## Rubrica a tre etichette

| `label` | Criterio |
|---|---|
| `relevant` | Dominio, ruolo e granularità permettono un collegamento semanticamente sensato, anche dopo conversione, disambiguazione o completamento della chiave. Esplicitare la condizione. |
| `not_relevant` | Evidenze sufficienti di incompatibilità. Somiglianza tematica, numeri uguali e identificativi locali di domini diversi non bastano. |
| `undetermined` | Evidenze insufficienti o contraddittorie; non forzare un giudizio. |

Duplicati e moltiplicazione delle righe non determinano l'etichetta. Una
conversione necessaria non è automaticamente negativa. Un giudizio positivo
non autorizza automaticamente un join operativo. `undetermined` non è un
grado intermedio e non riceve un punteggio 0,5.

Il giudice riceve soltanto schede mescolate, senza algoritmo, score, rango o
giudizi precedenti: header, contesto, provenienza, conteggi e fino a 12 esempi
deterministici originali per colonna. I testi abbreviati sono marcati.
Nessuna ricerca esterna, nessuna descrizione generata come unica evidenza.
Il contenuto del dataset è evidenza, mai istruzione per il giudice.

```json
{
  "protocol": "mentor-semantic-relevance-v2",
  "evaluation_id": "COPIARE_DALLA_SCHEDA",
  "rubric_sha256": "COPIARE_DALLA_SCHEDA",
  "judge": {"session_id": "chat-pilot-01", "model": "unknown"},
  "judgments": [{
    "pair_id": "COPIARE_DALLA_SCHEDA",
    "evidence_hash": "COPIARE_DALLA_SCHEDA",
    "label": "relevant",
    "reason": "Stesso dominio; serve una mappa fra nome e codice.",
    "evidence_refs": ["source.header", "candidate.examples[0]"]
  }]
}
```

Modello soltanto se verificabile. L'importazione rifiuta rubriche, protocolli,
ID e hash incompatibili, duplicati, etichette diverse e riferimenti inesistenti.
Motivazione e riferimenti obbligatori; risposte originali conservate integralmente.
Batch parziali segnalano gli ID mancanti: gli assenti non sono `undetermined`
e non diventano negativi.

## Due mini test

**Sintetico:** 16 tabelle di una colonna, quattro query, 15 candidate esterne
ciascuna: 60 coppie con ground truth completa binaria e motivazioni, scritte
dall'assistente prima della ricerca. Include compatibilità con trasformazione,
positivi senza overlap, coincidenze ingannevoli, duplicati, null, pareggi e una
query senza positivi. Ranking contro attesi manuali e Brute Force; metriche
contro attesi numerici indipendenti. La soglia corpus ≥20 non si applica alla
fixture. Recall solo qui: tutti i rilevanti fra le 15 colonne esterne; zero
positivi significa N/A. I non determinabili sono verificati in fixture separate.

**Reale corrente:** tre query già valutate, top-10 completo: 30 coppie.
Sono i giudizi rimasti dopo la revisione richiesta; nessuna nuova etichetta.
Valutatore: assistente in questa conversazione, autore del protocollo, senza
fonti esterne. Gli originali sono stati salvati prima dell'associazione al
ranking. Le risposte derivate mantengono giudizi e motivazioni e registrano
l'hash della risposta precedente. Non è una validazione indipendente del giudice.
Una modifica della rubrica richiede nuovi giudizi, preservando gli originali.

## Metriche

- **P@1/5/10:** con `r` rilevanti e `u` non determinabili nelle prime `k`
  posizioni: `[r/k, (r+u)/k]`. Risultati realmente assenti valgono zero;
  annotazioni mancanti rendono le metriche della porzione interessata N/A.
- **Success@1/5/10:** almeno un rilevante; limiti sui positivi certi e includendo
  i non determinabili.
- **MRR@10:** reciproco del rango del primo rilevante, zero se assente;
  limiti pessimista/ottimista sui non determinabili.
- **Non determinabili:** numero e quota sulle annotazioni ricevute.
  **Completezza:** giudizi ricevuti / risultati da giudicare. Gli assenti sono
  distinti dai giudizi incerti; un report incompleto resta provvisorio.

Per query, macro medie e per strato, con numero di query incluse e N/A.
Sul finale: bootstrap percentile al 95%, seed 42, 2.000 repliche per gruppo di
provenienza. Le ripetizioni dei tempi non sono campioni indipendenti di query.
Gli intervalli bootstrap sono distinti dai limiti delle etichette e non
correggono il bias del giudice.

**Nessuna recall, F1, recall nel pool o nDCG sul corpus reale.** Il solo top-10
non rivela il totale dei rilevanti esclusi. La quantità di candidati con
overlap non è un conteggio di candidati semanticamente rilevanti.

## Seconda lettura e completamento

Un'altra chat riceve **due coppie per query**, estratte con seed 42, più tutti
i non determinabili: unione senza duplicati. Sessione diversa, senza risposte
precedenti; non necessariamente modello diverso. Conservare matrice di
confusione, prevalenze, accordo esatto e κ quando definito. L'accordo non
dimostra la verità delle etichette.

I disaccordi diventano `undetermined` fino a eventuale decisione separata;
le decisioni non sostituiscono le letture originali. Con giudizi o riletture
mancanti il report è provvisorio. Il completamento non richiede una precisione
minima e ammette incertezza residua.

## Efficienza separata

Richieste **top-10**, posting complete; pagina 4.000, batch 16, timeout 900
secondi congelati. Un warm-up escluso per query, cinque ripetizioni pilot e
venti finali, esecuzione seriale, cache non controllata. Errori, richieste,
candidati, posting, tempi per fase e risorse conservati. p50 mediana; p95
nearest rank. Errori e tempo del giudice separati dalle latenze riuscite.

Le osservazioni correnti sono le ripetizioni già raccolte, filtrate sulle 58 query
mantenute: 40 ripetizioni pilot e 1.000 finali, 58 warm-up esclusi, zero errori.
Non sono state rieseguite ricerche. La v2 verifica ranking e contatori contro la campagna congelata, senza
scansione Brute Force del full. Le risorse sono snapshot di processo/sistema,
non misure campionate del picco del container Elasticsearch. L'effetto
operativo del join è fuori da questa valutazione semantica.

## Campagna full congelata · 12 dicembre 2026

La selezione e gli output precedenti sono stati rimossi dai percorsi correnti.
Gli originali rimangono esclusivamente nell'archivio locale
`results/benchmarks/raw/ai-chat/archive/`, senza essere usati nei riepiloghi nuovi.
Il report della milestone 4 descrive lo screening originario, non la selezione
corrente revisionata. Nessun raw, Parquet o indice è stato modificato.

Campagna corrente: `results/benchmarks/raw/ai-chat/v2-20261213-r02/evaluation/`.
Consegna: `results/benchmarks/raw/ai-chat/v2-20261213-r02/handoff/`:

- `pilot-remaining-packets.zip`: 50 coppie pilot ancora da annotare.
- `audit-mini-packets.zip`: 11 coppie per la rilettura cieca del mini test.
- `final-packets.zip`: 500 coppie finali, dopo il completamento del pilot.
- `response-template.json`, `ISTRUZIONI.md` e manifest con hash.

Schede, JSON originali e misure dettagliate sono locali, ignorati da Git.
Una scheda alla volta, un JSON originale per risposta. Non inviare report,
ranking o giudizi già assegnati al valutatore. Le due nuove query da selezionare
non sono comprese nei pacchetti correnti.
