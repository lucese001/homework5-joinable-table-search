# Matematica e valutazione

## Versione corrente: Google Slides - 21 dicembre 2026

La presentazione corrente è la [copia Google Slides modificabile](https://docs.google.com/presentation/d/1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8/edit),
con 49 slide complessive. Quest'ultima revisione aggiorna soltanto il documento
online: gli export PowerPoint precedenti restano conservati.

Le tre slide query usano tabelle native con cinque valori: Naroa Agirre,
Megacity e Area codes. Riportano i positivi Join dei due motori; per Megacity
riportano invece positivi e NDCG semantici. Nessun conteggio di distinti.
La slide 20 mostra le provenienze effettive disgiunte delle 8.000 coppie:
1.395 dalla testa top 30, 4.956 dai motori ai rank 31–500, 1.322 da KG/cluster,
327 dal residuo. Precision e Recall hanno ciascuna la stessa composizione
della NDCG: pannelli Join/Semantica e barre abbinate @10/@20;
le copie successive aggiungono tutti gli intervalli non degeneri. Formule
classiche visibili: Precision = TP/(TP+FP), Recall = TP/(TP+FN).
L'ideale mostrato riguarda la Precision,
con gli stessi ambiti della baseline (Join Precision su 19 query).

La slide PPI contiene tre punti sul metodo, il riferimento bibliografico
compatto e la tabella FPR/FNR. La copia immediatamente successiva mostra
le colonne State di senatori e fiori statali: falso positivo semantico
verificato nel caso Luca 137, senza cambiare il giudizio sul join.

Controllate struttura, tabelle native, terminologia e rendering delle 49 pagine;
corretta la sovrapposizione fra valori query e tabella dei punteggi. Due avvisi
del checker riguardano frecce intenzionali negli esempi preesistenti; nessun
errore strutturale. Evidenze correnti in `produzione-20261221/raw-prppi-output.json`,
`verification-prppi.json` e `prppi-render/`. Il PDF locale è
solo un artefatto di verifica. Metriche congelate e giudizi umani invariati.

## Export precedenti - 21 dicembre 2026

[PowerPoint della sezione valutazione](valutazione-risultati-20261221.pptx):
9 argomenti principali su 13 slide consecutive e sette approfondimenti
nascosti, con note da relatore per circa dieci minuti. Nessun bottone:
gli esempi e la versione con intervalli compaiono nella slide
successiva con il normale avanzamento. Le slide query 17-19 della copia
integrata mantengono lo stesso testo (categoria, hit lessicali, cardinalità)
e cambiano soltanto l'immagine a destra: Naroa Agirre, Megacity e costellazioni
in francese, con 8, 5 e 8 valori distinti reali, mai più di otto.
[Anteprima PDF](valutazione-risultati-20261221.pdf).

[HW5 completo con la nuova sezione](HW5-con-valutazione-20261221.pptx):
45 slide, conservando le 25 del riferimento e inserendo la valutazione fra
ricerca e demo. La versione Google Slides modificabile è una copia:
<https://docs.google.com/presentation/d/1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8/edit>.

L'ablation è esclusa per decisione del gruppo. Metriche dal ricalcolo dopo
il censimento top-10: 690 coppie umane, tutte le 481 nell'unione della testa.
Gli IC non nulli sono conservati, anche a k=10; la copia successiva svela gli IC
di NDCG@20 e Recall. La slide matematica nascosta deriva l'approssimazione
normale e ne dichiara i limiti; i grafici mantengono gli IC validati correnti.

Artefatti di preparazione, rendering e controlli in `produzione-20261221/`.
`scripts/evaluation/build_results_slides.py` prepara le richieste native dai
risultati congelati; le mutazioni Google Slides usano il connettore.
Le immagini delle query sono riproducibili con
`produzione-20261221/render_query_columns.py`; valori e ID sono nel manifest
di `produzione-20261221/query-columns/`. Verificati rendering, integrità ZIP,
apertura con python-pptx, 20 note, sette slide nascoste e assenza di bottoni
e collegamenti interni. Le modifiche manuali alle altre slide sono conservate.
Non è stata eseguita una prova interattiva in PowerPoint desktop.

## Checkpoint storico - 18 dicembre 2026

[Apri il PowerPoint](valutazione.pptx): 11 slide modificabili, con note del relatore.
Preparato come ultimo artefatto del setup del 18 dicembre 2026, dopo disegno,
roadmap e controllo di screening. Presenta il lavoro matematico e il metodo;
gli esempi sono illustrativi. La nuova campagna non è stata eseguita.

Il deck conserva il disegno iniziale del setup, precedente alla scelta di Terra
e agli ultimi cambiamenti di campionamento. Il riferimento corrente è la
roadmap con `config/evaluation.json`. Aggiornare le slide dopo report e ablation
come previsto da M10; questo checkpoint M1a non rigenera la presentazione.

Per rigenerarlo dalla root, con `python-pptx` disponibile nell'ambiente:

```powershell
.\.venv\Scripts\python.exe scripts/evaluation/build_presentation.py
```

La dipendenza di presentazione è separata dai requisiti runtime dell'applicazione.
Contenuto e note sono nel sorgente Python. Dopo il report M9 aggiornare contenuto,
risultati e limiti e rigenerare il PPT come ultimo passo scientifico (M10).
Le fonti sono `docs/EVALUATION_DESIGN.md`, `docs/ROADMAP.md` e l'allegato matematico.

Verificati apertura con `python-pptx`, numero di slide, presenza delle note e
integrità ZIP. Non è stato eseguito un rendering visuale in PowerPoint/LibreOffice.
