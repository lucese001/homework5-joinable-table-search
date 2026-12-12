from collections import Counter,defaultdict
import hashlib

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from experiments.ai_campaign import ScreeningCheckpoint
from experiments.ai_source_pool import build_pool


def test_bounded_frame_matches_independent_python_selection(tmp_path):
    source=tmp_path/'source';source.mkdir()
    columns=[];catalog=[]
    for table in range(60):
        tid=f't{table:03}'
        catalog.append({'table_id':tid,'source':f'urn:{tid}','reference_context':tid})
        for col,n in enumerate((1,20,250)):
            values=[f'{col}:{i}' for i in range(n)]
            columns.append({'column_id':f'{tid}:{col}','table_id':tid,'distinct_count':n,'values':values})
    frequencies=Counter(value for col in columns for value in col['values'])
    pq.write_table(pa.Table.from_pylist(columns),source/'columns.parquet')
    pq.write_table(pa.Table.from_pylist(catalog),source/'catalog.parquet')
    pq.write_table(pa.Table.from_pylist([{'value':v,'df':n} for v,n in frequencies.items()]),source/'frequencies.parquet')
    def key(col):
        return hashlib.sha256(('42:'+col['column_id']).encode()).hexdigest(),col['column_id']
    groups=defaultdict(list)
    for table in catalog:
        winner=min((c for c in columns if c['table_id']==table['table_id']),key=key)
        cost=sum(frequencies[v] for v in winner['values'])
        cardinality='1-5' if winner['distinct_count']<=5 else '6-20' if winner['distinct_count']<=20 else '21+'
        band='1-100' if cost<=100 else '101-10000' if cost<=10000 else '10001+'
        groups[cardinality,band].append(winner)
    expected=[]
    for band,items in groups.items():
        for turn,item in enumerate(sorted(items,key=key),1):
            expected.append((turn,*band,item['column_id']))
    expected=sorted(expected)[:30]
    actual=build_pool(source,tmp_path/'work',limit=30,seed=42,partitions=4)
    assert [(row['turn'],row['cardinality_band'],row['cost_band'],row['column_id']) for row in actual]==expected
    assert len({row['table_id'] for row in actual})==30
    assert all(row['expected_postings']==sum(frequencies[v] for v in next(c for c in columns if c['column_id']==row['column_id'])['values']) for row in actual)


def test_checkpoint_rejects_changed_identity_and_corrupt_records(tmp_path):
    path=tmp_path/'checkpoint'
    cache=ScreeningCheckpoint(path,{'snapshot':'one'})
    cache.append({'screening':{'column_id':'a'},'eligible':None})
    (path/'.incomplete.tmp').write_text('partial',encoding='utf-8')
    assert len(ScreeningCheckpoint(path,{'snapshot':'one'}).records)==1
    with pytest.raises(ValueError,match='another snapshot'):
        ScreeningCheckpoint(path,{'snapshot':'other'})
    p=path/'000001.json'
    p.write_text(p.read_text().replace('"a"','"changed"'),encoding='utf-8')
    with pytest.raises(ValueError,match='Changed screening'):
        ScreeningCheckpoint(path,{'snapshot':'one'})
