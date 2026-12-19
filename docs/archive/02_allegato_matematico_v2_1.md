# Joinable Table Search — allegato matematico

**Versione 2.1 — aggiornamento mirato, sostituisce la v2.0 · 18 dicembre 2026**

Compagno della [roadmap](../ROADMAP.md) e del [disegno operativo](../EVALUATION_DESIGN.md). Aggiornamento del setup: query scelte manualmente dal gruppo, 2 numeriche nel test, disponibilità di almeno 430 candidate distinte, pool annotato di 400. La scelta manuale non modifica il disegno casuale dell’audit umano. Questa versione elimina l'inferenza sul corpus non esplorato, il doppio campionamento inferenziale, il secondo giudice LLM, l'allocazione di Neyman e le tecniche di calibrazione avanzate. Rimangono Horvitz–Thompson (HT), correzione PPI, quattro intervalli ipergeometrici e Bonferroni. Tutti gli esempi numerici sono illustrativi e non risultati del dataset.

## 1. Popolazione e obiettivo dell'inferenza

Siano $Q=20$ le query di test scelte manualmente dal gruppo e congelate, di cui 2 numeriche. Non sono un campione probabilistico del corpus. Per ogni query $q$ definiamo:

- $\Omega_q$: tutte le colonne ammissibili del corpus (non vuote, esclusa la tabella sorgente).
- $H_{0q}$: unione deduplicata dei top-30 disponibili dei tre motori, ammettendo ranking corti o vuoti.
- $H_{1q}$: espansione esterna a tutta $H_{0q}$, target $400-|H_{0q}|$. Quote obiettivo 75% motori ai rank 31–500, 20% grafo/cluster esterni all’unione dei top-500, 5% residuo esterno a entrambi. Strati di appartenenza disgiunti, colonne estratte uniformemente senza reinserimento; regole complete nel disegno operativo.
- $U_q$: unione deduplicata delle candidate valide delle fonti abilitate dopo le esclusioni; screening obbligatorio $|U_q|\ge430$. Non sommare le lunghezze delle liste. Questa soglia non è la dimensione del pool annotato e non garantisce rilevanza.
- $C_q=H_{0q}\cup H_{1q}$: pool di valutazione, target $|C_q|=400$. Tutte le coppie del pool sono giudicate automaticamente da GPT Terra tramite Batch API.
- $A_{eqk}$: top-k del motore $e$ per la query $q$, con $A_{eqk}\subseteq C_q$ per i k valutati.

L'unità statistica $i=(q,\text{candidate\_column\_id})$ è una coppia query–colonna, non una tabella. Il pool globale $C$ è l'unione disgiunta delle coppie dei diversi $C_q$, con $M=|C|\simeq8000$. I pool, i ranking e le query vengono fissati prima dell'audit. Le eventuali estrazioni casuali per costruire $H_1$ non costituiscono un livello di inferenza: condizioniamo ai pool effettivamente ottenuti. Per lo strato di costruzione $h$ registriamo $N_h,n_h,\pi_h=n_h/N_h$. Il residuo è ignoto per rilevanza ma identificabile e contabile. Le $\pi_h$ descrivono l'estrazione del pool: non pesano le metriche e non si moltiplicano per le $\rho_i$ dell'audit. Fonti diverse possono cambiare l'ampiezza degli IC, non la procedura condizionale con quattro IC ipergeometrici e Bonferroni.

Per ogni $i\in C$:

$$Y_i\in\{0,1\}\quad\text{vera rilevanza secondo la rubrica umana},$$

$$f_i\in\{0,1\}\quad\text{predizione congelata di GPT Terra}.$$

Gli umani sono assunti corretti rispetto alla rubrica. Le etichette $Y_i$ sono fisse ma sconosciute salvo nelle coppie auditate (di seguito, audit). L'LLM può commettere errori sistematici: non serve assumerlo corretto, calibrato o indipendente tra coppie. Il pilot non fa parte delle stime di test.

Totali di interesse:

$$R_q=\sum_{i\in C_q}Y_i,\qquad T_{eqk}=\sum_{i\in A_{eqk}}Y_i,$$

$$R=\sum_q R_q,\qquad T_{ek}=\sum_q T_{eqk}.$$

