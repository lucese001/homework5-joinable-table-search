# Valutazione semantica v2 · stato della milestone 5

**Parte eseguibile completata; giudizi esterni e audit ancora pendenti.**

- [Mini test sintetico](synthetic.md): 16 tabelle, quattro query, 60 giudizi completi congelati prima della ricerca.
- [Mini test reale](mini-real.md): 30 giudizi originali, ancora da rileggere in cieco.
- [Numeri, hash e denominatori](summary.json). [Manifest](manifest.json).

## Efficienza

| Fase | Query | Ripetizioni valide | Errori incl. warm-up | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| pilot | 8 | 40/40 | 0 | 66.39 | 6481.88 |
| final | 50 | 1000/1000 | 0 | 87.51 | 6186.28 |

Unità dei percentili: richiesta riuscita; ripetizioni seriali dello stesso insieme di query, un warm-up escluso per query, cache non controllata. p50 mediana; p95 nearest-rank. Tempi del giudice e Brute Force esclusi. La parità col ranking congelato verifica stabilità tecnica, non rilevanza.

Durante questa esecuzione il PC è stato condiviso con test offline e attività di documentazione; le latenze non costituiscono una baseline in ambiente isolato.

## Evidenze mancanti

Restano 50 giudizi primari pilot e 500 finali; poi seconda lettura cieca di due coppie per query più tutti i non determinabili, conservando disaccordi e originali. I pacchetti finali non sono stati usati per modificare la rubrica. Nessun report finale di efficacia viene dichiarato concluso.

La selezione ha 2 posti query da completare con le nuove regole: almeno 7 record validi e sorgenti testuali. Nessuna sostituzione automatica.
