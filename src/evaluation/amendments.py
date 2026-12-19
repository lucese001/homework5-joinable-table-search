"""Append authorized corrections while preserving every original human vote."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3


def correct(path, corrections, *, authority, backup):
    if not authority or not corrections or len({(q, c) for q, c, _ in corrections}) != len(corrections):
        raise ValueError("An explicit authority and unique corrections are required")
    with closing(sqlite3.connect(path)) as db:
        if not backup.exists():
            with backup.open("xb"):
                pass
            with closing(sqlite3.connect(backup)) as saved:
                db.backup(saved)
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS amendments(
                task_id TEXT PRIMARY KEY REFERENCES judgments(task_id),
                original_label INTEGER NOT NULL, label INTEGER NOT NULL CHECK(label IN (0,1)),
                authority TEXT NOT NULL, saved_at_utc TEXT NOT NULL)""")
            for operation in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS immutable_amendments_{operation.lower()}
                    BEFORE {operation} ON amendments BEGIN SELECT RAISE(ABORT,'Immutable amendment'); END""")
            for query, candidate, label in corrections:
                if type(label) is not int or label not in (0, 1):
                    raise ValueError("Binary correction required")
                found = db.execute("""SELECT t.task_id,j.label FROM tasks t JOIN judgments j USING(task_id)
                    WHERE t.query_id=? AND t.candidate_id=?""", (query, candidate)).fetchone()
                if found is None:
                    raise ValueError("No original judgment for correction")
                old = db.execute("SELECT label,authority FROM amendments WHERE task_id=?", (found[0],)).fetchone()
                if old:
                    if old != (label, authority):
                        raise ValueError("Conflicting amendment")
                    continue
                if label == found[1]:
                    raise ValueError("Correction must change the original label")
                db.execute("INSERT INTO amendments VALUES(?,?,?,?,?)", (found[0], found[1], label,
                    authority, datetime.now(timezone.utc).isoformat()))
            db.execute("""CREATE VIEW IF NOT EXISTS effective_judgments AS
                SELECT j.task_id,j.annotator,coalesce(a.label,j.label) AS label,
                j.label AS original_label,j.saved_at_utc,j.evidence_sha256,
                a.authority AS correction_authority FROM judgments j LEFT JOIN amendments a USING(task_id)""")


def labels(path):
    with closing(sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        has_view = db.execute("SELECT 1 FROM sqlite_master WHERE name='effective_judgments'").fetchone()
        view = "effective_judgments" if has_view else "judgments"
        rows = [dict(r) for r in db.execute(f"""SELECT t.query_id,t.source_id,t.candidate_id,j.label
            FROM tasks t JOIN {view} j USING(task_id) ORDER BY t.query_id,t.candidate_id""")]
        amendments = db.execute("SELECT count(*) FROM amendments").fetchone()[0] if has_view else 0
        return rows, amendments
