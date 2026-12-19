# Proposta di pulizia di docs · 19 dicembre 2026

Aggiornamento: proposta approvata con le modifiche richieste dal gruppo.
Architettura, validazione, fonti didattiche, allegato e report sono ora in
`docs/archive/`; in `docs/` restano quattro documenti correnti. Il testo sotto
conserva la proposta originaria, non stabilisce obblighi di consultazione.

**Solo proposta: nessun documento eliminato o spostato.** Esaminati i documenti
attuali, le intestazioni e i riferimenti da AGENTS, README, contratti e roadmap,
dopo l'integrazione della PR #6 di Forest con il lavoro M1/M2a.

Il problema principale è la dispersione fra guide, stato corrente e checkpoint,
non la presenza di molti file privi di contenuto utile. Propongo tre
accorpamenti e quattro archiviazioni. Non eliminerei direttamente le evidenze.

## File eliminabili dopo aver trasferito il contenuto utile

| File in docs | Proposta | Perché e condizione prima della rimozione |
|---|---|---|
| `EVALUATION_FLOW.md` | Incorporare il diagramma Mermaid e le note essenziali in `ROADMAP.md`, poi eliminare il file separato | Descrive lo stesso processo governato dalla roadmap. Conservare il diagramma prima delle milestone e aggiornare i riferimenti di AGENTS, README, EVALUATION_DESIGN e VALIDATION. |
| `DATA_ANALYSIS.md` | Trasferire definizioni/denominatori delle metriche del corpus in una sezione di `VALIDATION.md`, poi eliminare il file separato | È una breve specifica metodologica, non un report di risultati. Le definizioni sono utili ma possono avere un solo riferimento canonico. Conservare la distinzione tra probe storici con seed e nuove query manuali; aggiornare AGENTS, ARCHITECTURE, PRD e README. Non sostituirlo con il solo report storico del 13 dicembre. |
| `LEGGIMI-MENTOR.md` | Integrare le istruzioni ancora valide nella sezione trasferimento/ripristino di `README.md`; eliminare la copia locale solo dopo verifica | È locale e non tracciato, quindi non va incluso né cancellato incidentalmente da un commit. Il riferimento a PR #5 non ancora integrata è superato; le istruzioni su ZIP, backup, UUID e timestamp conservano invece valore. Prima di accorpare, verificare insieme anche `scripts/transfer/`, anch'essa locale/non tracciata. |

Queste sono eliminazioni di file autonomi dopo accorpamento, non cancellazioni
del contenuto unico. Se si desidera soltanto cancellare senza alcun trasferimento
di contenuti, non propongo per ora nessuno di questi tre file.

## File da togliere dall'elenco operativo, conservandoli in archivio

| File | Destinazione proposta | Motivo |
|---|---|---|
| `EVALUATION_M1A_20261218.md` | `docs/archive/evaluation/` | Checkpoint concluso e parziale; M1b ha completato i controlli mancanti. Serve come provenienza, non come stato corrente. |
| `EVALUATION_M1B_20261219.md` | `docs/archive/evaluation/` | Attestazione M1 conclusa con comandi, dati e limiti. Conservare il collegamento al JSON originale. |
| `EVALUATION_M2A_20261219.md` | `docs/archive/evaluation/`, dopo che la proposta M2b è recepita nella roadmap/configurazione | I risultati sul campione sono storici e vanno preservati; la proposta full è ancora operativa e non deve diventare difficile da trovare. |
| `ANALYSIS_RESULTS_20261213.md` | `docs/archive/analysis/` | Report della campagna precedente, con snapshot, ranking e giudizi diversi. Importante per la provenienza; non è il protocollo della nuova campagna. |

Spostare questi quattro documenti richiede aggiornare sia i collegamenti entranti
sia quelli relativi contenuti nei documenti, inclusi JSON, grafici e riferimenti
fra report. Non modificare i file dei risultati originali per adeguarli alla
nuova campagna. La cronologia Git da sola non sostituisce un archivio navigabile.

## Documenti da mantenere

- `README.md`: ambiente, avvio, trasferimento, comandi; indice breve verso stato e contratti.
- `ROADMAP.md`: stato corrente, milestone, decisioni e diagramma del processo.
- `PRD.md`: requisiti del prodotto, distinti dal protocollo sperimentale.
- `ARCHITECTURE.md`: contratti dei dati, componenti, indici, API e anteprima.
- `VALIDATION.md`: correttezza, prove operative e definizioni delle metriche del corpus.
- `SOURCE_DISCOVERY.md`: relazione con la consegna e le lezioni; utile per questo progetto accademico.
- `EVALUATION_DESIGN.md`: protocollo della nuova campagna; non sostituibile dalla sola tabella delle milestone.
- `02_allegato_matematico_v2_1.md`: formule e dimostrazioni necessarie alla futura M8; non è inutile perché contiene un numero di versione.

## Sezioni da snellire senza eliminare interi documenti

Nel README tenere in primo piano l'Explorer web corrente e spostare i comandi
V1/V2 storici in una sezione chiaramente separata o nell'archivio. Farlo solo
conservando i riferimenti alle implementazioni ancora presenti: il codice
Streamlit storico non è stato ritirato da questa integrazione.

In VALIDATION distinguere il protocollo corrente dai resoconti datati di pilot
KG, Ollama e demo. I resoconti possono andare nell'archivio con le proprie
evidenze; il protocollo corrente deve restare accessibile. Evitare di mantenere
in più guide un riepilogo numerico del metodo che possa divergere da
EVALUATION_DESIGN e dalla configurazione.

Risultato proposto: **otto documenti operativi nella root di docs**, quattro
report conservati in archivio e tre file autonomi assorbiti (uno dei quali è
solo locale). La riduzione riguarda la navigazione, senza perdere risultati,
istruzioni di ripristino o contenuti accademici.

Prima di attuare: approvare l'elenco, trasferire i contenuti, aggiornare i link,
verificare riferimenti/ancore e comandi correnti, quindi eseguire un commit
dedicato alla pulizia. Questa integrazione non esegue tale riorganizzazione.
