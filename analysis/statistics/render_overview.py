"""Readable presentation of existing M2 aggregates; never processes corpus data."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter, NullFormatter

ROOT = Path(__file__).resolve().parents[2]


def histogram(ax, bins: list[dict], xlabel: str, population: str) -> None:
    """Show occupied categorical intervals only, without modifying their counts."""
    occupied = [b for b in bins if b['count'] > 0]
    labels = ['1 (tutti distinti)' if b['lower'] == 1 and b['upper'] == math.nextafter(1., math.inf)
              else f"[{b['lower']:g}, {b['upper']:g})" for b in occupied]
    counts = [b['count'] for b in occupied]
    ax.bar(range(len(counts)), counts, color='#277b9e', width=.78)
    ax.set_xticks(range(len(labels)), labels, rotation=40, ha='right', fontsize=9)
    if counts and max(counts) > min(counts) * 50:
        ax.set_yscale('log')
        ax.set_ylim(bottom=.8, top=max(counts) * 1.5)
        population += ' (scala log)'
    ax.set(xlabel=xlabel, ylabel=population)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda n, _: f'{n:,.0f}'.replace(',', '.')))
    ax.grid(axis='y', alpha=.2)
    ax.set_axisbelow(True)
    ax.spines[['top', 'right']].set_visible(False)


def render(aggregates: Path, summary: Path, output: Path, *, refresh: bool = False,
           source_label: str = 'Aggregati M2 verificati') -> dict:
    """Write new SVG/PNG plus a gallery from verified small aggregate JSON only."""
    raw = json.loads(aggregates.read_text(encoding='utf-8'))
    meta = json.loads(summary.read_text(encoding='utf-8'))
    digest = hashlib.sha256(aggregates.read_bytes()).hexdigest()
    expected = [v for k, v in meta['artifact_sha256'].items() if Path(k).name == aggregates.name]
    if expected != [digest] or meta['scope'] != 'full':
        raise ValueError('Aggregate hash or scope differs from verified full statistics')
    for name, bins in raw['histograms'].items():
        if sum(b['count'] for b in bins) != raw['distributions'][name]['n']:
            raise ValueError(f'Histogram does not reconcile: {name}')
    if output.exists():
        if not refresh:
            raise FileExistsError('Keep previous figures; use a new output directory')
        prior = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
        if prior.get('aggregates_sha256') != digest or prior.get('scope') != 'full':
            raise ValueError('Only refresh an overview of the identical verified aggregates')
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.size': 11, 'axes.titlesize': 12, 'figure.facecolor': '#ffffff',
                         'text.parse_math': False})
    cards = []

    def save(fig, name, title, explanation):
        fig.suptitle(title, x=.06, ha='left', fontsize=17, weight='bold')
        scope_line = (f"Corpus completo · {meta['totals']['accepted_tables']:,} tabelle · "
                      f"{meta['totals']['columns']:,} colonne").replace(',', '.')
        fig.text(.06, .015, scope_line + '\n' +
                 'Classi [a, b): include a, esclude b. Classi vuote omesse nei grafici a barre.\n'
                 f'{source_label}: {digest[:12]}', fontsize=8, color='#455564')
        fig.tight_layout(rect=(.02, .13, .99, .90))
        for extension in ('png', 'svg'):
            fig.savefig(output / f'{name}.{extension}', dpi=160, bbox_inches='tight')
        plt.close(fig)
        cards.append({'id': name, 'title': title, 'explanation': explanation})

    hist = raw['histograms']
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.7))
    histogram(axes[0], hist['rows_per_table'], 'Righe fisiche per tabella', 'Tabelle')
    cumulative, xs, ys = 0, [], []
    n = raw['distributions']['rows_per_table']['n']
    for b in hist['rows_per_table']:
        cumulative += b['count']
        xs.append(b['upper'])
        ys.append(cumulative / n if n else 0)
    axes[1].plot(xs, ys, 'o--', color='#277b9e')
    axes[1].set(xscale='log', ylim=(0, 1.03), xlabel='Soglia di righe (scala log)',
                ylabel='Quota di tabelle sotto la soglia', title='Cumulata ai limiti delle classi')
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1].xaxis.set_major_formatter(FuncFormatter(lambda n, _: f'{n:g}'))
    axes[1].xaxis.set_minor_formatter(NullFormatter())
    axes[1].grid(alpha=.2)
    save(fig, 'G01_rows', 'Quanto sono lunghe le tabelle?',
         'Le barre contano le tabelle per intervallo di righe fisiche, inclusi gli header. '
         'A destra, ogni punto dice quale quota ha meno righe della soglia. '
         'La scala log evita che poche tabelle molto lunghe comprimano tutto a sinistra. '
         'I punti sono calcolati sui limiti delle classi, non sono una ECDF esatta tra i limiti.')
    definitions = [
        ('columns_per_table', 'G02_columns', 'Quante colonne hanno le tabelle?', 'Colonne fisiche per tabella', 'Tabelle',
         'Distribuzione della larghezza: una tabella con molte colonne costa più lavoro di visualizzazione. '
         f"Il massimo osservato è {raw['distributions']['columns_per_table']['max']:,} colonne; non è la dimensione tipica."),
        ('distinct_per_column', 'G04_cardinality', 'Quanti valori diversi offre una colonna?', 'Valori distinti per colonna', 'Colonne',
         'La cardinalità conta i valori diversi dopo la normalizzazione V1, esclusi header e nulli. '
         'Include le colonne vuote. Una colonna con molte righe può comunque avere pochi distinti.'),
        ('uniqueness', 'G05_uniqueness', 'I valori della colonna si ripetono?', 'Distinti / valori non nulli', 'Colonne non vuote',
         'Un rapporto pari a 1 indica che i valori non nulli non si ripetono; 0,5 significa metà distinti. '
         'Le colonne vuote sono escluse dal rapporto. Unicità non significa chiave semanticamente valida.'),
        ('posting_length', 'G06_postings', 'Quanto lavoro richiede cercare un valore?', 'Colonne che contengono lo stesso valore', 'Valori distinti',
         'Per ogni valore, la posting list elenca le colonne che lo contengono. '
         'Un valore comune richiede di leggere più ID. Questo grafico misura la frequenza logica nel corpus, non la latenza.'),
    ]
    for metric, name, title, xlabel, population, explanation in definitions:
        fig, ax = plt.subplots(figsize=(11, 5.7))
        histogram(ax, hist[metric], xlabel, population)
        distribution = raw['distributions'][metric]
        observations = f"{distribution['n']:,}".replace(',', '.')
        ax.set_title(f"N: {observations} · Mediana: {distribution['median']:g} · 95° percentile: {distribution['p95']:g} · "
                     f"Massimo: {distribution['max']:g}", loc='left', color='#455564', fontsize=10)
        save(fig, name, title, explanation)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.7))
    histogram(axes[0], hist['nulls_per_table'], 'Posizioni senza dati, per tabella', 'Tabelle')
    histogram(axes[1], hist['null_fraction'], 'Quota di posizioni senza dati', 'Tabelle con quota definita')
    for ax, metric in zip(axes, ('nulls_per_table', 'null_fraction')):
        observations = f"{raw['distributions'][metric]['n']:,}".replace(',', '.')
        ax.set_title(f'N: {observations} tabelle', loc='left', fontsize=10)
    save(fig, 'G03_nulls', 'Quanti dati mancano nelle tabelle?',
         'A sinistra il numero assoluto di posizioni non header senza dati; a destra la loro quota. '
         'Una tabella grande può avere molti nulli ma una quota bassa. '
         'Il contratto V1 include celle assenti, testo mancante/null e vuoto dopo trim; i denominatori nulli sono esclusi dalla quota.')
    fig, ax = plt.subplots(figsize=(11, 7.5))
    ordered = list(reversed(raw['top_values']))
    ax.barh(range(len(ordered)), [r['document_frequency'] for r in ordered], color='#277b9e')
    ax.set_yticks(range(len(ordered)), [r['value'].replace('\n', ' ↵ ')[:55] for r in ordered], fontsize=10)
    ax.set_xlabel('Numero di colonne distinte contenenti il valore')
    ax.set_title(f'{len(ordered)} valori · ogni colonna conta al massimo una volta', loc='left', fontsize=10)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x:,.0f}'.replace(',', '.')))
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='x', alpha=.2)
    save(fig, 'G07_frequent_values', 'Quali valori producono le posting più lunghe?',
         'I 20 valori presenti nel maggior numero di colonne: ripeterli nella stessa colonna non aumenta il conteggio. '
         'Etichette abbreviate a 55 caratteri e newline mostrati come ↵. '
         'La frequenza spiega il costo della ricerca, non autorizza a rimuovere quei valori dai dati.')
    cards.sort(key=lambda c: c['id'])
    sections = ''.join(f'<section><h2>{html.escape(c["title"])}</h2>'
        f'<img src="{c["id"]}.svg" alt="{html.escape(c["title"])}">'
        f'<p>{html.escape(c["explanation"])}</p>'
        f'<a href="{c["id"]}.png">PNG</a> · <a href="{c["id"]}.svg">SVG</a></section>' for c in cards)
    page = '<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    page += '<title>Dataset Mentor — guida ai grafici</title><style>body{font:17px/1.6 system-ui;background:#f1f5f8;color:#183346;margin:0}main{max-width:1100px;margin:auto;padding:28px}section{background:white;border-radius:12px;padding:24px;margin:24px 0}img{width:100%;height:auto}h1,h2{line-height:1.2}a{color:#176683}</style><main>'
    page += '<h1>Conoscere il dataset Mentor</h1><p>Ogni grafico risponde a una domanda. Corpus completo; '+html.escape(source_label)+'.</p>' + sections + '</main></html>'
    (output / 'index.html').write_text(page, encoding='utf-8')
    record = {'scope': 'full', 'aggregates_sha256': digest, 'summary_sha256': hashlib.sha256(summary.read_bytes()).hexdigest(),
              'charts': cards, 'note': 'Rendering only, no raw/Parquet/index processing; original figures preserved.'}
    (output / 'manifest.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'results/figures/overview')
    parser.add_argument('--refresh', action='store_true', help='Refresh only an overview with identical source hash')
    args = parser.parse_args()
    render(ROOT / 'results/statistics/m2/full/aggregates.json', ROOT / 'results/statistics/m2/full/summary.json', args.output, refresh=args.refresh)
    print(args.output / 'index.html')


if __name__ == '__main__':
    main()
