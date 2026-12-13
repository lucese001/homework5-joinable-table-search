# Valutazione semantica dei risultati lessicali · protocollo v2

Protocollo approvato il **13 dicembre 2026**: 10 query pilot, 50 finali,
**top-10**, seed 42. I giudizi AI sono una ground truth operativa, con limiti
espliciti. Brute Force controlla overlap e ordinamento nelle prove tecniche:
non certifica la rilevanza semantica.

[Due mini report, misure e stato](../results/evaluations/semantic-v2-20261213/README.md)
· [Comandi](ANALYSIS_EVALUATION.md#3-query-congelate-e-consegna).

[Vista delle colonne e dei 50 giudizi](../results/benchmarks/raw/ai-chat/v2-20261213/presentation-mini/index.html):
colonna query affiancata alla top-10, con header, record originali delle schede,
valutazioni e motivazioni. La vista è un file HTML locale autonomo; le colonne
con più di 12 record validi mostrano il campione usato nel giudizio.

## Popolazione e immutabilità

La campagna v1 della milestone 4 resta immutata, inclusi i 1.200 accoppiamenti
e il top-20. La v2 ne deriva il top-10: **100 coppie pilot e 500 finali**,
con gli stessi ID di coppia ed evidenze, nuova rubrica e nuovo `evaluation_id`.
Il manifest registra hash del manifest v1, snapshot, indice e protocollo.
Nessuna conversione automatica dei giudizi v1, neppure a parità di ID.

Le query provengono esclusivamente da `analisi-full-02` e dal relativo indice
fisico verificato. Screening di 600 colonne, 445 eleggibili: almeno **20
candidati esterni distinti e overlap positivo**, contati su posting complete.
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

**Reale:** cinque pilot selezionate con seed 42 e rotazione fra strati,
top-10 completo: 50 coppie. Valutatore: assistente in questa conversazione,
autore del protocollo, senza fonti esterne. Giudizi salvati prima di associarli
al ranking. Non è una validazione indipendente del giudice. Le 50 annotazioni
sono riutilizzabili nel pilot solo se la rubrica resta invariata. Una modifica
richiede nuova valutazione e nuovi giudizi, preservando gli originali.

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

La v2 verifica ranking e contatori contro la campagna congelata, senza
scansione Brute Force del full. Le risorse sono snapshot di processo/sistema,
non misure campionate del picco del container Elasticsearch. L'effetto
operativo del join è fuori da questa valutazione semantica.

## Campagna full congelata · 12 dicembre 2026

Archivio originale: `results/benchmarks/raw/ai-chat/campaign-full-20261212/`.
Il relativo `handoff-full-20261212/` usa la rubrica **v1**: conservarlo,
**non usarlo per i nuovi giudizi**. [Report milestone 4](../results/validation/ai-milestone4-summary-20261212.json).

Campagna corrente: `results/benchmarks/raw/ai-chat/v2-20261213/evaluation/`.
Consegna: `results/benchmarks/raw/ai-chat/v2-20261213/handoff/`:

- `pilot-remaining-packets.zip`: 50 coppie pilot ancora da annotare.
- `audit-mini-packets.zip`: 31 coppie per la rilettura cieca del mini test.
- `final-packets.zip`: 500 coppie finali, dopo il pilot.
- `response-template.json`, `ISTRUZIONI.md` e manifest con hash.

Schede, JSON originali e misure dettagliate sono locali, ignorati da Git.
Una scheda alla volta, un JSON originale per risposta. Non inviare report,
ranking o giudizi già assegnati al valutatore.
