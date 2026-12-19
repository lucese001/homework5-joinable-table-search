"""Independent original-cell fixtures and persistent blinded annotation flows."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from starlette.testclient import TestClient

from demo.human_review import create_app
from src.data.pipeline import sha256_file
from src.evaluation.human import prepare, Queue, Review, Conflict, viewport
from src.lexical.generation import build
from test_lexical_pipeline import raw_table


@pytest.fixture
def prepared(tmp_path):
    raw = tmp_path / "raw.jsonl"
    tables = [raw_table("source" + str(i), [["Country", "Code"], [" Italy ", "IT"], ["France", "FR"]]) for i in range(5)]
    tables += [raw_table("candidate" + str(i), [["Name", "Code"], ["<script>alert(1)</script>", "IT"], ["France", "FR"]]) for i in range(50)]
    raw.write_text("\n".join(json.dumps(t) for t in tables), encoding="utf-8")
    lexical_root = tmp_path / "data/processed/lexical"
    build(raw, lexical_root, "fixture")
    lexical = lexical_root / "fixture"
    generation = tmp_path / "m4"
    generation.mkdir()
    queries = [{"query_id": f"T{i}", "column_id": f"mentor:source{i}:0", "table_id": f"source{i}"} for i in range(5)]
    dev = [{"query_id": f"T{i//10}", "candidate_column_id": f"mentor:candidate{i}:0", "table_id": f"candidate{i}"} for i in range(50)]
    pool = [{"query_id": f"T{i//400}", "candidate_column_id": f"test{i}"} for i in range(2000)]
    for name, rows in (("queries", queries), ("development", dev), ("pool", pool)):
        pq.write_table(pa.Table.from_pylist(rows), generation / (name + ".parquet"))
    complete = {"status": "complete", "m4_complete": True, "generation": "fixture",
        "snapshot_sha256": sha256_file(lexical / "manifest.json"),
        "artifacts": {p.name: {"sha256": sha256_file(p)} for p in generation.iterdir()}}
    (generation / "complete.json").write_text(json.dumps(complete))
    output = tmp_path / "queue.sqlite"
    prepare(tmp_path, generation, output)
    return tmp_path, generation, output


def test_original_cells_blinding_pagination_and_no_votes_on_read(prepared):
    _, _, path = prepared
    review = Review(Queue(path))
    try:
        result = review.next("Luca")
        pair = result["pair"]
        assert result["progress"] == {"done": 0, "total": 17}
        assert set(pair) == {"task_id", "receipt", "source", "candidate"}
        assert pair["source"]["rows"] == [[" Italy ", "IT"], ["France", "FR"]]
        assert pair["candidate"]["rows"][0][0] == "<script>alert(1)</script>"
        assert pair["source"]["key_index"] == 0
        assert pair["source"]["total_rows"] == 2
        page = viewport(review.store, pair["source"]["column_id"], offset=1, start=1, limit=1, width=1)
        assert page["rows"] == [["FR"]] and page["row_indexes"] == [2]
        forbidden = {"rank", "ranks", "score", "source_mask", "stratum", "label", "engine", "prediction", "query_id"}
        def walk(v):
            if isinstance(v, dict):
                assert not forbidden & v.keys()
                for x in v.values(): walk(x)
            elif isinstance(v, list):
                for x in v: walk(x)
        walk(result)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT count(*) FROM judgments").fetchone()[0] == 0
            assert dict(db.execute("SELECT annotator,count(*) FROM tasks GROUP BY annotator")) == {"Luca": 17, "Forest": 17, "Dragos": 16}
    finally:
        review.store.close()


def test_atomic_duplicates_conflicts_restart_and_concurrent_save(prepared):
    _, _, path = prepared
    queue = Queue(path)
    task, _ = queue.next("Luca")
    def save():
        Queue(path).save("Luca", task["task_id"], 1, "evidence")
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(lambda _: save(), range(8)))
    assert Queue(path).next("Luca")[1]["done"] == 1
    for label in (0,):
        with pytest.raises(Conflict): queue.save("Luca", task["task_id"], label, "evidence")
    with pytest.raises(Conflict): queue.save("Forest", task["task_id"], 1, "evidence")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM judgments").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM judgments")
    next_task, _ = queue.next("Luca")
    assert next_task["task_id"] != task["task_id"]
    for label in (True, "1", 2, None):
        with pytest.raises(ValueError): queue.save("Luca", next_task["task_id"], label, "evidence")


def test_http_flow_receipt_errors_readonly_tables_and_resume(prepared, monkeypatch):
    _, _, path = prepared
    review = Review(Queue(path))
    with TestClient(create_app(review)) as client:
        assert client.get("/").status_code == 200
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/api/next?annotator=unknown").status_code == 400
        pair = client.get("/api/next?annotator=Luca").json()["pair"]
        body = {"annotator": "Luca", "task_id": pair["task_id"], "label": 1, "receipt": pair["receipt"]}
        assert client.post("/api/vote", json={**body, "receipt": "fake"}).status_code == 409
        assert client.post("/api/vote", json=body, headers={"Origin": "https://elsewhere"}).status_code == 400
        params = {"annotator": "Luca", "task_id": pair["task_id"], "side": "candidate"}
        assert client.get("/api/table", params=params).status_code == 200
        assert client.get("/api/table", params={**params, "annotator": "Forest"}).status_code == 409
        assert client.post("/api/table", json={}).status_code == 405
        assert client.post("/api/vote", json=body).status_code == 200
        assert client.post("/api/vote", json=body).status_code == 200
        assert client.post("/api/vote", json={**body, "label": 0}).status_code == 409
        nxt = client.get("/api/next?annotator=Luca").json()["pair"]
        monkeypatch.setattr(review.store, "data_window", lambda *a: (_ for _ in ()).throw(OSError("broken")))
        assert client.get("/api/next?annotator=Luca").status_code == 503
        assert client.post("/api/vote", json={**body, "task_id": nxt["task_id"], "receipt": nxt["receipt"]}).status_code == 409
    restarted = Review(Queue(path))
    try:
        assert restarted.next("Luca")["progress"]["done"] == 1
    finally: restarted.store.close()


def test_fifty_act_budget_and_no_second_read_or_skipping(prepared):
    _, _, path = prepared
    queue = Queue(path)
    with closing(queue.connect()) as db:
        later = db.execute("SELECT task_id FROM tasks WHERE annotator='Luca' ORDER BY ordinal DESC LIMIT 1").fetchone()[0]
    with pytest.raises(Conflict): queue.save("Luca", later, 1, "evidence")
    for who, count in (("Luca", 17), ("Forest", 17), ("Dragos", 16)):
        for i in range(count):
            task, _ = queue.next(who)
            queue.save(who, task["task_id"], i % 2, "evidence")
        assert queue.next(who) == (None, {"done": count, "total": count})
    with closing(queue.connect()) as db:
        assert db.execute("SELECT count(*) FROM judgments").fetchone()[0] == 50
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_table_load_failure_revokes_vote_receipt(prepared, monkeypatch):
    _, _, path = prepared
    review = Review(Queue(path))
    try:
        pair = review.next("Luca")["pair"]
        monkeypatch.setattr(review.store, "data_window", lambda *a: (_ for _ in ()).throw(OSError("broken")))
        with pytest.raises(OSError): review.table("Luca", pair["task_id"], "source", 0, 0)
        with pytest.raises(Conflict): review.save("Luca", pair["task_id"], 1, pair["receipt"])
    finally: review.store.close()


def test_snapshot_change_blocks_read_and_vote(prepared):
    _, _, path = prepared
    review = Review(Queue(path))
    try:
        pair = review.next("Luca")["pair"]
        with (review.store.path / "cells.parquet").open("ab") as stream: stream.write(b"tamper")
        with pytest.raises(Conflict): review.next("Luca")
        with pytest.raises(Conflict): review.save("Luca", pair["task_id"], 1, pair["receipt"])
    finally: review.store.close()


def test_prepare_refuses_overwrite_incomplete_and_tampered_generation(prepared):
    root, generation, path = prepared
    with pytest.raises(FileExistsError): prepare(root, generation, path)
    complete = generation / "complete.json"
    data = json.loads(complete.read_text())
    data["status"] = "building"
    complete.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="incompleta"): prepare(root, generation, root / "bad.sqlite")
    data["status"] = "complete"
    complete.write_text(json.dumps(data))
    with (generation / "development.parquet").open("ab") as stream: stream.write(b"tamper")
    with pytest.raises(ValueError, match="modificato"): prepare(root, generation, root / "bad.sqlite")
    assert not (root / "bad.sqlite").exists()
