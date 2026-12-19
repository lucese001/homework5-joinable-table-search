"""Independent audit frames, reversible decisions, durable optimistic corrections."""
from collections import Counter
from contextlib import closing
import json
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from starlette.testclient import TestClient

from demo.human_review import create_app
from src.evaluation.audit import revision_schema, sample, load_predictions
from src.data.pipeline import sha256_file
from src.evaluation.human import Queue, Review, Conflict
from test_human_review import prepared


def frame():
    pool=[dict(query_id="T01",candidate_column_id=str(i),top10=i<8) for i in range(20)]
    predictions=[dict(query_id="T01",candidate_column_id=str(i),relevant=i%2) for i in range(20)]
    return pool,predictions


def test_four_strata_coverage_census_reproducibility_and_inclusion():
    pool,predictions=frame()
    rows,groups=sample(pool,predictions,pairs=12)
    assert (rows,groups)==sample(list(reversed(pool)),list(reversed(predictions)),pairs=12)
    assert len({r["candidate_column_id"] for r in rows})==12
    assert sum(g["population"] for g in groups.values())==20
    assert sum(g["sample"] for g in groups.values())==12
    for r in rows:
        vote=int(r["candidate_column_id"])%2
        assert r["audit_group"]==(("G1" if vote else "G2") if r["top10"] else ("G3" if vote else "G4"))
        assert r["rho"]==r["m_g"]/r["M_g"] and 0<r["rho"]<=1
    census,groups=sample(pool,predictions,pairs=20)
    assert len(census)==20 and all(g["rho"]==1 for g in groups.values())
    with pytest.raises(ValueError,match="binary"):
        sample(pool,predictions[:-1],pairs=12)
    with pytest.raises(ValueError):
        sample(pool+pool[:1],predictions,pairs=12)


def test_empty_groups_and_capped_redistribution():
    pool,predictions=frame()
    for row in predictions: row["relevant"]=0
    rows,groups=sample(pool,predictions,pairs=18)
    assert len(rows)==18 and groups["G1"]["sample"]==groups["G3"]["sample"]==0
    assert groups["G2"]["sample"]==8 and groups["G2"]["rho"]==1


def test_prediction_inputs_must_share_snapshot_and_judge_freeze(tmp_path):
    runs=[]
    for i in range(2):
        run=tmp_path/str(i);run.mkdir();runs.append(run)
        path=run/'judgments_llm.parquet'
        pq.write_table(pa.Table.from_pylist([dict(query_id=f'T{i}',candidate_column_id='c',status='judged',relevant=1)]),path)
        (run/'complete.json').write_text(json.dumps(dict(status='complete',unresolved_pairs=0,
            snapshot_sha256='snapshot',m5_freeze_sha256='freeze',judgments_sha256=sha256_file(path))))
    assert len(load_predictions(runs,'snapshot')[0])==2
    with pytest.raises(ValueError,match='snapshot'):
        load_predictions(runs,'different')
    path=runs[-1]/'complete.json';meta=json.loads(path.read_text());meta['m5_freeze_sha256']='different';path.write_text(json.dumps(meta))
    with pytest.raises(ValueError,match='freeze'):
        load_predictions(runs,'snapshot')


@pytest.fixture
def revisable(prepared):
    _,_,path=prepared
    with closing(sqlite3.connect(path)) as db,db:
        meta=json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])
        meta.update(allow_revisions=True,prior_human_acts=53,total_human_budget=105)
        db.execute("UPDATE metadata SET payload=?",(json.dumps(meta),))
        revision_schema(db)
    return path


def test_navigation_corrections_originals_budget_and_restart(revisable):
    review=Review(Queue(revisable))
    first=review.next("Luca")["pair"]
    review.save("Luca",first["task_id"],1,first["receipt"])
    second=review.next("Luca")["pair"]
    previous=review.history("Luca",second["task_id"],"previous")
    assert previous["pair"]["task_id"]==first["task_id"] and previous["navigation"]["label"]==1
    assert review.table("Luca",first["task_id"],"candidate",0,0)["rows"]
    review.revise("Luca",first["task_id"],0,first["receipt"],0,"event-1")
    review.revise("Luca",first["task_id"],0,first["receipt"],0,"event-1")
    with pytest.raises(Conflict,match="cambiato"):
        review.revise("Luca",first["task_id"],1,first["receipt"],0,"stale")
    revision=review.history("Luca",first["task_id"])["navigation"]["revision"]
    review.revise("Luca",first["task_id"],1,first["receipt"],revision,"event-2")
    revision=review.history("Luca",first["task_id"])["navigation"]["revision"]
    with pytest.raises(Conflict,match="esaurita"):
        review.revise("Luca",first["task_id"],0,first["receipt"],revision,"event-3")
    assert review.next("Luca")["progress"]["done"]==1
    review.store.close()
    restarted=Review(Queue(revisable))
    assert restarted.history("Luca",first["task_id"])["navigation"]["label"]==1
    restarted.store.close()
    with closing(sqlite3.connect(revisable)) as db:
        assert db.execute("SELECT label FROM judgments").fetchone()[0]==1
        assert db.execute("SELECT count(*) FROM revisions").fetchone()[0]==2
        with pytest.raises(sqlite3.IntegrityError): db.execute("DELETE FROM revisions")


def test_http_history_blinding_ownership_and_failed_evidence(revisable,monkeypatch):
    review=Review(Queue(revisable))
    with TestClient(create_app(review)) as client:
        first=client.get('/api/next',params={'annotator':'Luca'}).json()['pair']
        vote=dict(annotator='Luca',task_id=first['task_id'],label=1,receipt=first['receipt'])
        assert client.post('/api/vote',json=vote).status_code==200
        assert client.get('/api/history',params={'annotator':'Forest','task_id':first['task_id']}).status_code==409
        response=client.get('/api/history',params={'annotator':'Luca','task_id':first['task_id']}).json()
        assert not {'group','rho','prediction','engine','rank'}&response.keys()
        correction={**vote,'label':0,'revision':0,'event_id':'http-1'}
        assert client.post('/api/revise',json=correction).status_code==200
        assert client.post('/api/revise',json=correction).status_code==200
        monkeypatch.setattr(review.store,'data_window',lambda *a:(_ for _ in ()).throw(OSError('broken')))
        assert client.get('/api/history',params={'annotator':'Luca','task_id':first['task_id']}).status_code==503
        assert client.post('/api/revise',json={**correction,'event_id':'http-2'}).status_code==409
