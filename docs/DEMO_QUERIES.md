# Casi interessanti per demo e presentazione

Registro creato il 19 dicembre 2026. Si aggiorna su segnalazione del gruppo
in chat; non seleziona nuove query sperimentali e non modifica i giudizi.

**Sessione storica:** i voti riportati qui furono letti prima del riavvio M7
a due dimensioni del 19 dicembre. La raccolta precedente è stata scartata e
conservata nel backup locale `queue-before-dual-labels-20261219.sqlite`;
le note restano utili per la demo, ma non costituiscono giudizi della nuova
sessione. Le assegnazioni e gli ID delle coppie sono rimasti invariati.

## Quando consultarlo

Leggere questo documento soltanto per aggiungere o recuperare una segnalazione,
preparare la demo o preparare la presentazione. Non è una lettura obbligatoria
per gli altri task o per ogni milestone.

## Come interpretare le segnalazioni

- Annotatore predefinito: **Luca**, coda M7 delle venti query.
- Conservare il numero riportato in chat, ma risolverlo sempre su una coppia
  con ID stabili e contenuti verificati. La UI mostra i **completati**, non
  l'indice della coppia corrente: procedendo in avanti, 1/140 può essere
  visualizzato durante la seconda assegnazione. Tornando indietro il contatore
  non identifica univocamente la coppia; in caso di dubbio chiedere un titolo
  o alcuni valori, senza assegnare la nota a una coppia arbitraria.
- Il numero personale dell'assegnazione si ricava ordinando per `ordinal`
  le sole righe di Luca e contando da uno. Correzioni e navigazione non
  cambiano quest'ordine. Conservare separatamente riferimento della chat,
  numero personale e `task_id`.
- Per il caso astronomi/telescopi qui sotto, **1/140 in chat** corrisponde
  alla **seconda assegnazione di Luca**, non alla prima. La prima contiene
  valute/paesi ed era stata associata erroneamente alla segnalazione:
  non è un caso selezionato dal gruppo per la demo.
- La coppia identifica sia la colonna sorgente sia la colonna candidata.
  Salvare gli ID stabili, non soltanto il numero o il titolo della tabella.
- Registrare le osservazioni fornite in chat. Recuperare un voto già salvato
  dalla vista `final_judgments` soltanto quando utile, indicando la data della
  lettura; non creare voti o motivazioni al posto dell'annotatore.
- Una nuova coda o un altro annotatore richiedono un riferimento esplicito;
  conservare il riferimento originale dei casi già registrati.

Coda locale:
`results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite`.
Manifest delle assegnazioni: `audit_manifest.parquet` nella stessa directory,
SHA-256 `b4259e26b44b4d4750c12bacf7e296f1f15da0e6e392ab8847a5adfd5e35d448`.

## Informazioni da salvare per ogni caso

- Data, annotatore e numero personale della coppia, per esempio Luca 1/140.
- `task_id`, `ordinal` e `query_id` della coda.
- ID di entrambe le colonne e tabelle; titoli e intestazioni esatti.
- Motivo d'interesse segnalato dal gruppo e pochi valori originali utili
  a riconoscere il caso; eventuali cardinalità quando servono a illustrarlo.
- Voto umano effettivo, se disponibile e utile, con data e revisione.
- Eventuali materiali già prodotti, come screenshot, con percorso o link.
  Non generare automaticamente nuovi screenshot per ogni segnalazione.

I casi sono esempi scelti per la comunicazione: non rappresentano il corpus
e non sostituiscono le metriche della valutazione. Non riportare predizioni,
ranking o voti altrui nella UI di annotazione per arricchire questo registro.

## Casi segnalati

### Luca · riferimento in chat 1/140 · Astronomi e telescopi

Registrata il 19 dicembre 2026. **Seconda assegnazione personale di Luca**,
identificata dal contenuto astronomi/telescopi e dal voto umano già salvato.
Il riferimento 1/140 riportato in chat è distinto dal numero dell'assegnazione.

**Motivo d'interesse indicato da Luca:** le colonne non sono direttamente
joinabili, ma le tabelle sono fortemente correlate: telescopi e astronomi.
Il voto 0 descrive la mancata joinabilità delle chiavi di questa coppia;
il risultato può comunque essere utile per scoprire tabelle correlate.
È un esempio della differenza fra rilevanza per un join e utilità per
l'esplorazione: una ricerca con esito 0 non è necessariamente «inutile».
Questa nota non modifica la rubrica sperimentale o i giudizi salvati.

| | Sorgente | Candidata |
|---|---|---|
| Tabella | List of astronomers | List of largest optical telescopes in the 18th century |
| Colonna | Name | Name(s) |
| Righe dati della tabella | 854 | 19 |
| Distinti normalizzati | 844 | 19 |
| Primi valori originali | Aryabhata; Marc Aaronson; Paul G. Abel | Herschel 40-foot (1.26 m diameter); Rev John Michell's Gregorian reflector; Herschel "X Feet" or "Large 10 Feet" |

- Query: `T19`; task: `fZprCznG_IIT2PW_gp3cCCFG`; `ordinal=3` nella coda
  globale, assegnazione personale di Luca `2/140`.
