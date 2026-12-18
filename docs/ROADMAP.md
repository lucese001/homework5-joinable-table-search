# Roadmap del progetto · valutazione Joinable Table Search

Aggiornata il 18 dicembre 2026. Sostituisce `01_protocollo_joinable_table_search_v2_1.md`.
I contratti conservati e aggiornati sono in [EVALUATION_DESIGN.md](EVALUATION_DESIGN.md);
formule e dimostrazioni in [02_allegato_matematico_v2_1.md](02_allegato_matematico_v2_1.md).
Le cifre di pianificazione non sono risultati sperimentali.

## Stato e regole di avanzamento

Branch di setup: `setup/roadmap-valutazione`. Nessun pull durante il setup.
Gli artefatti locali e le modifiche preesistenti restano separati dal lavoro di questa roadmap.
Sono stati trovati e considerati i **3** nuovi documenti confermati dal gruppo:
protocollo (sostituito), allegato matematico e `LEGGIMI-MENTOR.md`.

Per ogni milestone aggiornare questa tabella e il registro in fondo nello stesso commit
del lavoro: stato, valori misurati rispetto ai criteri, dati/snapshot, comando, evidenze,
limiti e prossimo passo. Usare `da fare`, `in corso`, `completato`, `bloccato`.
Completare una fase solo con evidenze verificabili. Non confrontare una nuova baseline
con quella storica senza dichiarare il cambio di metodo.

| ID | Obiettivo e dipendenze | Criteri misurabili di completamento | Evidenza prevista | Stato |
|---|---|---|---|---|
| M0 | Setup e disegno prima del codice | Branch dedicato; 3 documenti esaminati; roadmap, Mermaid e contratti coerenti; nessun pull | Questa roadmap, diagramma, diff Git; controllo screening e slide di metodo | completato |
| M1 | Verificare identità e copertura degli input | Tutte le fonti usate riconciliate con snapshot/manifest/indici; ID colonna e tabella risolvibili; difetti bloccanti = 0 | Manifest della campagna e inventario coperture | da fare |
| M2 | Cercare granularità ottimali di cluster e sottocluster, dopo M1 | Tutte le configurazioni della griglia confrontate con campione fisso, almeno 3 seed; report dimensioni e qualità per livello; scelta o rifiuto motivato per ogni padre | `analysis/` per studio, report sotto la generazione sperimentale | da fare |
| M3 | Scelta manuale delle query e screening, dopo M2 | 6 pilot + 20 test disgiunte; 2 test numeriche; ogni motore ≥10 risultati; unione fonti ≥430 ID validi distinti per query; tutte le proposte/scarti tracciati | Registro query, report screening | da fare |
| M4 | Allineare motori e costruire pool pilot | 3 motori definiti; esclusione intera tabella sorgente; lessicale ordinato uguale a Brute Force sulle fixture; 400 coppie/query; H0∩H1 vuoto; tutti i top-30 disponibili in H0 | Fixture, ranking e manifest pool | da fare |
| M5 | Pilot e congelamento, dopo M4 | 10 few-shot + 40 ulteriori atti umani; prompt/rubrica/evidenza/modello/versione/retry congelati; token, costo e capienza verificati; regole H1 congelate | Manifest firmato da hash e report pilot | da fare |
| M6 | Ranking e annotazioni di test, dopo M5 | 20 pool ×400 =8000 coppie; predizioni binarie complete al 100%; duplicati =0; ranking immutati; originali conservati | Runs, pool e giudizi LLM con checkpoint | da fare |
| M7 | Audit umano cieco, dopo M6 | 4 gruppi esaustivi/disgiunti; ogni gruppo non vuoto campionato o censito; quote congelate prima dei giudizi; massimo 500 atti umani totali incluso sviluppo e seconde letture | Manifest audit, probabilità di inclusione, giudizi originali/finali | da fare |
| M8 | Stime e verifica matematica | Censimento coincide con vero valore; casi zero/tutti successi; limiti pesati verificati per enumerazione sintetica; al massimo 4 IC di base; 3 motori ×4 metriche a k=5,10 | Test statistici e `metrics.json`, stime raw e IC simultanei | da fare |
| M9 | Report della campagna, dopo M8 | Confronti appaiati, pooled recall dichiarata; risultati per categorie descrittivi; 2 casi numerici discussi anche se non falliscono; costi/deficit/IC ampi riportati | Report con manifest e limiti | da fare |
| M10 | PPT finale, ultimo passo dopo M9 | Slide su matematica, valutazione ed evidenze effettive; numeri rintracciabili; nessun risultato inventato | `demo/valutazione/valutazione.pptx` e sorgente riproducibile | da fare |
| M11 | Integrazione Git dopo verifica | Roadmap aggiornata; commit pertinenti; push branch verificato; successivo merge senza perdere modifiche locali | Commit e riferimento remoto | da fare |

