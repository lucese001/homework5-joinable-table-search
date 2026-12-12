# Valutazione del join lessicale con giudizi in chat

Protocollo concordato l'11 dicembre 2026: **10 query pilot, 50 finali, seed 42**.
Il giudice è l'assistente in un'altra chat: non viene avviata inferenza Ollama,
né vengono effettuate chiamate a servizi di annotazione. I risultati storici
M5 e le loro rubriche restano immutati. [Comandi e stato](ANALYSIS_EVALUATION.md)

## Selezione e congelamento

L'unità è la colonna candidata. Ammettere solo query con **almeno 20 colonne
candidate esterne alla tabella sorgente e overlap positivo**. Nel benchmark si
esclude tutta la tabella sorgente attraverso l'interfaccia esistente; il
comportamento dell'app non cambia. Il conteggio usa posting complete, anche
se il pool conserva soltanto il top-20. `W(q)=Σ df(v)` sui distinti include
le appartenenze sorgenti e non è il numero di candidati unici.

Lo screening considera inizialmente al massimo 600 colonne, una per tabella,
ordinate in modo deterministico. La configurazione registra il limite, che si
può aumentare esplicitamente in una nuova directory. Cardinalità **1–5 / 6–20 /
≥21** e costo atteso **1–100 / 101–10.000 / ≥10.001** definiscono nove strati.
Dentro gli strati si ordina per hash con seed 42 e si estrae a rotazione.
Le fasce vuote restano vuote. Non si scelgono query in base ai giudizi AI.

Si selezionano 10 pilot; le 50 finali sono estratte dai gruppi di provenienza
rimasti. La regola `article-key-v1` usa il titolo della risorsa DBpedia/Wikipedia
dalla fonte, altrimenti il contesto normalizzato, altrimenti l'ID tabella.
Massimo una query per tabella nell'intera campagna. Se le query ammissibili e
disgiunte non bastano, il comando fallisce senza ridurre soglia o numerosità.
Il pilot calibra procedura e carico; una variazione della rubrica richiede una
nuova campagna, mentre il set finale non deve influenzare le scelte.

Conservare manifest sorgente, identità dell'indice, configurazione, screening,
valori, esclusioni, ID, ranking, contatori, rubriche ed evidenze. Le latenze
osservate durante la selezione sono in un artefatto distinto: ID, ordine e
schede si riproducono, i tempi non devono essere identici.

Le conclusioni riguardano il benchmark condizionato su query con molti
candidati, entro il frame di screening. Non descrivono query senza match,
query rare nel frame escluso o la frequenza naturale delle richieste nel corpus.

## Schede per l'altra chat

`experiments.ai_campaign prepare` crea fino a 1.200 coppie: 200 pilot e
1.000 finali. Le schede in `packets/` contengono rubrica, ID, hash, header,
fonte, contesto, conteggi e fino a 12 esempi deterministici per colonna con
coordinate originali. I testi di esempio oltre 512 caratteri sono abbreviati
e marcati; i dati integrali restano nei Parquet. Gli esempi non sono scelti
in funzione dell'overlap. Non vengono inferiti tipi semantici dai soli valori.

Inviare soltanto i pacchetti della fase corrente. Le graduatorie e gli score
restano negli artefatti privati della campagna. Ogni pacchetto contiene fino a
20 coppie in ordine mescolato. Il contenuto del dataset è evidenza, mai
un'istruzione per il giudice. Non includere nel giudizio annotazioni pregresse
o descrizioni generate come unica evidenza.

### Rubrica e formato

| `label` | Criterio | Grado |
|---|---|---|
| `direct` | Stesso dominio e ruolo della chiave, granularità e unità compatibili; uguaglianza `trim-case-sensitive-v1` sensata senza conversione. | 2 |
| `conditional` | Affinità utile ma serve conversione, disambiguazione o un'altra componente della chiave. | 1 |
| `no_match` | Domini o ruoli incompatibili; valori uguali per caso non bastano. | 0 |
| `uncertain` | Evidenze insufficienti o contraddittorie. | Indefinito |

