# HW5 - Piano della sezione valutazione, circa 10 minuti

Piano approvato e realizzato il 21 dicembre 2026, con ablation esclusa su
richiesta del gruppo. Sostituisce per questa sezione il piano del 20 dicembre,
che resta conservato. Consegna: nove slide principali, due varianti
consecutive visibili, sette approfondimenti e note per circa dieci minuti.
Nessuna nuova annotazione o ablation eseguita.
Il riferimento di impaginazione resta HW5 su Google Slides.

## Stato dei dati e regole editoriali

Ultima revisione richiesta: la scelta delle query è descritta soltanto da
categoria, hit lessicali e cardinalità. Tre copie consecutive con testo
identico a sinistra e immagine diversa a destra: Naroa Agirre/Notes,
Megacity/Continent, costellazioni/French. Sono mostrati rispettivamente
8, 5 e 8 valori distinti reali del registro congelato, senza integrazioni.
La sezione corrente contiene 13 slide visibili e sette nascoste.

Aggiornamento dopo la consegna: rimossi tutti i bottoni su richiesta del
gruppo. Le due varianti sono slide consecutive visibili, raggiunte con il
normale avanzamento: 11 slide visibili per nove argomenti, sette nascoste.
I richiami ai pulsanti nelle descrizioni della bozza sotto sono superati
da questa decisione; il contenuto e il tempo degli argomenti non cambiano.

- 20 query manuali, 400 candidate per query, pool congelato di 8.000 coppie.
- Audit originale: 420 coppie. Completamento top-10: 270 nuove coppie.
  Totale 690 coppie con due etichette; unione top-10 censita: 481 coppie.
- Top-20 ancora incomplete: unione 946 coppie, 488 valutate, 458 mancanti.
  Il completamento delle top-20 è una possibilità discussa, non autorizzato
  né eseguito dalla sola richiesta di pianificare le slide.
- Metriche correnti: results/validation/evaluation-after-top10-census-20261221/metrics.csv.
- Mostrare ogni intervallo non degenere, anche a k=10. Il pulsante svela
  gli intervalli; la versione completa va mostrata prima di interpretare i dati.
- Le candidate non giudicate nell'ablation non diventano negativi: sono
  escluse dal confronto, con copertura esplicita e senza confrontare
  selezioni diverse come se fossero una misura completa comparabile.
- Terra giudica la joinabilità; Luna la rilevanza semantica. Usare il termine
  collettivo «giudice LLM» se non si vuole appesantire la slide con i nomi.
- Fonti degli esempi e ID stabili: docs/DEMO_QUERIES.md. Numeri della chat
  riferiti alla coda supplementare di Luca: n corrisponde a ordinal n,
  assegnazione personale n+1/270, verificata sui contenuti.

## Sequenza visibile - 600 secondi complessivi

### 1. Che cosa significa trovare una buona colonna? - 35 s

**Messaggio:** joinabilità e rilevanza semantica misurano due proprietà diverse.

Visuale: due colonne affiancate, con sorgente e candidata leggibili.
Esempio Luca 137: senatori USA / fiori statali, entrambe con chiave State.
Mostrare tre stati comuni; poi rivelare i voti umani: joinabilità 1,
rilevanza semantica 0. Un join fattibile non implica pertinenza al tema.
Microesempio positivo: Luca 120, antibiotici / chinoloni, voti 1/1.

Nota orale: stessa coppia e stesso motore possono riuscire su una dimensione
e fallire sull'altra; manterremo separate le due valutazioni.

### 2. Query scelte per mettere il sistema alla prova - 65 s

**Messaggio:** varietà e difficoltà sono intenzionali, non un campione casuale
delle richieste degli utenti.

Prima versione: 7 query semantiche, 7 lessicali, 6 miste. Non assegnare ID
ai tre gruppi finché la classificazione manuale completa non è disponibile.
Richiami: cardinalità 4-868 valori distinti; circa 14-17 mila hit;
pool di almeno 400 candidate per query, costruito combinando le fonti.
Le hit non sono il numero di positivi secondo gli umani.
Verificare il perimetro del conteggio 4-868 prima di confrontarlo con
la cardinalità normalizzata del benchmark, che può avere un'altra definizione.

