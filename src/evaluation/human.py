"""Development annotation queue and atomic, append-only human judgments."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import secrets
import sqlite3
from threading import RLock

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.lexical.store import Store


ANNOTATORS = ("Luca", "Forest", "Dragos")


class Conflict(ValueError):
    pass


def viewport(store, column_id, offset=0, start=0, limit=20, width=5):
    """Original cells, bounded pages, and an explicitly highlighted key."""
    column = store.column(column_id)
    table = store.table(column["table_id"])
    if offset < 0 or start < 0 or start >= table["column_count"]:
        raise ValueError("Pagina fuori intervallo")
    headers = store.headers(table["table_id"], start, width)
    indexes = [h["column_index"] for h in headers]
    actual, count, rows, cells = store.data_window(table, offset, limit, indexes)
    grid = {(c["row_index"], c["column_index"]): c["text"] for c in cells}
    return {"column_id": column_id, "key_index": column["column_index"],
            "header": column["header"], "distinct_count": column["distinct_count"],
            "title": table["reference_context"] or table["source"] or table["table_id"],
            "context": table["reference_context"], "source": table["source"],
            "headers": headers, "rows": [[grid.get((r, i)) for i in indexes] for r in rows],
            "row_indexes": rows, "offset": actual, "total_rows": count,
            "start": start, "total_columns": table["column_count"], "limit": limit, "width": width}


def evidence(store, column_id):
    column = store.column(column_id)
    if column["distinct_count"] <= 0:
        raise ValueError("Colonna vuota")
    return viewport(store, column_id, start=max(0, column["column_index"] - 2))


class Queue:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def metadata(self):
        with closing(self.connect()) as db:
            return json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])

    def next(self, annotator):
        if annotator not in ANNOTATORS:
            raise ValueError("Annotatore non valido")
        with closing(self.connect()) as db:
            total = db.execute("SELECT count(*) FROM tasks WHERE annotator=?", (annotator,)).fetchone()[0]
            done = db.execute("SELECT count(*) FROM judgments WHERE annotator=?", (annotator,)).fetchone()[0]
            row = db.execute("""SELECT tasks.* FROM tasks LEFT JOIN judgments USING(task_id)
                WHERE tasks.annotator=? AND judgments.task_id IS NULL ORDER BY ordinal LIMIT 1""",
                (annotator,)).fetchone()
            return dict(row) if row else None, {"done": done, "total": total}

    def save(self, annotator, task_id, label, evidence_sha256, semantic_label=None):
        if type(label) is not int or label not in (0, 1) or annotator not in ANNOTATORS:
            raise ValueError("Voto o annotatore non valido")
        dual = self.metadata().get("dual_labels", False)
        if dual and (type(semantic_label) is not int or semantic_label not in (0, 1)):
            raise ValueError("Valutare anche la rilevanza semantica")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            task = db.execute("SELECT * FROM tasks WHERE task_id=? AND annotator=?", (task_id, annotator)).fetchone()
            if task is None:
                raise Conflict("Coppia non assegnata")
            old = db.execute("SELECT * FROM judgments WHERE task_id=?", (task_id,)).fetchone()
            if old:
                if (old["label"] != label or old["evidence_sha256"] != evidence_sha256
                        or dual and old["semantic_label"] != semantic_label):
                    raise Conflict("Giudizio già salvato: non è modificabile")
                return  # Idempotent retry, including after process restart.
            first = db.execute("""SELECT t.task_id FROM tasks t LEFT JOIN judgments j USING(task_id)
                WHERE t.annotator=? AND j.task_id IS NULL ORDER BY ordinal LIMIT 1""", (annotator,)).fetchone()
            if first[0] != task_id:
                raise Conflict("La coppia corrente è cambiata")
            fields = "task_id,annotator,label,saved_at_utc,evidence_sha256"
            values = (task_id, annotator, label, datetime.now(timezone.utc).isoformat(), evidence_sha256)
            if dual:
                fields += ",semantic_label"
                values += (semantic_label,)
            db.execute(f"INSERT INTO judgments({fields}) VALUES({','.join('?' for _ in values)})", values)

    def historical(self, annotator, task_id=None, direction=None):
        if annotator not in ANNOTATORS or not self.metadata().get("allow_revisions"):
            raise Conflict("Cronologia non disponibile per questa coda")
        current, progress = self.next(annotator)
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT t.*,j.label FROM tasks t LEFT JOIN judgments j USING(task_id)
                WHERE t.annotator=? ORDER BY ordinal""", (annotator,)).fetchall()
            allowed = [r for r in rows if r["label"] is not None or current and r["task_id"] == current["task_id"]]
            if not allowed:
                return None, progress, {"previous": False, "next": False}
            selected = task_id or (current["task_id"] if current else allowed[-1]["task_id"])
            index = next((i for i,r in enumerate(allowed) if r["task_id"] == selected), None)
            if index is None:
                raise Conflict("Coppia non disponibile")
            if direction not in (None, "previous", "next"):
                raise ValueError("Direzione non valida")
            index += -1 if direction == "previous" else 1 if direction == "next" else 0
            if not 0 <= index < len(allowed):
                raise Conflict("Fine della cronologia")
            row = dict(allowed[index])
            revision = db.execute("SELECT * FROM revisions WHERE task_id=? ORDER BY id DESC LIMIT 1",
                                  (row["task_id"],)).fetchone()
            navigation = {"previous": index > 0, "next": index + 1 < len(allowed),
                "label": revision["label"] if revision else row["label"],
                "revision": revision["id"] if revision else 0}
            if self.metadata().get("dual_labels"):
                original = db.execute("SELECT semantic_label FROM judgments WHERE task_id=?", (row["task_id"],)).fetchone()
                navigation["dual_labels"] = True
                navigation["semantic_label"] = revision["semantic_label"] if revision else original[0] if original else None
            return row, progress, navigation

    def revise(self, annotator, task_id, label, receipt, revision, event_id, semantic_label=None):
        if type(label) is not int or label not in (0,1) or type(revision) is not int or not isinstance(event_id,str) or not 1 <= len(event_id) <= 100:
            raise ValueError("Correzione non valida")
        meta = self.metadata()
        dual = meta.get("dual_labels", False)
        if dual and (type(semantic_label) is not int or semantic_label not in (0, 1)):
            raise ValueError("Valutare anche la rilevanza semantica")
        if not meta.get("allow_revisions"):
            raise Conflict("Correzioni non abilitate")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old_event = db.execute("SELECT * FROM revisions WHERE event_id=?",(event_id,)).fetchone()
            if old_event:
                if ((old_event["task_id"],old_event["annotator"],old_event["label"],old_event["evidence_sha256"],old_event["expected_revision"]) != (task_id,annotator,label,receipt,revision)
                        or dual and old_event["semantic_label"] != semantic_label):
                    raise Conflict("Identificativo correzione già utilizzato")
                return
            original = db.execute("SELECT j.* FROM judgments j JOIN tasks t USING(task_id) WHERE j.task_id=? AND t.annotator=?",
                                  (task_id,annotator)).fetchone()
            if original is None:
                raise Conflict("Voto originale assente o coppia non assegnata")
            latest = db.execute("SELECT * FROM revisions WHERE task_id=? ORDER BY id DESC LIMIT 1",(task_id,)).fetchone()
            if (latest["id"] if latest else 0) != revision:
                raise Conflict("Il voto è cambiato: ricaricare la coppia")
            previous = latest["label"] if latest else original["label"]
            if previous == label and (not dual or (latest or original)["semantic_label"] == semantic_label):
                return
            # Reserve every still-unjudged assignment before consuming correction acts.
            tasks = db.execute("SELECT count(*) FROM tasks").fetchone()[0]
            corrections = db.execute("SELECT count(*) FROM revisions").fetchone()[0]
            if meta["prior_human_acts"] + tasks + corrections + 1 > meta["total_human_budget"]:
                raise Conflict("Riserva per correzioni esaurita; voto originale conservato")
            fields = "task_id,annotator,previous_label,label,saved_at_utc,evidence_sha256,expected_revision,event_id"
            values = (task_id,annotator,previous,label,datetime.now(timezone.utc).isoformat(),receipt,revision,event_id)
            if dual:
                fields += ",semantic_label"
                values += (semantic_label,)
            db.execute(f"INSERT INTO revisions({fields}) VALUES({','.join('?' for _ in values)})", values)


