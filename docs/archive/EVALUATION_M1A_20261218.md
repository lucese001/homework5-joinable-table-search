# M1a · configurazione e inventario locale

Checkpoint del 18 dicembre 2026. **M1a conclusa; M1 resta in corso.**
[Roadmap](../ROADMAP.md) · [Report aggregato](../../results/validation/evaluation-m1a-20261218.json).

## Cosa è stato completato

La configurazione approvata è in [config/evaluation.json](../../config/evaluation.json):
Terra `gpt-6.1-terra`, reasoning `low`, pilot 0/10 few-shot entro 2 USD, query
manuali con ranking corti ammessi, top-500 e quote H1 disgiunte 75/20/5, UI locale
prima dei giudizi e ablation finale del contesto testuale. La configurazione è
un contratto per le prossime milestone: non avvia automaticamente questi flussi.

Il diagramma Mermaid e i documenti operativo/matematico riflettono le decisioni.
Lo screening distingue una lista esplicitamente vuota da un motore mancante,
controlla la profondità 500 e conserva la soglia 430 dopo deduplicazione.

La chiave è nel `.env` locale, ignorato e non tracciato. Nessuna chiamata OpenAI,
spesa, rigenerazione, modifica dei timestamp, ripristino o attivazione.

## Dati e verifiche

Sorgente: `mentor-full-02`, manifest snapshot
`c2ed2a4e222dca8813826d05ce9b3d2402146aef743cea6da93e6480397e66eb`.
Il controllo in sola lettura ha superato **49 verifiche di metadati**:

| Fonte | Evidenza locale |
|---|---|
| Catalogo | 550.271 tabelle; 2.469.387 colonne, di cui 2.355.380 non vuote |
| Lookup SQLite | Conteggi coerenti; nessuna colonna orfana; numero di colonne per tabella coerente |
| Parquet | Conteggi dei footer coerenti per catalogo, colonne, celle e frequenze |
| Indici lessicali | Manifest, nomi/UUID dichiarati e conteggi dichiarati coerenti con lo snapshot |
| Pubblicazione semantica | Hash correnti di profili e report corrispondenti; copertura e snapshot coerenti |
| Vettori dichiarati | 541.945 tabelle e 2.301.650 colonne; non equivale a riconciliazione dell'archivio |
| Copertura semantica | 825 tabelle pendenti e 7.501 escluse, totale 8.326 senza vettore di tabella |
| Grafo | Identità snapshot e 550.271 tabelle coerenti |
| Mappa KG | 1.364 gruppi, 548.165 membri e 2.106 tabelle isolate |
| Mappa Embedding | 24 gruppi e 541.945 membri |
| Gerarchia | Collegamento alla mappa padre e pubblicazione coerenti; 24 padri, 64 figli, 387.509 membri |

La mappa KG full conserva i membri nei payload e non materializza le anteprime
nella propria tabella `tables`: il suo conteggio zero è previsto dal formato.
La mappa Embedding contiene invece quelle anteprime. La fixture verifica entrambi
i casi; non è stata apportata alcuna correzione ai dati originali.

## Riproduzione

Dalla root, con Python 3.12 e dipendenze del progetto:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation_inventory.py tests/test_evaluation_screening.py -q --tb=short
.\.venv\Scripts\python.exe -m src.evaluation.inventory --output results/validation/local/evaluation/m1a-nuova-verifica.json
```

La directory di output deve esistere. Usare un nome nuovo: il comando rifiuta di
sovrascrivere un checkpoint. Non usa la chiave API e non richiede servizi attivi.
Gli output dettagliati locali sono ignorati; si versiona solo l'aggregato privo
di celle, giudizi e credenziali. Il report include hash della configurazione e
del sorgente, oltre al commit di base; lo stesso checkpoint introduce il codice
non ancora committato al momento dell'esecuzione.

Test mirati: **16 passati**, su sole fixture sintetiche indipendenti. Coprono
identità errata, report semantico alterato, padre della gerarchia errato, ID
orfani, assenza di scritture, mancata creazione di DB assenti, ranking corti,
motori mancanti, profondità e deduplicazione. La verifica su dati reali è stata
eseguita dopo il superamento delle fixture.

Suite offline completa: **287 passati, 7 deselezionati**, in 72,48 secondi;
un warning di deprecazione Starlette/httpx già presente. Comando:
`.venv/Scripts/python.exe -m pytest -m "not integration" --tb=short -q`.
Nessuna integrazione Elasticsearch è inclusa in questo esito.

## Limiti e prossimo step

Il controllo dichiara sempre `m1_complete=false`. Restano per **M1b**:

- Hash completi dei dati lessicali e dei database KG/cluster/gerarchia.
- Integrità SQLite e riconciliazione esaustiva delle appartenenze fra fonti.
- Archivio embedding: frammenti, schema, vettori, ID e checksum.
- UUID, mapping, disponibilità e conteggi live dei quattro indici Elasticsearch,
  con verifiche separate dagli esiti offline.

Conteggi nei manifest o nei footer non provano l'integrità di ogni cella o vettore.
Nessuna query è stata scelta, nessuna metrica di efficacia è stata misurata.
Il PPT iniziale rimane storico: sarà aggiornato dopo report e ablation, in M10.