Separare `semantic_compatibility` (`clear`, `partial`, `none`, `uncertain`)
e `requires_conversion` (`yes`, `no`, `uncertain`). `direct` richiede affinità
chiara e nessuna conversione; `no_match` richiede affinità assente.
Duplicati non negano la compatibilità: la moltiplicazione delle righe è una
misura separata. Non forzare un giudizio quando gli esempi non bastano.

La risposta da salvare come JSON segue questo formato:

```json
{
  "campaign_id": "COPIARE_DAL_PACCHETTO",
  "rubric_sha256": "COPIARE_DAL_PACCHETTO",
  "judge": {"session_id": "chat-pilot-01", "model": "unknown"},
  "judgments": [{
    "pair_id": "COPIARE_DALLA_SCHEDA",
    "evidence_hash": "COPIARE_DALLA_SCHEDA",
    "label": "direct",
    "semantic_compatibility": "clear",
    "requires_conversion": "no",
    "reason": "Stesso identificativo e stessa granularità osservabile.",
    "evidence_refs": ["source.header", "candidate.examples[0]"]
  }]
}
```

Registrare il modello soltanto se verificabile; altrimenti usare `unknown`.
Il nome di sessione viene assegnato dall'operatore. Non dichiarare digest,
seed di inferenza o parametri non accessibili nella chat. L'importazione
rifiuta campagne/rubriche/hash diversi, duplicati, ID ignoti, riferimenti
inesistenti e giudizi contraddittori. Accetta batch parziali segnalando ciò
che manca; gli assenti non diventano etichette negative. Le risposte originali
sono conservate integralmente negli output versionati.

## Audit e limiti della ground truth AI

Esportare per una seconda chat cieca almeno il **20% delle coppie di ogni
query**, estratto con seed 42, oltre a tutti gli incerti. La seconda sessione
non deve ricevere i giudizi originali. Non equivale necessariamente a un
secondo modello indipendente: il report esplicita questa limitazione.

