"""Moving a queue must preserve votes and verify data independently of timestamps."""
import json
from pathlib import Path
import sqlite3

import pytest

from scripts.evaluation.portable_m7 import backup, digest, prepare, read_meta


@pytest.fixture
def portable(tmp_path):
    lexical = tmp_path / "other-computer" / "mentor-full-02"
    lexical.mkdir(parents=True)
    artifacts = {}
    for name in ("lookup.sqlite", "cells.parquet", "columns.parquet"):
        path = lexical / name
        path.write_bytes((name + " fixture").encode())
        artifacts[name] = {"bytes": path.stat().st_size, "sha256": digest(path)}
    (lexical / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    meta = {"dual_labels": True, "human_session": "session-1",
            "snapshot_sha256": digest(lexical / "manifest.json"),
            "lexical_path": "X:/old-computer/data", "corpus_stamps": {"manifest.json": [0, 0]}}
    with sqlite3.connect(bundle / "queue.sqlite") as db:
        db.executescript("""
            CREATE TABLE metadata(payload TEXT);
            CREATE TABLE tasks(task_id TEXT PRIMARY KEY, annotator TEXT);
            CREATE TABLE judgments(task_id TEXT PRIMARY KEY REFERENCES tasks, label INTEGER, semantic_label INTEGER);
            INSERT INTO tasks VALUES('luca-task', 'Luca'), ('forest-task', 'Forest');
            INSERT INTO judgments VALUES('luca-task', 1, 0);
        """)
        db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(meta),))
    (bundle / "handoff.json").write_text(json.dumps({
        "human_session": "session-1", "queue_sha256": digest(bundle / "queue.sqlite")}))
    return bundle, lexical


def test_relocation_preserves_original_and_resumes_votes(portable):
    bundle, lexical = portable
    original_hash = digest(bundle / "queue.sqlite")
    work = prepare(bundle, lexical)
    meta = read_meta(work)
    assert meta["lexical_path"] == str(lexical.resolve())
    assert meta["corpus_stamps"]["manifest.json"] != [0, 0]
    with sqlite3.connect(work) as db:
        assert db.execute("SELECT * FROM judgments").fetchall() == [("luca-task", 1, 0)]
        db.execute("INSERT INTO judgments VALUES('forest-task', 0, 1)")
    assert prepare(bundle, lexical) == work
    exported = bundle / "returned.sqlite"
    backup(work, exported)
    with sqlite3.connect(exported) as db:
        assert db.execute("SELECT * FROM judgments ORDER BY task_id").fetchall() == [
            ("forest-task", 0, 1), ("luca-task", 1, 0)]
    assert digest(bundle / "queue.sqlite") == original_hash
    with pytest.raises(FileExistsError):
        backup(work, exported)


@pytest.mark.parametrize("name", ["manifest.json", "lookup.sqlite", "cells.parquet", "columns.parquet"])
def test_changed_content_blocks_relocation(portable, name):
    bundle, lexical = portable
    path = lexical / name
    data = path.read_bytes()
    path.write_bytes(bytes([data[0] ^ 1]) + data[1:])  # Same length, different contents.
    with pytest.raises(ValueError, match="Manifest diverso|Corpus diverso"):
        prepare(bundle, lexical)
    assert not (bundle / "queue-Forest.sqlite").exists()


def test_wrong_work_session_is_preserved_and_rejected(portable):
    bundle, lexical = portable
    work = prepare(bundle, lexical)
    meta = read_meta(work)
    meta["human_session"] = "other-session"
    with sqlite3.connect(work) as db:
        db.execute("UPDATE metadata SET payload=?", (json.dumps(meta),))
    saved_hash = digest(work)
    with pytest.raises(ValueError, match="altra sessione"):
        prepare(bundle, lexical)
    assert digest(work) == saved_hash
