# Verifiche correnti

Campione casuale: **92 test offline superati**, un'integrazione esclusa.
Fixture indipendente per sorteggio riproducibile, senza rimpiazzo, tra colonne
non vuote, comprese quelle numeriche a cardinalità uno; errore sulla popolazione
incoerente. Nel reale: 10 sorgenti, 91 coppie, 69 df riconciliati su tutte le
2.469.387 colonne; identità fisica e immutabilità dei due indici verificate
in sola lettura prima e dopo. Tutti i giudizi presenti, esclusa la tabella
sorgente, hash dei nuovi bundle e dei risultati precedenti preservati.
Riepilogo: `results/validation/random-queries-20261213.json`.

Verifica della sorgente incompleta: **91 test offline superati**, un'integrazione esclusa.
L'ablation con sorgente incompleta è separata dai test Elasticsearch distruttivi:
385 ricerche tramite scansione streaming completa, 839 df riconciliati,
35 baseline identiche e nessun candidato dalla tabella sorgente. Manifest,
hash e identità fisica degli indici verificati prima e dopo la lettura.
Le 398 nuove letture AI sono primarie; audit indipendente pendente.
Riepilogo: `results/validation/incomplete-source-20261213.json`.
Il precedente test degli header è stato ritirato insieme a risultati, script,
test e riferimenti; la copia locale reversibile è ignorata da Git e non è input.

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

## Verifica sequenziale di analisi e presentazione

Riepilogo: `results/validation/analysis-sequential-20261213.json`.
87 test offline superati, un'integrazione esclusa; `pip check` coerente.
Le integrazioni distruttive non sono state eseguite. Le verifiche reali sono
in sola lettura: hash dello snapshot, UUID e write block dei due indici,
scansione streaming di tutte le colonne con riconciliazione degli 839 df delle
query e parità esatta dei 35 ranking base congelati. I JSON originali delle
metriche e tutti i giudizi ereditati sono preservati.

Il sintetico controlla gold esaustiva, namespace incompatibili, alias espliciti,
top-10 completi e confronto tecnico con Brute Force. Il confronto IDF registra
separatamente uno scambio di ID dovuto ad arrotondamento floating point.
Le ablation verificano l'esclusione dell'intera tabella sorgente e l'IDCG comune.
Le 70 nuove letture AI sono primarie nella stessa conversazione; nessun audit
indipendente è dichiarato completato.

Il PowerPoint nativo ha 12 slide e 12 note. Un lettore indipendente ha letto e
renderizzato tutte le slide per QA; immagini trial rimaste fuori dai risultati.
Il file consegnato è il PPTX nativo prodotto dal generatore, senza watermark.
Verificati integrità ZIP, confini delle forme e hash. L'automazione COM locale
restituisce 0x80048240 anche su una fixture minima; non viene dichiarata
un'esportazione PDF. Nessuna modifica a UI o sorgenti di produzione successiva
al checkpoint iniziale `8b15dad`.