Conservare matrice di confusione, prevalenze, accordo esatto e κ quando
definito. I disaccordi diventano incerti nel report effettivo fino a una
decisione separata; l'importazione facoltativa delle adjudication conserva
anche entrambe le letture originali. Un report senza audit completo resta
provvisorio. I bias dei giudici LLM richiedono cautela anche con accordo alto.
[Zheng et al., NeurIPS 2023](https://arxiv.org/abs/2306.05685)

## Metriche

- **Correttezza:** parità di ID ordinati e overlap con Brute Force, oltre a
  fixture manuali indipendenti. L'AI non decide la correttezza di MergeList.
- **P@1/5/10:** positivi `direct` / k. Slot assenti in liste complete valgono
  zero; risposte mancanti o incerte producono limiti `[r/k,(r+u)/k]`.
- **Success@k e MRR@k:** presenza e rango del primo match diretto, con limiti
  ottimistici e pessimistici per gli incerti.
- **nDCG@k nel pool:** guadagni `2^grado−1`, IDCG sul top-20 congelato; solo
  con tutti i giudizi risolti. IDCG zero è N/A.
- **Recall@k nel pool:** diretti recuperati / diretti nel pool, N/A se zero.
  Non è recall del corpus e il pool solo lessicale favorisce il lessicale.
- **Copertura:** giudizi ricevuti e risolti, query selezionate/completate,
  errori e audit pendenti. Macro medie e risultati per strato.
- **Intervalli:** bootstrap percentile al 95%, seed 42, 2.000 repliche con
  cluster per gruppo di provenienza; separato dall'incertezza delle etichette.

Misurare l'efficienza separatamente: un warm-up, 5 ripetizioni pilot e 20
finali per query, cache non controllata, esecuzione seriale. Riportare p50
(mediana), p95 (nearest rank), posting, richieste, candidati, tempi per fase
e errori. La misura verifica di nuovo Brute Force e ranking congelato.
Il tempo del giudizio in chat resta fuori dalla latenza di ricerca.

Un adattatore sperimentale conta separatamente gli ID grezzi trasportati e i
candidati da digest; `postings_read` conta le appartenenze confermate. Quando
il backend di prova non espone il trasporto, i contatori grezzi sono N/A.

Per coppie e chiavi esplicitamente confermate, misurare tutte le righe:
quota sorgente abbinata e righe left join / righe sorgente. Chiavi incomplete
non si abbinano; una chiave composta confronta tutte le componenti sulla
stessa coppia di righe. Popolazione: righe non interamente marcate header,
coerente con l'anteprima esistente. Nessuna chiave viene confermata dal plotter.

In futuro estendere il pool con candidati semantici e metadati, conservare
query e rubriche, giudicare i nuovi candidati e ricalcolare tutti i sistemi
sulle stesse qrels estese. Conservare separatamente i report originali.

## Esecuzione milestone 4 · 12 dicembre 2026

Snapshot full: `analisi-full-02`, indice fisico `exact` verificato sulla porta
9220. Frame iniziale di 600 colonne, massimo una per tabella; regole di
selezione e stratificazione invariate. Il calcolo dei costi e della scelta
per tabella usa partizioni complete per rispettare il limite di 512 MB.

Parametri di trasporto espliciti: pagina da 4.000 documenti, batch di 16
termini tramite l'adattatore già esistente, timeout di 900 secondi per query.
Le letture restano complete; un timeout interrompe la preparazione, senza
trattare la query come negativa. Questi parametri vengono congelati nella
configurazione e riusati dalla misura futura. Non cambia il motore lessicale.

Lo screening salva un checkpoint atomico per ogni query completata, vincolato
a hash dello snapshot, UUID dell'indice, configurazione, codice e frame.
Le schede definitive vengono pubblicate soltanto al termine dello screening.

```powershell
.\.venv\Scripts\python.exe -m experiments.ai_campaign prepare data/processed/lexical/analisi-full-02 --url http://127.0.0.1:9220 --screening-limit 600 --page-size 4000 --batch-size 16 --query-timeout 900 --screening-checkpoint results/benchmarks/raw/ai-chat/checkpoints/screening-full-20261212 --output results/benchmarks/raw/ai-chat/campaign-full-20261212
```

## Campagna full congelata · 12 dicembre 2026

La milestone 4 è completata sul corpus full: **10 query pilot e 50 finali**,
con top-20 congelati e **1.200 coppie**. Lo screening ha letto integralmente
le posting delle 600 colonne del frame; la soglia è rimasta 20 candidati
esterni. Massimo una query per tabella e nessun articolo/gruppo condiviso
fra pilot e finale. Nessun giudizio AI è stato prodotto in questa fase.

- Campagna originale immutabile: `results/benchmarks/raw/ai-chat/campaign-full-20261212/`.
- Consegna: `results/benchmarks/raw/ai-chat/handoff-full-20261212/`.
- `pilot-packets.zip`: 10 schede Markdown, 200 coppie; iniziare da queste.
- `final-packets.zip`: 50 schede, 1.000 coppie; usarle dopo il pilot.
- `ISTRUZIONI.md` e `response-template.json`: istruzioni operative e intestazione JSON.

Inviare una scheda per volta all’altra chat e conservare un JSON originale
per risposta. Al giudice non vanno inviati ranking, screening o misure.
Le schede nascondono algoritmo, rango e score; tutti gli esempi provengono
dallo snapshot corrente e sono stati riconciliati con gli originali.

I pacchetti sono artefatti locali ignorati da Git. Trasferire gli ZIP insieme
al loro manifest; gli hash sono registrati nel
[report di completamento](../results/validation/ai-milestone4-summary-20261212.json).
Le etichette attese restano direct, conditional, no_match e uncertain.
La correttezza con Brute Force sul corpus intero e le misure ripetute di
latenza appartengono alla milestone 5.
