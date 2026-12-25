# Codice per funzionalità

| Package | Contenuto |
|---|---|
| `data` | Reader JSONL, normalizzazione, estrazione colonne e pipeline M2 |
| `index` | Caricamento Elasticsearch, scope, posting paginate e verifica identità dell'indice |
| `search` | Contratti, MergeList e Brute Force V1 |
| `tables` | Schema, builder/audit delle tabelle complete e catalogo |
| `query` | Selezioni grafiche, frequenze, motore V2 e servizio applicativo |
| `join` | Left join, anteprima ed export |

L'Explorer web è `demo/web.py`, con asset in `demo/web_assets/` e API in `src/lexical/api.py`. La UI delle annotazioni è `demo/human_review.py`, con asset in `demo/human_assets/`. Entrambe usano Starlette e Uvicorn. I controlli dell'indice sono in `src/index/identity.py`; gli algoritmi in `search` e `query` restano riferimenti scientifici e non avvii alternativi dell'interfaccia.

`layout.py` risolve i nomi logici storici dei fingerprint nei nuovi percorsi. I manifest scientifici non sono riscritti. Non esistono copie o wrapper dei vecchi moduli piatti: import e comandi correnti sono aggiornati. Il commit `7f9e230` conserva la struttura precedente.

Partire dalla [guida breve](../docs/README.md), poi leggere soltanto il package su cui si lavora. Nessun package avvia elaborazioni o servizi all'importazione.
