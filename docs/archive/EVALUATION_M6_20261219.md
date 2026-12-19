# M6 · annotazione automatica dei cinque pool di test

19 dicembre 2026, branch `analisi-dataset`, base M5 `372c0e3`.
Generazione: `results/validation/local/evaluation/m6-terra-fourshot-20261219`.
Campagna automatica conclusa: **2.000/2.000 coppie binarie**, zero duplicati
e zero irrisolti. [Attestazione aggregata](../../results/validation/evaluation-m6-20261219.json).
Audit umano M7 non avviato.

## Metodo e input

Le candidate sono esattamente le **2.000 coppie** dei cinque pool M4 da 400,
disgiunte dalle 50 di sviluppo. Ranking, pool e origini grafo/cluster restano
immutati. Nessun recupero di nuove candidate, profilo, embedding o indice.

Il giudice è quello congelato in M5: `gpt-6.1-terra`, reasoning `low`, quattro
esempi (due positivi/due negativi), stesso prompt e schema JSON senza spiegazioni
del join. I payload non espongono motore, rank, strato, punteggio o giudizi
umani delle candidate di test. Non sono disponibili tool al modello.

Le evidenze usano celle originali Parquet e lookup SQLite in sola lettura:
chiave indicata, titolo/fonte/contesto, due colonne vicine e fino a 20 righe
distribuite uniformemente fra inizio e fine. Valori distinti normalizzati
completi fino a 100; testi fino a 512 caratteri con troncamenti dichiarati.
Gli esempi sono copiati dai payload M5 originali, senza ricostruire o cambiare
le loro evidenze. Tutti gli hash di freeze, prompt, configurazione e M4 sono
controllati prima e dopo il lavoro.

Ordine casuale registrato con seed 45 e suffisso query/test, fino a dieci
candidate per richiesta: **200 richieste iniziali**. Archivio delle evidenze
su disco (`evidence.sqlite`), separato da ranking e giudizi. Preparazione
53,62 s, massimo RSS osservato 355,84 MiB del processo Python; non comprende
servizi già in esecuzione. Archivio SQLite 18.907.136 byte, JSONL iniziale
10.589.145 byte. Non sono stati chiusi programmi per liberare RAM.

## Trasporto e ripresa