Pulsante «Altro esempio»: navigazione fra due slide duplicate, stesso layout
e stesso tempo totale, senza presentarle come due argomenti distinti.

- Versione A: query numerica, con valori e unità dal caso effettivo;
  continenti delle megacittà, pochi termini molto comuni e ambigui.
- Versione B: costellazioni in francese. Luca 145: colonna French contro
  Cosmic Call / Constellation in inglese. Rank lessicale 59, semantico 8,
  ibrido 22. Mostrare valori autentici delle due colonne, senza inventare
  coppie di traduzione che non compaiono nelle tabelle.
- Luca 154 come alternativa: Messier objects in inglese; chiarire che qui
  vince il lessicale, rank 8, mentre il semantico è a 404.

### 3. Come abbiamo costruito la misura - 40 s

**Messaggio:** stessa base di confronto per tutti i motori e annotazioni
deduplicate per query e candidata.

Flusso: 20 query → 400 candidate/query → 8.000 coppie → giudizi LLM → audit
umano originale 420 → completamento mirato 270 → 690 coppie umane.
Riquadro: unione top-10 = 481 coppie, tutte giudicate; coda auditata = 209.
Non rappresentare le 270 nuove come estrazioni casuali aggiuntive nella coda.

Riprendere le tre divisioni: natura lessicale/semantica/mista, cardinalità,
volume dei risultati. Le differenze nel numero di positivi umani possono
comparire solo con valori effettivamente verificati, separati dalle hit.

### 4. Prediction Powered Inference - 75 s

**Domanda:** possiamo accelerare la costruzione di una ground truth usando LLM?

A sinistra: riferimento breve a Yu et al., When LLM Judges Inflate Scores:
Exploring Overrating in Relevance Assessment, https://arxiv.org/abs/2602.17170.
Il paper supporta il rischio di sovrastima, non una legge universale sui modelli.

Al centro: tabella osservata sulle 690 coppie umane, senza estrapolarla al pool.

| Rubrica | FP | FPR | FN | FNR |
|---|---:|---:|---:|---:|
| Joinabilità, Terra | 92 | 30,46% | 30 | 7,73% |
| Rilevanza semantica, Luna | 72 | 37,31% | 48 | 9,66% |

Sotto: FPR = FP / negativi umani; FNR = FN / positivi umani.
Conteggi positivi osservati: Terra 450 contro 388 umani; Luna 521 contro 497.
Non usare 450/690 come accuratezza o FPR. Le 690 coppie non sono un SRS del pool.

A destra: un vero falso positivo selezionato dal confronto LLM-umano.
Luca 137 e 138 sono candidati narrativi, ma diventano esempi di errore LLM
solo dopo verifica della predizione nella rubrica pertinente: il solo voto
umano non basta per chiamarli falsi positivi.

Chiusura: stima automatica + correzione umana pesata. Intervalli ampi
dipendono da numerosità, disegno e variabilità dei residui, non soltanto
dal divario medio uomo-LLM; raccogliere giudizi umani fornisce la correzione.

### 5. Risultati: prima NDCG@10 - 80 s

**Messaggio:** distinguere qualità del ranking per il join e per la pertinenza.

Due pannelli, ordine fisso lessicale / semantico / ibrido, colori costanti.

| Rubrica | Lessicale | Semantico | Ibrido |
|---|---:|---:|---:|
| NDCG@10 joinabilità | 76,26% | 74,79% | 66,11% |
| NDCG@10 semantica | 85,17% | 89,67% | 78,04% |

Mostrare gli IC non nulli della joinabilità: [76,26;76,94], [74,17;76,48],
[65,69;67,14]%. La semantica è esatta sul benchmark rispetto ai voti umani.
Non chiamare significativo un confronto soltanto perché gli IC marginali
sono separati. Esempio a supporto: antibiotici, Luca 120; utile per tutti
ma rank 2/4/12, con l'ibrido che lo perde dalla propria top-10.

### 6. Quello che nascondono le metriche - 90 s

**Messaggio:** un numero preciso sulla testa e una stima incerta sulla coda
non raccontano lo stesso tipo di evidenza.

