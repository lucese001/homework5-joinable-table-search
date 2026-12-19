"""Independent row alignment, label isolation, immutable sources and zero-network preparation."""
from contextlib import closing
import json
from pathlib import Path
import socket
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import tiktoken

from src.data.pipeline import sha256_file
from src.evaluation.semantic_prepare import prepare, verify, sampled_rows, table_context, examples_from_queue
from src.lexical.generation import build
from test_lexical_pipeline import raw_table


def test_original_coordinates_skip_multiple_header_rows_and_sample_endpoints():
    assert sampled_rows(8, [0, 3], 3) == [1, 4, 7]
    assert sampled_rows(3, [0], 30) == [1, 2]
    with pytest.raises(ValueError):
        sampled_rows(1, [0], 3)


def test_token_limit_reduces_rows_without_changing_cells_or_columns():
    encoder = tiktoken.get_encoding('o200k_base')
    table = dict(table_id='x', reference_context='Title', source='Source', column_count=3)
    grid = {(r, c): f'cell-{r}-{c} ' * 60 for r in range(10) for c in range(3)}
    value = table_context(table, ['a', 'b', 'c'], 'Original summary', list(range(10)), grid, 10, encoder, 1800)
    assert value['sampling']['rows_reduced_for_token_limit']
    assert len(value['rows']) < 10
    assert value['headers'] == ['a', 'b', 'c']
    for r, cells in zip(value['sampling']['original_row_indexes'], value['rows']):
        assert cells == [grid[r, c] for c in range(3)]


