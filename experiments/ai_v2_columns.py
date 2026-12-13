"""Readable column-by-column review of frozen rankings and existing judgments."""
from __future__ import annotations

import argparse
from collections import Counter
from html import escape
from pathlib import Path

from experiments.ai_common import bundle, checked_bundle, load, sha, write
from experiments.ai_v2 import evaluation, select_queries

LABELS = {'relevant': 'Rilevante', 'not_relevant': 'Non rilevante',
          'undetermined': 'Non determinabile'}

STYLE = '''
:root{font-family:system-ui,sans-serif;color:#18232b;background:#f3f5f7;line-height:1.5}
*{box-sizing:border-box}body{margin:0}main{max-width:1180px;margin:auto;padding:28px 22px 70px}
h1{font-size:1.9rem;margin:0 0 8px}h2{font-size:1.4rem}h3{margin:0;font-size:1.1rem}
p{margin:8px 0}.intro,.muted{color:#53616c}.intro{max-width:90ch}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0}nav a{background:white;border:1px solid #cbd4db;
padding:8px 12px;border-radius:8px;color:#23455f;text-decoration:none}
section{padding-top:14px;margin-top:22px;border-top:2px solid #d5dce2;scroll-margin-top:12px}
.columns{display:grid;grid-template-columns:minmax(230px,0.8fr) minmax(0,2fr);gap:22px;align-items:start}
.source{position:sticky;top:16px;background:#edf3fa;border:1px solid #bdcfe1;border-radius:12px;padding:18px}
.result{background:white;border:1px solid #d5dce2;border-radius:12px;margin:0 0 14px;padding:18px}
.result-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:12px}
.badge{font-size:.85rem;font-weight:650;white-space:nowrap;border-radius:6px;padding:4px 9px}
.relevant{background:#e2f2e8;color:#175432}.not_relevant{background:#fbe5e5;color:#862929}
.undetermined{background:#fff0d3;color:#7a5109}.eyebrow{font-size:.8rem;text-transform:uppercase;
letter-spacing:.045em;font-weight:700;color:#53616c;margin:0 0 7px}
table{width:100%;border-collapse:collapse;table-layout:fixed;margin:8px 0;background:white}
th,td{text-align:left;padding:7px 10px;border:1px solid #dbe1e6;overflow-wrap:anywhere;white-space:pre-wrap}
th{background:#f6f8fa;font-weight:650}td{font-size:.92rem}.sample{font-size:.82rem;color:#596773}
.reason{border-top:1px solid #e1e6eb;padding-top:10px;margin-top:12px}.reason strong{display:block}
details{font-size:.85rem;color:#53616c;margin-top:10px}summary{cursor:pointer}
.top-title{margin:0 0 12px}.empty{font-style:italic;color:#596773}
@media(max-width:740px){main{padding:18px 12px 45px}.columns{grid-template-columns:1fr}
.source{position:static}.result-head{flex-direction:column;gap:7px}.badge{white-space:normal}}
'''


def header(column):
    value = column.get('header')
    return value if isinstance(value, str) and value.strip() else 'Header assente'


def column_view(column):
    examples = column['examples']
    records = [{'row_index': item['row_index'], 'text': item['text'],
                'truncated': item['truncated']} for item in examples]
    return {'header': header(column), 'records': records,
            'valid_records': column['valid_data_cells'], 'context': column.get('context') or ''}


def column_html(column):
    rows = ''.join('<tr><td>' + escape(r['text']) +
                   (' <span class="muted">[testo abbreviato]</span>' if r['truncated'] else '') +
                   '</td></tr>' for r in column['records'])
    if not rows:
        rows = '<tr><td class="empty">Nessun record disponibile nella scheda.</td></tr>'
    shown, total = len(column['records']), column['valid_records']
    note = (f'{shown} record mostrati su {total} validi.' if shown == total else
            f'{shown} record campionati su {total} validi; sono quelli usati nel giudizio.')
    context = ('<details><summary>Contesto della colonna</summary><p>' + escape(column['context']) +
               '</p></details>') if column['context'] else ''
    return ('<table><thead><tr><th>' + escape(column['header']) + '</th></tr></thead><tbody>' +
            rows + '</tbody></table><p class="sample">' + note + '</p>' + context)


