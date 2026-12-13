"""Independent exact baseline: direct intersections, no postings or shared counting."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
import math

from src.search.contracts import SearchHit, prepare_query
from src.search.frequencies import Frequencies, SnapshotFrequencies


def search(columns: Iterable[dict], values: Iterable[str | None], k: int,
           *, excluded_ids: Iterable[str] = (), frequencies=None) -> list[SearchHit]:
    query = prepare_query(values, k, excluded_ids)
    if not query.values:
        return []
    query_values = frozenset(query.values)
    if frequencies is None:
        # Independent oracle on bounded fixtures: derive df from the complete corpus.
        columns = list(columns)
        frequencies = Frequencies(sum(bool(c['values']) for c in columns),
                                  {v: sum(v in c['values'] for c in columns) for v in query.values})
    if frequencies is not None:
        frequencies.validate(query.values)
    matches = []
    for column in columns:
        if column["column_id"] in query.excluded_ids:
            continue
        shared = query_values.intersection(column["values"])
        overlap = len(shared)
        if overlap:
            information = (sum(math.log(frequencies.documents/max(1, frequencies.values[v]))
                               for v in sorted(shared)) if frequencies is not None and frequencies.documents else 0.0)
            matches.append(SearchHit(column["column_id"], column["table_id"], column.get("header"),
                                     column.get("source"), overlap, overlap/len(query_values), information))
    # Full sort is intentional: independent reference for the heap implementation.
    return sorted(matches, key=lambda hit:(-hit.overlap, -hit.information, hit.column_id))[:query.k]


def search_parquet(path: Path, values: Iterable[str | None], k: int,
                   *, selected: frozenset[str] | None = None, excluded_ids: Iterable[str] = (),
                   frequencies=None) -> list[SearchHit]:
    import pyarrow.parquet as pq
    values = tuple(values)
    if selected is not None:
        raise ValueError('Use a separately manifested snapshot for a restricted population')
    if frequencies is None:
        frequencies = SnapshotFrequencies(path.parent).lookup(prepare_query(values, k).values)
    def columns():
        with pq.ParquetFile(path) as file:
            for batch in file.iter_batches(batch_size=256):
                yield from batch.to_pylist()
    return search(columns(), values, k, excluded_ids=excluded_ids, frequencies=frequencies)
