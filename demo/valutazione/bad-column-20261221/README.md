# Colonna completa nella copia della slide3

## Revisione corrente: tabella nativa bilanciata

Su richiesta successiva l'immagine è sostituita da una tabella nativa
modificabile di6righe×6colonne, intestazioni comprese. Contiene5proprietà
e5elementi (La, Ce, Pr, Nd, Pm); la prima colonna conserva l'intestazione
originale Chemical element, evidenziando la struttura trasposta.
L'estratto è dichiarato esplicitamente: la richiesta di bilanciamento
sostituisce la precedente esposizione integrale delle11righe.
Tutte le36celle sono verificate contro i dati originali, coordinate in
`native-table-source.json`. Titolo generale, statistiche e oggetti fuori
dall'esempio invariati. Posizione4 confermata. Rendering `native-final.png`
ispezionato senza tagli o sovrapposizioni; ricevuta `raw-native-final.json`,
richieste `native-requests.json`. Immagine rimossa dalla slide.

## Versione precedente con immagine completa

Su richiesta del gruppo è stata aggiunta dopo la slide3 una copia della
stessa slide (`dset02_malformed_column`, posizione4, visibile).
Layout, titolo, sottotitolo, statistiche e oggetti fuori dal riquadro
dell'esempio sono conservati identici. Il vecchio riquadro, composto da
titolo, tabella e didascalia dell'esempio, è sostituito dall'immagine
`column-full.png`. La slide3 e l'approfondimento originale `eval_a06`
sono conservati; le modifiche concorrenti alle altre slide sono preservate.

Fonte originale: `data/processed/lexical/mentor-full-02/cells.parquet`,
tabella `5a708ac2c868a712fd72ac14`, colonna0 `Chemical element` di Lanthanide.
`read_column.py` legge le celle originali e conserva tutte le coordinate
in `original-cells.json`. `render_column.py` mostra l'intestazione e tutte
le11 righe dati della colonna, senza tagliare il testo, eliminare duplicati
o correggere simboli/unità. La e Ce (colonne1 e2) spiegano il contesto della
tabella: gli elementi sono sulle colonne, le proprietà sulle righe.
Le altre13 colonne non sono mostrate; la completezza riguarda la colonna
candidata, non tutta la tabella di16 colonne. Bordo arancione e sfondo
distinguono la colonna in esame.

Verificati posizione4, visibilità, elementi fuori dall'esempio identici
alla slide3, immagine senza deformazioni e rendering `final.png` leggibile
con tutte le11 righe. `raw-before.json`, `raw-after.json` e `requests.json`
conservano le ricevute. Nessun giudizio, dato originale o statistica modificato.
