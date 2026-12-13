"""Independent checks of nested masks, source weighting and exact retrieval."""
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from experiments.incomplete_source import make_runs, query_average, sample_values, stream_rankings
from src.search.brute_force import search as brute_force
from src.search.frequencies import Frequencies


def test_masks_are_nested_reproducible_and_use_distinct_values():
    values = [str(i) for i in range(20)]
    a = sample_values(values, .75, 42, 'query')
    b = sample_values(values, .5, 42, 'query')
    assert len(a) == 15 and len(b) == 10 and set(b) < set(a)
    assert a == sample_values(list(reversed(values)) + values, .75, 42, 'query')
    assert a != sample_values(values, .75, 43, 'query')


def test_rounding_low_cardinality_and_empty_source():
    assert len(sample_values(['A', 'B'], .75, 42, 'q')) == 1
    assert len(sample_values(['A'], .5, 42, 'q')) == 1
    with pytest.raises(ValueError):
        sample_values([], .5, 42, 'q')


def test_streaming_matches_oracle_excludes_siblings_and_keeps_short_lists(tmp_path):
    columns = [{'column_id': 'q', 'table_id': 'same', 'values': ['A', 'B', 'C', 'D']},
               {'column_id': 'sibling', 'table_id': 'same', 'values': ['A', 'B']},
               {'column_id': 'a', 'table_id': 'other', 'values': ['A', 'B', 'C']},
               {'column_id': 'b', 'table_id': 'another', 'values': ['C', 'D']}]
    path = tmp_path/'columns.parquet'
    pq.write_table(pa.Table.from_pylist(columns, schema=pa.schema([
        ('table_id', pa.string()), ('column_id', pa.string()), ('values', pa.list_(pa.string()))])), path)
    runs = make_runs([dict(query_id='q', column_id='q', table_id='same', article_group='article', values=['A', 'B', 'C', 'D'])])
    assert len(runs) == 11
    freq = Frequencies(4, {v: sum(v in c['values'] for c in columns) for v in 'ABCD'})
    tops, counts, audit = stream_rankings(path, runs, freq)
    for run, hits in zip(runs, tops):
        oracle = brute_force(columns, run['values'], 10, excluded_ids=['q', 'sibling'])
        assert [(h['column_id'], h['overlap']) for h in hits] == [(h.column_id, h.overlap) for h in oracle]
        assert len(hits) <= 2
    assert audit['all_df_reconciled'] and counts[0] == 2


def test_replicates_are_averaged_within_each_source_before_macro_scoring():
    def row(qid, value):
        return {'query_id': qid, 'article_group': qid, 'condition': '50%',
                'metrics': {k: {m: value for m in ('precision', 'success', 'mrr', 'ndcg')} for k in ('1', '5', '10')},
                'actual_retained_fraction': .5, 'candidate_count': 20, 'expected_logical_postings': 100,
                'returned': 10, 'new_top10_members': 2}
    results = query_average([row('a', 1), row('a', 0), row('b', .2)])
    assert len(results) == 2
    assert results[0]['metrics']['10']['precision'] == .5
    assert results[0]['replicates'] == 2
