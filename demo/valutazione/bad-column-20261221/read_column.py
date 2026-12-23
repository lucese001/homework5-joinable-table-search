import json
from pathlib import Path
import pyarrow.parquet as pq

here = Path(__file__).resolve().parent
root = here.parents[2]
p = root/'data/processed/lexical/mentor-full-02/cells.parquet'
rows = pq.read_table(p, columns=['column_index','row_index','text','is_header'],
                     filters=[('table_id','=','5a708ac2c868a712fd72ac14')]).to_pylist()
rows.sort(key=lambda r:(r['row_index'],r['column_index']))
out = dict(table_id='5a708ac2c868a712fd72ac14',rows=rows)
(here/'original-cells.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(columns=max(r['column_index'] for r in rows)+1,
    row_count=max(r['row_index'] for r in rows)+1,
    selected=[r for r in rows if r['column_index']<3]),ensure_ascii=True))
