"""Independent IDF expectations, complete reads and snapshot-bound Parquet df."""
from contextlib import contextmanager
import json
import math
from pathlib import Path
from unittest.mock import patch

import pytest

from experiments.ai_runtime import observed_search
from src.lexical.generation import build
from src.lexical.indexes import VerifiedSession
from src.lexical.store import Store
from src.search.frequencies import Frequencies, SnapshotFrequencies
from src.search.brute_force import search as brute_force
from src.search.mergelist import rank_all, search


def rows():
    return [{'column_id': 'mentor:'+name+':0', 'table_id': name, 'values': values}
            for name, values in [('source', ['common', 'rare']), ('a', ['common']),
                                 ('b', ['common']), ('z', ['rare']), ('empty', [])]]


@pytest.mark.parametrize('page_size', [1, 3])
def test_rare_shared_value_wins_tie_before_id_and_k(memory_backend, page_size):
    data = rows()
    freq = Frequencies(4, {'common': 3, 'rare': 2})
    backend = memory_backend(data, page_size)
    result = search(backend, ['rare', ' common ', 'rare', None], 1,
                    excluded_ids=['mentor:source:0'], frequencies=freq)
    assert result.hits[0].column_id == 'mentor:z:0'
    assert result.hits[0].overlap == 1
    assert result.hits[0].information == math.log(2)
    assert result.metrics.postings_read == 5
    assert result.metrics.candidate_count == 3
    assert result.hits == brute_force(data, ['common', 'rare'], 1,
                                      excluded_ids=['mentor:source:0'], frequencies=freq)
    full = rank_all(backend, ['common', 'rare'], excluded_ids=['mentor:source:0'], frequencies=freq)
    assert full.rows == [('mentor:z:0', 1), ('mentor:a:0', 1), ('mentor:b:0', 1)]


def test_overlap_remains_primary_and_zero_information_still_matches(memory_backend):
    data = rows()
    result = search(memory_backend(data), ['common', 'rare'], 10,
                    frequencies=Frequencies(4, {'common': 3, 'rare': 2}))
    assert [(h.column_id, h.overlap) for h in result.hits][:2] == [('mentor:source:0', 2), ('mentor:z:0', 1)]
    universal = [{'column_id': name, 'table_id': name, 'values': ['same']} for name in ['z', 'a']]
    hits = search(memory_backend(universal), ['same'], 10,
                  frequencies=Frequencies(2, {'same': 2})).hits
    assert [(h.column_id, h.information) for h in hits] == [('a', 0), ('z', 0)]


def test_observation_wrapper_keeps_frequency_provider(memory_backend):
    class Backend(memory_backend):
        def frequencies(self, terms):
            assert terms == ('common', 'rare')
            return Frequencies(4, {'common': 3, 'rare': 2})
    result, _ = observed_search(Backend(rows()), ['rare', 'common'], ['mentor:source:0'], k=1)
    assert result.hits[0].column_id == 'mentor:z:0'


@pytest.mark.parametrize('batch_size', [1, 2, 16])
def test_verified_batches_preserve_term_weights_and_full_counts(memory_backend, batch_size):
    data = rows()
    class Raw:
        def posting_pages(self, encoded):
            yield [r['column_id'] for r in data if encoded[3:] in r['values']]
        def named_posting_pages(self, terms):
            # Reverse names as Elasticsearch need not return matched names in order.
            hits = [(r['column_id'], list(reversed([i for i, t in enumerate(terms) if t[3:] in r['values']])))
                    for r in reversed(data)]
            yield [(cid, indexes) for cid, indexes in hits if indexes]
    class Lookup:
        def frequency(self, value): return sum(value in r['values'] for r in data)
        def column(self, cid): return next(r for r in data if r['column_id'] == cid)
    class Backend:
        def frequencies(self, terms): return Frequencies(4, {'common': 3, 'rare': 2})
        @contextmanager
        def snapshot(self, metrics):
            yield VerifiedSession(Raw(), Lookup(), float('inf'), batch_size)
    expected = brute_force(data, ['common', 'rare'], 10,
                           frequencies=Frequencies(4, {'common': 3, 'rare': 2}))
    result = search(Backend(), ['common', 'rare'], 10)
    assert result.hits == expected
    assert result.metrics.postings_read == 5


def test_incomplete_frequency_input_is_rejected(memory_backend):
    with pytest.raises(ValueError, match='incomplete'):
        search(memory_backend(rows()), ['common', 'rare'], 1,
               frequencies=Frequencies(4, {'common': 3}))


def test_weighted_digest_discards_collisions_before_scoring():
    value = 'x'*33000
    class Raw:
        def posting_pages(self, term):
            assert term.startswith('sha256:')
            yield ['a', 'collision', 'z']
    class Lookup:
        def frequency(self, term): return 2
        def filter_value(self, ids, term):
            assert term == value
            return [cid for cid in ids if cid != 'collision']
    weight = math.log(3/2)
    session = VerifiedSession(Raw(), Lookup(), float('inf'), 16)
    assert list(session.weighted_matching_pages([value], {value: weight})) == [[('a', weight), ('z', weight)]]


def test_frequency_failure_does_not_fall_back_to_id(memory_backend):
    class Backend(memory_backend):
        def frequencies(self, terms):
            raise FileNotFoundError('frequency artifact unavailable')
    with pytest.raises(FileNotFoundError, match='unavailable'):
        search(Backend(rows()), ['rare'], 10)


def test_missing_frequency_provider_is_an_error():
    with pytest.raises(ValueError, match='frequencies are required'):
        search(object(), ['rare'], 10)


def test_parquet_adapter_reads_current_schema_and_rejects_changes(tmp_path):
    source = tmp_path/'tables.json'
    tables = []
    for row in rows():
        texts = ['Value', *row['values']]
        tables.append({'_id': {'$oid': row['table_id']},
                       'maxDimensions': {'row': len(texts)-1, 'column': 0},
                       'cells': [{'Coordinates': {'row': i, 'column': 0}, 'isHeader': i == 0,
                                  'cleanedText': text} for i, text in enumerate(texts)]})
    source.write_text('\n'.join(json.dumps(t) for t in tables), encoding='utf-8')
    build(source, tmp_path/'generations', 'fixture')
    directory = tmp_path/'generations/fixture'
    store = Store(directory)
    try:
        freq = store.query_frequencies(('common', 'rare', 'absent'))
        assert freq == Frequencies(4, {'common': 3, 'rare': 2, 'absent': 0})
        # The ranking source is the Parquet, not the SQLite df lookup.
        with patch.object(store, 'frequency', side_effect=AssertionError('SQLite not allowed')):
            assert store.query_frequencies(('rare',)).values == {'rare': 2}
        manifest = directory/'manifest.json'
        manifest.write_text(manifest.read_text()+' ', encoding='utf-8')
        with pytest.raises(ValueError, match='changed'):
            store.query_frequencies(('rare',))
    finally:
        store.close()
    with (directory/'frequencies.parquet').open('ab') as stream:
        stream.write(b'corrupt')
    with pytest.raises(ValueError, match='verification|changed'):
        SnapshotFrequencies(directory)
