# Milestone di valutazione · guida operativa

Lo stato corrente e il diagramma sono nella [roadmap](ROADMAP.md).
Il [disegno della valutazione](EVALUATION_DESIGN.md) definisce il metodo;
il [PRD](PRD.md) serve ai task sui requisiti del prodotto.
Le regole di consultazione sono in `AGENTS.md`: leggere soltanto quanto serve
al task. Lo [storico](archive/README.md) non è un prerequisito automatico.

## Stato da cui ripartire

- M1 conclusa: identità e integrità degli input e verifica separata dei quattro indici.
- M2a conclusa sul campione; M2b preparata, bloccata dal preflight RAM (2,89 GiB disponibili, 10 richiesti).
- M3 e milestone successive non ancora avviate; le query sono scelte manualmente dal gruppo.
- Branch di lavoro: `analisi-dataset`, ripartito dal merge `d159178` con `main`.

## Ambiente

Comandi dalla root, con Python 3.12 e l'ambiente `.venv` già disponibile.
Solo se l'ambiente manca:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Verifiche

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration" --tb=short -q
```

Le prove offline usano fixture e non attestano disponibilità dei servizi o
prestazioni full. Eseguire i controlli live separatamente quando il task li richiede.

## M1 · controllare gli input esistenti

Usare `mentor-full-02` e i relativi manifest, lookup, KG, archivio embedding,
mappe e gerarchia. I quattro indici fisici devono appartenere allo stesso
snapshot. Non mescolare fixture, campioni o generazioni full.

```powershell
New-Item -ItemType Directory -Force results/validation/local/evaluation | Out-Null
.\.venv\Scripts\python.exe -m src.evaluation.verification --output results/validation/local/evaluation/m1-nuova-verifica.json
.\.venv\Scripts\python.exe -m src.evaluation.verification --es-url http://127.0.0.1:9220 --live-output results/validation/local/evaluation/m1-live-nuova-verifica.json
```

Scegliere nomi nuovi: i checkpoint non vengono sovrascritti. Se gli input
mancano, procurarsi il pacchetto del gruppo. Il ripristino è un task specifico:
richiede Docker Desktop, spazio per ZIP/estrazione/indici, ZIP64 e NTFS per
pacchetti grandi. Se il pacchetto locale include `scripts/transfer/`, il comando è:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\transfer\Ripristina-Mentor.ps1
```

Questi script sono locali, non inclusi nel checkout Git. Verificare che siano
disponibili prima dell'uso. Il ripristino dei quattro indici può assegnare nuovi
UUID e aggiorna i riferimenti locali solo dopo i controlli di mapping,
provenienza e conteggi; conserva vettori e cluster del pacchetto. Non eseguirlo
come parte di un semplice controllo M1. I dettagli sono nello storico del
[trasferimento](archive/TRASFERIMENTO_MENTOR.md).

## M2 · studiare cluster e sottocluster

Lo studio su campione riusa gli embedding e non attiva mappe:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_clustering_study.py -q --tb=short
.\.venv\Scripts\python.exe -m analysis.clustering_study --output data/processed/clusters/mentor-full-02/experiments/m2-nuovo-campione
```

Usare una directory nuova. Il comando è limitato al campione da 8.192 tabelle;
non esegue M2b. I risultati M2a restano nello storico e negli
aggregati originali; nessun esito sul campione autorizza un'attivazione full.

Per M2b il piano è congelato in `config/clustering_study_full.json`: due thread,
8 GiB RSS, due ore, 2 GiB output; servono almeno 10 GiB di RAM disponibile e
3 GiB di disco libero. Il comando controlla le risorse prima di leggere i dati
e sorveglia il processo di lavoro ogni 0,2 secondi. I limiti possono essere
superati brevemente fra due osservazioni. Non chiudere applicazioni dell'utente.

```powershell
.\.venv\Scripts\python.exe -m analysis.clustering_full_study --output data/processed/clusters/mentor-full-02/experiments/m2b-nuovo-full --preflight-output results/validation/local/evaluation/m2b-nuovo-preflight.json
```

Usare percorsi nuovi e creare prima la directory dei checkpoint come in M1.
Un preflight bloccato non crea la generazione. Se il worker parte, richiedere
sia `report.json` completo sia il checkpoint `*-monitor.json` con stato `passed`;
`RUN_INVALID.json` segnala una generazione non valida. Nessuna mappa viene attivata.
Il preflight del 19 dicembre è [conservato](../results/validation/evaluation-m2b-preflight-20261219.json):
M2 resta aperta finché lo studio full non termina entro i vincoli.

## M3–M11 · proseguire una milestone alla volta

La roadmap stabilisce dipendenze, criteri di completamento e prossimo passo.
EVALUATION_DESIGN governa query manuali, pool, pilot, audit e metriche. Per ora
non sono disponibili comandi operativi per tutte le milestone future: non
scambiare script e campagne storiche per il nuovo flusso.

Quando il task richiede di consultare il corpus nell'Explorer, avviare la task
VS Code **Mentor · Avvia progetto e apri Explorer**. Porte del progetto:
Elasticsearch 9220, API 8511, Explorer <http://127.0.0.1:8503>.
La chiave API serve soltanto ai task che chiamano modelli; conservarla nel `.env`
locale ignorato, mai in Git o nei report.

## Checkpoint di ogni milestone

Preservare il lavoro locale. Verificare prima le fixture pertinenti, poi i dati
previsti dal task; distinguere prove offline, live e giudizi umani. Aggiornare
la roadmap con evidenze, limiti e prossimo passo nello stesso commit, includere
solo i file pertinenti e pushare `analisi-dataset`. Pull, merge, rigenerazioni e
attivazioni richiedono il perimetro concordato. Fermarsi al riepilogo dello step.
