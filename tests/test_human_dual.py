"""Reset recovery, independent labels, atomic completion and correction history."""
from contextlib import closing
import json
import sqlite3

import pytest
from starlette.testclient import TestClient

from demo.human_review import create_app
from src.evaluation.human import Queue, Review
from src.evaluation.restart_human import restart
from test_human_audit import revisable
from test_human_review import prepared


@pytest.fixture
def dual(revisable):
    review = Review(Queue(revisable))
    first = review.next("Luca")["pair"]
    review.save("Luca", first["task_id"], 1, first["receipt"])
    review.store.close()
    with closing(sqlite3.connect(revisable)) as db, db:
        meta = json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])
        meta["stage"] = "audit_post_terra"
        meta["prediction_hashes"] = {"frozen-terra": "unchanged"}
        db.execute("UPDATE metadata SET payload=?", (json.dumps(meta),))
        tasks = db.execute("SELECT * FROM tasks ORDER BY ordinal").fetchall()
    backup = revisable.with_suffix(".backup.sqlite")
    report = restart(revisable, backup)
    assert report["discarded_judgments"] == 1
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT label FROM judgments").fetchall() == [(1,)]
    with closing(sqlite3.connect(revisable)) as db:
        assert db.execute("SELECT * FROM tasks ORDER BY ordinal").fetchall() == tasks
        assert db.execute("SELECT count(*) FROM final_judgments").fetchone()[0] == 0
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    meta = Queue(revisable).metadata()
    assert meta["prediction_hashes"] == {"frozen-terra": "unchanged"}
    assert meta["prior_human_acts"] == 54 and meta["total_human_budget"] == 106
    with pytest.raises(ValueError, match="already"):
        restart(revisable, revisable.with_suffix(".another.sqlite"))
    return revisable


def test_dual_atomic_save_independent_correction_restart_and_blinding(dual):
    review = Review(Queue(dual))
    with TestClient(create_app(review)) as client:
        data = client.get('/api/next', params={'annotator': 'Luca'}).json()
        assert data['progress']['done'] == 0 and data['navigation']['dual_labels']
        first = data['pair']
        vote = dict(annotator='Luca', task_id=first['task_id'], label=0, receipt=first['receipt'])
        for invalid in [None, True, 2, '1']:
            assert client.post('/api/vote', json={**vote, 'semantic_label': invalid}).status_code == 400
        assert client.get('/api/next', params={'annotator': 'Luca'}).json()['progress']['done'] == 0
        vote['semantic_label'] = 1
        assert client.post('/api/vote', json=vote).status_code == 200
        assert client.post('/api/vote', json=vote).status_code == 200
        assert client.post('/api/vote', json={**vote, 'semantic_label': 0}).status_code == 409
        correction = {**vote, 'semantic_label': 0, 'revision': 0, 'event_id': 'semantic-only'}
        assert client.post('/api/revise', json=correction).status_code == 200
        assert client.post('/api/revise', json=correction).status_code == 200
        assert client.post('/api/revise', json={**correction, 'semantic_label': 1}).status_code == 409
        assert client.get('/api/history', params={'annotator': 'Forest', 'task_id': first['task_id']}).status_code == 409
        current = client.get('/api/history', params={'annotator': 'Luca', 'task_id': first['task_id']}).json()
        assert current['navigation']['label'] == current['navigation']['semantic_label'] == 0
        assert not {'prediction_hashes', 'groups', 'rank', 'prediction'} & current.keys()
    restarted = Review(Queue(dual))
    assert restarted.history('Luca', first['task_id'])['navigation']['semantic_label'] == 0
    restarted.store.close()
    with closing(sqlite3.connect(dual)) as db:
        assert db.execute('SELECT label,semantic_label FROM judgments').fetchall() == [(0, 1)]
        assert db.execute('SELECT label,semantic_label FROM final_judgments').fetchall() == [(0, 0)]
        assert db.execute('SELECT count(*) FROM revisions').fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('DELETE FROM judgments')
