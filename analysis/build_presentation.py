"""Build a native PowerPoint from verified corpus and experiment artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

from experiments.ai_common import checked_bundle, load, sha, write
from experiments.lexical_ablation import METHODS

ROOT = Path(__file__).resolve().parents[1]
BG, NAVY, TEAL, AMBER, MUTED, WHITE = 'F4F2ED', '112D3A', '007F86', 'DFAC58', '526773', 'FFFFFF'


def build(output):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError('Choose a fresh presentation directory')
    analysis = ROOT/'results/analysis/analisi-full-02-20261211-r03'
    snapshot = ROOT/'data/processed/lexical/analisi-full-02'
    synthetic = ROOT/'results/benchmarks/synthetic-rich-20261213-r02'
    ablation = ROOT/'results/benchmarks/lexical-ablation-20261213'
    manifest = load(analysis/'manifest.json')
    for name, digest in manifest['inputs'].items():
        if sha(snapshot/name) != digest:
            raise ValueError(f'Analysis input changed: {name}')
    for name, digest in manifest['outputs'].items():
        if sha(analysis/name) != digest:
            raise ValueError(f'Published analysis changed: {name}')
    for directory in (synthetic/'gold', synthetic/'scores', ablation/'pool',
                      ablation/'scores-paired', ablation/'operational'):
        checked_bundle(directory)
    snapshot_id = sha(snapshot/'manifest.json')
    if load(ablation/'pool/manifest.json')['snapshot_sha256'] != snapshot_id:
        raise ValueError('Presentation sources use different snapshots')
    full, deep = load(analysis/'full_aggregates.json'), load(analysis/'deepening_aggregates.json')
    synth = load(synthetic/'scores/metrics.json')
    real = load(ablation/'scores-paired/metrics.json')
    operational = load(ablation/'operational/summary.json')
    output.mkdir(parents=True)
    charts = output/'charts'
    charts.mkdir()
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 13,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.spines.left': False, 'axes.labelcolor': '#'+NAVY,
                         'text.color': '#'+NAVY, 'xtick.color': '#'+MUTED, 'ytick.color': '#'+NAVY,
                         'figure.facecolor': '#'+BG, 'axes.facecolor': '#'+BG,
                         'axes.edgecolor': '#'+MUTED, 'savefig.facecolor': '#'+BG})

    def savefig(name, fig):
        fig.savefig(charts/(name+'.png'), dpi=220, bbox_inches='tight', pad_inches=.18)
        fig.savefig(charts/(name+'.svg'), bbox_inches='tight', pad_inches=.18)
        plt.close(fig)
        return charts/(name+'.png')

    # Compact distributions retain the exact full-corpus denominators.
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 2.7), gridspec_kw={'wspace': .48})
    for ax, key, categories, title in [
        (axes[0], 'rows_per_table', [4, 8, 16, 32, 64, 128], 'Righe fisiche, header inclusi'),
        (axes[1], 'columns_per_table', [2, 4, 8, 16], 'Colonne fisiche')]:
        hist = full['histograms'][key]
        counts = [sum(b['count'] for b in hist if b['lower'] >= lower and
                      (j == len(categories)-1 or b['lower'] < categories[j+1]))
                  for j, lower in enumerate(categories)]
        labels = [f'{v}–{categories[j+1]-1}' if j < len(categories)-1 else f'≥{v}'
                  for j, v in enumerate(categories)]
        values = [n/deep['totals']['accepted_tables'] for n in counts]
        ax.bar(labels, values, color='#'+TEAL, width=.65)
        ax.set_title(title, loc='left', fontsize=15, weight='bold', pad=18)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylim(0, .6)
        ax.tick_params(axis='x', labelsize=11)
        ax.grid(axis='y', alpha=.15)
        ax.set_axisbelow(True)
    shape_chart = savefig('shape', fig)

    states = {x['state']: x['n'] for x in deep['physical_states']}
    fig, ax = plt.subplots(figsize=(7, 3.7))
    labels = ['Testo dati', 'Celle blank', 'Header', 'Posizioni assenti']
    vals = [states[x]/1e6 for x in ('present', 'blank', 'header', 'absent')]
    ax.barh(labels[::-1], vals[::-1], color=['#'+AMBER, '#'+MUTED, '#'+TEAL, '#'+NAVY], height=.58)
    for i, v in enumerate(vals[::-1]):
        ax.text(v+.45, i, f'{v:.2f} M', va='center', fontsize=13)
    ax.set_xlim(0, 43)
    ax.set_xlabel('Milioni di posizioni fisiche')
    ax.grid(axis='x', alpha=.12)
    quality_chart = savefig('quality', fig)

    cases = ['clean_keys', 'partial_coverage', 'noise_and_duplicates', 'common_tokens', 'numeric_collisions', 'format_variants']
    names = ['Chiavi pulite', 'Copertura parziale', 'Rumore e duplicati', 'Valori comuni', 'Collisioni numeriche', 'Formati alternativi']
    values = [synth['by_case'][c]['operational']['10']['precision'] for c in cases]
    fig, ax = plt.subplots(figsize=(8, 3.9))
    ax.barh(names[::-1], values[::-1], color=['#'+(AMBER if v < .6 else TEAL) for v in values[::-1]], height=.58)
    for i, v in enumerate(values[::-1]):
        ax.text(v+.025, i, f'{v:.1%}', va='center', fontsize=13, weight='bold')
    ax.set_xlim(0, 1.18)
    ax.set_xticks([0, .25, .5, .75, 1], ['0%', '25%', '50%', '75%', '100%'])
    ax.set_xlabel('P@10 macro per scenario · quattro query per scenario')
    ax.grid(axis='x', alpha=.15)
    synthetic_chart = savefig('synthetic', fig)

    total_cost = deep['cost_audit']['sum_expected_postings']
    previous, top2_cost = 0, 0
    for group in deep['concentration_by_df'][:2]:
        top2_cost += (group['values_seen']-previous)*group['df']**2
        previous = group['values_seen']
    cost_share = top2_cost/total_cost
    membership_share = deep['concentration_by_df'][1]['memberships_seen']/deep['totals']['distinct_memberships']
    fig, ax = plt.subplots(figsize=(8, 2.7))
    ax.barh(['Costo teorico', 'Membership nell’indice'], [cost_share, membership_share], color='#'+TEAL, height=.5)
    ax.barh(['Costo teorico', 'Membership nell’indice'], [1-cost_share, 1-membership_share],
            left=[cost_share, membership_share], color='#D5DCDD', height=.5)
    ax.text(cost_share/2, 0, f'{cost_share:.1%}', va='center', ha='center', color='white', weight='bold', fontsize=19)
    ax.text(.045, 1, f'{membership_share:.2%}', va='center', weight='bold', fontsize=16)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.invert_yaxis()
    concentration_chart = savefig('concentration', fig)

    ppt = Presentation()
    ppt.slide_width, ppt.slide_height = Inches(13.333333), Inches(7.5)
    ppt.core_properties.title = 'Joinable Table Search — dataset e valutazione'
    ppt.core_properties.author = 'Luca Cerioni · lucese001'
    ppt.core_properties.subject = 'Analisi verificata di analisi-full-02, sintetico controllato e ablation lessicali'
    notes, outline = [], []

    def box(slide, x, y, w, h, color, radius=False):
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                      Inches(x), Inches(y), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color)
        shape.line.fill.background()
        return shape

    def text(slide, value, x, y, w, h, size=21, bold=False, color=NAVY):
        shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = shape.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = 0
        frame.margin_top = frame.margin_bottom = 0
        for i, line in enumerate(value.split('\n')):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.text = line
            p.font.name = 'Aptos'
            p.font.size = Pt(size)
            p.font.bold = bold
            p.font.color.rgb = RGBColor.from_string(color)
            p.space_after = Pt(11)
        return shape

    def slide(title, section, scope, source, speech):
        s = ppt.slides.add_slide(ppt.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor.from_string(BG)
        box(s, .42, .48, .07, .35, TEAL)
        text(s, section.upper(), .62, .48, 11, .26, 11, True, MUTED)
        text(s, title, .62, 1.02, 12.1, 1.18, 33, True)
        box(s, .62, 6.96, 12.1, .012, 'D5DCDD')
        text(s, scope.upper(), .62, 7.13, 3, .18, 8.5, True, TEAL)
        text(s, source, 3.6, 7.1, 8.2, .24, 8.5, False, MUTED)
        text(s, f'{len(ppt.slides):02}', 12.3, 7.08, .35, .24, 11, True)
        s.notes_slide.notes_text_frame.text = speech + '\n\nFonte: ' + source + '\nSnapshot: ' + snapshot_id
        notes.append(f'## Slide {len(ppt.slides)} — {title}\n\n{speech}\n\nFonte: {source}\n')
        outline.append({'slide': len(ppt.slides), 'title': title, 'scope': scope, 'source': source})
        return s

    def card(s, x, y, number, label, w=3.7, h=1.5, color=TEAL):
        box(s, x, y, w, h, WHITE, True)
        text(s, number, x+.22, y+.17, w-.4, .57, 34, True, color)
        text(s, label, x+.22, y+.9, w-.4, .47, 15, False, MUTED)

    def image(s, path, x, y, w):
        s.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w))

    s = slide('Quando due colonne sono davvero collegabili?', 'Joinable Table Search', 'Dataset e valutazione',
              'Snapshot analisi-full-02 · esperimenti del 13 dicembre 2026',
              'La presentazione distingue tre livelli: caratteristiche dell’intero corpus, comportamento in un mondo sintetico controllato e risultati di un campione reale esplorativo. Il motore valutato è lessicale, non un modello semantico addestrato.')
    text(s, 'Dalla struttura del corpus alla qualità del join', .66, 2.35, 10.8, .8, 26, False, MUTED)
    card(s, .65, 3.65, '550.271', 'tabelle reali')
    card(s, 4.65, 3.65, '24', 'query sintetiche controllate')
    card(s, 8.65, 3.65, '35', 'query reali esplorative')
    text(s, 'Luca Cerioni · lucese001  /  collaborazione con Forest904', .66, 6.15, 11.6, .4, 17)

    s = slide('Un corpus ampio, con tabelle soprattutto piccole', '01 / Il corpus', 'Corpus completo',
              'Analisi full r03 · full_summary.json e full_aggregates.json',
              'Tutti i 550.271 record del raw sono accettati come tabelle; ciò non implica che ogni cella sia utilizzabile. Le 43.452.478 celle conservate includono header e blank. Le colonne non vuote sono quelle con almeno un valore dati valido dopo la normalizzazione.')
    card(s, .65, 2.35, '2.469.387', 'colonne fisiche', w=5.8)
    card(s, 6.85, 2.35, '2.355.380', 'colonne con valori dati', w=5.8)
    card(s, .65, 4.15, '43,45 M', 'celle conservate, inclusi header e blank', w=5.8)
    card(s, 6.85, 4.15, '9,36 M', 'valori distinti nel vocabolario', w=5.8)
    text(s, '114.007 colonne vuote · 25,17 milioni di membership valore–colonna', .7, 6.15, 11.8, .4, 18)

    s = slide('La mediana racconta più della sola media', '02 / Forma delle tabelle', 'Corpus completo',
              'full_aggregates.json · classi aggregate senza campionamento',
              'Le righe fisiche includono gli header. Mediana 10 righe e 4 colonne; p95 57 righe e 7 colonne. Le distribuzioni sono full e le barre usano come denominatore le 550.271 tabelle. Le tabelle estreme rendono la media meno rappresentativa della forma tipica.')
    image(s, shape_chart, .65, 2.3, 11.9)
    text(s, 'Righe: mediana 10 · p95 57     |     Colonne: mediana 4 · p95 7', .8, 6.35, 11.8, .4, 20, True)

    physical = sum(states.values())
    missing_fraction = (states['blank']+states['absent'])/physical
    s = slide('Conservare una cella e avere una chiave utile sono cose diverse', '03 / Qualità e struttura', 'Corpus completo',
              'deepening_aggregates.json · stati fisici e key_categories',
              f'Il grafico riconcilia {physical:,} posizioni fisiche: testo dati, blank, header e coordinate assenti. Il 14,59% è la quota pesata di blank più assenti su queste posizioni, non la media delle frazioni per tabella. Non usare il 14,59% come tasso di errore semantico. Le categorie di chiave sono proprietà osservate del testo, non certificazioni di chiavi relazionali.')
    image(s, quality_chart, .6, 2.3, 7.5)
    card(s, 9.0, 2.4, f'{missing_fraction:.1%}'.replace('.', ','), 'posizioni blank o assenti', w=3.5)
    card(s, 9.0, 4.2, '127.927', 'colonne costanti non vuote', w=3.5, color=NAVY)
    text(s, 'Popolazioni e denominatori espliciti in ogni misura.', .8, 6.3, 11.8, .4, 19, False, MUTED)

    s = slide('Il motore cerca valori condivisi e ne pesa la rarità', '04 / Cosa stiamo valutando', 'Contratto lessicale',
              'src/search/mergelist.py · produzione invariata',
              'La normalizzazione elimina spazi iniziali e finali, mantiene maiuscole e minuscole e usa valori interi distinti. Si leggono posting complete anche con k piccolo. Il criterio primario è il numero di distinti condivisi, poi la somma log(N/df), con N numero di colonne non vuote dello stesso snapshot. L’ID interviene solo a parità di entrambi i punteggi. Negli esperimenti sono escluse tutte le colonne della stessa tabella sorgente.')
    for x, number, label in [( .7, '01', 'Distinti normalizzati'), (4.8, '02', 'Overlap decrescente'), (8.9, '03', 'Rarità come spareggio')]:
        box(s, x, 2.65, 3.7, 2.1, WHITE, True)
        text(s, number, x+.25, 2.9, 3.1, .65, 38, True, TEAL)
        text(s, label, x+.25, 3.83, 3.1, .65, 21, True)
    text(s, 'Informatività = Σ log(N / df(v)) sui valori distinti condivisi', .85, 5.3, 11.8, .5, 25, True)
    text(s, 'Tutte le colonne della tabella sorgente escluse dagli esperimenti.', .85, 6.1, 11.8, .45, 18, False, MUTED)

    s = slide('Un sintetico che mette alla prova anche i casi ordinari', '05 / Disegno sperimentale', 'Sintetico controllato',
              'synthetic-rich-20261213-r02 · gold congelata prima della ricerca',
              'Il benchmark ha 24 query, 1.176 colonne e 28.200 coppie esterne con gold esaustiva. Per query si definiscono 16 candidati direttamente compatibili e 8 alias con trasformazione biunivoca esplicita, oltre a collisioni e colonne estranee. Sei scenari con quattro repliche. Il ranking cerca nell’intero universo, con almeno 32 candidati esterni a overlap positivo e dieci risultati per query. La composizione degli scenari è controllata e non stima la prevalenza del reale. Il pilot precedente è conservato; r02 resta esplorativo.')
    card(s, .7, 2.4, '28.200', 'coppie con gold esaustiva', w=5.8)
    card(s, 6.8, 2.4, '≥32', 'candidati esterni per query', w=5.8)
    text(s, 'Due obiettivi, valutati sullo stesso ranking', .85, 4.4, 11.6, .5, 26, True)
    text(s, 'Operativo: uguaglianza attuale, con identità compatibili.\nSemantico: comprende gli alias risolvibili con una conversione dichiarata.', .85, 5.1, 11.6, 1.15, 21)

    s = slide('Il lessicale funziona; le collisioni ne mostrano il confine', '06 / Risultati sintetici', 'Sintetico controllato',
              'synthetic-rich-20261213-r02/scores/metrics.json',
              'La P@10 macro è 75%, P@1 91,67%, MRR@10 95,14%, nDCG@10 78,83%. Il top-10 è sempre completo. P@10 operativa e semantica coincidono perché gli alias semanticamente positivi non hanno overlap e non sono recuperati. Nel solo sintetico, con gold esaustiva, recall@10 operativa 46,875% e semantica 31,25%. La recall non viene trasferita al reale. Il grafico mostra medie per scenario, quattro query ciascuno, non stime di accuratezza generale.')
    image(s, synthetic_chart, .6, 2.1, 9.0)
    card(s, 10.0, 2.5, '75,0%', 'P@10 macro', w=2.65)
    text(s, 'Gli alias senza overlap\nrestano fuori dal recupero.', 10.05, 4.5, 2.55, 1.1, 19)
    text(s, 'P@10 uguale nei due obiettivi; recall sintetica 46,9% operativa e 31,3% semantica.', .8, 6.45, 11.9, .34, 15, False, MUTED)

    s = slide('Sul reale misuriamo un campione esplorativo selezionato', '07 / Protocollo sul reale', '35 query esplorative',
              'lexical-ablation-20261213/pool · manifest e schede',
              'Si mantengono le 35 query testuali già congelate; non è un campione rappresentativo di tutte le colonne. Per lo più sono nomi o testi informativi con almeno 20 candidati. Le prime query conservano eccezioni esplicite. Zero coppie della stessa tabella, 19 della stessa pagina ma di tabelle distinte. Il pool unisce i top-10 di tre metodi: 420 coppie. I 350 giudizi precedenti sono ereditati invariati; 70 nuove schede sono lette senza rango o punteggio. Il giudice è nella stessa conversazione e non è indipendente. Le 75 seconde letture precedenti restano pendenti.')
    card(s, .7, 2.35, '420', 'coppie nel pool comune')
    card(s, 4.8, 2.35, '0', 'coppie della stessa tabella')
    card(s, 8.9, 2.35, '19/350', 'stessa pagina nelle coppie base')
    text(s, '350 giudizi conservati + 70 nuove letture primarie', .85, 4.5, 11.7, .6, 27, True)
    text(s, 'Il protocollo resta provvisorio: audit indipendente pendente.\nPrecision, MRR e nDCG nel pool; nessuna recall dell’intero database.', .85, 5.35, 11.7, 1.0, 21)

    s = slide('Lo spareggio IDF aiuta qui; il campione non basta a generalizzare', '08 / Due ablation lessicali', '35 query esplorative',
              'lexical-ablation-20261213/scores-paired/metrics.json',
              'Si confrontano overlap più IDF, overlap senza IDF e solo IDF senza priorità all’overlap. La nDCG è DCG/IDCG, con lo stesso ideale ricavato dall’unione giudicata dei tre top-10. Il vecchio ideale riordinava soltanto le dieci coppie del metodo: era una misura interna all’elenco, meno adatta al confronto fra recuperi diversi. I guadagni 2/1/0 sono preservati; l’incertezza con gain 1 è una convenzione, non rilevanza certificata. Senza IDF cambiano 70 membri e 187 posizioni su 24 query; delta P@10 -2,29 punti, intervallo bootstrap appaiato 95% da -6,29 a +0,86 punti. Solo IDF dà gli stessi ID nello stesso ordine su tutte le 35 query. Nessuna evidenza di superiorità stabile; bootstrap non misura il bias del giudice.')
    headings = [('Variante', .9, 5.6), ('P@10', 6.9, 1.6), ('MRR@10', 8.8, 1.6), ('nDCG@10', 10.7, 1.7)]
    for label, x, w in headings:
        text(s, label, x, 2.4, w, .4, 18, True, MUTED)
    for i, (method, label) in enumerate(zip(METHODS, ['Overlap + IDF', 'Overlap senza IDF', 'Solo IDF'])):
        y = 3.1+i*.7
        box(s, .7, y-.08, 11.9, .6, WHITE if i != 1 else 'E4EEEA', True)
        text(s, label, .9, y, 5.6, .4, 22, True)
        for metric, x in [('precision', 6.9), ('mrr', 8.8), ('ndcg', 10.7)]:
            value = real['macro'][method]['10'][metric]['mean']
            text(s, f'{value:.1%}'.replace('.', ','), x, y, 1.7, .4, 22, True, TEAL)
    text(s, 'nDCG = DCG / IDCG · stesso ideale per tutti i metodi', .9, 5.55, 11.5, .45, 22, True)
    text(s, 'Delta P@10 senza IDF: −2,29 punti · IC bootstrap 95% [−6,29; +0,86]', .9, 6.25, 11.5, .4, 18, False, MUTED)

    s = slide('Due valori spiegano il 60,5% del costo teorico', '09 / Chicca 1 · il costo nascosto', 'Corpus completo',
              'deepening_aggregates.json · audit full delle frequenze',
              f'Turnout ha df 341.216 e Majority df 233.152. Se ogni colonna non vuota è usata come query una volta e si leggono posting complete, ciascun valore contribuisce df volte a query che leggono df posting: costo totale sum(df²) = {total_cost:,}. I due valori contribuiscono {top2_cost:,}, pari al 60,486%. Le loro membership sono invece solo il 2,282% dell’indice. È un costo combinatorio di letture logiche, non una latenza misurata o traffico HTTP. Questo spiega perché una piccola parte del vocabolario può dominare il lavoro di recupero.')
    text(s, 'Turnout + Majority', .9, 2.3, 11.5, .5, 26, True, TEAL)
    image(s, concentration_chart, .9, 3.03, 10.0)
    text(s, 'Il costo delle posting complete cresce con Σ df(v)².', .9, 6.2, 11.7, .4, 23, True)
    text(s, 'Ipotesi: ogni colonna non vuota diventa una query una volta. Costo logico, non latenza.', .9, 6.7, 11.7, .22, 12, False, MUTED)

    relevant_expanded = operational['semantic_relevant_with_row_multiplication']
    s = slide('Una coppia rilevante può moltiplicare le righe', '10 / Chicca 2 · semantica e operatività', '350 coppie selezionate',
              'lexical-ablation-20261213/operational · conteggi completi delle celle',
              'Le proprietà sono calcolate su tutte le celle delle colonne delle 350 coppie base, non sui dodici esempi mostrati al giudice. Header esclusi, uguaglianza trim case-sensitive, left join che mantiene le righe con chiave nulla o senza match. Dei 329 giudizi rilevanti, 151 producono più righe del left join rispetto alla sorgente. In totale 156 delle 350 coppie moltiplicano le righe e 203 hanno chiave candidata non unica. La copertura media delle righe sorgenti è 53,84%; l’espansione mediana è 1, il p95 3,96, massimo 174,57. Queste proprietà non rendono automaticamente negativo il giudizio semantico e non sono prevalenze del corpus.')
    card(s, .7, 2.4, f'{relevant_expanded}/329', 'rilevanti con moltiplicazione righe', w=5.8)
    card(s, 6.8, 2.4, '53,8%', 'copertura media delle righe sorgenti', w=5.8)
    card(s, .7, 4.3, '3,96×', 'espansione p95 del left join', w=5.8, color=NAVY)
    card(s, 6.8, 4.3, '174,57×', 'massimo osservato nel campione', w=5.8, color=NAVY)
    text(s, 'Valutare insieme significato, copertura e cardinalità del join.', .85, 6.25, 11.5, .4, 21, True)

    s = slide('Tre conclusioni supportate dai dati', '11 / Cosa possiamo affermare', 'Evidenze e limiti',
              'Manifest e note riproducibili allegati alla presentazione',
              'Il lessicale è una baseline valida per valori coerenti e non va giudicato solo su casi avversi. Il sintetico controllato ha 24 query e top-10 completi, con due gold distinte. Il reale suggerisce un effetto positivo dello spareggio IDF, ma il campione è selezionato e il suo intervallo include zero. Il solo IDF non cambia il ranking in questo campione. Una valutazione utile separa compatibilità semantica, copertura operativa e moltiplicazione. Restano aperti l’audit indipendente, un campione reale più ampio e un holdout indipendente. Non si dichiara recall del database, né una superiorità semantica non misurata.')
    for y, number, title, body in [
        (2.35, '01', 'Il lessicale è una baseline valida', 'Chiavi pulite e valori coerenti producono risultati utili.'),
        (3.72, '02', 'La valutazione deve rendere visibili i limiti', 'Pool comune, stessi candidati, incertezza e audit dichiarati.'),
        (5.09, '03', 'La qualità del join ha più di una dimensione', 'Significato, copertura delle righe e moltiplicazione vanno distinti.')]:
        text(s, number, .8, y, .65, .6, 29, True, TEAL)
        text(s, title, 1.65, y, 10.8, .45, 24, True)
        text(s, body, 1.65, y+.58, 10.8, .45, 18, False, MUTED)

    ppt.save(output/'dataset-evaluation.pptx')
    (output/'speaker-notes.md').write_text('# Note del relatore\n\n'+'\n'.join(notes), encoding='utf-8')
    write(output/'outline.json', outline)
    write(output/'facts.json', {'snapshot_sha256': snapshot_id, 'corpus_totals': deep['totals'],
                              'synthetic_macro': synth['macro'], 'ablation_macro': real['macro'],
                              'operational': operational, 'top2_cost_share': cost_share,
                              'top2_membership_share': membership_share, 'total_logical_cost': total_cost})
    sources = [analysis/'manifest.json', synthetic/'gold/manifest.json', synthetic/'scores/manifest.json',
               ablation/'pool/manifest.json', ablation/'scores-paired/manifest.json', ablation/'operational/manifest.json']
    write(output/'manifest.json', {'kind': 'dataset-evaluation-presentation', 'slides': len(ppt.slides),
                                  'snapshot_sha256': snapshot_id, 'native_editable_text': True,
                                  'sources': {str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in sources},
                                  'source_verification': 'all six Parquets, analysis outputs and experiment bundles verified',
                                  'files': {str(p.relative_to(output)).replace('\\', '/'): sha(p)
                                            for p in output.rglob('*') if p.is_file()}})
    print({'pptx': str(output/'dataset-evaluation.pptx'), 'slides': len(ppt.slides),
           'top2_logical_cost_share': cost_share})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
