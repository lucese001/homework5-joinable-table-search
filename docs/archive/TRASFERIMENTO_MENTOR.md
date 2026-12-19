# Mentor full-02 su un altro PC Windows

Documento conservato nello storico il 19 dicembre 2026. Per le milestone
usare il [README corrente](../README.md); queste procedure si consultano solo
per task specifici e non attestano nuove verifiche o autorizzazioni.

Usa il codice della pull request #5 oppure un checkout che includa il commit 9f154aa. Se la PR non è ancora integrata, da un clone pulito puoi ottenere il codice con:

```powershell
git fetch https://github.com/lucese001/homework5-joinable-table-search.git refs/pull/5/head
git switch -c mentor-transfer FETCH_HEAD
```

Estrai il contenuto dello ZIP direttamente nella root del checkout, dove si trova `docker-compose.yml`. Usa un checkout con `data/processed` libero dagli artefatti di altre generazioni. Per ZIP di queste dimensioni usa un estrattore con supporto ZIP64 e un disco NTFS.

Servono Docker Desktop in esecuzione, Python 3.12 e spazio sia per lo ZIP estratto sia per gli indici Docker. Dalla root del checkout, prepara l’ambiente se manca:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Per le ricerche **Ibrida** e **Semantica** da testo, configura la tua `OPENAI_API_KEY` nel `.env` locale. Il clustering e la ricerca semantica da una tabella con vettore già salvato usano gli artefatti inclusi.

Avvia il ripristino da PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\transfer\Ripristina-Mentor.ps1
```

Lo script usa Elasticsearch 8.19.0 sulla porta 9220. Ripristina i quattro indici da uno snapshot in sola lettura. Su un’istanza vuota Elasticsearch assegna nuovi UUID agli indici. Dopo aver verificato mapping, provenienza e conteggi, lo script aggiorna i riferimenti locali, ripristina la precisione dei timestamp del grafo e della pubblicazione semantica e verifica le mappe Cluster. I vettori e i cluster restano quelli del pacchetto.

Il sito si apre su <http://127.0.0.1:8503>. In **Stato** controlla catalogo, ricerca esatta, KG e copertura delle mappe. Nella scheda **Cluster → Embedding** trovi 24 gruppi e, nei gruppi suddivisi, i sottocluster. Per riavviare l’Explorer puoi usare lo stesso script su un volume già ripristinato. Se la porta 9220 appartiene a un altro Elasticsearch o contiene una pubblicazione Mentor diversa, usa un’istanza dedicata.

Il pacchetto contiene snapshot lessicale, profili, archivio degli embedding, mappe full, gerarchia e backup dei quattro indici. Il codice si ottiene da Git. Nessuna chiave API è inclusa.

## Organizzazione locale del pacchetto

I file del trasferimento sono stati ricollocati senza rigenerare i dati:

- `docs/LEGGIMI-MENTOR.md`: questa guida.
- `scripts/transfer/`: launcher, verifica Python e override Compose.
- `data/processed/transfer/`: metadati di ripristino e `elasticsearch-snapshot/`.
- `data/processed/lexical/mentor-full-02/`: snapshot lessicale.
- `data/processed/semantic/mentor-full-02/`: profili, pubblicazione e archivio embedding.
- `data/processed/clusters/mentor-full-02/`: mappe e gerarchia.

I comandi riportati qui vanno eseguiti dalla root del checkout. I percorsi del backup nell'override Compose sono relativi al primo file Compose, `docker-compose.yml`. I dati di trasferimento restano ignorati da Git. La generazione precedente `analisi-full-02` ? conservata.

## Verifica locale del 17 dicembre 2026

Verificati gli hash degli artefatti dichiarati dal manifest lessicale, dei profili e del report; corrispondenza dello snapshot con la pubblicazione e con il piano embedding; integrit? del checkpoint; checksum, schema e numero di righe di tutti i 143 frammenti. L'archivio contiene 541.945 vettori di tabella e 2.301.650 vettori di colonna.

Verificati hash e integrit? SQLite delle due mappe full (1.364 gruppi KG e 24 gruppi Embedding) e della gerarchia, con collegamento alla mappa padre. L'estrazione ha modificato i timestamp dei file: i metadati di ripristino conservano quelli attesi per entrambe le sorgenti. Il launcher li ripristina durante la verifica.

Il backup Elasticsearch ? presente; mapping, UUID, conteggi e operativit? delle ricerche richiedono il ripristino su Docker e non sono attestati dalla sola verifica offline.
