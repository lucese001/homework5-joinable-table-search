# Analisi corrente del dataset

[Apri i 20 grafici](../results/analysis/analisi-full-02-20261211-r03/index.html).
Unica cartella: `results/analysis/analisi-full-02-20261211-r03/`.
Contiene distribuzioni full, approfondimenti, statistiche degli indici,
aggregati JSON, [manifest](../results/analysis/analisi-full-02-20261211-r03/manifest.json)
e [validazione](../results/analysis/analisi-full-02-20261211-r03/validation.json).

Unici input: sei Parquet di `data/processed/lexical/analisi-full-02/`, relativi
manifest e due indici Elasticsearch della stessa generazione. Nessun input
da vecchi Parquet, raw o report precedenti. Il sesto Parquet ha manifest separato.

Popolazione: 550.271 tabelle, 2.469.387 colonne, di cui 2.355.380 non vuote;
43.452.478 celle conservate. Snapshot SHA-256:
`5377e27c4add04255d81616bd55fc19e2b965e3489ca6ebc0bf23e1235b0f3bd`.

L'analisi include dimensioni, null, cardinalità, unicità, posting, valori frequenti,
riconciliazioni, densità, concentrazione, provenienza, link e costi dei probe.
Ogni grafico dichiara popolazione, unità, denominatore, classi e perimetro;
percentili esatti tramite `quantile_cont`. Gli aggregati si riconciliano con
Parquet e manifest. Gli audit di coordinate e costi sono partizionati.

Queste sono statistiche del corpus: precedono lo spareggio informativo e restano
valide. Non costituiscono una nuova misura di latenza o rilevanza del ranking.
Quelle evidenze sono separate nella [valutazione corrente](AI_EVALUATION.md).

Per rigenerare scegliere una nuova destinazione, senza sovrascrivere l'analisi:

```powershell
python -m analysis.statistics.full_snapshot data/processed/lexical/analisi-full-02 --url http://127.0.0.1:9220 --output results/analysis/analisi-full-02-nuova-analisi
```

## Due approfondimenti per la presentazione

1. **La concentrazione del costo supera quella dell'indice.** Se ogni colonna non
   vuota diventa una query una volta, con posting complete, il totale teorico delle
   posting logiche lette è `sum(df(v)^2) = 282.358.835.210`. Solo `Turnout` e
   `Majority` contribuiscono per 170.788.213.760, cioè **60,49%** del costo,
   pur occupando solo **2,28%** delle 25.174.440 membership valore-colonna.
   Sono due dei 9.357.185 valori distinti. È una proprietà combinatoria esatta
   del corpus, non una misura di latenza, I/O fisico o traffico HTTP.
   Fonte: `deepening_aggregates.json`, audit dei costi e concentrazione per df.
2. **Rilevanza e moltiplicazione delle righe possono coesistere.** Fra le 329
   coppie giudicate rilevanti del campione reale, 151 producono più righe nel
   left join; il massimo osservato sulle 350 coppie è 174,57 volte. I conteggi
   derivano dalle celle complete e dalla normalizzazione corrente, non dagli
   esempi mostrati al giudice. Questo motiva la separazione fra gold semantica
   e proprietà operative. Fonte: `results/benchmarks/lexical-ablation-20261213/operational/`.

Il secondo approfondimento riguarda soltanto le 35 query esplorative. Metodo,
limiti e ablation sono documentati in [AI_EVALUATION.md](AI_EVALUATION.md).

Lo script verifica identità e hash prima di combinare dati; non attiva generazioni
né scrive sugli indici. I file intermedi `_work` non sono risultati pubblicati.
