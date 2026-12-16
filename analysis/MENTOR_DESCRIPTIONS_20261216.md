# Prima verifica delle descrizioni Mentor full · 16 dicembre 2026

L'export ricevuto dal server è in `data/processed/semantic/mentor-full-02/`, con `profiles.parquet` e `report.json`. È associato allo snapshot lessicale omonimo. Il report identifica Qwen2.5 1.5B Instruct Q4_K_M, modalità `equivalent` e formato `mentor-ollama-profile-v2`.

## Integrità e copertura

Lo SHA-256 dei profili coincide con il report. Coincidono anche gli hash del manifest lessicale, del manifest degli input e del Parquet degli input. Gli ID delle tre categorie sono disgiunti e coprono esattamente i 550.271 ID degli input locali. Gli ID dei profili sono univoci e le esclusioni coincidono con gli input anche per motivo.

| Esito | Tabelle | Quota del corpus |
|---|---:|---:|
| Con descrizione | 541.945 | 98,49% |
| Escluse per copertura | 7.501 | 1,36% |
| Pendenti | 825 | 0,15% |

Tra le 542.770 tabelle idonee la copertura è **99,85%**. Tra le escluse, 7.400 superano il 50% di posizioni dati mancanti e 101 sono senza dati. Tra le pendenti, 651 riportano «Output Ollama incompleto» e 174 errori di parsing JSON. Il report mantiene lo stato `incomplete`. Lo ZIP contiene il solo export e il relativo report. La verifica della selezione ha usato gli ID degli input locali, dato che `selection.json` e il checkpoint del server sono assenti dallo ZIP.

| Colonne | Profili | Pendenti | Quota pendente tra le idonee |
|---|---:|---:|---:|
| 1–4 | 428.956 | 394 | 0,09% |
| 5–8 | 94.238 | 295 | 0,31% |
| 9 o più | 18.751 | 136 | 0,72% |

Tutti i profili hanno origine `ollama`. Le 541.945 descrizioni e le 2.301.650 etichette di colonna sono valorizzate. Numero e sequenza degli ID di colonna concordano con gli input in tutti i profili. La descrizione mediana ha 13 parole, con 7 al decimo percentile e 24 al novantesimo, contando i token separati da spazi.

## Controllo qualitativo

Ho estratto 20 ID uniformemente dai profili e altri 5 dalle tabelle con almeno 9 colonne. Per riprodurre le estrazioni, usare la stessa istanza Python `random.Random(42)` e chiamare `sample` prima sui 541.945 ID ordinati lessicograficamente e poi sugli ID ordinati dei profili con almeno 9 colonne. Ho confrontato descrizioni ed etichette con contesto, intestazioni e righe di esempio dei blocchi `legacy_blocks` del derivato locale. Il controllo è esplorativo e non stima un tasso di errori fattuali o la qualità del ranking.

| Tabella | Osservazione |
|---|---|
| `5a7090a8c868a712fd73197b` | La descrizione identifica le apparizioni televisive di Laura Leighton. Titolo, ruolo e note sono coerenti con le righe. |
| `5a709ed6c868a712fd749ec7` | «List of Top Gear episodes» identifica il tema, ma lascia fuori recensioni, servizi e ospiti, già esplicitati nelle intestazioni. |
| `5a70aed1c868a712fd762a91` | Il 52,3% è presente, ma «won the Republican Party nomination» scambia un risultato elettorale per una nomina di partito. |
| `5a7091d8c868a712fd73301f` | La descrizione introduce anno 2019, elezioni locali e percentuali di swing. L'input identifica la circoscrizione parlamentare, contiene voti e la parola «Swing» senza percentuali. |
| `5a70a4fdc868a712fd75440a` | Nel caso Anne Keothavong la descrizione si ferma al 2002 sebbene i blocchi mostrino anni successivi. Alcune etichette, tra cui «Team 1» e «Team 2», sono assegnate a colonne con intestazioni annuali. |
| `5a70c202c868a712fd77b93a` | Nel caso Rockchip la descrizione è in cinese, con etichette miste, e riassume il blocco CPU lasciando fuori GPU e memoria. |

La copertura è alta e diversi profili identificano correttamente il tema della tabella. La revisione ha però rilevato dettagli fattuali fuorvianti e perdita di informazione nei profili delle tabelle larghe. L'effetto sul recupero semantico resta da misurare.
