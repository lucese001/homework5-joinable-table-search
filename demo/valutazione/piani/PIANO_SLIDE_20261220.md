# HW5 — piano della presentazione da rivedere

Bozza concordata il 20 dicembre 2026. Destinazione: docente tecnico,
7–10 minuti per otto slide nuove, oltre alle cinque di analisi del dataset.
Questo file conserva il planning: non attesta modifiche a Google Slides,
nuovi esperimenti o risultati della valutazione.

## Slide esistenti

### Slide 1: altre proposte dalle figure

Ridurre le due pie del 25%, conservando le proporzioni, e aggiungere uno
o due richiami brevi. Non selezionare automaticamente il contenuto.

| Candidato | Testo | Note |
|---|---|---|
| Cardinalità, consigliato | Una colonna contiene tipicamente solo **6 valori distinti** | Mediana 6; 95° percentile 32. Collega le dimensioni all'informazione disponibile per cercare join. |
| Unicità | Il **55,94%** delle colonne non vuote ha valori tutti distinti | Unicità osservata, senza certificare una chiave semanticamente valida. |
| Scarsa variabilità | **127.927 colonne** contengono un solo valore distinto | Il 5,43% delle colonne non vuote; non implica che tutte le righe siano valorizzate. |

Le prime due possono diventare due piccoli riquadri sotto le distribuzioni.
Fonti: `results/figures/overview/G04_cardinality.png`,
`results/figures/overview/G05_uniqueness.png` e aggregati full verificati
in `results/analysis/analisi-full-02-20261211-r03/full_aggregates.json`.

### Slide 5: modifica richiesta

- Eliminare il riquadro Header e la relativa freccia; riequilibrare gli altri tre rami.
- Sostituire nelle note il passaggio che escludeva quantità sui link con:
  «5,97 milioni di link nelle celle puntano ad articoli presenti nel corpus.
  Il conteggio riguarda occorrenze di link, non archi distinti del grafo.»
- Conservare le altre note. La rimozione è editoriale: gli header rimangono
  nell'implementazione e nell'ablation.

## Otto nuove slide: sequenza consigliata

| N. | Titolo / domanda | Impostazione |
|---|---|---|
| 1 | Joinabilità e rilevanza semantica sono due obiettivi distinti | Schema a due dimensioni con esempi brevi; tre motori; richiamo a Precision, pooled Recall, F1 e NDCG. |
| 2 | Come costruiamo il benchmark | 20 query manuali → 400 candidate/query → 8.000 coppie → giudizi automatici → audit di 420 coppie. Matrice dei quattro strati. |
| 3 | Dai giudizi automatici alle stime con incertezza | Una formula intuitiva: stima automatica + correzione umana pesata. Quattro gruppi → intervalli ipergeometrici → copertura simultanea. |
| 4 | Quale motore trova colonne utilizzabili per un join? | Quattro pannelli a k=10 con stime e IC dei tre motori. k=5 nelle note. |
| 5 | Quale motore trova colonne semanticamente pertinenti? | Stessa struttura, ordine e scale; rubrica tematica separata. |
| 6 | Quanto contribuiscono titolo e descrizione? | Ablation del ramo testuale; differenze appaiate di Precision@10 e NDCG@10 con intervalli. |
| 7 | Quando i due obiettivi divergono | Due casi reali del pool, dopo validazione: relazione tematica senza join e join significativo. Limiti del benchmark. |
| 8 | Costo della preparazione e della valutazione | Riassunti locali, giudizi automatici e lavoro umano; distinguere misure, stime e quantità da consolidare. |

Alternative alla slide 7:

- Affidabilità del giudice: pilot e discrepanze uomo–LLM. Il pilot 36/40 è
  sviluppo, non accuratezza finale indipendente.
- Qualità dei cluster: dimensioni, stabilità e copertura M2a, dichiarando
  lo scope campionario e senza attribuirgli efficacia retrieval sul full.
- Differenze tra query: heatmap descrittiva, senza nuove metriche di retrieval.

La sequenza consigliata mantiene l'ablation del contesto.

## Metodo statistico da presentare

- Distinguere costruzione del pool da campionamento umano. Le query sono
  manuali; le probabilità dell'audit pesano le stime.
- Joinabilità: HT/PPI e quattro intervalli di base previsti dal protocollo.
- Semantica: proposta di stime HT dalle etichette umane negli stessi strati;
  Luna resta un confronto automatico separato.
- Scelta concordata per il planning: **95% separato per rubrica**, non una
  garanzia congiunta al 95% sulle due rubriche. La formalizzazione per M8
  deve restare esplicita e coerente con i documenti del metodo.
- Formula completa, pesi, inversione ipergeometrica e Bonferroni nelle note.
  Inferenza condizionata alle query e ai pool congelati.
- Ablation: rimuovere titolo e descrizione solo dal ramo testuale, mantenendo
  embedding, pool, giudizi, altri boost e RRF=60. La conclusione riguarda quel ramo.

## Costi

Informazioni comunicate dal gruppo: 36 ore, due Xeon Gold da 32 core
fisici ciascuno, 256 GB RAM DDR5 installata, limite operativo 200 GB,
RTX 5000 Ada con 32 GB VRAM. Non attribuire 200 GB a un picco RSS misurato.

I 150 euro indicano un valore infrastrutturale stimato, non sola elettricità:
36 ore × circa 4,17 euro/ora. Questa tariffa non è confermata dai componenti.

Confronto consultato il 20 dicembre: UpCloud pubblica L40S, 20 core e 256 GB
RAM a 2,33 euro/ora: 83,88 euro per 36 ore di allocazione, prima di imposte
e costi aggiuntivi. Hardware e prestazioni differiscono; non è una replica
della macchina né una previsione del tempo dello stesso job nel cloud.
Fonte: https://upcloud.com/products/gpu-servers/.

Separare nella slide: tempo locale comunicato; risorse; circa 150 euro con
tariffa assunta; Terra circa 6,18 USD inclusi i pilot dai report di campagna;
Luna da consolidare; numero di coppie e tempo umano effettivo.
Non sommare valute, stime infrastrutturali e consumi API in un unico totale.

## Verifiche prima della presentazione

- Preparare schemi e spazi dei grafici senza risultati simulati.
- Inserire metriche soltanto dopo validazione di audit e giudizi.
- Ogni numero deve avere fonte, scope e stato: osservato, stimato o incompleto.
- Mantenere colori e ordine dei motori, scale e stile delle due rubriche.
- Controllare rendering, frecce, accenti, leggibilità e note delle slide.
