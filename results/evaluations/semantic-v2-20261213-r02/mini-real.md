# Mini test reale · 3 query, 30 coppie

**Provvisorio: seconda lettura cieca ancora assente.** Valutatore: assistente autore del protocollo, sessione `codex-mini-semantic-20261213`, modello non verificabile (`unknown`). Nessuna fonte esterna. I giudizi sono stati salvati prima dell’associazione al ranking; questo non equivale a una valutazione indipendente.

Snapshot: `analisi-full-02`. 3 pilot mantenute dalla selezione con seed 42; top-10 congelato. Rilevanza semantica anche condizionata a trasformazioni, distinta dalla possibilità di eseguire il join.

La popolazione è stata revisionata su richiesta: le query rimosse non entrano in conteggi, metriche, pacchetti o figure correnti. Il cambiamento del gruppo non è un miglioramento del motore.

## Risultati

| Query | Rilevanti | Non rilevanti | Non determinabili | P@10 min–max |
|---|---:|---:|---:|---:|
| pilot-002 | 10 | 0 | 0 | 100%–100% |
| pilot-003 | 3 | 3 | 4 | 30%–70% |
| pilot-004 | 0 | 8 | 2 | 0%–20% |

| Misura macro | Minimo | Massimo |
|---|---:|---:|
| precision@1 | 0.333 | 1.000 |
| success@1 | 0.333 | 1.000 |
| precision@5 | 0.400 | 0.667 |
| success@5 | 0.667 | 1.000 |
| precision@10 | 0.433 | 0.633 |
| success@10 | 0.667 | 1.000 |
| mrr@10 | 0.417 | 1.000 |

Annotazioni ricevute: **30/30**. Rilevanti **13**, non rilevanti **11**, non determinabili **6 (20%)**. Per P@10: 13/30 = 43%; trattando i 6 casi non determinabili come positivi si ottiene (13+6)/30 = 63%. Non è un intervallo di confidenza.

## Casi osservati

- Le categorie elettorali Majority e Turnout sono compatibili come tipi di indicatore. Nelle colonne miste con persone o partiti, il giudizio positivo richiede di isolare i riepiloghi; non implica che persone e indicatori siano la stessa chiave.
- Nomi di mulini, stazioni, carceri e stadi non diventano compatibili per la sola somiglianza geografica.
- Scritture e codici di scrittura possono essere compatibili mediante mappatura; le ambiguità fra lingua, scrittura e notazione restano esplicite.

## Limiti e prossima lettura

Restano 11 coppie da rileggere, selezionate dall’unione di due estrazioni per query e di tutti i non determinabili. Le 30 motivazioni originali e i riferimenti sono conservati integralmente nei cinque JSON locali di `responses-mini/`. Nessuna recall del corpus è calcolata. La qualità del giudice non è dimostrata da questo mini test.