def render(root, scores, output):
    meta, queries, pairs = evaluation(root)
    saved = checked_bundle(scores)
    if (saved.get('kind') != 'semantic-relevance-scores' or saved.get('evaluation_id') != meta['evaluation_id']
            or saved.get('evaluation_manifest_sha256') != sha(Path(root)/'manifest.json')):
        raise ValueError('Judgments and frozen evaluation are incompatible')
    metrics = load(Path(scores)/'metrics.json')
    queries = select_queries(meta, queries, metrics['split'])
    labels = load(Path(scores)/'qrels.json')
    originals, judges = {}, {}
    for batch in load(Path(scores)/'judgments-original.json'):
        for item in batch['response']['judgments']:
            pid = item['pair_id']
            if pid in originals:
                raise ValueError('Duplicate original judgment')
            originals[pid] = item
            judges[pid] = batch['response']['judge']
    views = []
    for q in queries:
        if len(q['hits']) != 10:
            raise ValueError('Expected frozen top-ten results')
        source = pairs[q['hits'][0]['pair_id']]['source']
        results = []
        for rank, hit in enumerate(q['hits'], 1):
            pid = hit['pair_id']
            pair = pairs[pid]
            judgment = originals.get(pid)
            if (not judgment or judgment['evidence_hash'] != pair['evidence_hash']
                    or judgment['label'] not in LABELS or labels.get(pid) != judgment['label']):
                raise ValueError('A matching original judgment is required; audited changes need explicit presentation')
            if pair['source'] != source or pair['candidate']['column_id'] != hit['column_id']:
                raise ValueError('Column evidence does not match the frozen ranking')
            results.append({'rank': rank, 'pair_id': pid, 'candidate': column_view(pair['candidate']),
                            'label': judgment['label'], 'reason': judgment['reason']})
            if judges[pid].get('model') == 'human':
                results[-1]['corrected_by_user'] = True
        views.append({'query_id': q['query_id'], 'source': column_view(source), 'top10': results})
    expanded = bool(meta.get('query_counts', {}).get('exploratory'))
    title = ('Colonne e valutazioni · ' + str(len(views)) + ' query' if expanded else
             'Colonne e valutazioni · mini test reale')
    scope_note = ('<p class="intro">Tre query e i relativi giudizi sono conservati dalla prova precedente. '
                  'Le 27 nuove sorgenti hanno almeno 7 record validi, valori testuali informativi e '
                  'almeno 20 candidati esterni con overlap positivo. La selezione è esplorativa, '
                  'distinta dalle 50 query finali riservate.</p>') if expanded else ''
    reranked = bool(meta.get('reranked_from'))
    if reranked:
        reuse = meta['reuse']
        scope_note = ('<p class="intro">Stesse ' + str(len(views)) + ' query, con top-10 ricalcolata: '
                      'overlap decrescente, poi informatività dei valori condivisi. '
                      + str(reuse['retained']) + ' giudizi precedenti riutilizzati senza modifiche; '
                      + str(reuse['new']) + ' nuove coppie valutate. Le coppie uscite dalla top-10 '
                      'sono escluse da questa presentazione e dalle metriche correnti.</p>')
    if meta.get('refresh_from'):
        reuse = meta['reuse']
        scope_note = ('<p class="intro">27 sorgenti mantenute, tre sostituite nelle posizioni 4, 20 e 26; '
                      'cinque sorgenti aggiunte nelle posizioni 31–35. '
                      + str(reuse['unchanged_judgments']) + ' giudizi precedenti invariati, '
                      + str(reuse['user_corrections']) + ' correzioni esplicite dell’utente e '
                      + str(reuse['new']) + ' nuove coppie valutate. '
                      'Le sorgenti sostituite sono escluse dai risultati correnti.</p>')
    nav = ''.join('<a href="#' + escape(v['query_id'], quote=True) + '">' +
                  escape((str(i) + '. ' if expanded else '') + v['source']['header'] +
                         (' · ' + v['source']['context'].replace('_', ' ') if expanded else '')) +
                  '</a>' for i, v in enumerate(views, 1))
    metric_summary = ''
    macro = metrics['metrics']['macro']
    if 'precision' in macro.get('10', {}):
        rows = []
        for k in ('1', '5', '10'):
            for name, title_name in (('precision', 'P'), ('success', 'Success')):
                value = macro[k][name]['mean']
                rows.append(f'<tr><td>{title_name}@{k}</td><td>' +
                            (f'{value:.2%}' if value is not None else 'N/A') + '</td></tr>')
        for name, title_name in (('mrr', 'MRR@10'), ('ndcg', 'nDCG@10')):
            value = macro['10'][name]['mean']
            rows.append(f'<tr><td>{title_name}</td><td>' +
                        (f'{value:.4f}' if value is not None else 'N/A') + '</td></tr>')
        metric_summary = ('<section id="metriche"><h2>Metriche</h2><table>'
                          '<thead><tr><th>Misura macro</th><th>Valore</th></tr></thead><tbody>' +
                          ''.join(rows) + '</tbody></table><p class="sample">'
                          'Precisione, Success e MRR standard: rilevante = 1; '
                          'non determinabile e non rilevante = 0. '
                          'nDCG: rilevante = 2; non determinabile = 1; non rilevante = 0. '
                          'nDCG confronta l’ordine con quello ideale delle stesse dieci coppie giudicate, '
                          'non dell’intero corpus. Nessuna recall del corpus. Audit ancora pendente.</p></section>')
    if meta.get('binary_transition'):
        transition = meta['binary_transition']
        scope_note += ('<p class="intro">Protocollo binario: '
                       + str(transition['carried_binary_judgments']) + ' giudizi binari conservati e '
                       + str(transition['explicitly_rejudged']) + ' coppie riesaminate con decisione binaria. '
                       'Nessuna nuova valutazione cieca dei giudizi conservati.</p>')
    if meta.get('regrade'):
        revision = meta['regrade']
        human_count = sum(bool(r.get('corrected_by_user')) for v in views for r in v['top10'])
        scope_note = ('<p class="intro">Stesse ' + str(len(views)) + ' query e stessi ranking. '
                      'Rivalutata la top-10 della query ' + str(revision['query_position']) +
                      ' usando le evidenze originali, senza mostrare rango, score o giudizi precedenti. '
                      + str(revision['retained']) + ' giudizi delle altre query conservati; '
                      + str(human_count) + ' correzioni dell’utente ancora attive. '
                      'La rilettura è nella stessa conversazione e non costituisce un audit cieco indipendente.</p>')
    sections = []
    for i, view in enumerate(views, 1):
        cards = []
        for result in view['top10']:
            label = result['label']
            reason_title = {'not_relevant': 'Perché l’ho rifiutata', 'undetermined': 'Perché non posso decidere',
                            'relevant': 'Perché l’ho considerata rilevante'}[label]
            if result.get('corrected_by_user'):
                reason_title = 'Correzione dell’utente'
            cards.append('<article class="result" data-label="' + label + '">' +
                         '<div class="result-head"><h3>' + str(result['rank']) + '. ' +
                         escape(result['candidate']['header']) + '</h3><span class="badge ' + label + '">' +
                         LABELS[label] + '</span></div>' + column_html(result['candidate']) +
                         '<p class="reason"><strong>' + reason_title + '</strong>' +
                         escape(result['reason']) + '</p></article>')
        informative = meta.get('config', {}).get('ranking') == 'overlap-information-v2'
        ranking_title = 'Top 10 · overlap, poi informatività' if informative else 'Top 10 · ordine originale'
        sections.append('<section id="' + escape(view['query_id'], quote=True) + '"><h2>' +
                        str(i) + '. ' + escape(view['source']['header']) + '</h2><div class="columns">' +
                        '<aside class="source"><p class="eyebrow">Colonna query</p>' +
                        column_html(view['source']) + '</aside><div><h3 class="top-title">' + ranking_title + '</h3>' +
                        ''.join(cards) + '</div></div></section>')
    document = ('<!doctype html><html lang="it"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>' + escape(title) + '</title><style>' + STYLE + '</style></head>'
                '<body><main><h1>' + escape(title) + '</h1>'
                '<p class="intro">La colonna query è affiancata ai suoi dieci risultati. '
                'Ogni risultato mostra header, record e valutazione già assegnata, con la motivazione originale.</p>'
                '<p class="intro">I record sono gli stessi delle schede di giudizio, fino a 12 per colonna. '
                'Le valutazioni sono provvisorie: la seconda lettura cieca è ancora da completare.</p>'
                + scope_note + metric_summary + '<nav aria-label="Scegli una colonna query">' + nav + '</nav>' + ''.join(sections) +
                '</main></body></html>')
    with bundle(output, {'kind': 'semantic-relevance-column-presentation', 'evaluation_id': meta['evaluation_id'],
                         'evaluation_manifest_sha256': sha(Path(root)/'manifest.json'),
                         'scores_manifest_sha256': sha(Path(scores)/'manifest.json'),
                         'query_count': len(views), 'results': sum(len(v['top10']) for v in views),
                         'labels': dict(Counter(r['label'] for v in views for r in v['top10'])),
                         'records': 'original judged examples; not a new sample or complete columns'},
                inputs=[root, scores]) as stage:
        (stage/'index.html').write_text(document, encoding='utf-8')
        write(stage/'columns.json', views)
    return {'queries': len(views), 'results': sum(len(v['top10']) for v in views)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evaluation', type=Path)
    parser.add_argument('scores', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(render(args.evaluation, args.scores, args.output))


if __name__ == '__main__':
    main()
