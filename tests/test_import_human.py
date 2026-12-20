"""Import actual original-cell fixture votes without replacing immutable history."""

from contextlib import closing
import json
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.pipeline import sha256_file
from src.evaluation.human import Queue, Review
from src.evaluation.import_human import import_export, state
from test_human_review import prepared
from test_human_audit import revisable
from test_human_dual import dual


def read_state(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        return state(db)


def write_export(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


@pytest.fixture
def transfer(dual):
    queue = dual
    with closing(sqlite3.connect(queue)) as db:
        db.row_factory = sqlite3.Row
        tasks = [dict(r) for r in db.execute('SELECT * FROM tasks ORDER BY ordinal')]
        meta = json.loads(db.execute('SELECT payload FROM metadata').fetchone()[0])
        audit = queue.parent / 'audit_manifest.parquet'
        pq.write_table(pa.Table.from_pylist([{'query_id': r['query_id'], 'source_id': r['source_id'],
            'candidate_column_id': r['candidate_id'], 'annotator': r['annotator'],
            'audit_group': 'G1', 'M_g': 100, 'm_g': 50, 'rho': .5} for r in tasks]), audit)
        prediction = queue.parent / 'frozen-predictions.json'
        prediction.write_text('fixture original predictions')
        meta.update(pairs=50, audit_manifest_sha256=sha256_file(audit),
                    groups={'G1': {'population': 100, 'sample': 50, 'rho': .5}},
                    prediction_sources_sha256={str(prediction): sha256_file(prediction)})
        db.execute('UPDATE metadata SET payload=?', (json.dumps(meta),))
        db.commit()
        portable = queue.with_name('forest.sqlite')
        with closing(sqlite3.connect(portable)) as other:
            db.backup(other)

    def annotate(path, users):
        review = Review(Queue(path))
        try:
            for user in users:
                first = None
                while review.queue.next(user)[0] is not None:
                    pair = review.next(user)['pair']
                    first = first or pair
                    review.save(user, pair['task_id'], 0, pair['receipt'], 1)
                if user != 'Dragos':
                    review.revise(user, first['task_id'], 0, first['receipt'], 0, user + '-event', 0)
        finally:
            review.store.close()

    annotate(queue, ['Luca', 'Dragos'])
    annotate(portable, ['Forest'])
    with closing(sqlite3.connect(portable)) as db:
        db.row_factory = sqlite3.Row
        export = {'campaign': queue.parent.name, 'annotator': 'Forest',
                  **{k: meta[k] for k in ('human_session', 'snapshot_sha256', 'audit_manifest_sha256')},
                  'labels': {'label': 'joinability', 'semantic_label': 'semantic_relevance'},
                  **{name: [dict(r) for r in db.execute(f"SELECT * FROM {name} WHERE annotator='Forest'")]
                     for name in ('judgments', 'revisions', 'final_judgments')}}
    source = queue.parent / 'forest.json'
    write_export(source, export)
    return queue, source, export


def test_complete_import_remaps_revision_preserves_history_and_is_idempotent(transfer):
    queue, source, exported = transfer
    before = read_state(queue)
    verified = import_export(queue, source)
    assert verified['status'] == 'verified' and verified['complete']
    assert verified['verified_evidence_receipts'] == 52
    assert read_state(queue) == before
    output = queue.parent / 'import-artifacts'
    report = import_export(queue, source, output, apply=True)
    assert report['inserted_originals'] == 17 and report['inserted_revisions'] == 1
    assert report['revision_id_map'] == {0: 0, 1: 2}
    assert report['judgments'] == 50 and report['revisions'] == 2
    assert report['reserved_human_acts'] == report['human_queue_budget'] == 106
    after = read_state(queue)
    assert after['tasks'] == before['tasks']
    assert [r for r in after['judgments'] if r['annotator'] != 'Forest'] == before['judgments']
    assert [r for r in after['revisions'] if r['annotator'] != 'Forest'] == before['revisions']
    assert [r for r in after['judgments'] if r['annotator'] == 'Forest'] == sorted(exported['judgments'], key=lambda r: r['task_id'])
    assert read_state(output / 'queue-before.sqlite') == before
    assert (output / source.name).read_bytes() == source.read_bytes()
    assert json.loads(after['metadata'][0]['payload'])['status'] == 'complete_human_annotation'
    with closing(sqlite3.connect(queue)) as db:
        row = db.execute("SELECT label,semantic_label,original_semantic_label,revision FROM final_judgments WHERE task_id=?",
                         (exported['revisions'][0]['task_id'],)).fetchone()
        assert row == (0, 0, 1, 2)
        with pytest.raises(sqlite3.IntegrityError, match='Immutable'):
            db.execute("UPDATE judgments SET semantic_label=0 WHERE annotator='Forest'")
    again = import_export(queue, source, output, apply=True)
    assert again['status'] == 'already_imported'
    assert again['inserted_originals'] == again['inserted_revisions'] == 0
    assert read_state(queue) == after


@pytest.mark.parametrize('bad', ['session', 'snapshot', 'manifest', 'campaign', 'missing', 'duplicate',
    'boolean', 'missing_semantic', 'definitions', 'final', 'evidence', 'chain', 'mixed', 'event', 'budget', 'frozen'])
def test_invalid_exports_leave_queue_unchanged(transfer, bad):
    queue, source, exported = transfer
    if bad == 'session': exported['human_session'] = 'another-session'
    elif bad == 'snapshot': exported['snapshot_sha256'] = '0' * 64
    elif bad == 'manifest': exported['audit_manifest_sha256'] = '0' * 64
    elif bad == 'campaign': exported['campaign'] = 'another-campaign'
    elif bad == 'missing': exported['judgments'].pop()
    elif bad == 'duplicate': exported['judgments'].append(exported['judgments'][0])
    elif bad == 'boolean': exported['judgments'][0]['semantic_label'] = True
    elif bad == 'missing_semantic': del exported['judgments'][0]['semantic_label']
    elif bad == 'definitions': exported['labels']['label'] = 'semantic_relevance'
    elif bad == 'final': exported['final_judgments'][0]['label'] = 1
    elif bad == 'evidence': exported['judgments'][0]['evidence_sha256'] = '0' * 64
    elif bad == 'chain': exported['revisions'][0]['expected_revision'] = 99
    elif bad == 'mixed': exported['revisions'][0]['annotator'] = 'Luca'
    elif bad == 'event': exported['revisions'][0]['event_id'] = 'Luca-event'
    elif bad == 'budget':
        with closing(sqlite3.connect(queue)) as db, db:
            meta = json.loads(db.execute('SELECT payload FROM metadata').fetchone()[0])
            meta['total_human_budget'] -= 1
            db.execute('UPDATE metadata SET payload=?', (json.dumps(meta),))
    elif bad == 'frozen': (queue.parent / 'frozen-predictions.json').write_text('changed')
    write_export(source, exported)
    before = read_state(queue)
    output = queue.parent / 'must-not-exist'
    with pytest.raises(ValueError):
        import_export(queue, source, output, apply=True)
    assert read_state(queue) == before
    assert not output.exists()


def test_late_sql_failure_rolls_back_both_labels_and_all_rows(transfer):
    queue, source, _ = transfer
    with closing(sqlite3.connect(queue)) as db, db:
        db.execute("""CREATE TRIGGER reject_imported_revision BEFORE INSERT ON revisions
                      WHEN NEW.annotator='Forest' BEGIN SELECT RAISE(ABORT,'fixture failure'); END""")
    before = read_state(queue)
    with pytest.raises(sqlite3.IntegrityError, match='fixture failure'):
        import_export(queue, source, queue.parent / 'failed-import', apply=True)
    assert read_state(queue) == before


def test_conflicting_existing_original_is_never_overwritten(transfer):
    queue, source, exported = transfer
    original = exported['judgments'][0]
    with closing(sqlite3.connect(queue)) as db, db:
        db.execute('INSERT INTO judgments VALUES(?,?,?,?,?,?)',
                   (original['task_id'], 'Forest', 1, original['saved_at_utc'], original['evidence_sha256'], 1))
    before = read_state(queue)
    with pytest.raises(ValueError, match='Conflicting original'):
        import_export(queue, source, queue.parent / 'conflict', apply=True)
    assert read_state(queue) == before


def test_multiple_revisions_are_remapped_as_a_chain(transfer):
    queue, source, exported = transfer
    first = exported['revisions'][0]
    exported['revisions'].append({**first, 'id': 2, 'expected_revision': 1,
                                 'label': 1, 'previous_label': 0, 'event_id': 'Forest-second'})
    for row in exported['final_judgments']:
        if row['task_id'] == first['task_id']:
            row.update(label=1, revision=2)
    write_export(source, exported)
    with closing(sqlite3.connect(queue)) as db, db:
        meta = json.loads(db.execute('SELECT payload FROM metadata').fetchone()[0])
        meta['total_human_budget'] += 1
        db.execute('UPDATE metadata SET payload=?', (json.dumps(meta),))
    report = import_export(queue, source, queue.parent / 'chain', apply=True)
    assert report['revision_id_map'] == {0: 0, 1: 2, 2: 3}
    with closing(sqlite3.connect(queue)) as db:
        assert db.execute("SELECT id,expected_revision,label,semantic_label FROM revisions WHERE annotator='Forest' ORDER BY id").fetchall() == [
            (2, 0, 0, 0), (3, 2, 1, 0)]
    assert import_export(queue, source, apply=True)['status'] == 'already_imported'
