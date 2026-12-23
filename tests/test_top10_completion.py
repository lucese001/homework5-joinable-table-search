"""Independent union membership, cross-query deduplication and supplementary UI."""
from contextlib import closing
import json
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from starlette.testclient import TestClient

from demo.human_review import create_app
from src.data.pipeline import sha256_file
from src.evaluation.human import Queue, Review
from src.evaluation.top10_completion import missing_pairs, prepare
from test_human_review import prepared
from test_human_audit import revisable
from test_human_dual import dual


def run(q, c, e="lexical", rank=1):
    return dict(query_id=q, candidate_column_id=c, engine=e, rank=rank)


def test_union_deduplicates_engines_but_preserves_different_queries():
    runs = [run("q1", "same"), run("q1", "same", "semantic", 3),
            run("q2", "same"), run("q1", "done", rank=2), run("q1", "deep", rank=11)]
    head, missing = missing_pairs(runs, {("q1", "done"), ("q9", "irrelevant")})
    assert set(head) == {("q1", "same"), ("q2", "same"), ("q1", "done")}
    assert set(missing) == {("q1", "same"), ("q2", "same")}
    assert missing["q1", "same"] == dict(lexical=1, semantic=3, hybrid=None)
    assert missing_pairs(list(reversed(runs)), {("q1", "done")}) == (head, missing)


@pytest.mark.parametrize("runs", [
    [run("q", "a"), run("q", "b")],
    [run("q", "a"), run("q", "a", rank=2)],
    [run("q", "a", rank=0)],
    [run("q", "a", e="unknown")],
])
def test_invalid_frozen_heads_are_rejected(runs):
    with pytest.raises(ValueError):
        missing_pairs(runs, set())


def test_supplementary_queue_preserves_source_and_accepts_dual_votes(prepared, dual):
    root, generation, _ = prepared
    original = Queue(dual)
    for who in ("Luca", "Forest", "Dragos"):
        while True:
            task, _ = original.next(who)
            if task is None:
                break
            original.save(who, task["task_id"], 1, "fixture", 0)
    with closing(sqlite3.connect(dual)) as db:
        tasks = db.execute("SELECT query_id,candidate_id FROM tasks ORDER BY ordinal").fetchall()
    known = tasks[0]
    # These candidate IDs occur in the reference under other query IDs only.
    new = [("T0", "mentor:candidate10:0"), ("T0", "mentor:candidate11:0")]
    runs = [run(*known), run(*new[0], e="semantic"), run(*new[0], e="hybrid"),
            run(*new[1], rank=2)]
    head = {known, *new}
    rows = [dict(query_id=q, candidate_column_id=c, top10=(q, c) in head) for q, c in [*tasks, *new]]
    pq.write_table(pa.Table.from_pylist(rows), generation / "pool.parquet")
    pq.write_table(pa.Table.from_pylist(runs), generation / "runs.parquet")
    complete_path = generation / "complete.json"
    complete = json.loads(complete_path.read_text())
    complete["artifacts"] = {p.name: {"sha256": sha256_file(p)} for p in generation.glob("*.parquet")}
    complete_path.write_text(json.dumps(complete))
    with closing(sqlite3.connect(dual)) as db, db:
        meta = json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])
        meta["pool_complete_sha256"] = sha256_file(complete_path)
        db.execute("UPDATE metadata SET payload=?", (json.dumps(meta),))
    before = sha256_file(dual)
    output = root / "top10"
    report = prepare(generation, dual, output)
    assert report["pairs"] == 2 and report["union_top10_pairs"] == 3
    assert report["already_judged_top10_pairs"] == 1
    assert report["assignment_counts"] == {"Luca": 2}
    assert sha256_file(dual) == before
    path = output / "queue.sqlite"
    with closing(sqlite3.connect(path)) as db:
        assert set(db.execute("SELECT query_id,candidate_id FROM tasks")) == set(new)
        assert db.execute("SELECT count(*) FROM judgments").fetchone()[0] == 0
    with TestClient(create_app(Review(Queue(path)))) as client:
        data = client.get("/api/next?annotator=Luca").json()
        assert data["navigation"]["dual_labels"]
        assert data["progress"] == dict(done=0, total=2)
        assert set(data["pair"]) == {"task_id", "receipt", "source", "candidate"}
        pair = data["pair"]
        vote = dict(annotator="Luca", task_id=pair["task_id"], label=0, receipt=pair["receipt"])
        assert client.post("/api/vote", json=vote).status_code == 400
        vote["semantic_label"] = 1
        assert client.post("/api/vote", json=vote).status_code == 200
        assert client.post("/api/vote", json=vote).status_code == 200
        assert client.get("/api/next?annotator=Luca").json()["progress"] == dict(done=1, total=2)
    assert sha256_file(dual) == before
    with pytest.raises(FileExistsError):
        prepare(generation, dual, output)
    with closing(sqlite3.connect(dual)) as db, db:
        meta["snapshot_sha256"] = "wrong"
        db.execute("UPDATE metadata SET payload=?", (json.dumps(meta),))
    with pytest.raises(ValueError, match="identity"):
        prepare(generation, dual, root / "bad")
    assert not (root / "bad").exists()
