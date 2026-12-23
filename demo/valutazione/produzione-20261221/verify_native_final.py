import json
from pathlib import Path
import pymupdf
from PIL import Image, ImageDraw

base = Path(__file__).parent
raw = json.loads((base / 'raw-native-final.json').read_text(encoding='utf-8'))['structuredContent']
slides = raw['slides']
out = base / 'native-final-render'
out.mkdir(exist_ok=True)
doc = pymupdf.open(base / 'native-final-qa.pdf')
assert len(doc) == len(slides) == 46
for i, (page, slide) in enumerate(zip(doc, slides)):
    page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25)).save(out / (slide['objectId'] + '.png'))
for batch_start in range(0, len(slides), 8):
    subset = slides[batch_start:batch_start+8]
    sheet = Image.new('RGB', (1600, 4 * 475), '#ddd')
    draw = ImageDraw.Draw(sheet)
    for j, slide in enumerate(subset):
        im = Image.open(out / (slide['objectId'] + '.png'))
        im.thumbnail((790, 445))
        x, y = (j % 2)*800, (j // 2)*475
        sheet.paste(im, (x, y+25))
        draw.text((x+5,y+5), f"{batch_start+j+1}: {slide['objectId']}", fill='black')
    sheet.save(out / f'contact-{batch_start//8+1}.png')
checks = {'slide_count': len(slides), 'native_query_tables': {}, 'visible_terminology': {}, 'rendered_pages': len(doc)}
all_text = ''
for slide in slides:
    texts = []
    for el in slide.get('pageElements', []):
        if 'shape' in el:
            texts.extend(t.get('textRun', {}).get('content', '') for t in el['shape'].get('text', {}).get('textElements', []))
    all_text += ''.join(texts)
    if slide['objectId'] in ['eval_02','eval_02_continents','eval_02_french']:
        tables = [e['table'] for e in slide['pageElements'] if 'table' in e]
        assert len(tables) == 1 and tables[0]['rows'] == 6 and tables[0]['columns'] == 1
        assert not any('image' in e for e in slide['pageElements'])
        checks['native_query_tables'][slide['objectId']] = 'header + 5 values, no image'
checks['visible_terminology']['joinabilita_absent'] = 'joinabilità' not in all_text.lower()
checks['visible_terminology']['ideal_pool_absent'] = 'ideale pool' not in all_text.lower()
assert all(checks['visible_terminology'].values())
(base / 'verification-native-final.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False), encoding='utf-8')
print(json.dumps(checks, ensure_ascii=False))