def prepare(root, generation, output):
    """Verify M4 split and snapshot; persist only development tasks, no labels."""
    generation, output, root = Path(generation), Path(output), Path(root)
    if output.exists():
        raise FileExistsError(output)
    complete_path = generation / "complete.json"
    complete = json.loads(complete_path.read_text(encoding="utf-8"))
    if complete.get("status") != "complete" or not complete.get("m4_complete"):
        raise ValueError("Generazione M4 incompleta")
    for name in ("queries.parquet", "development.parquet", "pool.parquet"):
        if sha256_file(generation / name) != complete["artifacts"][name]["sha256"]:
            raise ValueError("Artefatto M4 modificato: " + name)
    lexical = root / "data/processed/lexical" / complete["generation"]
    if sha256_file(lexical / "manifest.json") != complete["snapshot_sha256"]:
        raise ValueError("Snapshot differente")
    manifest = json.loads((lexical / "manifest.json").read_text(encoding="utf-8"))
    # Full content checks once at preparation, then cheap immutable file stamps at serving.
    for name in ("lookup.sqlite", "cells.parquet", "columns.parquet"):
        if sha256_file(lexical / name) != manifest["artifacts"][name]["sha256"]:
            raise ValueError("Corpus modificato: " + name)
    queries = {q["query_id"]: q for q in pq.read_table(generation / "queries.parquet").to_pylist()}
    dev = pq.read_table(generation / "development.parquet").to_pylist()
    test = {(r["query_id"], r["candidate_column_id"]) for r in pq.read_table(generation / "pool.parquet").to_pylist()}
    pairs = {(r["query_id"], r["candidate_column_id"]) for r in dev}
    if len(queries) != 5 or len(dev) != 50 or len(pairs) != 50 or pairs & test or len(test) != 2000:
        raise ValueError("Split non valido")
    store = Store(lexical)
    try:
        for qid, q in queries.items():
            if sum(r["query_id"] == qid for r in dev) != 10:
                raise ValueError("Servono dieci coppie per query")
            if store.column(q["column_id"])["table_id"] != q["table_id"]:
                raise ValueError("Sorgente non valida")
            evidence(store, q["column_id"])
        for row in dev:
            q = queries[row["query_id"]]
            col = store.column(row["candidate_column_id"])
            if col["table_id"] != row["table_id"] or col["table_id"] == q["table_id"]:
                raise ValueError("Candidata non valida")
            evidence(store, col["column_id"])
    finally:
        store.close()
    # Pair order and assignments fixed before any human judgment.
    dev.sort(key=lambda r: (r["query_id"], r["candidate_column_id"]))
    random.Random(44).shuffle(dev)
    metadata = {"stage": "development", "seed": 44, "assignment": "shuffled_round_robin",
        "annotators": list(ANNOTATORS), "pairs": 50, "snapshot_sha256": complete["snapshot_sha256"],
        "m4_complete_sha256": sha256_file(complete_path), "lexical_path": str(lexical.resolve()),
        "corpus_stamps": {n: [ (lexical/n).stat().st_size, (lexical/n).stat().st_mtime_ns]
            for n in ("manifest.json", "lookup.sqlite", "cells.parquet", "columns.parquet")}}
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents accidentally replacing or resetting a queue with votes.
    with output.open("xb"):
        pass
    with closing(sqlite3.connect(output)) as db, db:
        db.executescript("""
            CREATE TABLE metadata(payload TEXT NOT NULL);
            CREATE TABLE tasks(task_id TEXT PRIMARY KEY, ordinal INTEGER UNIQUE NOT NULL,
                annotator TEXT NOT NULL, query_id TEXT NOT NULL, source_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL, UNIQUE(query_id,candidate_id));
            CREATE TABLE judgments(task_id TEXT PRIMARY KEY REFERENCES tasks,
                annotator TEXT NOT NULL, label INTEGER NOT NULL CHECK(label IN (0,1)),
                saved_at_utc TEXT NOT NULL, evidence_sha256 TEXT NOT NULL);
            CREATE TRIGGER immutable_judgments_update BEFORE UPDATE ON judgments
                BEGIN SELECT RAISE(ABORT,'Immutable judgment'); END;
            CREATE TRIGGER immutable_judgments_delete BEFORE DELETE ON judgments
                BEGIN SELECT RAISE(ABORT,'Immutable judgment'); END;
        """)
        for i, row in enumerate(dev):
            db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?)", (secrets.token_urlsafe(18), i,
                ANNOTATORS[i % 3], row["query_id"], queries[row["query_id"]]["column_id"], row["candidate_column_id"]))
        db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(metadata),))
    return metadata


