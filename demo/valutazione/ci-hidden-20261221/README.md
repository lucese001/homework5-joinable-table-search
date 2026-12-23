# Slide nascosta: intervalli del disegno umano

## Revisione matematica richiesta dal gruppo

La stessa slide nascosta ora presenta sei passi generali: Y_i binaria e
indicatore di inclusione, HT con attesa condizionata, PPI, ipergeometrica,
disuguaglianza di Bonferroni e propagazione alla Recall con numeratore
censito. Formule rese come immagine da sorgenti LaTeX con KaTeX, narrativa
nativa. Sorgenti in `formulas.tex` e `formulas.html`, generazione riproducibile
con `render_katex.py`, immagine `formulas-katex.png`. Il renderer Mathtext
iniziale è conservato come preparazione; l'asset consegnato usa KaTeX.

Y_i ~ Bernoulli(p_i) è un modello binario facoltativo per l'etichetta,
senza ipotesi iid. La validità del disegno viene formulata condizionando ai
voti realizzati: la casualità di HT e degli IC è quella dell'inclusione I_i.
Questa esposizione non cambia il metodo sperimentale o i suoi risultati.
I significati di C, S, f_i e dei parametri ipergeometrici sono nelle note,
insieme alla cautela Luna e all'esempio numerico già spiegato.

`raw-math-final.json` conserva il risultato finale; `math-checked.png` il
rendering ispezionato. Stato nascosto e proporzioni dell'immagine verificati.
Le note spiegano anche perché690 coppie su20 query non eliminano gli errori
LLM o l'incertezza della coda:481 coppie censite nella testa,209 su7519 in
coda. Nessuna nuova annotazione, chiamata LLM o stima sperimentale.

## Prima versione numerica

Presentazione Google Slides `1RQLIFHAOmZOsV5YT2WL00F_MW1aE7tlsnL4Nt6t7bh8`.
Nuova slide `eval_ci_exact_walkthrough`, duplicata dall'approfondimento
gaussiano `eval_a01` e collocata subito dopo. `isSkipped=true` verificato.
Le slide preesistenti sono state conservate identiche alla revisione letta
immediatamente prima della mutazione.

Quattro passaggi con numeri già congelati della joinabilità: conteggi umani,
due IC ipergeometrici al 97,5% con Bonferroni, totale [1687,2811],
propagazione alla Recall lessicale@10 [5,41%,9,01%] con punto6,95%.
Fonte numerica: `results/validation/evaluation-after-top10-census-20261221/metrics.json`.
La garanzia riguarda il campionamento originale entro rubrica, non i voti
umani o le query future. Nessun nuovo calcolo statistico, giudizio o test.

`speaker-notes.txt` contiene la spiegazione estesa salvata nelle note,
inclusi HT/PPI, rapporti e proiezioni, Luna/few-shot, propagazione dei pesi,
Precision e NDCG@10, interpretazione frequentista e limiti del pool.
`requests.json` conserva le richieste di creazione; `raw-after.json` il
readback verificato; `final.png` il rendering ispezionato senza difetti.
Il controllo strutturale non ha rilevato problemi. Ultima chiarificazione
testuale: K3/K4 indicano i totali positivi degli strati e la frase sull'ideale
NDCG è esplicitamente riferita a k=10.
## Revisione richiesta: indipendenza e somma

La slide nascosta `eval_ci_exact_walkthrough` ora sostituisce Bonferroni con
l'indipendenza delle estrazioni G3/G4, condizionatamente alle etichette fissate:
copertura congiunta almeno `0.975^2 = 0.950625`. Mostra poi esplicitamente
`[L_R,U_R] = R_testa + [L3+L4,U3+U4]` e la propagazione alla Recall.
Le altre formule sono preservate. Gli IC marginali al 97,5% e tutti i risultati
numerici rimangono quelli congelati; nessun ricalcolo statistico.
Le note distinguono questa indipendenza dal caso degli FP/FN Luna nello stesso
strato Terra. `formulas-independence.tex` conserva il LaTeX,
`formulas-independence.png` l'asset, `independence-slide.json` il readback e
`independence-checked.png` il rendering ispezionato. Solo questa slide cambia
rispetto alla revisione letta prima della scrittura; stato nascosto confermato.