La pooled recall (candidate-set recall) usa $R_q$ o $R$, non il numero di rilevanti dell'intero corpus. Le candidate fuori $C_q$ rimangono non giudicate. Se tutti i risultati del top-k sono in $C_q$, la recall vera sull'intero corpus, quando definita, è minore o uguale alla vera pooled recall. Questa relazione riguarda le quantità vere, non una loro stima puntuale rumorosa.

### Quali fonti di incertezza restano?

| Fonte | Trattamento |
|---|---|
| Costruzione del pool e rilevanti esterni | Esclusa dal target inferenziale; limite dichiarato |
| Selezione delle 20 query | Condizioniamo alle query fissate; nessuna generalizzazione inferenziale |
| Errori del giudice automatico | Unica fonte di incertezza quantificata dai CI, mediante campionamento umano |

Non ci sono due fasi di HT nell'inferenza scelta. Condizionatamente a $C$, ogni coppia del pool riceve una predizione automatica con probabilità 1: questo censimento è distinto dalle $\pi_h$ usate prima per costruire il pool. Non è un censimento umano né del corpus.

## 2. Disegno campionario umano: quattro gruppi

Definiamo $A_q=A_{Lq,10}\cup A_{Sq,10}\cup A_{Iq,10}$, unione dei top-10 (non dei top-30). I gruppi globali $G_1,\ldots,G_4$ sono disgiunti ed esaustivi nel pool $C$.

| Gruppo | Dominio | $f_i$ | Audit iniziale $m_g$ |
|---|---|---:|---:|
| G1 | $i\in A_q$ | 1 | 125 |
| G2 | $i\in A_q$ | 0 | 100 |
| G3 | $i\notin A_q$ | 1 | 100 |
| G4 | $i\notin A_q$ | 0 | 125 |
| Totale | | | 450 |

I gruppi G3/G4 includono sia rank 11–30 che candidate di H1. Non confondere G con H. I restanti 50 dei 500 atti umani sono 10 esempi few-shot e 40 giudizi di pilot/validazione.

Per ciascun gruppo definiamo $M_g=|G_g|$, $S_g\subseteq G_g$ campione umano, $m_g=|S_g|$, $x_g=\sum_{i\in S_g}Y_i$ e $K_g=\sum_{i\in G_g}Y_i$ (vero totale sconosciuto). Il campione complessivo è $S=\bigcup_g S_g$. Le quote vengono fissate prima di osservare le etichette umane di test; se $M_g$ è inferiore alla quota, censire e redistribuire l'eccedenza. Estrarre casualmente senza reinserimento in ciascun gruppo, indipendentemente dagli altri. Tutti i gruppi non vuoti devono avere $m_g>0$.

La probabilità di inclusione umana è nota:

$$\rho_i=\frac{m_g}{M_g},\qquad i\in G_g.$$

Se $m_g=M_g$ è un censimento: $\rho_i=1$. Nessuna probabilità dipende da giudizi umani di test già visti. Le quote non sono una stima della probabilità di rilevanza. Se servono seconde letture, devono rientrare nel budget umano e il numero di coppie di audit va fissato prima dell'estrazione. Non sostituire i casi irrisolti con casi più facili; gestire esplicitamente le etichette umane mancanti (vedi §9).

## 3. Stimatore puntuale unico: HT + PPI

Per un vettore di coefficienti noti $a_i$, fissato prima dell'audit, vogliamo stimare la quantità additiva

$$T(a)=\sum_{i\in C} a_i Y_i.$$

Usiamo l'identità $Y_i=f_i+(Y_i-f_i)$ e il residuo $e_i=Y_i-f_i\in\{-1,0,1\}$. Lo stimatore per differenza, ispirato alla Prediction-Powered Inference, è

$$\boxed{\widehat T(a)=\sum_{i\in C}a_if_i+\sum_{i\in S}\frac{a_i(Y_i-f_i)}{\rho_i}.}$$

Il primo termine è interamente noto; il secondo stima gli errori con Horvitz–Thompson. La somma può essere implementata per gruppo:

$$\widehat T(a)=\sum_{i\in C}a_if_i+\sum_g\frac{M_g}{m_g}\sum_{i\in S_g}a_i(Y_i-f_i).$$

### Dimostrazione della non distorsione

Sia $Z_i$ l'indicatore che la coppia $i$ è selezionata per l'audit. Condizionatamente a $C$, ai ranking, a $f$ e ai gruppi congelati, $E[Z_i]=\rho_i$. Pertanto