## Studio iniziale di cluster e sottocluster

L'«ottimo» è relativo a una griglia e a vincoli dichiarati, non una proprietà già
dimostrata dei 24 gruppi attuali. Misurare sia **numero di gruppi** sia **numero di
tabelle per gruppo** (minimo, p10, mediana, p90, massimo, frazione di piccoli gruppi,
gruppi vuoti, copertura e sbilanciamento). I cluster sono di tabelle, non di colonne.

Prima fase: analisi riproducibile su campione deterministico, distinta dal full e
senza riattivare mappe. Riutilizzare gli embedding esistenti, senza rigenerarli.
Per ogni configurazione misurare silhouette coseno su ID di valutazione fissi,
stabilità ARI fra almeno 3 seed, copertura, tempi e picco RAM. Tenere separati
training e valutazione come già avviene nello studio dei sottocluster.

Griglia proposta per Embedding: k = 8, 16, 24, 32, 48, 64, limitata dalle dimensioni
del campione; include il confronto storico 16/24/32. Per ogni padre provare k figli
da 2 a 8 quando ammissibili, includendo **nessuna suddivisione**. Per i figli usare
inizialmente i vincoli già presenti: almeno `max(25, ceil(n_padre/100))` tabelle
per figlio, silhouette ≥0,08 e ARI minimo fra seed ≥0,70. Per i padri proporre
e congelare nel piano sperimentale vincoli su taglia minima, copertura e stabilità
prima di misurare la griglia. Non attribuire all'attuale codice il confronto a 3 seed.

Fra configurazioni ammissibili massimizzare la silhouette media, poi stabilità
minima, poi minor numero di gruppi come spareggio deterministico. Se nessuna
suddivisione supera i vincoli mantenere il padre indiviso e registrarne il motivo.
Riportare anche configurazioni scartate e distribuzioni delle taglie: ottimizzare
solo k senza misurare le dimensioni effettive non soddisfa M2.

Per il KG confrontare la granularità delle comunità ottenibili dall'algoritmo
esistente, documentando se dispone di un parametro di risoluzione e quali valori
sono supportati. Misurare dimensioni, copertura, stabilità e qualità del grafo;
non applicare silhouette embedding a un grafo privo di vettori. Se non esiste una
gerarchia KG, dichiararlo: lo studio dei sottocluster riguarda Embedding.

Prima del passaggio full concordare griglia, scope, tempo, RAM e disco. Produrre
una generazione separata e validarla prima di qualsiasi attivazione. La scelta
deve precedere il test e non massimizzare i risultati di retrieval sulle etichette
di test. Eventuali affinamenti della griglia sono sviluppo e vanno registrati.

## Categorie delle query

Le **categorie sono proposte**, gli ID li sceglie il gruppo. Quote di test proposte
per ottenere 20 query diverse; l'unico vincolo numerico già richiesto è 2 numeriche.
La categoria primaria è unica per il conteggio, gli altri tratti sono tag multipli.

| Categoria primaria | Test proposte | Diversità cercata |
|---|---:|---|
| Geografia e amministrazione | 3 | Paesi, città, territori; livelli geografici differenti |
| Persone e organizzazioni | 3 | Nomi propri, enti, ambiguità/omonimia |
| Codici e identificativi testuali | 3 | Codici contro nomi estesi, namespace e formati diversi |
| Categorie di dominio | 3 | Sanità, sport, economia o cultura; tassonomie diverse |
| Lingue e varianti di scrittura | 2 | Traduzioni, sinonimi, abbreviazioni, diacritici |
| Date e periodi | 2 | Formati e granularità temporali; non contano come le 2 numeriche |
| Contesto scarso o ambiguo | 2 | Header assenti, parole generiche, dipendenza dal contesto |
| Numeriche | **2** | Una chiave numerica/identificativo; una misura quantitativa con unità e granularità |
| Totale | **20** | Nessun ID preselezionato automaticamente |

