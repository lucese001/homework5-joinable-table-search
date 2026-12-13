"""Ablation invariants: same-table exclusion, shared ideal and unknown judgments."""
import math

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from collections import Counter
from experiments.lexical_ablation import METHODS, join_statistics, ordering, pooled_metrics, scan_rankings
from src.search.frequencies import Frequencies


def test_common_ideal_penalizes_missed_pool_positives():
    result = pooled_metrics(['relevant'] + ['not_relevant']*9, ['relevant']*10, 10)
    assert result['precision'] == .1
    assert result['ndcg'] == pytest.approx(1/sum(1/math.log2(i+2) for i in range(10)))
    assert pooled_metrics(['relevant'], ['relevant', None], 1)['ndcg'] is None


def test_streaming_scan_excludes_every_source_table_column(tmp_path):
    path = tmp_path/'columns.parquet'
    pq.write_table(pa.Table.from_pylist([
        {'column_id': 'source', 'table_id': 'same', 'values': ['A', 'B']},
        {'column_id': 'sibling', 'table_id': 'same', 'values': ['A']},
        {'column_id': 'external', 'table_id': 'other', 'values': ['A']},
    ], schema=pa.schema([('table_id', pa.string()), ('column_id', pa.string()),
                          ('values', pa.list_(pa.string()))])), path)
    tops, counts, audit = scan_rankings(path, [{'values': ['A', 'B'], 'table_id': 'same'}],
                                       Frequencies(3, {'A': 3, 'B': 1}))
    assert counts == [1]
    assert all([h['column_id'] for h in tops[0][method]] == ['external'] for method in METHODS)
    assert audit['all_query_df_reconciled']
    with pytest.raises(ValueError, match='reconcile'):
        scan_rankings(path, [{'values': ['A', 'B'], 'table_id': 'same'}], Frequencies(3, {'A': 2, 'B': 1}))


def test_ablation_can_change_order_without_changing_candidate_scores():
    broad = {'column_id': 'b', 'overlap': 4, 'information': 2.0}
    rare = {'column_id': 'a', 'overlap': 2, 'information': 5.0}
    assert ordering(broad, 'overlap_information') < ordering(rare, 'overlap_information')
    assert ordering(broad, 'overlap_only') < ordering(rare, 'overlap_only')
    assert ordering(rare, 'information_only') < ordering(broad, 'information_only')


def test_operational_join_counts_duplicates_and_unmatched_rows():
    result = join_statistics(Counter({'A': 2, 'B': 1}), Counter({'A': 3}), 4)
    assert result['matched_source_fraction'] == .5
    assert result['left_join_rows'] == 8
    assert result['left_join_expansion'] == 2
    assert result['source_rows_with_multiple_matches'] == 2
    assert result['shared_distinct'] == 1
