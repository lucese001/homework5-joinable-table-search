import random

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from experiments.random_queries import sample_columns


def test_uniform_nonempty_positions_keep_numeric_and_low_cardinality_columns(tmp_path):
    columns = [{'table_id': 't', 'column_id': 'empty', 'values': []},
               *[{'table_id': str(i), 'column_id': str(i), 'values': [str(i)]} for i in range(20)]]
    path = tmp_path/'columns.parquet'
    pq.write_table(pa.Table.from_pylist(columns, schema=pa.schema([
        ('table_id', pa.string()), ('column_id', pa.string()), ('values', pa.list_(pa.string()))])), path)
    selected, positions = sample_columns(path, 20, 10, 42)
    assert positions == random.Random(42).sample(range(20), 10)
    assert [r['column_id'] for r in selected] == [str(i) for i in positions]
    assert len(set(positions)) == 10
    assert sample_columns(path, 20, 10, 42) == (selected, positions)
    with pytest.raises(ValueError, match='population'):
        sample_columns(path, 21, 10, 42)
