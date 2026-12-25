# Valutazioni umane · pilot e finale

L'archivio ha soltanto due cartelle, senza ulteriori sottocartelle:

- `pilot/valutazioni.json` (anche CSV): 50 coppie del pilot ripetuto a due rubriche.
- `finale/valutazioni.json` (anche CSV): 690 coppie test, 420 audit e 270 top-10.

Ogni riga affianca `joinability_label` e `semantic_label`, entrambe binarie.
Le 690 coppie finali hanno 1.380 etichette; tutte le 481 coppie dell'unione
top-10 sono censite. `campaign` distingue audit e completamento top-10 senza
separarli in cartelle. ID delle colonne e della query, annotatore, ricevuta,
timestamp e ultima revisione conservano la provenienza del voto finale.

In ciascuna cartella `storico.json` conserva le tabelle e gli schemi originali
dei database pertinenti, incluse tutte le revisioni: tre snapshot nel pilot
e sei nel finale. Il pilot comprende anche i 50 giudizi di sviluppo iniziali,
che avevano soltanto la joinabilità e non vengono completati artificialmente
con etichette semantiche di un'altra sessione. Gli snapshot, le copie di
consegna e le versioni prima delle correzioni non sono ulteriori coppie test.

L'export Forest, il report d'importazione, gli input umani M5 e le attestazioni
di preparazione sono conservati byte per byte nelle due cartelle. Le ultime
descrivono la preparazione, non lo stato finale. `finale/assegnazioni.json`
conserva tutte le righe dei manifest audit e top-10, schema Arrow e hash.
`manifest.json` registra hash, conteggi, fonti e destinazione di ogni snapshot.
I percorsi locali nei metadati sono informazioni di provenienza; i database
operativi e il corpus restano locali. Le proiezioni finali non sono nuovi voti.

Il codice applicativo coincide con l'ultimo checkpoint `analisi-dataset`
(`4e97c50`). Il consolidamento dei branch non aveva modificato quel codice;
Streamlit era già presente in quel checkpoint.

Per riprodurre da fonti locali originali in una directory nuova:

```powershell
.\.venv\Scripts\python.exe scripts/evaluation/export_human_archive.py --output results/validation/human-evaluations-nuovo
```

Transazioni di sola lettura e controlli d'integrità preservano le fonti.
Output esistenti e fonti modificate durante la lettura sono rifiutati.
Nessun nuovo Parquet, database SQLite, chiave API o risposta LLM è pubblicato.
Nessuna nuova annotazione, variazione del metodo o verifica live Elasticsearch.