$$\begin{aligned}
E[\widehat T(a)]&=\sum_i a_i f_i+\sum_i \frac{a_i(Y_i-f_i)E[Z_i]}{\rho_i}\\
&=\sum_i a_i f_i+\sum_i a_i(Y_i-f_i)\\
&=T(a).
\end{aligned}$$

Non richiede errori medi nulli né omogenei tra query, fonti o motori. La garanzia riguarda i totali additivi, non i rapporti, né le etichette individuali. L'uso di un LLM accurato può ridurre la varianza, ma non garantisce IC stretti.

### Semplificazione per il totale dei rilevanti

Se $a_i=1$, all'interno di ogni gruppo $f_i=c_g$ è costante (0 o 1). Quindi

$$\begin{aligned}
\widehat K_g&=M_gc_g+\frac{M_g}{m_g}(x_g-m_gc_g)\\
&=M_g\frac{x_g}{m_g}.
\end{aligned}$$

$$\boxed{\widehat R=\sum_g M_g\frac{x_g}{m_g}.}$$

In questo caso PPI coincide con HT stratificato sulle vere etichette umane; il contributo del giudice automatico consiste nel creare gruppi informativi. Per un top-k di un singolo motore, una singola query o DCG, $a_i$ non è costante nel gruppo: usare la formula generica, non applicare meccanicamente il tasso medio $x_g/m_g$ a ogni sottogruppo. Quest'ultimo approccio presumerebbe omogeneità degli errori.

### Esempio numerico completo (8.000 coppie)

| Gruppo | $M_g$ | $m_g$ | $x_g$ | $\widehat K_g$ |
|---|---:|---:|---:|---:|
| G1 | 260 | 125 | 110 | 228,8 |
| G2 | 140 | 100 | 10 | 14 |
| G3 | 740 | 100 | 80 | 592 |
| G4 | 6.860 | 125 | 0 | 0 |
| Totale | 8.000 | 450 | 200 | 834,8 |

L'LLM aveva trovato 260+740=1.000 rilevanti. Falsi positivi stimati = 179,2; falsi negativi stimati = 14. Totale corretto = 1.000−179,2+14 = 834,8. Lo zero di G4 è una stima, non prova dell'assenza di falsi negativi.

### Varianza (facoltativa, non necessaria agli IC esatti)

Per $z_i=a_i(Y_i-f_i)$ e varianza finita $S_{z,g}^2$ nel gruppo, la varianza condizionale è

$$\operatorname{Var}(\widehat T(a))=\sum_g M_g^2\left(1-\frac{m_g}{M_g}\right)\frac{S_{z,g}^2}{m_g}.$$

Si può sostituire $S^2$ con la varianza campionaria se $m_g\ge2$. Per un gruppo censito il termine è zero. Non costruire IC normali quando gli errori sono rari e la varianza stimata è zero: la procedura ufficiale è quella esatta del §4. Non serve ottimizzare Neyman.

## 4. Quattro intervalli ipergeometrici di base

L'audit è un campionamento casuale semplice senza reinserimento da una popolazione finita con etichette binarie. Quindi

$$X_g\sim\operatorname{Hypergeom}(M_g,K_g,m_g),$$

$$P_{K_g}(X_g=x)=\frac{\binom{K_g}{x}\binom{M_g-K_g}{m_g-x}}{\binom{M_g}{m_g}}.$$

Vogliamo un intervallo esatto per il parametro intero sconosciuto $K_g$, dato $x_g$.

### 4.1 Bonferroni

Fissiamo $\alpha=0.05$. Se tutti i quattro gruppi sono non vuoti e non censiti, assegniamo

$$\alpha_g=\alpha/4=0.0125.$$

