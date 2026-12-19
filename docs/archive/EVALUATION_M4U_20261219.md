# M4u · interfaccia locale per i giudizi umani

Completata il 19 dicembre 2026 su `analisi-dataset`, dopo M3/M4 (`77e6f6e`,
push precedente verificato). App: <http://127.0.0.1:8504>.
Comandi di avvio e preparazione nella [guida corrente](../README.md#m4u--giudizi-umani-di-sviluppo).

## Comportamento disponibile

La UI mostra due colonne affiancate con chiavi evidenziate, titolo, contesto,
fonte, cardinalità e prime 20 righe originali. Il campione iniziale è dichiarato;
la tabella interna permette di scorrere tutte le righe e colonne, con pagine
limitate a 40 righe e 10 colonne. Una sola finestra di tabella alla volta,
in sola lettura. I testi delle celle entrano nel DOM come testo.

I pulsanti a sinistra sono «1 Join rilevante, anche con conversioni» e
«0 Join non rilevante». Non sono esposti motori, ranking, strati, punteggi,
predizioni o giudizi altrui. Nessun Rimanda o salto manuale. Un caricamento
fallito revoca l'abilitazione del voto fino a una nuova lettura riuscita.

L'applicazione usa interfacce esplicite: `Review` per evidenze e operazioni,
`Queue` per assegnazioni/persistenza e `Store` per lookup e Parquet originali.
Non dipende da Elasticsearch e non chiama modelli. Nessuna descrizione o
embedding è stato rigenerato; ranking e pool M4 restano invariati.

## Coda e persistenza

Input: generazione M4 `m4-five-query-20261219-v2`, snapshot
`c2ed2a4e222dca8813826d05ce9b3d2402146aef743cea6da93e6480397e66eb`.
Controllati hash di queries/development/pool, manifest, lookup, cells e columns;
caricate le evidenze di tutte le sorgenti/candidate prima della preparazione.
Controlli di dimensioni/timestamp prima e dopo le letture e prima dei voti
bloccano modifiche accidentali successive allo snapshot attestato.

Le 50 coppie di sviluppo, dieci per query e disgiunte dai 2.000 test, sono
ordinate per ID, mescolate con seed 44 e assegnate round-robin: Luca 17,
Forest 17, Dragos 16. Nessun giudizio influenza ordine o assegnazione.
Il database contiene gli abbinamenti originali per il successivo pilot.
Non è ancora implementata l'assegnazione delle 450 coppie di audit M7.

Database locale ignorato da Git:
`results/validation/local/evaluation/m4u-development-20261219.sqlite`.
Transazioni SQLite `BEGIN IMMEDIATE`, `synchronous=FULL`, chiave primaria
unica per coppia e trigger contro modifica/cancellazione dei giudizi.
Timestamp UTC e hash delle evidenze sono conservati con ogni etichetta.
Un retry identico è idempotente; un voto diverso sulla stessa coppia è un
conflitto. Non si può inviare un voto senza avere caricato entrambe le
evidenze, né votare una coppia di un altro annotatore o saltare in avanti.
Riavvio e ricarica riprendono dalla prima coppia non giudicata.

La UI è locale, vincolata a `127.0.0.1`; la selezione del nome non è un login.
Usare una sola coda condivisa sul PC. Protezione e backup dei file locali
restano responsabilità operativa; non modificare direttamente il database.
Non sono stati raccolti giudizi umani reali in M4u.

## Verifiche e limiti

Fixture sintetiche con celle originali e attesi indipendenti: evidenze e
paginazione, assenza di metadati proibiti, assegnazioni 17/17/16, persistenza,
otto invii concorrenti con un solo salvataggio, conflitto su cambi di voto,
limite di 50 atti, divieto di salto e seconda lettura, errori delle evidenze,
snapshot modificato, generazioni incomplete/alterate e nessuna sovrascrittura.
Flusso HTTP esercitato tramite Starlette TestClient.

Sette test mirati passati. Suite offline finale:
`.venv/Scripts/python.exe -m pytest -m "not integration" --tb=short -q`:
**353 passati, 7 deselezionati, 122,55 s**; un warning Starlette/httpx
preesistente. `git diff --check` e percorsi dei link dei documenti modificati
verificati. [Attestazione compatta](../../results/validation/evaluation-m4u-20261219.json).

Browser reale Edge 159, su **copia temporanea isolata**: selezione annotatore,
due colonne e chiavi evidenziate, apertura tabella interna, doppio click,
persistenza alla ricarica e errore simulato con entrambi i voti disabilitati.
Un solo voto sintetico nella copia, nessuno nella coda originale. Schermate
desktop 1440×1100 e mobile 390×844 ispezionate. Una prima prova a cache fredda
ha superato il timeout iniziale di 10 s; la ripetizione è passata e il timeout
dello script è stato portato a 30 s. Non è una misura delle prestazioni.

Le verifiche tecniche non attestano qualità delle etichette, accordo fra
annotatori o validità della rubrica. Le trasformazioni ammesse e gli esempi
del giudice restano da fissare nel pilot. Nessuna etichetta di test è stata letta.
I 15 artefatti originali M4 e i cinque file locali preesistenti sono invariati.

Prossimo passo: il gruppo annota le 50 coppie di sviluppo; M5 seleziona dieci
esempi (5+/5−) e usa le altre 40 per il confronto del giudice, entro il budget
concordato e dopo verifica dei parametri API. Fermarsi qui al termine di M4u.