Prima vista: Precision@10 e NDCG@20 con punti dei tre motori, due rubriche.
Pulsante «Mostra gli intervalli»: seconda slide duplicata identica con IC
visibili. Mantenerne il tempo nel medesimo blocco di 90 secondi.
Precision@10 senza barre perché censita: joinabilità 80,00 / 74,74 / 67,89%;
semantica 83,50 / 89,00 / 76,50%. Nota: T07 esclusa solo dalla Precision
di joinabilità, su 19 query; gli altri confronti mantengono le 20.

NDCG@20, con IC correnti sempre disponibili al pulsante:

| Rubrica | Lessicale | Semantico | Ibrido |
|---|---|---|---|
| Joinabilità | 75,37 [50,87;92,61] | 70,14 [50,48;91,44] | 65,39 [51,23;80,18] |
| Semantica | 79,33 [56,81;92,10] | 88,72 [61,31;95,51] | 76,49 [62,91;86,12] |

A lato, tabella Recall@10 osservata/stimata contro riferimento ideale 100%
nel pool, esplicitamente teorico, non un motore realizzato.

| Rubrica | Lessicale | Semantico | Ibrido |
|---|---|---|---|
| Joinabilità | 6,95 [5,41;9,01] | 6,54 [5,09;8,48] | 5,95 [4,62;7,71] |
| Semantica | 4,42 [3,48;5,10] | 4,72 [3,71;5,43] | 4,05 [3,19;4,67] |

Tutti i valori di queste due tabelle sono percentuali. Specificare pooled
Recall, non recall sul corpus. Gli IC attuali restano quelli validati:
non sostituirli con barre gaussiane nulle da residui rari.
Precision@20, Recall@20 e F1@10/20 complete nell'appendice A2.

### 7. Che cosa ci saremmo persi fermandoci alla top 10? - 75 s

**Messaggio:** mostrare positivi veri che una top-10 non racconta.

Due esempi a confronto:

1. Luca 145, costellazioni francesi / Cosmic Call: positivo 1/1;
   semantico 8, ibrido 22, lessicale 59. Le top-10 di due motori lo perdono,
   ma il caso è comunque nella top-10 del terzo: dichiararlo.
2. Esempio originale dell'audit fuori da tutte le top-10: T13,
   Stargate (device) / Constellation, candidata
   mentor:5a709152c868a712fd732457:2. Voti umani 1/1; lessicale 13,
   semantico 306, ibrido assente dal run. Verificare leggibilità del
   contesto narrativo prima di scegliere questo caso come principale.

Pulsante alternativo: Luca 120, chinoloni, perso dall'ibrido che lo ha a 12.
Indicare sempre motore e rank: «fuori dalla top-10 di un motore» è diverso
da «fuori dall'unione delle top-10».

### 8. Perché abbiamo campionato in profondità - 65 s

**Messaggio:** la profondità rende misurabili omissioni, denominatore della
Recall e comportamento dei giudici fuori dai primi risultati.

Visuale: una colonna da 400 candidate, testa evidenziata e campioni nella
coda; a fianco lo scenario alternativo «più query, solo top-10».
Quest'ultimo descriverebbe meglio la testa su più query ma non fornirebbe
etichette fuori dalla testa per stimare quanti positivi si stanno perdendo.

Tre risposte rese possibili dal disegno: esistono positivi oltre i primi 10?
Quanti positivi stimiamo nel pool? Gli errori del giudice cambiano con la
profondità? L'ultima è un'analisi da eseguire, non una conclusione già misurata.
Riprendere il caso umano fuori da tutte le top-10 della slide 7.

Limite esplicito: profondità entro il pool congelato di 400, non censimento
del corpus. Le query manuali limitano la generalizzabilità; non sono
un campione casuale delle future richieste.

### 9. Cosa abbiamo imparato - 30 s

Tre righe: il motore più utile dipende dall'obiettivo; la testa interamente
giudicata dà misure solide; guardare oltre la testa rivela omissioni e
permette di stimare il denominatore della Recall.
Chiusura con richiamo a due esempi, antibiotici e costellazioni, senza
presentare una graduatoria universale o una vittoria statistica non verificata.

