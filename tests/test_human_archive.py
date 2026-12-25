"""Independent checks of read-only human queue exports and derived final labels."""

import hashlib
import sqlite3

from scripts.evaluation.export_human_archive import final_rows, snapshot


def test_snapshot_reads_committed_wal_and_preserves_originals_and_schema(tmp_path):
    path = tmp_path / "queue.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE metadata(payload TEXT);
            CREATE TABLE tasks(task_id TEXT PRIMARY KEY, query_id TEXT, candidate_id TEXT);
            CREATE TABLE judgments(task_id TEXT, label INTEGER, semantic_label INTEGER);
            CREATE TABLE revisions(task_id TEXT, label INTEGER, semantic_label INTEGER);
            CREATE VIEW final_judgments AS SELECT * FROM revisions;
            INSERT INTO metadata VALUES('{}');
            INSERT INTO tasks VALUES('task', 'T01', 'column');
            INSERT INTO judgments VALUES('task', 0, 1);
            INSERT INTO revisions VALUES('task', 1, 0);
        """)
        db.commit()
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (path, tmp_path / "queue.sqlite-wal")}
        state = snapshot(path)
        assert state["tables_and_views"]["judgments"] == [
            dict(task_id="task", label=0, semantic_label=1)]
        assert state["tables_and_views"]["revisions"] == [
            dict(task_id="task", label=1, semantic_label=0)]
        assert final_rows(state, "audit") == [dict(campaign="audit", task_id="task",
            query_id="T01", candidate_id="column", label=1, semantic_label=0)]
        assert any(r["name"] == "final_judgments" and r["type"] == "view"
                   for r in state["schema"])
        assert before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in (path, tmp_path / "queue.sqlite-wal")}


def test_corpus_database_is_not_exported_as_human_data(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE cells(text TEXT)")
    assert snapshot(path) is None
