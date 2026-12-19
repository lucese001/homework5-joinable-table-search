# M7 · estensione a venti query e raccolta umana locale

19 dicembre 2026, branch `analisi-dataset`, base M6 `4fea6a9`.
Preparazione conclusa: pool e 8.000 predizioni verificati, 420 assegnazioni
caricate su <http://127.0.0.1:8504>. Raccolta umana reale ancora da completare.
[Attestazione aggregata](../../results/validation/evaluation-m7-20261219.json).

## Decisioni e perimetro

Il gruppo approva quattro sorgenti indicate direttamente e undici proposte
verificate nel corpus. Il [registro operativo](../../analysis/TEST_QUERIES_20_20261219.csv)
contiene le venti sorgenti e gli hash dei distinti. La configurazione è
[evaluation_twenty.json](../../config/evaluation_twenty.json); il file originale
`config/evaluation.json`, il freeze M5 e gli artefatti M3–M6 restano invariati.
La selezione delle quindici aggiunte avviene dopo il pilot e l'esecuzione
iniziale: il confronto è descrittivo e condizionato ai pool, non un test su
query indipendenti né un'inferenza al corpus.

L'idea iniziale di caricare l'audit prima di Terra richiedeva di cambiare i
gruppi statistici. Il gruppo ha confermato invece **Terra prima dell'audit**:
si mantengono quattro gruppi globali, incrociando appartenenza all'unione dei
top-10 dei tre motori con il voto binario Terra. Nessun audit pre-Terra è
stato attivato o campionato e nessun giudizio umano di audit è stato simulato
sui dati reali.

## Pool e conservazione della baseline

Generazione locale: `m7-twenty-query-pools-20261219` sotto
`results/validation/local/evaluation`. Esattamente 400 coppie per query,
**8.000 coppie di test**. T01–T05 sono copiati e verificati dalla generazione
M4 originale: ranking e pool non vengono ricalcolati dopo i giudizi.
T06–T20 usano gli stessi motori, esclusione della tabella sorgente, top-500,
H0 unione top-30 e H1 disgiunto 75/20/5 con grafo/cluster/residuo, seed 42.
Tutti i vicinati ausiliari restano completi, con gli stessi snapshot e mappe.

Le 200 coppie di sviluppo sono disgiunte dal test: 50 originali e 150 nuove
solo riservate. Le nuove 150 non sono assegnate o annotate e non modificano
il prompt. Restano 53 atti umani originali: 50 voti e tre rettifiche.

Preparazione dei pool: 302,39 s; massimo RSS osservato 211.603.456 byte
(201,80 MiB). Nessuna ingestione raw JSON, rigenerazione di descrizioni o
embedding, rebuild o attivazione di indici. I quattro file Parquet e i
manifest registrano provenienza, N_h/n_h e probabilità della costruzione.

## Terra aggiuntivo

Generazione: `m6-extension-fifteen-terra-20261219`. Il codice prepara e invia
**solo 6.000 coppie nuove**; le 2.000 risposte originali M6 vengono riusate.
Prompt italiano, schema senza spiegazioni del join, quattro esempi originali
2+/2−, modello `gpt-6.1-terra`, reasoning `low`, `store=false`, nessun tool.
Evidenze originali Parquet con contesto, due colonne vicine e fino a 20 righe;
distinti completi fino a 100 (200 nel retry), testi 512 caratteri (1.024 nel
retry). Nessun rank, motore, strato o voto umano nel payload delle candidate.

600 richieste iniziali, dieci candidate ciascuna. Evidenze su SQLite:
254,47 s di preparazione, massimo RSS osservato 420.560.896 byte (401,08 MiB).
Il piano originale prevede al massimo un retry dei casi mancanti, invalidi o
insufficienti, senza convertirli in 0. La riserva teorica di 66,8594113 USD
è un bound conservativo in byte e massimo output per l'intero retry, non
una previsione di spesa. La proiezione iniziale dalla campagna M6 era circa
4,59 USD; il costo finale si ricava dall'usage effettivo.

Trasporto in job da massimo 25 richieste. Dopo i primi due job, la concorrenza
è stata aumentata da due a quattro per mantenere la coda attiva durante la
finalizzazione dei job; evento conservato in `transport/concurrency-adjustment.json`.
Un rifiuto di capacità prima di elaborare richieste rimette in coda solo
quelle richieste; checkpoint e riconciliazione impediscono doppi invii incerti.
I payload e gli ID originali non cambiano per adattare il trasporto.