@pytest.fixture
def prepared_semantic(tmp_path, monkeypatch):
    root = tmp_path
    raw = root / 'raw.jsonl'
    raw.write_text('\n'.join(json.dumps(raw_table(oid, [
        ['Name', 'Context'], [oid+' one', 'α'], [oid+' two', 'β'], [oid+' three', 'γ'],
        [oid+' four', 'δ'], [oid+' five', 'ε']])) for oid in ['s1', 's2', 'a', 'b', 'c', 'd']), encoding='utf-8')
    build(raw, root/'data/processed/lexical', 'fixture')
    lex = root/'data/processed/lexical/fixture'
    semantic = root/'data/processed/semantic/fixture'; semantic.mkdir(parents=True)
    profiles = semantic/'profiles.parquet'
    pq.write_table(pa.Table.from_pylist([{'table_id': oid, 'description': 'Existing summary of '+oid}
                                       for oid in ['s1', 's2', 'a', 'b', 'c']]), profiles)
    snapshot = sha256_file(lex/'manifest.json')
    (semantic/'embeddings.json').write_text(json.dumps({'identity': {
        'snapshot_sha256': snapshot, 'profiles_sha256': sha256_file(profiles)}}))
    generation = root/'pools'; generation.mkdir()
    queries = [dict(query_id='T01', column_id='mentor:s1:0', table_id='s1'),
               dict(query_id='T02', column_id='mentor:s2:0', table_id='s2')]
    pool = [dict(query_id='T01' if i < 2 else 'T02', candidate_column_id='mentor:'+oid+':0', table_id=oid,
                 top10=True, source_mask=31, rank=1) for i, oid in enumerate(['a', 'b', 'c', 'd'])]
    for name, rows in [('queries', queries), ('pool', pool), ('development', [dict(query_id='T01', candidate_column_id='reserved')])]:
        pq.write_table(pa.Table.from_pylist(rows), generation/(name+'.parquet'))
    (generation/'complete.json').write_text(json.dumps(dict(status='complete', m4_complete=True, generation='fixture',
        snapshot_sha256=snapshot, artifacts={p.name:{'sha256':sha256_file(p)} for p in generation.iterdir()})))
    choices = [{'task_id': 'e'+str(i), 'semantic_label': int(i < 2)} for i in range(4)]
    config = json.loads(Path('config/evaluation_semantic_luna.json').read_text())
    config.update(expected_query_count=2, pairs_per_query=2, examples=choices, requests_per_file=2)
    config_path = root/'config.json'; config_path.write_text(json.dumps(config))
    queue = root/'human.sqlite'
    with closing(sqlite3.connect(queue)) as db, db:
        db.executescript('''CREATE TABLE tasks(task_id TEXT,annotator TEXT,query_id TEXT,source_id TEXT,candidate_id TEXT);
            CREATE TABLE final_judgments(task_id TEXT,semantic_label INTEGER,revision INTEGER);
            CREATE TABLE metadata(payload TEXT);''')
        db.execute('INSERT INTO metadata VALUES(?)', (json.dumps(dict(snapshot_sha256=snapshot,
            corpus_stamps={n:[(lex/n).stat().st_size,(lex/n).stat().st_mtime_ns] for n in ['manifest.json','lookup.sqlite','cells.parquet','columns.parquet']})),))
        for i, (row, choice) in enumerate(zip(pool, choices)):
            db.execute('INSERT INTO tasks VALUES(?,?,?,?,?)', (choice['task_id'], 'Luca', row['query_id'], queries[i//2]['column_id'], row['candidate_column_id']))
            db.execute('INSERT INTO final_judgments VALUES(?,?,0)', (choice['task_id'], choice['semantic_label']))
    queue_hash = sha256_file(queue)
    tiktoken.get_encoding('o200k_base')
    def blocked(*args, **kwargs):
        raise AssertionError('Network must never be used during preparation')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    output = root/'prepared-luna'
    report = prepare(root, generation, queue, output, config_path=config_path,
                     prompt_path=Path('prompts/evaluation/semantic_relevance_it_v1.txt').resolve())
    assert sha256_file(queue) == queue_hash
    return output, report, root


def test_preparation_is_complete_blinded_balanced_reproducible_and_offline(prepared_semantic):
    output, report, _ = prepared_semantic
    assert report['api_calls'] == 0 and report['pairs'] == 4 and report['queries'] == 2
    assert report['fewshot_overlap_pairs'] == 4 and report['max_example_rows'] == 3
    assert report['max_target_rows'] == 5
    assert report['tables_without_existing_summary'] == 1
    assert verify(output)['status'] == 'verified_offline'
    examples = json.loads((output/'examples.json').read_text())
    assert [e['semantic_label'] for e in examples] == [1,1,0,0]
    for path in output.glob('requests-*.jsonl'):
        for line in path.read_text().splitlines():
            request = json.loads(line)
            payload = json.loads(request['body']['input'][1]['content'])
            assert request['body']['reasoning'] == {'effort': 'none'}
            assert set(payload) == {'examples','query','candidates'}
            assert len(payload['candidates']) == 2
            assert all(set(c) == {'id','column'} for c in payload['candidates'])
            assert all(len(e['query']['rows']) == 3 for e in payload['examples'])
            for candidate in payload['candidates']:
                if candidate['column']['table_id'] == 'd':
                    assert candidate['column']['summary'] is None
                    assert candidate['column']['summary_status'] == 'not_available_in_existing_profiles'
    assert not list(output.glob('*batch-state*'))


def test_verify_rejects_changed_prepared_payload(prepared_semantic):
    output, _, _ = prepared_semantic
    path = next(output.glob('requests-*.jsonl'))
    path.write_text(path.read_text()+'\n')
    with pytest.raises(ValueError, match='artifact changed'):
        verify(output)


def test_examples_require_real_current_votes_and_four_unique_pairs(prepared_semantic):
    _, _, root = prepared_semantic
    choices = [{'task_id': 'e'+str(i), 'semantic_label': int(i < 2)} for i in range(4)]
    assert len(examples_from_queue(root/'human.sqlite', choices)) == 4
    duplicate = [choices[0], choices[0], *choices[2:]]
    with pytest.raises(ValueError, match='Repeated'):
        examples_from_queue(root/'human.sqlite', duplicate)
    with closing(sqlite3.connect(root/'human.sqlite')) as db, db:
        db.execute("UPDATE final_judgments SET semantic_label=0 WHERE task_id='e0'")
    with pytest.raises(ValueError, match='changed'):
        examples_from_queue(root/'human.sqlite', choices)
