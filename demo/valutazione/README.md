# Matematica e valutazione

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
