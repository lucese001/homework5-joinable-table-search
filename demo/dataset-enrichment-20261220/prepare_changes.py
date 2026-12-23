import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent
raw = json.loads((WORK / 'raw-before.json').read_text(encoding='utf-8'))
deck = raw['structuredContent']
objects = {e['objectId']: e for s in deck['slides'] for e in s.get('pageElements', [])}
requests = []

def transform(oid, x, y, w, h, exemplar=None):
    obj = objects[exemplar or oid]
    size = obj['size']
    width = size['width']['magnitude'] / (12700 if size['width']['unit'] == 'EMU' else 1)
    height = size['height']['magnitude'] / (12700 if size['height']['unit'] == 'EMU' else 1)
    requests.append({'updatePageElementTransform': {'objectId': oid, 'applyMode': 'ABSOLUTE',
        'transform': {'scaleX': w / width, 'scaleY': h / height, 'shearX': 0, 'shearY': 0,
                      'translateX': x, 'translateY': y, 'unit': 'PT'}}})

def fontsize(oid, size):
    requests.append({'updateTextStyle': {'objectId': oid, 'textRange': {'type': 'ALL'},
        'style': {'fontSize': {'magnitude': size, 'unit': 'PT'}}, 'fields': 'fontSize'}})

def replace(oid, new, exemplar=None):
    obj = objects[exemplar or oid]
    old = ''.join(e.get('textRun', {}).get('content', '') for e in obj['shape']['text']['textElements']).rstrip('\n')
    # All source runs in these objects share the same style, including the terminal newline.
    requests.extend([
        {'deleteText': {'objectId': oid, 'textRange': {'type': 'FIXED_RANGE', 'startIndex': 0, 'endIndex': len(old)}}},
        {'insertText': {'objectId': oid, 'insertionIndex': 0, 'text': new}},
    ])

def duplicate(source, target):
    requests.append({'duplicateObject': {'objectId': source, 'objectIds': {source: target}}})

# Slide 2: reuse its metric column, fitting four measures alongside the unchanged example.
replace('dset02_i27', 'Completezza dei dati e posizione degli header')
for i, (number, label) in enumerate([('dset02_i29', 'dset02_i30'), ('dset02_i31', 'dset02_i32'), ('dset02_i33', 'dset02_i34')]):
    y = 170 + i * 84
    transform(number, 48, y, 225, 38)
    transform(label, 48, y + 37, 225, 45)
    fontsize(number, 30)
    fontsize(label, 17)
duplicate('dset02_i29', 'enrich02_header_count')
duplicate('dset02_i30', 'enrich02_header_label')
replace('enrich02_header_count', '78.061', 'dset02_i29')
replace('enrich02_header_label', 'tabelle (14,19%) con header\ndopo la prima riga', 'dset02_i30')
transform('enrich02_header_count', 48, 422, 225, 38, 'dset02_i29')
transform('enrich02_header_label', 48, 459, 225, 43, 'dset02_i30')
fontsize('enrich02_header_count', 30)
fontsize('enrich02_header_label', 16)
duplicate('dset02_sparse_note', 'enrich02_header_note')
replace('enrich02_header_note', 'Il conteggio include le intestazioni su pi\u00f9 righe.', 'dset02_sparse_note')
transform('enrich02_header_note', 292, 477, 525, 26, 'dset02_sparse_note')
requests.append({'updateTextStyle': {'objectId': 'enrich02_header_note', 'textRange': {'type': 'ALL'},
    'style': {'bold': False, 'foregroundColor': {'opaqueColor': {'rgbColor': {'red': 0.29803923, 'green': 0.38431373, 'blue': 0.4392157}}}},
    'fields': 'bold,foregroundColor'}})

# Slide 3: reuse the existing bars and duplicate their native objects for ranks 6-10.
top = json.loads((ROOT / 'results/analysis/analisi-full-02-20261211-r03/full_aggregates.json').read_text(encoding='utf-8'))['top_values'][:10]
replace('dset03a_bar_title', 'I dieci valori pi\u00f9 diffusi')
for i, row in enumerate(top):
    source_i = min(i, 4)
    label, bar, count = [f'dset03a_{kind}{i}' for kind in ('label', 'bar', 'count')]
    if i >= 5:
        for kind in ('label', 'bar', 'count'):
            duplicate(f'dset03a_{kind}4', f'dset03a_{kind}{i}')
        replace(label, row['value'], 'dset03a_label4')
        replace(count, f"{row['document_frequency']:,}".replace(',', '.'), 'dset03a_count4')
    y = 188 + i * 29
    transform(label, 48, y, 178, 26, f'dset03a_label{source_i}')
    transform(bar, 235, y + 5, 224 * row['document_frequency'] / top[0]['document_frequency'], 17, f'dset03a_bar{source_i}')
    transform(count, 468, y, 105, 26, f'dset03a_count{source_i}')
    fontsize(label, 17)
    fontsize(count, 16)
transform('dset03a_bar_axis', 48, 489, 525, 27)

plan = {'slides': [
    {'id': 'dset02', 'role': 'Data completeness and declared header positions', 'exemplar': 'existing dset02',
     'method': 'edit in place; duplicate metric and note objects; keep native example table'},
    {'id': 'dset03a', 'role': 'Ten most widespread values by column membership', 'exemplar': 'existing dset03a',
     'method': 'edit in place; duplicate native bars, labels and counts; keep right-side statistics'},
], 'facts': {'header_tables_after_first_row': 78061, 'tables': 550271, 'percentage': 78061 / 550271 * 100,
             'interpretation': 'Tables with any is_header cell at row_index > 0, including multi-row headers; not independently verified errors.',
             'top10': top},
    'sources': ['results/analysis/analisi-full-02-20261211-r03/full_summary.json',
                'results/analysis/analisi-full-02-20261211-r03/full_aggregates.json', 'src/data/discovery.py'],
    'unchanged_slides': ['dset01', 'dset03b', 'dset04'], 'requests': requests}
(WORK / 'change-plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'requests': len(requests), 'top10': top, 'header_tables': 78061}))