OpenAI Batch Responses, finestra 24h, `store=false`, massimo 4.096 token
di output per richiesta. Parametri e tariffe riconfermati il 19 dicembre
sulla [documentazione del modello](https://developers.openai.com/api/docs/models/gpt-6.1-terra),
[Batch](https://developers.openai.com/api/docs/guides/batch) e
[prezzi](https://developers.openai.com/api/docs/pricing).

Il servizio ha respinto i due invii iniziali completi con
`token_limit_exceeded`: impossibile riservare capacità. Entrambi hanno zero
richieste completate, nessun output e nessun uso di token di generazione
restituito. Il secondo invio, predisposto come retry prima di distinguere
l'errore di trasporto, è stato respinto allo stesso modo. Metadati e file
originali di entrambi gli invii sono conservati.

Il recupero operativo suddivide le stesse richieste in job da massimo 25,
due contemporanei. Un ulteriore rifiuto di capacità dimezza il numero di
richieste per job e rimette in coda soltanto richieste non elaborate.
Prompt, evidenze, candidate e ID delle richieste non cambiano. Un rifiuto
prima dell'elaborazione non è una predizione né un tentativo semantico.

Otto job hanno ricevuto le 200 richieste iniziali. Il settimo è rimasto fermo
a 24 richieste completate su 25; l'annullamento controllato ha conservato
tutte le 24 risposte parziali e la ricevuta della cancellazione. Dopo il
recupero risultavano 1.989 predizioni binarie: dieci coppie della richiesta
mancante e una dichiarata insufficiente sono state inviate in due richieste
nel nono job. Tutte le undici sono state risolte al secondo tentativo;
nessuna coppia già giudicata è stata rivalutata. Totale: **201 richieste con
output**, nove job elaborati, due rifiuti preliminari di capacità separati.

Per casi mancanti/invalidi/insufficienti rimane al massimo **un retry semantico**:
stesso prompt, fino a 20 righe, distinti completi fino a 200, testi fino a
1.024 caratteri e massimo 8.192 token di output. Solo i casi senza esito
binario vengono ritentati; nessun caso irrisolto diventa automaticamente 0.

Le risposte raw, l'usage, gli ID remoti e i checkpoint atomici permettono la
ripresa. Gli invii incerti vengono riconciliati tramite metadati remoti;
non si reinviano automaticamente richieste potenzialmente già accettate.
`complete.json` viene scritto soltanto dopo tutte le 2.000 predizioni binarie
e gli export coerenti. La ripresa dopo il completamento controlla gli hash
senza ulteriori chiamate al modello.

## Artefatti locali

- `manifest.json`: snapshot, freeze M5, hash degli input e del codice di
  preparazione, ordine, limiti, stima e bound conservativo dei costi.
- `targets.json`: coppie e colonne sorgenti/candidate, senza ranking.
- `evidence.sqlite`, `examples.json`, `prompt.txt`: evidenze originali e
  materiale esatto per il giudice, con hash per colonna e tentativo.
- `requests-1.jsonl`, `requests-2.jsonl`: piano iniziale e massimo retry.
- `transport/`: input effettivamente inviati, risposte originali, metadati
  Batch e checkpoint del trasporto segmentato.
- `judgments_llm.parquet` e `.jsonl`: una riga per coppia con voto, modello,
  tentativo, request/response/Batch ID e hash di evidenze, esempi e prompt.
- `report.json`: stato, conteggi e consumo; `complete.json` attesta il
  completamento e gli hash finali. Un solo `report.json` non prova la chiusura.

La riserva teorica della preparazione, comprensiva di un intero retry,
è 22,18025425 USD: usa byte UTF-8 più 16.384 token per framing/schema e tutto
il massimo output per ogni richiesta. È un bound largo; la spesa viene
calcolata dall'usage effettivo alle tariffe Batch. Il tetto di 2 USD riguarda
M5; M6 esegue il carico di 2.000 coppie autorizzato dal gruppo, senza invii
aggiuntivi per confrontare prompt. La proiezione M5 era 1,673825 USD.

## Esiti e costo effettivo

| Query | Positivi automatici | Negativi automatici | Totale |
| --- | ---: | ---: | ---: |
| T01 · UEFA Champions League | 253 | 147 | 400 |
| T02 · Seven Ages of Rock | 289 | 111 | 400 |
| T03 · Città U23 | 235 | 165 | 400 |
| T04 · Nomi chimici | 140 | 260 | 400 |
| T05 · Codici IOC ASEAN | 65 | 335 | 400 |
| Totale | **982** | **1.018** | **2.000** |

Usage riconciliato dalle risposte originali: 2.685.665 token input, zero cached,
74.427 output, di cui 5.531 reasoning già inclusi nell'output. Costo base Batch
**1,5289000 USD**, incluse le due richieste di retry; cumulativo con tutti i
pilot M5 **1,6369245 USD**, prima di eventuali imposte o conversioni.
Non si tratta di una stima proiettata. Chiusura locale: 19 dicembre 2026,
15:45:10 UTC. Output Parquet SHA-256
`d428900e64d183a9d716fe6b3d53ac7141667f6ada4e9bd65e54d13723a0893f`.

## Verifiche e limiti

Fixture sintetica indipendente di cinque query con 400 candidate ciascuna:
copertura e unicità delle 2.000 coppie, payload ciechi, quattro esempi
bilanciati, esportazione binaria con provenienza, ripresa senza duplicati,
controllo degli hash e di output alterati. Test di retry dei soli 200 casi
simulati insufficienti e arresto con casi permanentemente irrisolti, senza
imputazione a zero. Il test di capacità simula rifiuto, riduzione dei job,
riaccodamento, 200 richieste elaborate una volta sola e nessun retry semantico.
Una fixture di annullamento conserva 1.990 predizioni parziali e ritenta
soltanto le dieci mancanti, senza duplicare i giudizi già ricevuti.

15 test mirati passati (8 M6 + 7 M5), in 30,63 s. Suite offline finale:
**368 passati, 7 deselezionati, 118,43 s**; warning Starlette/httpx preesistente.
Una prima fixture cercava il commit nella directory temporanea dei dati:
corretto il riferimento alla repository del codice prima dell'invio reale.

Verifica indipendente sugli artefatti reali: tutte le predizioni raw
riconciliate con entrambi gli export, 2.000 coppie esattamente uguali al pool
M4 e disgiunte dallo sviluppo, costo ricalcolato con decimali, hash di ogni
evidenza esportata e di tutte le fonti congelate verificati. I 50 giudizi
umani originali coincidono con il backup, restano soltanto le tre rettifiche
autorizzate; i cinque file locali preesistenti sono invariati. Nessun nuovo
atto umano: restano 447 coppie disponibili per l'audit M7.

Le predizioni sono etichette automatiche, non ground truth umana. Questa
milestone verifica completezza, provenienza e costo, non precision/recall
dei motori. L'audit M7 e le stime M8 restano da eseguire; nessun giudizio
umano ulteriore viene raccolto in M6.
