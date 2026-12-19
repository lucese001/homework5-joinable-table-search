# Comandi operativi

| Percorso | Scopo |
|---|---|
| `check.ps1` | Unico controllo corrente: test offline + dipendenze; nessun servizio o rebuild |
| `Setup-Repo.ps1` | Setup Windows di Python 3.12 e dipendenze. Disponibile dalle [task VS Code](../docs/archive/OPERATIONS_20261219.md#task-vs-code-su-windows) |
| `data/Start-LexicalExplorer.ps1` | Build lessicale con avanzamento e indici verificati. `-BuildOnly` si ferma prima dell'attivazione. [Comando full](../docs/archive/OPERATIONS_20261219.md#generare-gli-artefatti-lessicali-full) |
| `data/run_m2_full.ps1` | Preparazione M2 storica, costosa: non rilanciare su artefatti validi |
| `index/run_m3_scope.ps1` | Indicizzazione esplicitamente autorizzata per uno scope |
| `evaluation/run_m5_preparation.ps1` | Preparazione esperimenti; richiede autorizzazione |
| `setup_codex.sh` | Ambiente offline Linux/Codex |

I vecchi `analysis/check_v2_2.ps1` e `check_v2_3.ps1` sono stati consolidati in `check.ps1`. I report storici mantengono il comando realmente eseguito. Le guide attive usano i nuovi percorsi.