- Colonna sorgente: `mentor:5a708babc868a712fd72bb9e:0`;
  tabella: `5a708babc868a712fd72bb9e`.
- Colonna candidata: `mentor:5a70c4c2c868a712fd77f169:0`;
  tabella: `5a70c4c2c868a712fd77f169`.
- Fonte sorgente: <http://dbpedia.org/resource/List_of_astronomers?dbpv=2016-10&nif=table&ref=0_1>.
- Fonte candidata: <http://dbpedia.org/resource/List_of_largest_optical_telescopes_in_the_18th_century?dbpv=2016-10&nif=table&ref=1_2>.
- Voto umano di Luca già salvato: **0 — non rilevante per il join**,
  originale 0, revisione 0; letto il 19 dicembre 2026. Nessun giudizio scritto
  o modificato durante questa registrazione.

### Luca · riferimento in chat 6/140 · Antibiotici e antiretrovirali

Registrata il 19 dicembre 2026. **Settima assegnazione personale di Luca**,
riconosciuta dai contenuti; il riferimento in chat 6/140 è il contatore dei
completati mostrato dalla UI durante l'avanzamento.

**Motivo d'interesse indicato da Luca:** «antibiotici simili a antiretrovirali
(stessa ragione di prima, ma do score 1)». Come per astronomi/telescopi,
interessa l'utilità di trovare tabelle correlate oltre al confronto diretto
delle colonne. In questo caso Luca assegna **1**, diversamente dallo 0 del
caso precedente. La nota registra la valutazione dell'annotatore senza
aggiungere una motivazione di join non fornita o cambiare la rubrica.

| | Sorgente | Candidata |
|---|---|---|
| Tabella | List of antibiotics | Fixed-dose combination (antiretroviral) |
| Colonna | Generic name \| Generic Name | Drug Names (INN) |
| Righe dati della tabella | 141 | 15 |
| Distinti normalizzati | 139 | 15 |
| Primi valori originali | Amikacin; Gentamicin; Kanamycin; Neomycin | lamivudine + zidovudine; lopinavir + ritonavir; abacavir + lamivudine + zidovudine; abacavir + lamivudine |

- Query: `T18`; task: `GOtkRCO6Ekk9tQpwtjNrkA13`; `ordinal=18` nella coda
  globale, assegnazione personale di Luca `7/140`.
- Colonna sorgente: `mentor:5a70b301c868a712fd768a5d:0`;
  tabella: `5a70b301c868a712fd768a5d`.
- Colonna candidata: `mentor:5a709f5ac868a712fd74abd2:1`;
  tabella: `5a709f5ac868a712fd74abd2`.
- Fonte sorgente: <http://dbpedia.org/resource/List_of_antibiotics?dbpv=2016-10&nif=table&ref=2_2>.
- Fonte candidata: <http://dbpedia.org/resource/Fixed-dose_combination_(antiretroviral)?dbpv=2016-10&nif=table&ref=0_1>.
- Voto comunicato in chat e già salvato da Luca: **1**, revisione 0;
  letto il 19 dicembre 2026. Nessun giudizio scritto o modificato durante
  questa registrazione.

### Luca · riferimento in chat 14/140 · Astronomi e minerali meteoritici

Registrata il 19 dicembre 2026. **Quindicesima assegnazione personale di Luca**,
secondo la convenzione del contatore UI già verificata nei casi precedenti.

**Motivo d'interesse indicato da Luca:** «stessa ragione» dei casi precedenti:
il recupero di tabelle tematicamente correlate può essere utile per la demo
anche quando la correlazione non equivale alla joinabilità delle colonne.
Qui la sorgente contiene nomi di astronomi e la candidata nomi di minerali
meteoritici. Non è stato comunicato un nuovo score in chat; al momento della
lettura non risulta ancora un voto salvato per questa coppia. Non si eredita
automaticamente lo score 1 del caso precedente.

| | Sorgente | Candidata |
|---|---|---|
| Tabella | List of astronomers | List of meteorite minerals |
| Colonna | Name | Names |
| Righe dati della tabella | 854 | 49 |
| Distinti normalizzati | 844 | 49 |
| Primi valori originali | Aryabhata; Marc Aaronson; Paul G. Abel; Marcelo Gleiser | Akimotoite; Alabandite; Allabogdanite; Antitaenite |

- Query: `T19`; task: `FqChcjRTgPHYnc0e6q_z5zPS`; `ordinal=42` nella coda
  globale, assegnazione personale di Luca `15/140`.
- Colonna sorgente: `mentor:5a708babc868a712fd72bb9e:0`;
  tabella: `5a708babc868a712fd72bb9e`.
- Colonna candidata: `mentor:5a70d1b4c868a712fd792016:0`;
  tabella: `5a70d1b4c868a712fd792016`.
- Fonte sorgente: <http://dbpedia.org/resource/List_of_astronomers?dbpv=2016-10&nif=table&ref=0_1>.
- Fonte candidata: <http://dbpedia.org/resource/List_of_meteorite_minerals?dbpv=2016-10&nif=table&ref=1_2>.
- Nessun giudizio scritto o modificato durante questa registrazione.

