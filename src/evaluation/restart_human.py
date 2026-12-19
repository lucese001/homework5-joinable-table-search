"""Restart an explicitly discarded audit, preserving its original SQLite backup."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import sqlite3

from src.data.pipeline import sha256_file
from src.evaluation.audit import revision_schema


def restart(queue, backup):
    """Run only with the review server stopped; retain assignments and LLM references."""
    queue, backup = Path(queue).resolve(), Path(backup).resolve()
    if not queue.is_file() or backup.exists() or queue == backup:
        raise ValueError("Existing queue and new backup path required")
    pending = queue.with_name(queue.name + ".new-" + secrets.token_hex(6))
    backup.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(f"file:{queue.as_posix()}?mode=ro", uri=True)) as original:
        meta = json.loads(original.execute("SELECT payload FROM metadata").fetchone()[0])
        if meta.get("stage") != "audit_post_terra":
            raise ValueError("Only the active test audit can be restarted; pilot is historical")
        if meta.get("dual_labels"):
            raise ValueError("Dual-label session already prepared; refusing another reset")
        with backup.open("xb"):
            pass
        with closing(sqlite3.connect(backup)) as saved:
            original.backup(saved)
    with closing(sqlite3.connect(f"file:{backup.as_posix()}?mode=ro", uri=True)) as saved:
        if saved.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Invalid backup")
        tasks = saved.execute("SELECT * FROM tasks ORDER BY ordinal").fetchall()
        discarded = saved.execute("SELECT count(*) FROM judgments").fetchone()[0]
        corrections = saved.execute("SELECT count(*) FROM revisions").fetchone()[0]
        schemas = [saved.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()[0]
                   for name in ("metadata", "tasks", "judgments")]
    report = {"restarted_at_utc": datetime.now(timezone.utc).isoformat(),
              "backup": str(backup), "backup_sha256": sha256_file(backup),
              "discarded_judgments": discarded, "discarded_revisions": corrections,
              "assignments": len(tasks), "llm_predictions": "unchanged",
              "human_labels": ["joinability", "semantic_relevance"]}
    # Keep lifetime consumption visible; discarding a vote does not refund its act.
    reserve = meta["total_human_budget"] - meta["prior_human_acts"] - len(tasks)
    meta.update(dual_labels=True, human_session=secrets.token_hex(16),
                previous_human_budget=meta["total_human_budget"], restart=report,
                prior_human_acts=meta["prior_human_acts"] + discarded + corrections)
    meta["total_human_budget"] = meta["prior_human_acts"] + len(tasks) + reserve
    with pending.open("xb"):
        pass
    with closing(sqlite3.connect(pending)) as db, db:
        for schema in schemas:
            db.execute(schema)
        db.execute("ALTER TABLE judgments ADD COLUMN semantic_label INTEGER NOT NULL CHECK(semantic_label IN (0,1))")
        revision_schema(db)
        db.execute("ALTER TABLE revisions ADD COLUMN semantic_label INTEGER NOT NULL DEFAULT 0 CHECK(semantic_label IN (0,1))")
        db.execute("DROP VIEW final_judgments")
        db.executescript("""
            CREATE VIEW final_judgments AS SELECT j.task_id,j.annotator,j.label AS original_label,
              coalesce((SELECT r.label FROM revisions r WHERE r.task_id=j.task_id ORDER BY id DESC LIMIT 1),j.label) AS label,
              coalesce((SELECT r.id FROM revisions r WHERE r.task_id=j.task_id ORDER BY id DESC LIMIT 1),0) AS revision,
              j.semantic_label AS original_semantic_label,
              coalesce((SELECT r.semantic_label FROM revisions r WHERE r.task_id=j.task_id ORDER BY id DESC LIMIT 1),j.semantic_label) AS semantic_label
              FROM judgments j;
            CREATE TRIGGER immutable_judgments_update BEFORE UPDATE ON judgments
              BEGIN SELECT RAISE(ABORT,'Immutable judgment'); END;
            CREATE TRIGGER immutable_judgments_delete BEFORE DELETE ON judgments
              BEGIN SELECT RAISE(ABORT,'Immutable judgment'); END;
        """)
        db.executemany("INSERT INTO tasks VALUES(?,?,?,?,?,?)", tasks)
        db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(meta),))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Invalid replacement queue")
    # Refuse to overwrite any votes written after the server was supposed to stop.
    if sha256_file(queue) != report["backup_sha256"]:
        # A SQLite backup can differ at byte level: compare the logical vote history.
        with closing(sqlite3.connect(f"file:{queue.as_posix()}?mode=ro", uri=True)) as live, \
             closing(sqlite3.connect(f"file:{backup.as_posix()}?mode=ro", uri=True)) as saved:
            for name in ("tasks", "judgments", "revisions", "metadata"):
                if live.execute(f"SELECT * FROM {name}").fetchall() != saved.execute(f"SELECT * FROM {name}").fetchall():
                    raise ValueError("Queue changed during reset; original preserved")
    os.replace(pending, queue)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--backup", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(restart(args.queue, args.backup), indent=2))


if __name__ == "__main__":
    main()
