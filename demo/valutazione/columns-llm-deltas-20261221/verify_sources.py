import json
from pathlib import Path
import pyarrow.parquet as pq

root = Path(__file__).resolve().parents[3]
folder = root / 'data/processed/lexical/mentor-full-02'
cases = [('French', '5a70d51ac868a712fd796f0b', 7),
         ('Cosmic Call', '5a70b80ac868a712fd76e71b', 2),
         ('Stargate (device)', '5a709152c868a712fd732457', 2)]
out = []
for name, table_id, column in cases:
    rows = pq.read_table(folder / 'cells.parquet', columns=['row_index', 'text', 'is_header'],
                         filters=[('table_id', '=', table_id), ('column_index', '=', column),
                                  ('row_index', '<', 10)]).to_pylist()
    rows.sort(key=lambda r: r['row_index'])
    out.append(dict(name=name, table_id=table_id, column_index=column, rows=rows))
metrics = json.loads((root / 'results/validation/evaluation-after-top10-census-20261221/metrics.json').read_text())
deltas = {r: {e: {k: (v['estimates']['llm']['ndcg'] - v['estimates']['ppi']['ndcg']) * 100
                 for k, v in c.items()} for e, c in b['engines'].items()}
          for r, b in metrics['rubrics'].items()}
data = dict(columns=out, deltas_pp=deltas)
Path(__file__).with_name('source-data.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(data, ensure_ascii=True))
