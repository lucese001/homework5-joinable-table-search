"""Read exact-value frequencies from the active Explorer generation."""
from functools import lru_cache
import math

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file

FILE = "frequencies.parquet"
SCHEMA = pa.schema([("value", pa.string()), ("df", pa.int64())])


def stamp(path):
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@lru_cache(maxsize=4)
def verify(path, identity, size, digest):
    if identity[0] != size or pq.read_schema(path) != SCHEMA or sha256_file(path) != digest:
        raise ValueError("Invalid snapshot frequencies")
    if stamp(path) != identity:
        raise ValueError("Snapshot frequencies changed during verification")


def weights(path, manifest, values):
    path = path / FILE
    identity = stamp(path)
    artifact = manifest["artifacts"][FILE]
    verify(path, identity, artifact["bytes"], artifact["sha256"])
    documents = manifest["totals"]["nonempty_columns"]
    with duckdb.connect(config={"memory_limit": "128MB", "threads": "1"}) as db:
        db.register("query_values", pa.table({"value": pa.array(values, type=pa.string())}))
        rows = db.execute(
            "SELECT f.value, f.df FROM read_parquet(?) f SEMI JOIN query_values q USING (value)",
            [str(path)],
        ).fetchall()
    if (stamp(path) != identity or len(rows) != len(values) or {value for value, _ in rows} != set(values)
            or any(df is None or not 1 <= df <= documents for _, df in rows)):
        raise ValueError("Incomplete or invalid snapshot frequencies")
    return {value: math.log(documents / df) for value, df in rows}