Ogni intervallo individuale ha copertura almeno $1-\alpha_g=98.75\%$, con probabilità di coda $\alpha_g/2=0.00625$. Si può mantenere questa divisione anche quando alcuni gruppi sono censiti o vuoti; in alternativa dividere fra i soli gruppi non censiti e non vuoti (scelta determinata prima dell'audit, in base alle dimensioni). Per un gruppo censito $[L_g,U_g]=[x_g,x_g]$; vuoto $[0,0]$. Se un gruppo non vuoto non ha audit (violazione del protocollo), l'intervallo logico è $[0,M_g]$ ma la stima HT non è identificata.

### 4.2 Inversione numerica

Il supporto del parametro compatibile con i dati è

$$x_g\le K_g\le M_g-m_g+x_g.$$

Definiamo l'insieme dei valori non rifiutati dai due test di coda:

$$\mathcal K_g=\{K:\ P_K(X_g\ge x_g)\ge\alpha_g/2,\quad P_K(X_g\le x_g)\ge\alpha_g/2\}.$$

Prendere $L_g=\min\mathcal K_g$, $U_g=\max\mathcal K_g$. Le distribuzioni sono discrete: il livello effettivo può essere maggiore del nominale. L'inclusione delle uguaglianze è conservativa.

Implementazione di riferimento, sufficiente per gruppi di poche migliaia di unità:

```python
import numpy as np
from scipy.stats import hypergeom


def hypergeom_ci(M, m, x, alpha):
    assert 0 <= x <= m <= M and 0 < alpha < 1
    if M == 0:
        return 0, 0
    if m == 0:
        return 0, M
    if m == M:
        return x, x
    K = np.arange(x, M - m + x + 1, dtype=np.int64)
    accepted = K[(hypergeom.sf(x - 1, M, K, m) >= alpha / 2)
                 & (hypergeom.cdf(x, M, K, m) >= alpha / 2)]
    if not len(accepted):
        raise ArithmeticError('Empty hypergeometric confidence set')
    return int(accepted[0]), int(accepted[-1])
```

La `sf(x-1)` calcola $P(X\ge x)$ senza sottrazione numericamente instabile. Non sostituire l'ipergeometrica con la binomiale nel calcolo ufficiale; la ricerca binaria è facoltativa.

### 4.3 Intervallo sul totale del pool

Applicando la funzione ai dati dell'esempio precedente con $\alpha_g=0.0125$, si ottiene:

| Gruppo | Stima | IC 98,75% |
|---|---:|---:|
| G1 | 228,8 | [212, 240] |
| G2 | 14 | [10, 21] |
| G3 | 592 | [511, 653] |
| G4 | 0 | [0, 270] |

Poiché $R=\sum_g K_g$, sommiamo gli estremi:

$$\boxed{IC_R=[733,1184],\qquad\widehat R=834.8.}$$

Questi estremi sono stati verificati con SciPy. L'intervallo non deve essere necessariamente simmetrico attorno alla stima puntuale.

### 4.4 Perché la copertura è almeno il 95%?

Definiamo l'evento $E=\bigcap_g\{L_g\le K_g\le U_g\}$. Per Bonferroni (union bound),

$$P(E^c)\le \sum_g P(K_g\notin[L_g,U_g])\le\sum_g\alpha_g\le0.05.$$

Quindi $P(E)\ge0.95$. Non è necessaria l'indipendenza dei singoli IC. Tutti i limiti derivati logicamente da $E$ valgono simultaneamente sullo stesso evento. Questa proprietà permetterà di ottenere gli IC di tutti i motori e metriche senza ulteriori correzioni di Bonferroni. Non significa che gli intervalli siano stretti o che la vera rilevanza delle singole coppie sia stata determinata.

## 5. Come ottenere limiti per qualunque somma pesata

Abbiamo quattro intervalli sui totali dei gruppi, ma servono anche limiti sul top-k di ciascun motore, sul totale di ciascuna query e sul DCG. Non serve calcolare altri intervalli probabilistici: si ricavano **limiti deterministici compatibili con gli IC di base e con le etichette umane certe**.

Per ogni gruppo $g$, chiamiamo $U_g^{obs}=G_g\setminus S_g$ l'insieme non verificato (distinto dall'estremo superiore $U_g$) e $d_g=M_g-m_g$ la sua cardinalità. Il numero di rilevanti non auditati deve essere compreso fra

$$\ell_g=\max(0,L_g-x_g),\qquad u_g=\min(d_g,U_g-x_g).$$

Prendiamo qualunque vettore di pesi noti $a_i\ge0$. I contributi delle coppie auditate sono esatti:

$$b_g(a)=\sum_{i\in S_g}a_iY_i.$$

Ordiniamo in modo crescente i $d_g$ pesi delle coppie non verificate, inclusi gli zeri fuori dal dominio di interesse:

$$a_{g,(1)}\le\cdots\le a_{g,(d_g)}.$$

