# Dataset originale (locale)

I dati Mentor sono stati scaricati manualmente il **4 dicembre 2026** come archivi `.tar.gz`, poi estratti con **WinRAR** e inseriti in questa cartella (procedura confermata dal gruppo). Presenza verificata il 5 dicembre 2026:

- `tables.json`: corpus Tables previsto per il progetto.
- `bicolumnsAll.json` e `bicolumnsTyped.json`: disponibili per l'eventuale estensione BiColumns (P2).

Inventario, dimensioni, risultati e limiti sono in [architettura storica](../../docs/archive/ARCHITECTURE.md). Non ripetere il download. I dati non erano inclusi nello ZIP di bootstrap.

`config/settings.yaml` indica `data/raw/tables.json`. La scansione M1 eseguita dall'utente e revisionata il 5 dicembre 2026 ha contato **550.271 righe fisiche** su **15.278.412.180 byte**; SHA-256: `7cab75eee7a298e18fd9c64cd6f8f041d0f7969cd2f7e23d94890a9328433800`. Il successivo run M2, revisionato il 6 dicembre, ha confermato lo stesso hash e accettato tutte le tabelle, senza esclusioni o ID duplicati. Manifest M1: `results/statistics/discovery-full.json`; conclusioni M2: [architettura storica](../../docs/archive/ARCHITECTURE.md). Conservare gli originali immutati e non versionarli.
