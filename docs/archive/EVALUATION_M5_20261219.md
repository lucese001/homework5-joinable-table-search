# M5 · pilot Terra senza spiegazioni

19 dicembre 2026, branch `analisi-dataset`, base M4u `1b6d6d2`.
Confronto API completato e configurazione finale congelata a quattro esempi
(2 positivi/2 negativi), come richiesto dal gruppo per ridurre i costi.
Nessun test M6 o audit M7 avviato. Comandi nella [guida corrente](../README.md#m5--pilot-del-giudice).

## Rettifiche autorizzate

Il gruppo ha autorizzato tre rettifiche 1→0 dopo avere chiarito che si valuta
la colonna candidata evidenziata, non tutta la tabella. I 50 voti originali
sono immutati (32 positivi/18 negativi); la tabella append-only `amendments`
conserva rettifiche, autorità e timestamp UTC. La vista `effective_judgments`
espone il riferimento corrente: **29 positivi/21 negativi**. Backup SQLite
coerente prima della prima rettifica, originale e modifiche fuori da Git.

Conteggio prudenziale: 50 atti originali + 3 rettifiche = 53; restano 447
atti per l'audit, 149 a testa, senza nuove letture automatiche. Le quote
iniziali dei quattro gruppi sono riscalate a 124/100/99/124; in M7 si
verificano capienze e si congelano le quote effettive prima dell'estrazione.
Nessuna altra etichetta è modificata in base alle risposte di Terra.

## Input congelati prima dell'invio

- [Prompt esatto](../../prompts/evaluation/judge_it_v1.txt): colonna specifica,
  rubriche di compatibilità e conversioni, nessuna spiegazione o motivazione.
- [Configurazione pilot](../../config/evaluation_pilot.json): dieci coppie
  proposte al gruppo prima dell'avvio, cinque positive e cinque negative.
  Etichette ed evidenze complete degli esempi restano nel pacchetto locale.
- Altre 40 coppie: otto per ciascuna delle cinque query, identiche nei due
  bracci e disgiunte dai dieci esempi e dalle 2.000 coppie di test.
- Evidenze: celle originali Parquet, titolo/fonte/contesto, chiave indicata
  e due colonne vicine; fino a 20 righe distribuite uniformemente fra inizio
  e fine. Valori distinti normalizzati completi per cardinalità fino a 100.
  Troncamento a 512 caratteri per cella dichiarato nelle coordinate.
- Nessun ranking, punteggio, strato o voto umano sulle candidate da valutare.
  Ordine candidate seed 45, uguale fra i due bracci per ogni query.
- Terra `gpt-6.1-terra`, reasoning `low`, Batch `/v1/responses`, nessun tool,
  `store=false`, massimo 4.096 token di output per richiesta. Output JSON
  rigoroso: ID, status e voto; null soltanto per evidenza insufficiente.

La rubrica consente di valutare compatibilità del dominio anche quando il
campione non mostra overlap, senza inventare match in righe non mostrate.
Ammette pulizia del testo e mapping non ambiguo fra identificatori dello
stesso dominio, inclusi paesi/codici e sostanze/CAS. Questa interpretazione
è parte del pilot e dei limiti del benchmark.

## Risultati osservati

Confronto iniziale: un Batch, dieci richieste (cinque per braccio), completate
al primo tentativo. Estensione richiesta dal gruppo: un secondo Batch di cinque
richieste, soltanto il braccio a quattro esempi. In totale **120 predizioni
binarie, nessun caso irrisolto, nessun retry**. Le 40 predizioni dei bracci
0 e 10 sono identiche; con quattro esempi cambia una sola predizione.

| Braccio | Accordi con riferimento umano | TP | TN | FP | FN |
|---|---:|---:|---:|---:|---:|
| Nessun esempio | 35/40 (87,5%) | 19 | 16 | 0 | 5 |
| Dieci esempi | 35/40 (87,5%) | 19 | 16 | 0 | 5 |
| Quattro esempi | 36/40 (90%) | 20 | 16 | 0 | 4 |

FP/FN sono definiti rispetto alle etichette umane di sviluppo, non a una
verità verificata indipendentemente. I quattro disaccordi del braccio finale
sono un sottoinsieme dei cinque iniziali; alcuni riguardano chiavi miste o
entità diverse nella stessa tabella. Non dimostrano automaticamente errori
del modello. Dettagli nei rispettivi
`pilot-report.json` locale, senza pubblicare i giudizi originali in Git.
Non sono state chieste nuove letture o applicate ulteriori correzioni.

## Token e costi

| Braccio | Input | Cached input | Output, incluso reasoning | Di cui reasoning | USD base |
|---|---:|---:|---:|---:|---:|
| Nessun esempio | 31.703 | 0 | 1.530 | 146 | 0,0196765 |
| Dieci esempi | 102.228 | 0 | 1.503 | 119 | 0,0548715 |
| Quattro esempi | 59.253 | 0 | 1.540 | 154 | 0,0334765 |
| Totale | 193.184 | 0 | 4.573 | 419 | **0,1080245** |

Costo calcolato dall'usage API alle tariffe Batch verificate il 19 dicembre:
0,50 USD/M input, 0,025 USD/M cached input e 2,50 USD/M output per contesto
breve. Il reasoning è già incluso nell'output e non viene contato due volte.
Non è una fattura né comprende eventuali imposte. Una riserva del 10% per
eventuali maggiorazioni porta la stima cautelativa cumulativa a **0,118827 USD**.

Prima dell'invio era riservato un massimo conservativo di **1,1323422 USD**
per entrambi i bracci e un intero retry, sotto il limite di 2 USD. Il bound
usa byte UTF-8 più 16.384 token per framing/schema e l'intero tetto di output;
non dipende dal download di un tokenizer. Il retry avrebbe usato massimo 20
righe, fino a 200 distinti e celle di 1.024 caratteri, output massimo 8.192.
Nessun retry è stato necessario.

L'estensione a quattro esempi aveva una riserva aggiuntiva di 0,52520435 USD,
compreso un intero retry: sommandola alla spesa iniziale con margine risultava
un massimo cumulativo di 0,60720715 USD, sempre sotto il tetto di 2 USD.

Proiezione lineare ×50 sulle 2.000 coppie, con le stesse dimensioni di batch,
evidenze e pattern cache/retry: **0,983825 USD** senza esempi oppure
**2,743575 USD** con dieci. Con riserva del 10%: 1,0822075 e 3,0179325 USD.
È una proiezione dal pilot, non un tetto garantito per M6: distribuzione
delle candidate, lunghezza delle celle, raggruppamento e retry possono cambiare.

Per il braccio finale con quattro esempi: proiezione **1,673825 USD** sui
2.000 test; includendo tutti i pilot, **1,7818495 USD**. Con margine del 10%
1,96003445 USD, arrotondato prudenzialmente a 1,97 USD.

Fonti ufficiali verificate: [modello](https://developers.openai.com/api/docs/models/gpt-6.1-terra),
[prezzi](https://developers.openai.com/api/docs/pricing),
[Batch](https://developers.openai.com/api/docs/guides/batch),
[output strutturati](https://developers.openai.com/api/docs/guides/structured-outputs).

## Persistenza e limiti

Pacchetto locale ignorato da Git:
`results/validation/local/evaluation/m5-terra-20261219`.
Estensione finale:
`results/validation/local/evaluation/m5-terra-20261219-fourshot`.
Manifest con hash, split, evidenze, prompt, riserva e conteggio umano;
richieste e risposte raw, ID remoti e checkpoint atomici per ripresa.
Un invio incerto viene riconciliato tramite metadati remoti, senza ripeterlo
automaticamente. Si ritentano soltanto i casi irrisolti, al massimo una volta;
risposte invalide o insufficienti non sono etichette negative.

Il confronto usa sviluppo sulle stesse cinque sorgenti manuali, non query
indipendenti. La selezione dei dieci esempi ha usato le etichette di sviluppo.
Non attesta superiorità generale di un prompt o correttezza perfetta delle
etichette umane. Non cambia ranking, pool, KG, cluster o embedding M4.

## Scelta finale e verifiche

Il gruppo richiede due esempi positivi e due negativi e delega la selezione:
sono usati artisti musicali e sostanze/CAS come positivi, città/club e
codici IOC/PCI Express come negativi. Sono un sottoinsieme dei dieci originali;
i sei esclusi restano riservati. Le 40 coppie, le evidenze, l'ordine e il prompt
sono invariati rispetto al confronto iniziale. I risultati precedenti sono
riusati, senza nuovi invii 0/10. Nessun altro giudizio umano è stato raccolto.

La scelta di aggiungere il braccio 4 avviene dopo il confronto iniziale:
è sviluppo adattivo sulle stesse sorgenti e coppie, non un test indipendente
o una dimostrazione di superiorità del braccio. Le quattro coppie sono scelte
per coprire rubrica e conversioni, senza usare i quaranta casi come esempi.

`frozen.json` nella generazione fourshot registra scelta richiesta dal gruppo,
hash di manifest/report/prompt/configurazione, costo cumulativo e budget umano.
La configurazione corrente ha `final_fewshot_count=4` e `fourshot_pairs`.

Sette test mirati passati, inclusi rettifiche atomiche/idempotenti con originali
preservati, schema senza spiegazioni, costi/cache/reasoning, ripresa Batch senza
duplicati, retry dei soli irrisolti, arresto dopo due tentativi, estensione 4
senza riusare i sei esclusi e freeze verificato sulle risposte originali.
Suite offline finale: **360 passati, 7 deselezionati, 61,08 s**, un warning
Starlette/httpx preesistente; test mirati ripetuti dopo l'ultimo aggiornamento
del freeze: 7 passati. Live Batch ed evidenze reali verificati separatamente.
La prima preparazione dei test tentava di scaricare il tokenizer mancante;
eliminata tale dipendenza, il preflight usa soltanto il bound locale per byte.

La verifica separata riconcilia 120 risposte con i 40 casi per braccio,
consumi e costi ricalcolati dall'usage, quattro esempi bilanciati, nessuna
spiegazione nelle predizioni, conservazione dei voti originali e degli input M4.
[Attestazione aggregata](../../results/validation/evaluation-m5-20261219.json).
M5 conclusa; push soltanto al checkpoint finale, poi fermarsi al riepilogo.
M6 resta il prossimo passo, senza avviarlo in questa milestone.
