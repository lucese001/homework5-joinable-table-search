# M4 · ranking e pool delle cinque query

19 dicembre 2026 · milestone conclusa dopo la scelta manuale delle cinque query di test.

## Risultato

**2.000 coppie di test** (400 per query) e **50 coppie di sviluppo** (10 per query), disgiunte per coppia (query, candidata). Le sorgenti sono le stesse, come autorizzato dal gruppo. Nessuna etichetta prodotta e nessuna chiamata a modelli.

[Attestazione aggregata](../../results/validation/evaluation-m4-20261219.json) · [Registro definitivo](../../analysis/TEST_QUERIES_20261219.md).

| Query | Lessicale top-500 | Semantico | Ibrido | Unione motori | H0 | H1 | Sviluppo |
|---|---:|---:|---:|---:|---:|---:|---:|
| T01 | 191 | 500 | 500 | 906 | 70 | 330 | 10 |
| T02 | 500 | 500 | 500 | 1189 | 74 | 326 | 10 |
| T03 | 471 | 500 | 500 | 1204 | 75 | 325 | 10 |
| T04 | 26 | 500 | 500 | 754 | 69 | 331 | 10 |
| T05 | 184 | 500 | 500 | 921 | 73 | 327 | 10 |

## Metodo e identità

- Snapshot `mentor-full-02`, manifest SHA-256 `c2ed2a4e222dca8813826d05ce9b3d2402146aef743cea6da93e6480397e66eb`.
- Lessicale: tutti i posting dei distinti normalizzati, esclusione delle colonne della tabella sorgente prima dei conteggi; ordine overlap/IDF/ID e poi limite 500.
- Semantico puro: solo kNN coseno sui vettori esistenti, k=500 e num_candidates=2.500; nessuna fusione testuale.
- Ibrido: RRF60 dei top-500 BM25 sui metadati e dei medesimi top-500 kNN. Campo testo sorgente header+label, campi BM25 `header^3,label^3,type,title,description`.
- Tutti i motori escludono l’intera tabella sorgente e le candidate vuote. Nessun filtro globale elimina colonne prive di vettore dai frame lessicale, ausiliario o residuo.
- KG completo per ancore articolo/link/header, senza LIMIT o soglia di grado; sottocluster attivo della sorgente, senza ricalcolo dei cluster. Tutte le cinque sorgenti ricadono in un figlio attivo.
- H0 contiene l’unione dei top-30 disponibili di ogni motore. H1 usa sette combinazioni dei motori, tre combinazioni KG/cluster e residuo disgiunti, con pesi 75/20/5, maggiori resti e redistribuzione limitata dalle capacità. Nessun gruppo ha richiesto redistribuzione fra gruppi in questa esecuzione.
- Campionamento uniforme senza reinserimento per strato con reservoir su ID ordinati, seed 42 derivato da query/strato; N_h, n_h e probabilità salvati. Sviluppo: seed 43, dieci candidate per query dall’unione dei motori fuori dal pool test.
- Hash completi dei file critici prima dell’esecuzione, stamp invariati dopo; UUID, mapping e blocco scrittura degli indici verificati prima/dopo.

## Artefatti originali

`results/validation/local/evaluation/m4-five-query-20261219-v2` (locale ignorato da Git):

- `queries.parquet`: cinque sorgenti approvate, valori distinti e hash.
- `runs.parquet`: 6372 righe di ranking con ordine e punteggi originali.
- `pool.parquet`: 2.000 coppie, H0/H1, strati, provenienze, rank, top-10, probabilità.
- `development.parquet`: 50 coppie esterne ai pool di test.
- Manifest e ranking per query, provenienza e `complete.json`; hash pubblicati nell’attestazione aggregata.

## Verifiche

- Sei nuovi test indipendenti di pooling/frame; 24 mirati con screening e conteggi. MergeList confrontata con Brute Force sulle fixture con esclusione dell’intera tabella; spareggio IDF verificato con attesi indipendenti.
- Suite offline: **346 passati, 7 deselezionati**, 67,06 s; warning Starlette/httpx preesistente.
- Controllo separato sui file generati: hash, ID validi/non vuoti, intera sorgente esclusa, assenza duplicati, 400+10 per query, disgiunzione test/sviluppo, tutti i top-30 in H0, H1 esterno a H0, N_h/n_h e probabilità coerenti.
- Per tutte le 2.000 coppie ricontrollate indipendentemente le provenienze KG e sottocluster sui database originali, senza usare i flag come oracolo.
- Durata full della generazione: **137.18 s**; RSS osservata alle fasi 200.37 MiB, picco working set Windows **231.71 MiB**. Il frame temporaneo completo era su disco e viene rimosso dopo il successo.

## Limiti e prossimo passo

- Cinque sorgenti manuali, tutte testuali e senza quote rappresentative: sostituiscono per decisione del gruppo il piano iniziale di venti test e due numeriche.
- Sviluppo e test condividono le sorgenti; le coppie sono disgiunte. Il pilot non è una validazione del giudice su nuove query.
- Le 50 coppie sono ancora senza giudizi: in M5 il gruppo sceglierà dieci esempi 5+/5− e quaranta casi di confronto. Se il bilanciamento non è possibile, fermarsi e concordare una variazione nel budget massimo di 500 atti umani.
- kNN approssimato: 500 è una finestra di recupero, non il totale delle corrispondenze o dei rilevanti. Capienza e pool validi non attestano qualità del retrieval.
- La generazione iniziale senza suffisso si era interrotta per un import mancante e non ha un checkpoint completo; la generazione valida è quella `-v2` indicata sopra. Nessun input originale è stato sostituito.
- I motori e i pool sono fissati prima dei giudizi. M5 può scegliere il prompt del giudice; una modifica ai motori richiederebbe una nuova generazione e una nuova verifica delle disgiunzioni.
- **Prossima milestone: M4u**, interfaccia e persistenza dei giudizi umani. Nessun avvio di M4u o del pilot a pagamento in questo step.