Tariffe e supporto riconfermati dalla documentazione ufficiale OpenAI:
[Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) e
[Batch](https://developers.openai.com/api/docs/guides/batch). Input 0,50 USD/M,
cached 0,025 USD/M, output 2,50 USD/M entro il contesto breve; reasoning già
incluso nell'output. I prezzi riportati sono prima di imposte/conversioni.

### Esito delle nuove chiamate

**6.000/6.000** predizioni nuove, 1.973 positive e 4.027 negative, zero
irrisolti o duplicati. Con le originali: **8.000**, 2.955 positive e 5.045
negative automatiche. Sono etichette del modello, non ground truth umana.
24 job completati, 600 richieste con output, nessun rifiuto di capacità,
nessun annullamento e nessun retry. Tutte le nuove coppie sono al primo tentativo.

Usage aggiuntivo: 7.994.051 input, zero cached, 220.417 output, di cui 14.873
reasoning già inclusi nell'output. Costo aggiuntivo **4,5480680 USD**;
intera campagna delle 8.000 coppie **6,0769680 USD**, inclusi tutti i pilot M5
**6,1849925 USD**. Chiusura Terra: 19 dicembre 2026, 17:08:21 UTC.
Export Parquet SHA-256
`5cbe343aceb54360d4383b209302d1e23ee34da825b66ad9995ee69e9bf517c1`.

## Audit e revisione delle decisioni

Campionamento indipendente SRS senza reinserimento in ciascuno dei quattro
gruppi globali; seed 46, ID ordinati prima dell'estrazione. Pesi iniziali
124/100/99/124, riscalati a **420 coppie**, con maggiori resti e spareggio
alfabetico; i gruppi insufficienti sono censiti e l'eccedenza redistribuita
con la stessa regola limitata dalla capacità. Ogni gruppo non vuoto ha
probabilità positiva, ogni coppia una sola appartenenza. Si registrano
M_g, m_g e rho=m_g/M_g. Il frame è l'intero pool da 8.000, non i soli nuovi
risultati. I giudizi umani di sviluppo restano esterni.

| Gruppo | Popolazione M_g | Campione m_g | rho |
|---|---:|---:|---:|
| G1 · top-10, Terra 1 | 357 | 117 | 117/357 |
| G2 · top-10, Terra 0 | 124 | 94 | 94/124 |
| G3 · fuori top-10, Terra 1 | 2.598 | 93 | 93/2.598 |
| G4 · fuori top-10, Terra 0 | 4.921 | 116 | 116/4.921 |
| Totale | **8.000** | **420** | |

Tutti e quattro i gruppi sono campionati e nessuno è vuoto. Tutte le venti
query compaiono nel campione, con 17–29 coppie ciascuna; non si è condizionato
il sorteggio a queste quantità. Manifest SHA-256
`b4259e26b44b4d4750c12bacf7e296f1f15da0e6e392ab8847a5adfd5e35d448`.
Database: `results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite`.

Budget: **53 precedenti + 420 coppie + 27 correzioni di riserva = 500**.
Assegnazione casualizzata round-robin, **140 coppie ciascuno** a Luca, Forest,
Dragos. Nessuna etichetta umana è generata dal programma. Una coda pronta
non costituisce 420 annotazioni completate: la chiusura M7 richiede i voti
reali e la verifica finale di budget, originali e giudizi effettivi.

La UI mostra le due colonne e il loro contesto originale, con tabelle
navigabili; non espone predizioni, gruppi, probabilità, ranking o voti altrui.
Le nuove funzioni sono **Coppia precedente**, **Coppia successiva** e
**Riprendi da valutare**. Non si può saltare avanti alle coppie non votate.
Il voto corrente del proprio storico è visibile e può essere cambiato.

Gli originali restano immutabili in `judgments`. Ogni cambio effettivo
aggiunge una riga a `revisions` con autore, etichette precedente/nuova,
timestamp, hash dell'evidenza, revisione attesa e ID univoco. La vista
`final_judgments` risolve il valore corrente. Invii duplicati sono idempotenti;
versioni obsolete sono respinte. La riserva include tutte le assegnazioni
ancora da giudicare: non si spendono in correzioni gli atti necessari a
completare il campione. Una riconferma dello stesso voto non cambia dati.
A riserva esaurita nuove modifiche sono bloccate. Errori di caricamento o
snapshot cambiato revocano anche la possibilità di correggere. I giudizi
M4u originali e le tre rettifiche storiche non sono migrati o riscritti.

## Verifiche

- Fixture di riuso della baseline: identità, snapshot e hash alterati bloccano.
- Fixture 20 query: solo 6.000 nuove coppie inviate, nessuna delle 2.000 già
  valutate; export completo e blocco se si alterano le predizioni di base.
- Audit sintetico: quattro gruppi esaustivi/disgiunti, seed riproducibile,
  censimento, gruppi vuoti, capacità insufficienti, probabilità e input incompleti.
- Revisioni: originali intatti, storia append-only, retry identico, conflitti
  di versione, budget, isolamento degli annotatori, ripresa dopo riavvio e
  revoca del voto dopo errore di evidenza.
- Browser Edge headless su fixture isolata: precedente, correzione, tabella
  storica, ripresa, ricaricamento; screenshot desktop e mobile verificato.
  Un voto e una correzione simulati esclusivamente sulla fixture, zero sui dati reali.
- Suite offline finale: **375 passati, 7 deselezionati, 133,32 s**, warning
  Starlette/httpx preesistente. Nessuna nuova modifica ai motori di ricerca.

Originali, pool, risposte Terra, manifest dettagliati e database umani restano
locali fuori da Git. In Git soltanto codice, registri approvati, configurazione,
documentazione e attestazione aggregata della preparazione. Nessun pull o merge.

Verifica indipendente dei dati reali: Parquet/JSONL e tutte le risposte raw
riconciliati per 8.000 coppie, ogni hash di evidenza verificato, costi ricalcolati
con decimali, baseline conservata, top-30 inclusi, sviluppo disgiunto. Il
sorteggio è stato riprodotto dagli ID ordinati e le 420 assegnazioni del
manifest corrispondono al database. La lettura HTTP live ha confermato 0/140
per ciascuno dei tre annotatori e non ha scritto voti o revisioni reali.
Il programma non dichiara completata la raccolta M7: richiede le vostre
420 decisioni e il controllo finale, prima delle stime M8.
