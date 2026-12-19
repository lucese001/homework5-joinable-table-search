# M1b · integrità e risoluzione degli input

Checkpoint del 19 dicembre 2026, successivo a M1a (`80dad56`).
**M1b completata; M1 chiusa con zero difetti bloccanti.**
[Roadmap](../ROADMAP.md) · [Attestazione aggregata](../../results/validation/evaluation-m1b-20261219.json).

## Verificatore e perimetro

`src/evaluation/verification.py` aggiunge una scansione locale completa e una
verifica Elasticsearch separata. Gli input sono aperti in sola lettura; gli ID
intermedi sono scritti soltanto in un database temporaneo eliminato al termine.
Nessun rebuild, ripristino, rebind, attivazione, selezione di query o richiesta
a modelli. Il lavoro locale preesistente resta escluso dal commit.

La scansione locale ripete l'inventario M1a e verifica:

- SHA-256 integrali e dimensioni dei sette artefatti lessicali contro il manifest;
  hash del KG contro la selezione attiva e dei database cluster/gerarchia contro
  i rispettivi identificativi di build.
- `integrity_check` e `foreign_key_check` dei cinque database di dati e integrità
  del checkpoint dell'archivio embedding.
- Identità, schema, metadati, checksum e copertura degli shard embedding;
  corrispondenza degli ID effettivi con gli outcome; unicità per ruolo;
  vettori da 256 componenti finite e non tutti nulli; corrispondenza esaustiva
  di tabelle, colonne e coordinate con il lookup e dei profili con i vettori.
- Risoluzione delle tabelle KG e delle coordinate di link/header; appartenenze
  dei cluster senza duplicati, dimensioni dei gruppi e appartenenze alla gerarchia;
  corrispondenza della mappa Embedding con tutte le tabelle vettorializzate.
- Unicità degli ID Parquet, riferimenti tabella/colonna delle celle e confronto
  ordinato degli ID/coordinate Parquet con il lookup SQLite.

La verifica live richiede un singolo indice fisico per ruolo, UUID atteso,
blocco in scrittura, provenienza e campi del mapping, conteggio documenti e zero
shard falliti. Il confronto dei mapping esplicita i default che Elasticsearch
omette nella serializzazione (`norms=false` e `index_options=docs` per keyword,
`index=true` per text). I test simulano anche questa omissione.

## Riproduzione

Usare nomi nuovi: il verificatore rifiuta output già esistenti. La directory di
destinazione deve esistere. I report dettagliati locali sono ignorati da Git.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation_verification.py tests/test_evaluation_inventory.py tests/test_evaluation_screening.py -q --tb=short
.\.venv\Scripts\python.exe -m src.evaluation.verification --output results/validation/local/evaluation/m1b-nuova-verifica.json
.\.venv\Scripts\python.exe -m src.evaluation.verification --es-url http://127.0.0.1:9220 --live-output results/validation/local/evaluation/m1b-es-nuova-verifica.json
.\.venv\Scripts\python.exe -m pytest -m "not integration" --tb=short -q
```

La porta 9220 è quella delle task Explorer di questa repository; specificarla
esplicitamente. Per questa verifica è stato avviato il container esistente
`homework5-joinable-table-search-main-elasticsearch-1`, conservando il suo volume.

## Verifiche e limiti

Snapshot lessicale:
`c2ed2a4e222dca8813826d05ce9b3d2402146aef743cea6da93e6480397e66eb`.
Scansione full: **79 controlli M1b e 49 controlli M1a ripetuti passati**, zero
fallimenti. **156 artefatti con hash registrato**, inclusi **143 frammenti** con
2.843.595 vettori (541.945 tabelle e 2.301.650 colonne). Le appartenenze
riconciliate sono 548.165 per KG e 541.945 per Embedding; la gerarchia conserva
i 24 padri, 64 figli e 387.509 membri dichiarati. Le 2.469.387 colonne e i
riferimenti tabella/colonna delle 43.452.478 celle Parquet sono stati verificati.
Il controllo finale di dimensioni e timestamp conferma input invariati durante
la scansione; sulle fixture sono verificati anche i byte prima/dopo.

Verifica live: **20 controlli passati, zero fallimenti**.

| Indice | Documenti live | UUID |
|---|---:|---|
| Lessicale exact | 2.355.380 | `Q1T1erTiS0eyWtxJCApMnA` |
| Catalogo | 550.271 | `p8HuHd3GShWD_0fjcxCjAQ` |
| Semantico columns | 2.301.650 | `yqggme6NRh6yequlJ3DTag` |
| Semantico tables | 541.945 | `n_Kkq_JcTV2Y_3G9GB4H_w` |

Fixture sintetiche prima della scansione conclusiva: **36 test mirati passati**.
Comprendono fixture completa e preservazione di byte/timestamp, checksum alterati,
ID di membro/cella/outcome errati, vettori duplicati/nulli/non finiti, coordinate
errate e indici con UUID, mapping, conteggi errati o indisponibili.

Suite offline completa: **307 passati, 7 deselezionati**, in 53,71 secondi;
un warning Starlette/httpx preesistente. Le integrazioni Elasticsearch sono
eseguite dal comando separato e non sono incluse nel conteggio offline.

Gli esiti offline e live restano separati: ciascuno dichiara
`m1_complete=false`. La chiusura M1 richiede entrambi gli esiti positivi riferiti
allo stesso snapshot e alla stessa configurazione. L'attestazione aggregata
verifica questa corrispondenza, conserva gli hash dei due report originali e
dichiara `m1_complete=true`. Include hash di sorgente/configurazione e commit
base `80dad56`: il verificatore viene introdotto dal presente checkpoint.

Integrità e risoluzione degli ID non dimostrano correttezza semantica dei testi,
qualità dei vettori o rilevanza dei join. Non viene ripetuta l'ingestione raw e
non viene confrontata l'efficacia del retrieval con la baseline storica.

## Checkpoint e arresto

Branch dedicato `analisi-dataset` (gli spazi non sono ammessi nei nomi Git),
creato da `80dad56`. Nessun pull o merge. Commit dei soli file M1b e roadmap,
con push su `origin/analisi-dataset`; SHA/esito comunicati al termine e da
registrare al checkpoint successivo secondo la procedura della roadmap.
Il report semantico modificato, il lock PPTX, `docs/LEGGIMI-MENTOR.md` e
`scripts/transfer/` restano lavoro locale preesistente, escluso dal commit.

Il prossimo passo previsto è M2, da avviare in uno step separato; nessuno studio
di granularità o scelta di query è stato avviato qui.
