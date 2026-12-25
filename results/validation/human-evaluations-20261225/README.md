# Archivio delle valutazioni umane · 25 dicembre 2026

Export autorizzato per l'integrazione dei branch in main. I database locali
non sono modificati. Nessun Parquet, indice, chiave API o risposta di modelli
è incluso. Non si tratta di nuove annotazioni né di un ricalcolo delle metriche.

`final_judgments.json` e `final_judgments.csv` contengono le proiezioni finali:
420 coppie audit e 270 top-10, disgiunte, per 690 coppie test e 1.380 etichette;
50 giudizi di sviluppo e 50 del pilot ripetuto restano campagne separate.
Il pilot ripete le coppie di sviluppo: non sommare queste righe come nuove
coppie test. I nomi degli annotatori sono gli identificativi della campagna.

`queues/` conserva nove snapshot JSON delle tabelle, degli schemi e delle
viste SQLite: originali, revisioni, ricevute, assegnazioni, timestamp e metadati
di provenienza. Include lo sviluppo prima delle rettifiche, l'audit prima del
riavvio a due rubriche, prima dell'import Forest e le copie di consegna.
Questi snapshot storici non sono ulteriori giudizi finali e non vanno sommati.
I percorsi locali nei metadati documentano la provenienza e non rendono il
corpus disponibile su un altro PC. Le proiezioni finali non sostituiscono gli
originali e non vanno importate come nuovi voti.

`originals/` conserva byte per byte l'export Forest, il report d'importazione,
gli input umani dei pilot e le attestazioni di preparazione. Queste ultime
descrivono la preparazione, non lo stato finale della raccolta.
`manifests/` conserva in JSON tutte le righe dei due manifest Parquet di
assegnazione, con schema Arrow e hash dei file sorgenti; i Parquet restano locali.
`manifest.json` registra hash SHA-256, conteggi e percorsi relativi delle fonti.
Gli hash dei database sorgenti sono accompagnati da quello del WAL, se presente.

Riproduzione dalla root della repository, con le fonti locali originali e una
cartella di output nuova:

```powershell
.\.venv\Scripts\python.exe scripts/evaluation/export_human_archive.py --output results/validation/human-evaluations-nuovo
```

L'export usa transazioni di sola lettura, verifica integrità e riferimenti,
rifiuta fonti modificate durante la lettura e output già esistenti. Browser,
fixture e store di evidenze del corpus sono esclusi. La disponibilità degli
indici Elasticsearch non è verificata da questo archivio.