class Review:
    def __init__(self, queue):
        self.queue = queue
        self.meta = queue.metadata()
        self.store = Store(Path(self.meta["lexical_path"]))
        self.receipts = {}
        self.lock = RLock()

    def check(self):
        for name, stamp in self.meta["corpus_stamps"].items():
            stat = (self.store.path / name).stat()
            if [stat.st_size, stat.st_mtime_ns] != stamp:
                raise Conflict("Snapshot modificato: voto bloccato")

    def next(self, annotator):
        if self.meta.get("allow_revisions"):
            return self.history(annotator)
        with self.lock:
            self.check()
            task, progress = self.queue.next(annotator)
            if task is None:
                return {"progress": progress, "pair": None}
            try:
                source = evidence(self.store, task["source_id"])
                candidate = evidence(self.store, task["candidate_id"])
                self.check()
            except Exception:
                self.receipts.pop((annotator, task["task_id"]), None)
                raise
            import hashlib
            digest = hashlib.sha256(json.dumps([source, candidate], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            self.receipts[(annotator, task["task_id"])] = digest
            return {"progress": progress, "pair": {"task_id": task["task_id"],
                "receipt": digest, "source": source, "candidate": candidate}}

    def history(self, annotator, task_id=None, direction=None):
        with self.lock:
            self.check()
            task, progress, navigation = self.queue.historical(annotator, task_id, direction)
            if task is None:
                return {"progress": progress, "pair": None, "navigation": navigation}
            self.receipts.pop((annotator,task["task_id"]),None)
            source = evidence(self.store,task["source_id"])
            candidate = evidence(self.store,task["candidate_id"])
            self.check()
            import hashlib
            receipt = hashlib.sha256(json.dumps([source,candidate,self.meta.get("human_session")],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            self.receipts[(annotator,task["task_id"])] = receipt
            return {"progress": progress, "navigation": navigation, "pair": {
                "task_id": task["task_id"], "receipt": receipt, "source": source, "candidate": candidate}}

    def revise(self, annotator, task_id, label, receipt, revision, event_id, semantic_label=None):
        with self.lock:
            self.check()
            if self.receipts.get((annotator,task_id)) != receipt:
                raise Conflict("Caricare entrambe le colonne prima di correggere")
            self.queue.revise(annotator,task_id,label,receipt,revision,event_id,semantic_label)

    def save(self, annotator, task_id, label, receipt, semantic_label=None):
        with self.lock:
            self.check()
            if self.receipts.get((annotator, task_id)) != receipt:
                raise Conflict("Caricare entrambe le colonne prima di votare")
            self.queue.save(annotator, task_id, label, receipt, semantic_label)

    def table(self, annotator, task_id, side, offset, start):
        with self.lock:
            self.check()
            task, _ = self.queue.next(annotator)
            if self.meta.get("allow_revisions"):
                task, _, _ = self.queue.historical(annotator,task_id)
            if task is None or task["task_id"] != task_id or side not in ("source", "candidate"):
                raise Conflict("Tabella non disponibile per questa coppia")
            try:
                page = viewport(self.store, task[side + "_id"], offset, start, 40, 10)
                self.check()
                return page
            except Exception:
                self.receipts.pop((annotator, task_id), None)
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--generation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.root.resolve(), args.generation.resolve(), args.output.resolve())
    print(json.dumps({k: result[k] for k in ("stage", "pairs", "seed")}))


if __name__ == "__main__":
    main()
