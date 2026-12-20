# M7 conclusa — audit umano a due etichette

Chiusura del 20 dicembre 2026, snapshot `mentor-full-02`, 20 query e pool
congelato di 8.000 coppie. Nessun calcolo di metriche o intervalli M8 in
questo checkpoint. [Attestazione aggregata](../../results/validation/evaluation-m7-completion-20261220.json).

## Raccolta e importazione

La coda principale conteneva 280 originali (Luca 140, Dragos 140) e tre
revisioni. L'export JSON di Forest contiene 140 originali, una revisione
e la proiezione dei valori finali, per entrambe le rubriche indipendenti:
`label` per la joinabilità e `semantic_label` per la rilevanza semantica.

Sessione attiva, manifest dell'audit, snapshot e tutte le assegnazioni
coincidono. L'export originale è archiviato fuori da Git nella cartella
locale `m7-audit-twenty-20261219/imports/forest-20261220/source/`.
La sottocartella `applied/` conserva copia byte per byte dell'export,
backup SQLite coerente verificato e report con la corrispondenza degli ID.

L'importatore `python -m src.evaluation.import_human` esegue per impostazione
predefinita soltanto verifiche. Con `--apply --output NUOVA_CARTELLA_LOCALE`
inserisce originali e revisioni in una sola transazione, conservando timestamp,
ricevute e valori delle due etichette. Gli ID delle revisioni vengono rimappati
per evitare collisioni fra i PC; `final_judgments` rimane una proiezione della
storia, non una seconda raccolta di voti. Una variazione concorrente o un
conflitto annulla l'intera scrittura. La ripetizione reale ha restituito
`already_imported`, zero nuovi originali e zero nuove revisioni.

## Verifiche e risultato

- 420 coppie uniche, 140 per Luca, Forest e Dragos: **840 etichette binarie**.
- Quattro revisioni complessive: Luca due, Dragos una, Forest una.
- Catene delle revisioni e valori finali ricostruiti indipendentemente.
- Tutte le **424 ricevute** di originali e revisioni ricalcolate sulle celle
  originali e sulla sessione attiva: nessun disallineamento.
- Originali, revisioni e timestamp di Luca e Dragos invariati; i dati Forest
  coincidono con l'export, salvo la rimappatura documentata degli ID.
- Backup verificato contro lo stato logico precedente, integrità SQLite
  e foreign key valide. Assegnazioni e probabilità invariate.
- **50 file congelati** di pool, ranking e predizioni Terra riconciliati
  con gli hash originali prima e dopo l'importazione.
- **407 test offline passati, 7 integrazioni deselezionate**, 187,87 secondi.
  Warning Starlette/httpx preesistente. Le nuove fixture coprono importazione,
  idempotenza, correzioni solo semantiche, catene e collisioni degli ID,
  conflitti, dati incompleti, hash alterati, budget e rollback tardivo.
- Lettura HTTP della UI reale: 140/140 per ciascuno dei tre annotatori,
  con sole richieste GET; nessun voto o correzione inviato dai controlli.
- Nessuna chiamata a modelli, nessun voto inventato e nessuna modifica al
  report semantico locale preesistente.

Il registro della coda comprende 157 atti pregressi + 420 originali + quattro
revisioni = **581 su 604**. La ripetizione separata del pilot a due dimensioni
aggiunge 50 invii già autorizzati: **631 su 654** complessivi, con 23 correzioni
ancora disponibili. L'importazione trasferisce atti esistenti, non li conta
una seconda volta e non modifica il freeze M5.

## Limiti e prossimo passo

M7 attesta raccolta, provenienza e consistenza dei giudizi, non l'efficacia
dei motori o l'infallibilità degli annotatori. I due target restano distinti;
Luna mantiene output da validare e consolidare separatamente. Le query sono
manuali e l'inferenza successiva resterà condizionata ai pool congelati.

Prossimo passo M8: verifiche statistiche su fixture e successivo calcolo delle
stime e degli intervalli secondo il metodo concordato. Nessun M8, M9 o nuovo
esperimento avviato in questa chiusura. Database, export e giudizi individuali
restano locali fuori da Git; si pubblicano solo codice, test e attestazioni
aggregate.
