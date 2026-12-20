"""Bind a copied M7 queue to a verified local corpus, or export its judgments."""
import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile


FILES = ("manifest.json", "lookup.sqlite", "cells.parquet", "columns.parquet")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_meta(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Database non integro")
        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Riferimenti della coda non validi")
        return json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])


def backup(source, destination, metadata=None):
    """Publish a complete SQLite backup without replacing an existing file."""
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "queue.sqlite"
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(staged)) as dst:
                src.backup(dst)
                if metadata is not None:
                    with dst:
                        dst.execute("UPDATE metadata SET payload=?", (json.dumps(metadata),))
        read_meta(staged)
        # Exclusive destination creation also prevents a concurrent overwrite.
        with destination.open("xb") as output, staged.open("rb") as stream:
            import shutil
            shutil.copyfileobj(stream, output)


def prepare(bundle, lexical):
    source = bundle / "queue.sqlite"
    handoff = json.loads((bundle / "handoff.json").read_text(encoding="utf-8"))
    if digest(source) != handoff["queue_sha256"]:
        raise ValueError("La coda originale del pacchetto e stata modificata")
    original = read_meta(source)
    if not original.get("dual_labels") or original.get("human_session") != handoff["human_session"]:
        raise ValueError("Sessione M7 errata")
    before = {name: [(lexical / name).stat().st_size, (lexical / name).stat().st_mtime_ns]
              for name in FILES}
    print("Verifico l'identita del corpus locale (nessuna rigenerazione)...", flush=True)
    if digest(lexical / "manifest.json") != original["snapshot_sha256"]:
        raise ValueError("Manifest diverso dallo snapshot della coda")
    manifest = json.loads((lexical / "manifest.json").read_text(encoding="utf-8"))
    for name in FILES[1:]:
        expected = manifest["artifacts"][name]
        if before[name][0] != expected["bytes"] or digest(lexical / name) != expected["sha256"]:
            raise ValueError("Corpus diverso o danneggiato: " + name)
    after = {name: [(lexical / name).stat().st_size, (lexical / name).stat().st_mtime_ns]
             for name in FILES}
    if before != after:
        raise ValueError("Corpus modificato durante la verifica")
    work = bundle / "queue-Forest.sqlite"
    meta = read_meta(work) if work.exists() else original.copy()
    for key in ("human_session", "snapshot_sha256", "dual_labels"):
        if meta.get(key) != original.get(key):
            raise ValueError("La coda di lavoro appartiene a un'altra sessione")
    if work.exists():
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(work)) as dst:
            if src.execute("SELECT * FROM tasks ORDER BY task_id").fetchall() != dst.execute(
                    "SELECT * FROM tasks ORDER BY task_id").fetchall():
                raise ValueError("Assegnazioni di lavoro modificate")
    meta["lexical_path"] = str(lexical.resolve())
    meta["corpus_stamps"] = after
    if work.exists():
        with closing(sqlite3.connect(work)) as db, db:
            db.execute("UPDATE metadata SET payload=?", (json.dumps(meta),))
    else:
        backup(source, work, meta)
    return work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--lexical", type=Path)
    parser.add_argument("--bundle", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--port", type=int, default=8504)
    args = parser.parse_args()
    bundle, repo = args.bundle.resolve(), args.repo.resolve()
    if args.export:
        work = bundle / "queue-Forest.sqlite"
        meta = read_meta(work)
        handoff = json.loads((bundle / "handoff.json").read_text(encoding="utf-8"))
        if meta.get("human_session") != handoff["human_session"]:
            raise ValueError("Sessione di restituzione errata")
        target = bundle / ("queue-Forest-annotata-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".sqlite")
        backup(work, target)
        print("Invia a Luca questo file e handoff.json:\n" + str(target))
        return
    lexical = (args.lexical or repo / "data/processed/lexical/mentor-full-02").resolve()
    work = prepare(bundle, lexical)
    if args.prepare_only:
        print("Coda pronta: " + str(work))
        return
    if not (repo / "demo/human_review.py").is_file():
        raise ValueError("Repository non trovata: specificare --repo")
    print(f"Apri http://127.0.0.1:{args.port} e scegli Forest.\nI giudizi vengono salvati in {work}", flush=True)
    subprocess.run([sys.executable, "-m", "demo.human_review", "--queue", str(work),
                    "--port", str(args.port)], cwd=repo, check=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error) as error:
        raise SystemExit("Avvio bloccato: " + str(error))