Per la misura numerica non presumere che uguaglianza di valori implichi una chiave
utile. Annotare con la stessa rubrica ed esporre falsi positivi, falsi negativi e
successi effettivi. Le categorie sovrapposte non devono far contare una terza query
puramente numerica nel test senza una revisione esplicita del piano.

Distribuire trasversalmente cardinalità (1–3, 4–15, 16+), quantità di valori mancanti,
overlap atteso basso/alto motivato senza etichette, qualità header, dominio,
granularità e namespace. Preferire tabelle sorgenti diverse. Il pilot usa 6 colonne
diverse dal test, coprendo almeno un caso numerico e le trasformazioni da calibrare.
Congelare categorie effettive e ragioni della scelta prima dei giudizi di test.

## Controlli di pool e annotazione

Per query, `U_q` è l'unione degli ID validi delle fonti abilitate, dopo esclusione
dell'intera tabella sorgente e delle colonne vuote. Richiedere `|U_q| ≥430` e
registrare deficit e conteggi prima/dopo dedup. Il controllo non equivale a sommare
le lunghezze delle ricerche. Ogni motore deve inoltre avere almeno 10 risultati.

H0 contiene tutta l'unione dei top-30 disponibili dei tre motori. H1 contiene
`400 - |H0|` ulteriori colonne esterne **a tutta H0**, usando ranking oltre 30,
vicinati KG, cluster e sottocluster. Le quote delle fonti si determinano nel pilot.
Deduplicare per coppia query/candidata, conservando provenienze multiple e rank.
La stessa colonna può apparire per query diverse. Se le quote non consentono il
pool completo, bloccarlo anche se 430 ID erano disponibili. Nessuna etichetta di
test entra nella scelta di query, cluster o candidate.

Un unico giudice automatico Sol; il nome del protocollo fornito è una scelta
progettuale, non un ID API verificato. Verificare ID disponibile, parametri e prezzi
prima dell'esecuzione. Il target resta 8000 giudizi, audit iniziale 125/100/100/125
nei quattro gruppi globali, entro 500 atti umani totali. Le stime tariffarie
conservate nel disegno non costituiscono un preventivo corrente.

## Checkpoint Git

Ogni obiettivo concluso comporta aggiornamento della roadmap, verifiche pertinenti,
commit dei soli file pertinenti e push del branch di progetto. Non usare
`git add .` con il lavoro locale preesistente. Conservare segreti, artefatti e
giudizi privati fuori da Git; versionare schemi, script, manifest pubblicabili e
report aggregati. Annotare comando, esito del push e SHA nel registro al checkpoint
successivo, senza creare un ciclo di commit solo per includere il proprio hash.

Durante il setup non fare pull. Prima del merge successivo verificare divergenze
e modifiche locali; eventuale aggiornamento remoto e integrazione si fanno quando
il gruppo decide di riprendere la sincronizzazione. Nessun merge automatico ora.

## Registro di avanzamento

| Data | Fase | Cosa è disponibile | Verifica e limiti | Prossimo passo |
|---|---|---|---|---|
| 2026-12-18 | M0 | Branch, Mermaid prima del codice, migrazione protocollo in roadmap/disegno, allegato aggiornato | 3 documenti confermati; 430 disponibili e 400 annotati confermati; nessun pull, nessun batch o rebuild | Completare controllo documentale e strumenti di screening; M1/M2 prima della scelta definitiva delle query |
| 2026-12-18 | M0 concluso | Controllo puro `src/evaluation/screening.py` su liste già filtrate; 6 fixture indipendenti; 11 slide modificabili con note in `demo/valutazione/` | 6 test screening passati; link documentali e integrità PPTX verificati; nessun rendering slide. Controllo non ancora collegato ai motori: identità, esclusioni e recupero restano responsabilità degli adattatori futuri | M1, poi studio M2; aggiornare le slide con risultati reali solo dopo M9 |
| 2026-12-18 | Verifica setup | Suite offline: `.venv/Scripts/python.exe -m pytest -m "not integration" --tb=short -q` | 277 passati, 7 deselezionati, 1 warning di deprecazione Starlette/httpx; nessuna integrazione Elasticsearch o esecuzione full. Commit e push sul branch di setup dopo queste verifiche; SHA/esito da registrare al checkpoint successivo | Integrazione e studio sui dati ancora da eseguire |
