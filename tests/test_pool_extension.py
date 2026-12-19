"""Frozen base reuse must not silently rerank or change judged queries."""
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.pipeline import sha256_file
from src.evaluation.build_pools import load_base


def test_base_identity_snapshot_and_content_are_verified(tmp_path):
    query = dict(query_id="T01", column_id="source:0", table_id="source", values_sha256="values")
    path = tmp_path / "queries.parquet"
    pq.write_table(pa.Table.from_pylist([query]), path)
    complete = dict(status="complete", m4_complete=True, snapshot_sha256="snapshot",
                    artifacts={path.name: {"sha256": sha256_file(path)}})
    (tmp_path / "complete.json").write_text(json.dumps(complete))
    assert load_base(tmp_path, "snapshot", [query])[1] == [query]
    with pytest.raises(ValueError, match="identity"):
        load_base(tmp_path, "snapshot", [{**query, "column_id": "other:0"}])
    with pytest.raises(ValueError, match="Invalid base"):
        load_base(tmp_path, "different", [query])
    with path.open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(ValueError, match="artifact changed"):
        load_base(tmp_path, "snapshot", [query])
