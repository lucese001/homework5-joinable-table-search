from collections import Counter

import pyarrow as pa
import pyarrow.parquet as pq

from experiments.ai_source_policy import assess, DEFAULT_POLICY
from experiments.ai_source_pool import build_pool


def test_complete_record_threshold_and_numeric_majority():
    assert not assess(6,['Rome','Paris'])['eligible']
    assert assess(7,['Rome','Paris'])['eligible']
    assert assess(7,['same text'])['eligible']  # record count, not distinct cardinality
    assert not assess(20,['1','2','3','Ret'])['eligible']
    assert not assess(20,['-1.5','2e3','40%'])['eligible']
    assert not assess(20,['1','text'])['eligible']
    assert assess(20,['1','Rome','Paris'])['eligible']
    assert not assess(7,[])['eligible']


def test_policy_applied_before_one_per_table_and_costs_use_complete_corpus(tmp_path):
    source=tmp_path/'source';source.mkdir()
    columns=[{'column_id':'t0:bad','table_id':'t0','distinct_count':3,'non_null_count':20,'values':['1','2','shared']},
             {'column_id':'t0:good','table_id':'t0','distinct_count':2,'non_null_count':7,'values':['shared','Rome']},
             {'column_id':'t1:short','table_id':'t1','distinct_count':1,'non_null_count':6,'values':['shared']},
             {'column_id':'t2:good','table_id':'t2','distinct_count':1,'non_null_count':8,'values':['shared']}]
    freq=Counter(v for c in columns for v in c['values'])
    catalog=[{'table_id':t,'source':'urn:'+t,'reference_context':t} for t in ('t0','t1','t2')]
    for name,rows in [('columns',columns),('catalog',catalog),('frequencies',[{'value':v,'df':n} for v,n in freq.items()])]:
        pq.write_table(pa.Table.from_pylist(rows),source/(name+'.parquet'))
    rows=build_pool(source,tmp_path/'work',limit=10,partitions=4,policy=DEFAULT_POLICY)
    assert {r['column_id'] for r in rows}=={'t0:good','t2:good'}
    assert {r['column_id']:r['expected_postings'] for r in rows}=={'t0:good':5,'t2:good':4}
    assert {r['column_id']:r['valid_record_count'] for r in rows}=={'t0:good':7,'t2:good':8}
    assert all(r['numeric_distinct_fraction']==0 for r in rows)


def test_empty_eligible_frame_is_explicit(tmp_path):
    source=tmp_path/'source';source.mkdir()
    for name,rows in [('columns',[{'column_id':'c','table_id':'t','distinct_count':1,'non_null_count':1,'values':['1']}]),
                      ('catalog',[{'table_id':'t','source':'urn:t','reference_context':'t'}]),
                      ('frequencies',[{'value':'1','df':1}])]:
        pq.write_table(pa.Table.from_pylist(rows),source/(name+'.parquet'))
    assert build_pool(source,tmp_path/'work',partitions=4,policy=DEFAULT_POLICY)==[]
