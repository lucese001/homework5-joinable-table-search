# Verifiche correnti

```powershell
python -m pytest -m "not integration" --tb=short
```

Restano i test di lettura e normalizzazione, schema e generazione lessicale,
identità degli indici, posting complete, hash/digest, frequenze dello snapshot,
spareggio informativo, equivalenza con Brute Force, anteprima, sesto Parquet,
statistiche full e protocollo delle metriche. Le fixture sono piccole e isolate
in `tests/fixtures/` o generate in directory temporanee.

I test dei vecchi percorsi M2/M3, catalogo V2, precedenti revisioni delle query,
protocollo binario e campagne abbandonate sono stati rimossi dal checkout.
Gli ID rimangono un criterio terziario deterministico: non un motore alternativo.

Le integrazioni Elasticsearch richiedono un servizio esplicito e indici di test
isolati. Non eseguire prove distruttive contro gli indici reali. Lo snapshot
reale è vincolato a manifest, hash e UUID dei due indici `analisi-full-02`.

Verifica dopo la pulizia: **80 test offline superati**, un'integrazione esclusa,
dipendenze coerenti. Probe reale in sola lettura: top-10, overlap, candidati e
posting complete identici al ranking congelato. API sullo snapshot full pronta;
JSON delle metriche riprodotto identico. Due indici full mantenuti aperti e
verificati; sei precedenti indici di fixture/campione chiusi reversibilmente.

L'analisi pubblicata ha manifest e riconciliazioni propri. I risultati di ricerca
e le metriche più recenti sono immutati dalla pulizia; i controlli verificano
anche i loro hash. Il riepilogo della pulizia è in
`results/validation/cleanup-current-20261213.json`.
