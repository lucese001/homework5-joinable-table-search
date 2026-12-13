# Dataset e valutazione — 13 dicembre 2026

[Apri il PowerPoint](dataset-evaluation.pptx) · [note del relatore](speaker-notes.md)
· [fatti numerici](facts.json) · [validazione](validation.json).

12 slide in italiano, testo modificabile e grafici esportabili in `charts/`.
Fonti e limiti sono indicati nelle note di ogni slide. Il corpus completo,
il sintetico controllato e il campione reale esplorativo sono distinti.

Le due chicche sono la concentrazione del costo logico delle posting e la
moltiplicazione delle righe nei join semanticamente rilevanti. L'audit
indipendente dei giudizi resta pendente. Nessuna recall del database reale.

Rigenerazione con una destinazione nuova:

```powershell
python -m pip install -r analysis/presentation-requirements.txt
python -m analysis.build_presentation --output results/presentations/nuova-presentazione
```