Nel caso pessimistico assegniamo i soli $\ell_g$ rilevanti ai pesi più piccoli. Nel caso ottimistico assegniamo gli $u_g$ rilevanti ai pesi maggiori. Poiché i pesi sono non negativi, questi sono gli estremi possibili della somma nel gruppo:

$$\boxed{L_g(a)=b_g(a)+\sum_{j=1}^{\ell_g}a_{g,(j)},\qquad U_g(a)=b_g(a)+\sum_{j=d_g-u_g+1}^{d_g}a_{g,(j)}.}$$

La somma vuota vale zero. Il limite complessivo è

$$\boxed{L(a)=\sum_g L_g(a),\qquad U(a)=\sum_g U_g(a).}$$

I limiti sono validi simultaneamente sullo stesso evento $E$. Possono essere conservativi quando si combinano più quantità: non occorre risolvere un problema di ottimizzazione intero globale.

### 5.1 Caso speciale: indicatori di appartenenza

Supponiamo che $a_i=1$ se la coppia appartiene al top-10 del motore lessicale (su tutte le query), 0 altrimenti. In un gruppo ci sono $v_g$ coppie non auditate appartenenti al dominio di interesse e $d_g-v_g$ fuori dal dominio. Allora

$$L_g(a)=b_g(a)+\max(0,\ell_g-(d_g-v_g)),$$

$$U_g(a)=b_g(a)+\min(v_g,u_g).$$

Esempio G1: $M_1=260,m_1=125,x_1=110,[L_1,U_1]=[212,240]$. Restano 135 coppie non verificate, di cui 102–130 rilevanti. Se 65 appartengono al top-10 del lessicale, le altre 70 non vi appartengono. Nel caso peggiore almeno 102−70=32 delle 65 devono essere rilevanti; nel migliore possono esserlo tutte e 65. Aggiungere i rilevanti già confermati nel top-10 all'interno di G1; ripetere per G2–G4 e sommare. G3/G4 hanno peso zero per il top-10.

Lo stesso procedimento con $a_i=\mathbf1\{q(i)=q\}$ dà limiti sul totale vero $R_q$ nella singola query, anche se il suo audit è piccolo o assente. Non assumiamo che il tasso di rilevanza della query sia uguale alla media del gruppo.

### 5.2 Pseudocodice generico

```python
import numpy as np


def weighted_bounds(groups, weights):
    # Ogni gruppo contiene M, m, x, L, U, lista di ID auditati con Y
    # e lista di ID non auditati. weights: mapping ID -> peso >= 0.
    low = high = 0.0
    for g in groups:
        d = len(g['unreviewed'])
        ell = max(0, g['L'] - g['x'])
        u = min(d, g['U'] - g['x'])
        assert 0 <= ell <= u <= d
        b = sum(weights.get(i, 0.0) * y for i, y in g['reviewed'])
        w = np.sort([weights.get(i, 0.0) for i in g['unreviewed']])
        low += b + w[:ell].sum()
        high += b + (w[d-u:].sum() if u else 0.0)
    return float(low), float(high)
```

La funzione si riusa per qualunque motore, query e k. Non chiamarla con pesi negativi (le differenze tra motori richiedono un adattamento o la sottrazione conservativa degli estremi). Non costruire altri IC ipergeometrici per ogni top-k.

## 6. Precision, pooled Recall e F1

Per il confronto principale $k=10$, $Qk=200$ posizioni per motore. Le posizioni possono essere mancanti: contribuiscono zero senza creare coppie fittizie. Il denominatore resta $Qk$; i risultati effettivi sono presenti nel pool. Usiamo quantità aggregate:

$$P_{e,k}=\frac{T_{ek}}{Qk},\qquad Recall_{e,k}^{pool}=\frac{T_{ek}}{R},\qquad F1_{e,k}^{micro}=\frac{2T_{ek}}{Qk+R}.$$

La precision aggregata coincide con la macro-media delle precision per query perché ogni query ha denominatore fisso k anche con posizioni mancanti. Recall micro non è la media delle recall individuali; F1 micro non è la media degli F1 individuali. Questo è il target concordato per ridurre l'instabilità di rapporti per query con audit scarso.

### 6.1 Stime puntuali

- $\widehat R$: formula semplificata del §3.
- $\widehat T_{ek}$: formula generica PPI con $a_i=\mathbf1\{i\in A_{eqk}\}$.
- Sostituire $T,R$ nelle formule delle metriche (plug-in). La non distorsione è garantita per i totali additivi e per la precision con denominatore fisso; non per recall e F1.