### Luca · riferimento in chat 17/140 · Codici aeroportuali senza overlap esatto

Registrata il 19 dicembre 2026. **Diciottesima assegnazione personale di Luca**,
secondo la convenzione del contatore UI dei casi precedenti.

**Motivo d'interesse indicato da Luca:** «match pure senza corrispondenze tra
i record». La sorgente contiene codici IATA di aeroporti tedeschi; la candidata
codici aeroportuali dell'area di Montréal, con intestazione ICAO/TC LID/IATA.
Il confronto dei distinti normalizzati delle celle complete conferma
**zero valori esattamente in comune**. Si registra il caso come esempio di
match segnalato dall'annotatore senza overlap esatto; non si afferma che esista
un join con righe abbinate o che i diversi namespace siano intercambiabili.

| | Sorgente | Candidata |
|---|---|---|
| Tabella | List of airports in Germany | List of airports in the Montreal area |
| Colonna | IATA | ICAO/TC LID/IATA |
| Righe dati della tabella | 102 | 5 |
| Distinti normalizzati | 66 | 4 |
| Esempi di celle originali non vuote | AAH; AOC; AGB | CTT2; CTA7; CYCV (YCV) |

- Query: `T12`; task: `o4AlEKwkQ8KQIDyurZV3ive0`; `ordinal=51` nella coda
  globale, assegnazione personale di Luca `18/140`.
- Colonna sorgente: `mentor:5a708f39c868a712fd72f8f0:3`;
  tabella: `5a708f39c868a712fd72f8f0`.
- Colonna candidata: `mentor:5a7095b9c868a712fd73a36b:1`;
  tabella: `5a7095b9c868a712fd73a36b`.
- Fonte sorgente: <http://dbpedia.org/resource/List_of_airports_in_Germany?dbpv=2016-10&nif=table&ref=1_2>.
- Fonte candidata: <http://dbpedia.org/resource/List_of_airports_in_the_Montreal_area?dbpv=2016-10&nif=table&ref=3_2>.
- Voto umano di Luca già salvato: **1**, revisione 0; letto il 19 dicembre
  2026. Nessun giudizio scritto o modificato durante questa registrazione.

### Luca · riferimenti in chat 19, 21, 25, 34, 39, 41, 68, 70 e 71/140

Registrati il 19 dicembre 2026 come casi aggiuntivi per la demo. Il numero in chat segue il contatore UI; task e assegnazione personale restano conservati per evitare ambiguità.

| Chat | Coppia | Motivo indicato | Hit tra distinti normalizzati |
|---:|---|---|---:|
| 19 | `Megacity · Continent` / `Independence · Continent` | Valori molto comuni che possono distrarre il modello. | 3 (`Africa`, `Asia`, `Europe`) |
| 21 | `Aida · Voice type` / `List of compositions by Giuseppe Verdi · Remarks` | Colonne non joinabili, ma tematicamente simili (Aida/Verdi). | 0 |
| 25 | `88 modern constellations in different languages · French` / `Redoutable-class submarine (1931) · Name` | Colonne non joinabili, ma comunque nella stessa lingua. | 3 (`Persée`, `Phénix`, `Pégase`) |
| 34 | `List of astronomers · Name` / `List of lunar features · Eponym` | Molto simili semanticamente (astronomi/luna), ma con significati diversi. | 4 (`Alexis Bouvard`, `Johann Hieronymus Schröter`, `Johann Palitzsch`, `Walter Baade`) |
| 39 | `List of current United States senators · State` / elezione federale australiana · `Party` | Caso “Sex Party”: campo politico dello stesso dominio. | 0 |
| 41 | `List of airports in Germany · IATA` / `List of airports in Mexico · ICAO` | Nessun valore in comune, eppure dominio totalmente joinabile (aeroporti). | 0 |
| 68 | `List of commonly available chemicals · Chemical name` / `Abundance of elements in Earth's crust · Element` | Colonne molto simili; verificata la presenza di hit. | 3 (`bismuth`, `carbon`, `copper`) |
| 70 | `88 modern constellations in different languages · French` / `Brithenig · French` | Il modello riconosce la lingua francese. | 0 |
| 71 | `Period 5 element · Chemical element` / `Group 7 element · Element` | Colonne non joinabili, ma contenuto indicato come spaziale. | 0 |

Gli hit sono stati calcolati sulle liste complete dei distinti normalizzati del lookup Parquet e non modificano i giudizi M7. Task, nell’ordine: `Pk2PG4Zd5l2VCzfLWV8WY7EP`, `McZrGV9l0-hrd2IUh9cn6l0w`, `F4hAdsg656wXmvaEvkz3HLWK`, `vqX5arUux2cIufwVJHQRCrvk`, `UdqX-_6MO9SZn2ouIAkI8ods`, `jvIf4DNn6sJz222QIzLgKzhn`, `PO81rA494bVlOUyWKuh_vfHf`, `K3RKvkh3ImCUaXnayY5mUn4L`, `DSqhqi9FQm37cdbX2lwjKk82`.
