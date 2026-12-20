# Preparazione della rilevanza tematica con Luna

Aggiornamento M8 del 20 dicembre: raccolta validata e consolidata su
**8.000/8.000 etichette semantiche binarie**, 1.600 richieste riuscite.
Un errore `transport_exhausted` su cinque coppie è stato recuperato con una
sola nuova richiesta Responses identica, salvata separatamente senza
sovrascrivere l'errore originale. Nessun caso irrisolto convertito in zero.
Uso registrato delle risposte riuscite: 13.060.938 token input, 184.024 output,
zero cached. Il vecchio preventivo Batch non è il costo effettivo Responses;
l'errore di trasporto non ha una ricevuta di usage e l'eventuale costo remoto
di quel tentativo non è ricostruibile da questi file.

Il consolidato con provenienza per coppia resta privato nella generazione
`results/validation/local/evaluation/m8-dual-metrics-20261220-v2/`:
`judgments_semantic_llm.parquet`, omonimo JSONL e `semantic-consolidation.json`.
[Risultati aggregati M8](../results/validation/evaluation-m8-20261220/metrics.json)
e [contratto aggiornato](EVALUATION_DESIGN.md#estensione-m8-autorizzata-il-20-dicembre-2026).
Le sezioni seguenti documentano la precedente preparazione offline.
Nessun output grezzo o credenziale viene pubblicato.
I primi tentativi Batch usavano erroneamente `/v1/embeddings`: la loro
risposta `model_not_found` non dimostra l'indisponibilità di Luna in Batch.
Il runner ora specifica `/v1/responses`; nessun nuovo invio è stato eseguito
durante la chiusura dell'interfaccia pilot.

La preparazione riguarda tutte le **20 query e 8.000 coppie**, comprese le
prime cinque query già valutate da Terra. Non modifica ranking, pool,
assegnazioni, giudizi Terra o voti umani. In questo step non si invia nulla
all'API: l'invio è stato esplicitamente rimandato al prossimo prompt.

## Materiale preparato

Cartella locale, ignorata da Git:
`results/validation/local/evaluation/luna-semantic-twenty-20261219`.

- `pool_for_luna.parquet`: tutti gli ID originali, un ID per coppia e il
  collegamento alla richiesta; segnala le quattro coppie già usate come esempi.
- `evidence.sqlite`: celle originali campionate e contesti delle tabelle.
- `examples.json`: i quattro esempi effettivamente inclusi nel prompt.
- `examples_provenance.json`: task e revisione del voto umano scelto; questi
  metadati non vengono inviati al modello.
- `prompt.txt`: copia esatta del prompt approvato, in italiano.
- `requests-NNN.jsonl`: richieste Responses pronte per Batch, al massimo
  cinque candidate della stessa query per richiesta e 100 richieste per file.
- `preflight.json`, `manifest.json`, `ready.json`: conteggi, costo stimato,
  hash, identità degli input e verifica offline. `ready.json` non attesta un
  invio API o la disponibilità effettiva del modello nell'account.

La configurazione è [evaluation_semantic_luna.json](../config/evaluation_semantic_luna.json)
e il prompt è [semantic_relevance_it_v1.txt](../prompts/evaluation/semantic_relevance_it_v1.txt).
Si usa `gpt-6-luna`, reasoning `none`, output strutturato con una sola
etichetta `semantic_label` per coppia, senza spiegazioni. Eventuale evidenza
insufficiente rimane esplicita e non diventa automaticamente un negativo.

La versione verificata contiene **1.600 richieste in 16 file**, riferite alle
8.000 coppie originali. Delle 7.073 tabelle distinte, 53 non hanno un riassunto
preesistente (63 coppie interessate); nessuna sorgente è priva di riassunto.
18 tabelle richiedono meno righe per il limite di token; tutte conservano
le colonne, fino a 1.000 per tabella. Il massimo locale stimato per richiesta
è 60.913 token. Il preflight finale stima 13.155.338 token di input,
0,657767 USD di input e fino a 0,192 USD di output: **1,019721 USD con il
margine del 20%**, prima di eventuali retry. Nessuna chiamata API effettuata.

## Contesto e riduzione delle righe

Ogni tabella conserva titolo, fonte, intestazioni di **tutte le colonne** e
riassunto già salvato. Vengono scelte fino a 30 righe dati distribuite lungo
la tabella, includendo gli estremi ed escludendo le righe header. Restano
memorizzate le coordinate fisiche originali. Le celle non vengono riscritte
o troncate e il loro ordine per riga resta invariato.

Se il contesto di una tabella supera 20.000 token stimati, si riducono
ulteriormente solo le righe, conservando tutte le colonne e segnalando la
riduzione. Le tabelle piccole vengono mostrate integralmente. Per gli esempi
il limite iniziale è tre righe per tabella. Non vengono aggiunte nuove
descrizioni: un riassunto assente è `null`, con stato esplicito, non un voto 0.

Gli esempi sono letti dai nuovi giudizi umani semantici, non dai voti di join:

| Etichetta | Sorgente | Candidata |
|---:|---|---|
| 1 | List of astronomers · Name | List of largest optical telescopes in the 18th century · Name(s) |
| 1 | Aida · Voice type | List of compositions by Giuseppe Verdi · Remarks |
| 0 | List of current United States Senators · State | List of Copa do Brasil de Futebol Feminino winners · State |
| 0 | Megacity · Continent | Independence · Continent |

Queste quattro coppie rimangono nel pool, ma sono marcate `used_as_fewshot`:
un accordo Luna/uomo su di esse non è una verifica indipendente. Il loro
riuso è l'eccezione circoscritta autorizzata dal gruppo per il nuovo target;
non cambia il freeze M5 o il protocollo di joinabilità Terra.

## Verifica e budget prima dell'invio

Il preparatore verifica copertura e unicità delle coppie, 400 candidate per
query, esclusione delle tabelle sorgenti, split sviluppo/test, disponibilità
dei quattro voti scelti, snapshot dei Parquet e provenienza dei riassunti.
Le richieste contengono solo dati ed esempi: ranking, strati di audit, voto
Terra e altri voti umani non entrano nel payload. La verifica riconcilia tutti
gli ID e i gruppi, controlla allineamento e limiti delle righe, modello, schema,
prompt, esempi e hash delle fonti. I test su fixture bloccano la rete.

Il primo preventivo completo, con una richiesta per coppia, superava il
margine di budget: 2,11 USD prima della riserva del 20%. Quel tentativo locale
è conservato in `luna-semantic-twenty-20261219-unpacked-over-budget` e non va
inviato. La versione corrente condivide sorgente ed esempi tra cinque
candidate, mantenendo tutti i contenuti e gli ID distinti.

Il conteggio con `o200k_base` è una **stima locale**, non una garanzia dei
token fatturati da Luna. Il preventivo usa input senza cache a 0,05 USD/M e
output a 0,25 USD/M in Batch, massimo 96 token di output per coppia e una
riserva del 20%. Il tetto pianificato resta 2 USD rispetto al credito
comunicato di 2,46 USD. Prima dell'invio controllare il preflight finale e
riservare il costo delle richieste pendenti; niente retry ciechi.
[Tariffe ufficiali](https://developers.openai.com/api/docs/pricing?pricing=batch).

Solo dopo la futura raccolta si scriveranno
`judgments_semantic_llm.parquet` e `judgments_semantic_llm.jsonl` nella stessa
nuova generazione. L'eventuale unione con Terra e audit userà la chiave
`(query_id, candidate_column_id)`, verificando unicità, copertura e snapshot;
le etichette tematiche non sostituiranno quelle di joinabilità.

```powershell
.\.venv\Scripts\python.exe -m src.evaluation.semantic_prepare verify --run results/validation/local/evaluation/luna-semantic-twenty-20261219
```

Non ripetere `prepare` sullo stesso percorso: rifiuta di sovrascrivere una
preparazione esistente. Questo modulo offre solo preparazione e verifica;
non contiene un trasporto API e non legge `.env`.
L'indicazione nel manifest che la rete non è autorizzata in questo step
documenta soltanto la preparazione corrente: il prossimo prompt del gruppo
può autorizzare l'invio di queste stesse richieste, senza rifare il pool o
modificare il freeze Terra.