Per effetto del campionamento, $\widehat T$ potrebbe essere negativo o superare $\widehat R$ o $Qk$. Conservare le stime additive raw. Se serve un valore descrittivo vincolato, usare $\widetilde R=\mathrm{clip}(\widehat R,0,M)$ e $\widetilde T=\mathrm{clip}(\widehat T,0,\min(Qk,\widetilde R))$, dichiarando che questa proiezione può introdurre bias e non serve per costruire gli IC. Non sostituire silenziosamente le stime raw. Se il denominatore stimato è zero, la recall puntuale è non definita; riportare l'IC e l'instabilità.

### 6.2 Intervalli

Sia $[L_T,U_T]=[L(a),U(a)]$ ottenuto con §5, e $[L_R,U_R]=[\sum_g L_g,\sum_g U_g]$.

$$\boxed{CI_P=\left[\frac{L_T}{Qk},\frac{U_T}{Qk}\right].}$$

Per $R>0$ e $L_R>0$:

$$\boxed{CI_{Recall}=\left[\frac{L_T}{U_R},\min(1,\frac{U_T}{L_R})\right].}$$

$$\boxed{CI_{F1}=\left[\frac{2L_T}{Qk+U_R},\min(1,\frac{2U_T}{Qk+L_R})\right].}$$

Si possono rafforzare i limiti utilizzando $T\le R$ o costruendo direttamente l'intervallo per il numero di rilevanti fuori dal top-k con $a_i=1-\mathbf1\{i\in A_{eqk}\}$. Non è obbligatorio per l'implementazione minima. Se $L_R=0<U_R$, limite superiore recall = 1 (o 0 se $U_T=0$), e dichiarare la possibilità di recall non definita quando $R=0$. Se $U_R=0$, recall non definita. F1 ha denominatore positivo quando $Qk>0$ e vale 0 quando $R=T=0$.

Esempio ipotetico: $T\in[95,139]$, $R\in[733,1184]$. Allora precision IC = [47,5%,69,5%], pooled recall IC = [8,02%,18,96%], F1 IC = [13,73%,29,80%]. I limiti di T sono illustrativi; non si possono dedurre dai soli conteggi del §4 senza gli ID/rank e le etichette auditate.

Ripetere per tutti e tre i motori e per k=5,10. Non serve altro Bonferroni: gli intervalli sono conseguenze di $E$ e quindi hanno copertura simultanea almeno 95% condizionatamente al disegno. La conclusione non implica inferenza sull'intero corpus o su query future.

## 7. NDCG binaria: stima e intervallo

Per il motore $e$ e la query $q$:

$$DCG_{eqk}=\sum_{j=1}^k \frac{Y_{i(e,q,j)}}{\log_2(j+1)},$$

$$IDCG_{qk}=D_k(R_q),\qquad D_k(r)=\sum_{j=1}^{\min(r,k)}\frac{1}{\log_2(j+1)},$$

$$NDCG_{eqk}=DCG_{eqk}/IDCG_{qk},\qquad NDCG_{ek}^{macro}=Q^{-1}\sum_qNDCG_{eqk}.$$

La somma ideale dipende dal numero di veri rilevanti nel **pool comune della query**, non dal numero di rilevanti ritrovati da un motore nel proprio top-k. Per $R_q=0$ adottiamo la convenzione NDCG=0. Per $k=10$, se $R_q\ge10$, $IDCG=4.543559338\ldots$.

### 7.1 Stime puntuali

Per DCG, usare PPI con $a_i=1/\log_2(j+1)$ sulle coppie al rank j del motore e query considerati, 0 altrove. Per $R_q$, usare PPI con $a_i=\mathbf1\{q(i)=q\}$. Le stime sono additive e non distorte, ma il rapporto non lo è.

Se il numero di rilevanti è noto essere almeno k (per esempio almeno k etichette umane positive nella query, oppure il limite inferiore simultaneo $L_{R_q}\ge k$), IDCG è noto esattamente. Altrimenti usare $D_k$ sulla stima di $R_q$. Poiché il totale stimato può essere frazionario, estendere $D_k$ per interpolazione lineare tra interi: per $r\in[0,k)$, con $t=\lfloor r\rfloor$,