## Slide nascoste

### A1. Come si ricavano gli intervalli: approssimazione gaussiana

Slide matematica richiesta dal gruppo, riferita alla normale e ai suoi
limiti; non descriverla come il metodo principale degli IC attuali.

1. Per ogni strato h, N_h coppie, n_h giudicate casualmente senza
   reinserimento, peso di audit N_h/n_h. La testa censita ha peso 1.
2. Per un totale pesato, definire e_i = w_i(y_i - yhat_i).
3. Stimatore PPI: T_hat = sum_i w_i*yhat_i +
   sum_h N_h * mean_sample_h(e_i).
4. Varianza stimata: V_hat = sum_h N_h^2 * (1-n_h/N_h) * s_h(e)^2/n_h.
   Serve almeno n_h >= 2 negli strati non censiti; per il censimento
   il contributo è esattamente nullo.
5. IC normale marginale: T_hat +/- 1,96*sqrt(V_hat).
   Per Precision, dividere punto e limiti per Q*k, rispettando le esclusioni.
6. Recall e NDCG non ereditano automaticamente lo stesso IC: sono rapporti
   o funzioni non lineari. Servono covarianze e condizioni per il metodo
   delta; saturazione dell'IDCG e conteggi piccoli richiedono cautela.

Riquadro limiti: query/pool fissi; casualità soltanto nell'audit; campioni
abbastanza informativi, non sola numerosità complessiva; residui rari;
varianza osservata zero non dimostra certezza; marginale 95% non significa
copertura simultanea 95% di tutte le barre. Le etichette umane sono il
riferimento, non si misura qui l'accordo fra annotatori.
Gli IC validati correnti sono quelli esatti del disegno: la normale resta
una sensibilità dove appropriata. Non usare l'approssimazione per ottenere
artificialmente barre più piccole. Evitare Bonferroni in questa derivazione.

### A2. Tutte le metriche, entrambe le profondità

Tabelle complete NDCG, Precision, Recall e F1 a k=10/20 dal CSV corrente;
mostrare ogni intervallo non nullo e dichiarare esclusioni e denominatori.
Nessuna incertezza fra query inferita dalle venti scelte manualmente.

### A3. Errori LLM nella testa censita

481 coppie: joinabilità FP55/TN101, FN23/TP302, FPR35,26%, FNR7,08%;
semantica FP43/TN51, FN28/TP359, FPR45,74%, FNR7,24%.
Non confondere questi tassi con quelli sulle 690 coppie o con stime sul pool.

### A4. Esempi di riserva

- Luca 138: lantanidi, colonna estratta con proprietà al posto dei nomi;
  voti 0/1, semantico16, ibrido3, overlap0. Mostrare la tabella completa
  per spiegare la formattazione, non soltanto una lista di valori isolati.
- Luca 154: costellazioni inglesi di Messier, lessicale8, semantico404.
- Luca 191: astronomi / creatori delle mappe stellari, lessicale5,
  overlap7, voti1/1. Nessuna prova di recupero semantico senza overlap.
- Luca 243: astronomi / persone eponime delle leggi scientifiche,
  lessicale3, overlap10, voti1/1. Stessa cautela del caso precedente.
- Caso IATA/ICAO già registrato nel documento demo: utile per discutere
  namespace e significato, distinto dalla presenza di righe abbinabili.

## Consegna e tempi effettivi

Ablation rimossa per decisione del gruppo. Nel deck gli approfondimenti
sono separati in sette slide: matematica, metriche @10, metriche @20,
conteggi FP/FN, antibiotici, formattazione, astronomi. I casi aggiuntivi
restano tutti nel registro demo anche quando non compaiono nel deck.

Tempi delle nove slide principali: 40, 75, 45, 85, 90, 90, 80, 65, 30
secondi, per 600 secondi complessivi; le due varianti interattive sono
incluse nel tempo dei rispettivi argomenti. La prima versione dei tempi
nei titoli sopra è conservata come traccia della proposta.

PowerPoint, PDF, copia integrata HW5 e verifiche sono elencati in
`demo/valutazione/README.md`. Nessuna nuova annotazione top-20 avviata.
