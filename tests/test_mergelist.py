"""Progressive M3 smoke correctness; systematic extended validation remains M4."""
from contextlib import contextmanager
import json
from pathlib import Path
import random

import pytest

from src.search.brute_force import search as brute_force
from src.search.mergelist import search

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/search_columns.json"


class MemoryBackend:
    def __init__(self, columns, page_size=2):
        self.columns, self.page_size = columns, page_size
        self.opened = self.closed = self.metadata_calls = 0

    @contextmanager
    def snapshot(self, metrics):
        self.opened += 1
        try:
            yield self
        finally:
            self.closed += 1

    def posting_pages(self, value):
        ids = [row["column_id"] for row in self.columns if value in row["values"]]
        for i in range(0,len(ids),self.page_size):
            yield ids[i:i+self.page_size]

    def metadata(self, ids):
        self.metadata_calls += 1
        return {r["column_id"]:r for r in self.columns if r["column_id"] in ids}

    def frequencies(self, terms):
        from src.search.frequencies import Frequencies
        return Frequencies(sum(bool(r['values']) for r in self.columns),
                           {v: sum(v in r['values'] for r in self.columns) for v in terms})


@pytest.mark.parametrize("page_size", [1,2,1000])
def test_manual_expected_ties_exclusions_and_work(page_size):
    columns = json.loads(FIXTURE.read_text(encoding="utf-8"))
    backend = MemoryBackend(columns,page_size)
    result = search(backend, [" Roma ","Milano","Roma"], 10, excluded_ids=["mentor:fixture-a:0"])
    assert [(h.column_id,h.overlap,h.coverage) for h in result.hits] == [
        ("mentor:fixture-e:0",2,1.0),("mentor:fixture-b:0",1,0.5)]
    assert result.hits == brute_force(columns,[" Roma ","Milano","Roma"],10,excluded_ids=["mentor:fixture-a:0"])
    assert result.metrics.postings_read == 5  # W(Q), BEFORE excluding source column.
    assert result.metrics.query_cardinality == result.metrics.candidate_count == 2
    assert backend.opened == backend.closed == backend.metadata_calls == 1
    assert result.metrics.overhead_time_ms >= 0


def test_empty_query_and_no_match_avoid_unneeded_metadata():
    backend = MemoryBackend(json.loads(FIXTURE.read_text(encoding="utf-8")))
    assert search(backend,[None," "],5).hits == []
    assert backend.opened == 0
    result = search(backend,["absent"],5)
    assert result.hits == [] and backend.metadata_calls == 0
    assert backend.opened == backend.closed == 1


def test_seeded_heap_matches_independent_full_sort():
    rng = random.Random(42)
    columns = [{"column_id":f"mentor:r:{i:03}","table_id":"r", "header":None,"source":None,
                "values":rng.sample([str(i) for i in range(20)], rng.randrange(10))} for i in range(50)]
    for k in (1,2,5,100):
        values = rng.sample([str(i) for i in range(20)],7)
        actual = search(MemoryBackend(columns),values,k).hits
        expected = brute_force(columns,values,k)
        assert [(h.column_id, h.overlap, h.coverage) for h in actual] == [
            (h.column_id, h.overlap, h.coverage) for h in expected]
        assert [h.information for h in actual] == pytest.approx([h.information for h in expected])