$$D_k(r)=D_k(t)+(r-t)/\log_2(t+2),$$

per $r\ge k$, $D_k(r)=D_k(k)$. Questo è soltanto un plug-in descrittivo. Per ottenere valori puntuali interpretabili conservare le stime raw e dichiarare la seguente proiezione: limitare $\widehat R_q$ alla regione fisica coerente con i giudizi già osservati (almeno i positivi umani, al massimo $|C_q|$ meno i negativi umani), calcolare IDCG, limitare $\widehat{DCG}$ a $[0,IDCG]$. Se IDCG stimato è 0, usare la convenzione NDCG=0 e segnalare l'instabilità se $R_q=0$ non è certo. La proiezione può introdurre bias. Non usare queste stime proiettate per gli IC. Riportare numero di query per cui il plug-in è instabile; l'IC rimane il risultato inferenziale.

### 7.2 Intervalli senza altri test statistici

1. Per ogni query $q$ applicare §5 con l'indicatore di query. Ottenere $R_q\in[L_{R_q},U_{R_q}]$.
2. Poiché $D_k$ è crescente, $IDCG\in[L_I,U_I]=[D_k(L_{R_q}),D_k(U_{R_q})]$. Qui i limiti di $R_q$ sono interi, quindi non serve interpolazione.
3. Per ogni motore e query applicare §5 con i pesi DCG (zeri per tutte le altre coppie). Ottenere $DCG\in[L_D,U_D]$.
4. Se $L_I>0$, trasformare gli estremi:

$$\boxed{CI_{NDCG,eqk}=\left[\frac{L_D}{U_I},\min(1,\frac{U_D}{L_I})\right].}$$

5. Se $U_I=0$, NDCG=0 per convenzione. Se $L_I=0<U_I$, usare limite superiore 1 (oppure 0 se $U_D=0$), e limite inferiore 0: la query può non avere alcun rilevante. Non dividere per zero.
6. Se $[l_{eqk},u_{eqk}]$ sono i limiti per ogni query, l'intervallo macro è

$$\boxed{CI_{NDCG,ek}^{macro}=\left[Q^{-1}\sum_q l_{eqk},\ Q^{-1}\sum_q u_{eqk}\right].}$$

Tutti i limiti derivano dallo stesso evento $E$. L'IC macro può essere ampio perché l'audit è globale e i conteggi veri per query non sono direttamente vincolati in modo stretto. Non usare un denominatore ideale unico per l'intero DCG aggregato: sarebbe una metrica diversa. Non presumere che una query abbia almeno 10 rilevanti dal numero di candidate restituite; i ranking possono anche essere corti o vuoti.

## 8. Limiti e dimensionamento del pool

La dimensione di 400 candidate/query è un compromesso di progetto, non un ottimo matematico dimostrato. Con 450 audit definitivi, un pool più grande può aumentare l'incertezza assoluta sui falsi negativi anche se il giudice è economico. Per esempio, con 125 osservazioni umane tutte negative nel gruppo negativo fuori dal top-10, l'approssimazione binomiale unilaterale al 95% dà un limite alla frequenza di falsi negativi di

$$1-0.05^{1/125}\simeq2.37\%.$$

Moltiplicato per 6.860 candidate, equivale a circa 162–163 falsi negativi possibili. Il vero IC ufficiale ipergeometrico con Bonferroni bilaterale dell'esempio è più ampio: [0,270]. Non confondere questo limite con il FNR $P(f=0\mid Y=1)$: si riferisce invece a $P(Y=1\mid f=0)$ nel gruppo considerato.

Non abbiamo stimato i rilevanti esterni al pool, né la variabilità fra nuove query, né gli errori umani. Le categorie delle query sono quote progettuali manuali, non strati probabilistici: non applicare pesi di popolazione. Le 2 query numeriche servono a documentare casi limite, senza garantire una conclusione negativa sul modello. I ranking di 0–9 risultati sono ammessi e le posizioni mancanti contribuiscono zero; errori tecnici non sono liste vuote. La scelta manuale e il pool finito limitano comunque il target al benchmark. Non estendere i CI ad altre query o versioni degli indici. Se i risultati sono incerti, riportare IC ampi e non ricorrere a ipotesi post hoc.

## 9. Implementazione statistica minima e controlli

Sequenza obbligatoria:

