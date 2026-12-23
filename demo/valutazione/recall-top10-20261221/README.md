# Recall top-10 e massimo nel pool

Modifica richiesta dal gruppo il 21 dicembre 2026 alla presentazione Google
Slides `1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8`.
Target: `eval_recall` e `eval_recall_ci`. Rimosse le barre @20, conservati
i punti e gli intervalli della Recall micro @10. Aggiunta sotto i motori
una barra grigia del massimo raggiungibile da un ranking ideale nel pool.
Scala comune 0–12,5%, stessa nei due pannelli e nelle due slide.

## Fonte e calcolo

Fonte congelata: `results/validation/evaluation-after-top10-census-20261221/metrics.json`.
Hash e valori senza arrotondamento in `maximum.json`.
Il target è `sum_q min(10, Rq) / P`, con `P=sum_q Rq`.
Le venti query sono tutte incluse, anche T07. Non è Recall sul corpus,
né Capped Recall macro. Il riferimento è identico per i tre motori.

Per il punto descrittivo si limita Rq stimato ai limiti umani disponibili
prima di applicare min(10, Rq). Per le query certificate con almeno dieci
positivi il contributo è già noto essere dieci. Questo evita di usare la
stima PPI raw negativa di T08 come numero di positivi recuperabili.
La limitazione è descrittiva e non garantita non distorta; il denominatore
resta lo stesso totale PPI della Recall micro già mostrata.

- Join: diciassette query certificate >=10, T18/T19 stimate >=10, T07 stimata
  a 3. Numeratore 193, denominatore 2186,343993325918: massimo 8,827522%.
- Semantica: tutte le venti query certificate >=10. Numeratore 200,
  denominatore 3774,067575083426: massimo 5,299322%.

Limiti conservativi del massimo:
`[sum_q min(10,L_Rq)/U_P, sum_q min(10,U_Rq)/L_P]`.
Sono conseguenze dello stesso evento simultaneo umano della valutazione,
senza nuovi IC di base o assunzioni di indipendenza. Join: [6,688011%,
11,855365%]; semantica: [4,168404%, 6,105006%]. Copertura almeno 95%
separata per rubrica, non congiunta tra rubriche. L'ampiezza non attesta
una differenza significativa rispetto ai motori.

## Verifiche e limiti

Richieste native salvate in `requests.json`; prima mutazione respinta
per revisione concorrente, senza applicare modifiche. Verificate entrambe
le slide target invariate, applicate le richieste alla revisione aggiornata.
Le modifiche concorrenti alle altre slide sono state preservate.
`raw-final.json` conserva il readback dopo il salvataggio.
Nessun @20 residuo nelle due slide. Controllo strutturale senza errori;
due avvisi su caratteri bullet già esistenti in altre slide.
Rendering `render-0.png` e `render-1.png` ispezionati: quattro barre per
pannello; nella seconda copia sono presenti anche gli IC del massimo.
Nessun nuovo giudizio, chiamata LLM o aggiornamento dei risultati originali.
