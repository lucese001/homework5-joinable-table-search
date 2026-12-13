# Mini test reale · 5 query, 50 coppie

**Provvisorio: seconda lettura cieca ancora assente.** Valutatore: assistente autore del protocollo, sessione `codex-mini-semantic-20261213`, modello non verificabile (`unknown`). Nessuna fonte esterna. I giudizi sono stati salvati prima dell’associazione al ranking; questo non equivale a una valutazione indipendente.

Snapshot: `analisi-full-02`. Cinque pilot estratte con seed 42 e rotazione fra strati; top-10 congelato. Rilevanza semantica anche condizionata a trasformazioni, distinta dalla possibilità di eseguire il join.

## Risultati

| Query | Rilevanti | Non rilevanti | Non determinabili | P@10 min–max |
|---|---:|---:|---:|---:|
| pilot-001 | 0 | 0 | 10 | 0%–100% |
| pilot-002 | 10 | 0 | 0 | 100%–100% |
| pilot-003 | 3 | 3 | 4 | 30%–70% |
| pilot-004 | 0 | 8 | 2 | 0%–20% |
| pilot-005 | 0 | 0 | 10 | 0%–100% |

| Misura macro | Minimo | Massimo |
|---|---:|---:|
| precision@1 | 0.200 | 1.000 |
| success@1 | 0.200 | 1.000 |
| precision@5 | 0.240 | 0.800 |
| success@5 | 0.400 | 1.000 |
| precision@10 | 0.260 | 0.780 |
| success@10 | 0.400 | 1.000 |
| mrr@10 | 0.250 | 1.000 |

Annotazioni ricevute: **50/50**. Rilevanti **13**, non rilevanti **11**, non determinabili **26 (52%)**. Per P@10: 13/50 = 26%; trattando i 26 casi non determinabili come positivi si ottiene (13+26)/50 = 78%. Non è un intervallo di confidenza.

## Casi osservati

- Le categorie elettorali Majority e Turnout sono compatibili come tipi di indicatore. Nelle colonne miste con persone o partiti, il giudizio positivo richiede di isolare i riepiloghi; non implica che persone e indicatori siano la stessa chiave.
- Una sorgente chiamata Second yellow card contiene solo DFB-Pokal: header e valore sono in conflitto. La coincidenza con nomi di competizioni non risolve il significato della colonna.
- Gli header abbreviati delle gare e gli interi non chiariscono sufficientemente se entrambe le colonne descrivano posizioni, punti o codici: non determinabili.
- Nomi di mulini, stazioni, carceri e stadi non diventano compatibili per la sola somiglianza geografica.
- Scritture e codici di scrittura possono essere compatibili mediante mappatura; le ambiguità fra lingua, scrittura e notazione restano esplicite.

## Limiti e prossima lettura

Restano 31 coppie da rileggere, selezionate dall’unione di due estrazioni per query e di tutti i non determinabili. Le [50 motivazioni originali e i riferimenti](../../benchmarks/raw/ai-chat/v2-20261213/mini-score/judgments-original.json) sono conservati integralmente nei cinque JSON locali di `responses-mini/`. Nessuna recall del corpus è calcolata. La qualità del giudice non è dimostrata da questo mini test.