1. Congelare query, pool, ranking e output binari Terra; fissare prima dei giudizi anche le 6 query e la regola dell'ablation finale sul contesto.
2. Costruire G1–G4, fissare numerosità e estrarre l'audit casuale; salvare $M_g,m_g,\rho_i$.
3. Acquisire etichette umane cieche. Calcolare $x_g$, stimatore HT/PPI del totale e somme pesate dei motori.
4. Calcolare fino a quattro IC ipergeometrici con Bonferroni.
5. Ricavare i limiti sulle somme pesate con `weighted_bounds`.
6. Trasformare i limiti nelle quattro metriche, aggregando micro o macro come definito; salvare stime raw, eventuali proiezioni dichiarate, IC e limiti del target.

Per etichette umane irrisolte, non eliminarle né codificarle come 0. Risolvere con la rubrica/evidenza nel budget. Se non possibile, un'opzione conservativa è considerare tutte le completazioni binarie delle etichette umane mancanti, prendere l'inviluppo degli IC e dei limiti derivati; le stime puntuali rimangono incerte. La copertura assume che le etichette determinate siano vere rispetto alla rubrica. Prima del test assicurarsi di avere f binario su tutte le coppie del pool, altrimenti la stratificazione non è definita come previsto.

Controlli unitari: gruppi disgiunti ed esaustivi, quote positive, campioni senza reinserimento, censimento (tutte le stime e limiti coincidono col vero valore), predizione perfetta, zero successi, tutti successi, piccoli gruppi, domini top-k sovrapposti, IDCG noto/non noto, assenza di rilevanti. Su popolazioni sintetiche piccole confrontare `weighted_bounds` con enumerazione delle possibili etichette non osservate. È facoltativo simulare 1.000 audit su una gold completa per verificare bias e copertura: non è richiesto Monte Carlo per costruire gli IC reali.

Per confronti tra motori sulle stesse query usare le stesse etichette e lo stesso audit. Un intervallo conservativo per la differenza di due metriche con limiti simultanei è $[L_A-U_B,U_A-L_B]$. Non interpretare automaticamente sovrapposizione di IC marginali come test di significatività. Non sono richiesti ulteriori test statistici.

### Ablation sul contesto testuale

Ricalcolare i ranking delle due configurazioni sulle stesse 400 candidate delle 6 query prescelte, senza cambiare $Y_i$, $f_i$, gruppi o probabilità di audit. I nuovi indicatori top-k e pesi DCG si trattano con lo stimatore generico e `weighted_bounds`. Le regole dei ranking e la scelta delle query non devono dipendere dalle etichette umane: l'esecuzione può avvenire dopo l'audit, la scelta non è adattiva ai voti. I limiti sono conseguenze dello stesso evento simultaneo, quindi non richiedono un secondo audit o ulteriori IC ipergeometrici. Non isolano il contesto già incorporato negli embedding e non valgono per risultati esterni al pool.

## 10. Riferimenti scientifici

- Fisch et al. (2024), *Stratified Prediction-Powered Inference for Hybrid Language Model Evaluation*, NeurIPS: https://arxiv.org/pdf/2406.04291. Motivazione della stratificazione e correzione mediante predittori. La nostra formula a popolazione finita è uno stimatore per differenza; non riproduce gli IC normali asintotici del paper.
- Oosterhuis et al. (2024), *Reliable Confidence Intervals for Information Retrieval Evaluation Using Generative A.I.*, KDD: https://arxiv.org/pdf/2407.02464. PPI applicata a metriche IR; il loro disegno di valutazione è diverso dall'audit di singole coppie qui proposto.
- *LakeBench: A Benchmark for Discovering Joinable and Unionable Tables in Data Lakes*, PVLDB (2024): https://www.vldb.org/pvldb/vol17/p1925-chai.pdf. Contesto applicativo della costruzione di benchmark e pooling.

Opzionali: *Assessor Error in Stratified Evaluation* (2010), https://user.eng.umd.edu/~oard/pdf/cikm10.pdf; *Overview of the TREC 2010 Legal Track*, https://trec.nist.gov/pubs/trec19/papers/LEGAL10.OVERVIEW.pdf. Il progetto v2 non implementa più la doppia inferenza sul corpus proposta nella v1. I quattro IC ipergeometrici con proiezione deterministica dei limiti sono un adattamento conservativo di tecniche classiche al nostro disegno, non una riproduzione esatta di un algoritmo dei paper citati.
