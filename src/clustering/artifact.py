"""Publish and read immutable cluster maps independently of the search indexes."""

from contextlib import closing, contextmanager
import json
import re
import sqlite3
from uuid import uuid4

from src.data.pipeline import sha256_file
from src.lexical.generation import write_json


VERSION = 1
VIEWS = ("kg", "embedding")
PAGE_SIZE = 30
MAP_LIMIT = 48
SCHEMA = """
CREATE TABLE overview (payload TEXT NOT NULL);
CREATE TABLE clusters (id TEXT PRIMARY KEY, rank INTEGER UNIQUE, summary TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE members (cluster TEXT REFERENCES clusters, position INTEGER, payload TEXT NOT NULL,
    PRIMARY KEY (cluster, position)) WITHOUT ROWID;
CREATE TABLE tables (id TEXT PRIMARY KEY, cluster TEXT REFERENCES clusters, title TEXT NOT NULL);
CREATE TABLE columns (table_id TEXT REFERENCES tables, position INTEGER, payload TEXT NOT NULL,
    PRIMARY KEY (table_id, position)) WITHOUT ROWID;
"""


class IncompatibleClusters(ValueError):
    pass


class StaleClusters(ValueError):
    pass


def directory(snapshot):
    return snapshot.parent.parent / "clusters" / snapshot.name


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@contextmanager
def publish(snapshot, identity, overview, clusters, tables, *, staged=None):
    """Stage a build, letting the caller validate its input before activation."""
    location = staged if staged is not None else directory(snapshot)
    location.mkdir(parents=True, exist_ok=True)
    view = identity["view"]
    temporary = location / f".{view}-{uuid4().hex}.sqlite"
    try:
        with closing(sqlite3.connect(temporary)) as db:
            db.executescript(SCHEMA)
            with db:
                db.execute("INSERT INTO overview VALUES (?)", (encode(overview),))
                for rank, (summary, detail, members) in enumerate(clusters):
                    key = summary["id"]
                    db.execute("INSERT INTO clusters VALUES (?, ?, ?, ?)", (key, rank, encode(summary), encode(detail)))
                    db.executemany("INSERT INTO members VALUES (?, ?, ?)",
                                   ((key, index, encode(item)) for index, item in enumerate(members)))
                for key, cluster, title, columns in tables:
                    db.execute("INSERT INTO tables VALUES (?, ?, ?)", (key, cluster, title))
                    db.executemany("INSERT INTO columns VALUES (?, ?, ?)",
                                   ((key, index, encode(item)) for index, item in enumerate(columns)))
            if (db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
                    or db.execute("PRAGMA foreign_key_check").fetchone() is not None
                    or db.execute("SELECT COUNT(*) FROM members").fetchone()[0] != overview["assigned"]):
                raise IncompatibleClusters("L’artefatto Cluster non ha superato la verifica.")
        build = sha256_file(temporary)
        yield build
        target = location / f"{view}-{build}.sqlite"
        if not target.is_file() or sha256_file(target) != build:
            temporary.replace(target)
        name = f"{view}-{build}.json" if staged is not None else f"{view}.json"
        write_json(location / name, identity | {"version": VERSION, "build": build})
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def open_map(snapshot, snapshot_hash, view, build=None):
    location = directory(snapshot)
    try:
        try:
            active = json.loads((location / "active.json").read_bytes())
        except FileNotFoundError:
            active = {"scope": "sample"}
        if active["scope"] == "full":
            identity = active["views"][view]
            location = location / "full"
        elif active["scope"] == "sample":
            identity = json.loads((location / f"{view}.json").read_bytes())
        else:
            raise IncompatibleClusters("Selezione Cluster incompatibile.")
        current = identity["build"]
        if (identity["version"] != VERSION or identity["view"] != view
                or identity["snapshot_sha256"] != snapshot_hash or identity["generation"] != snapshot.name
                or re.fullmatch(r"[a-f0-9]{64}", current) is None):
            raise IncompatibleClusters("La mappa appartiene a un altro snapshot o a una versione incompatibile.")
        if build is not None and build != current:
            raise StaleClusters("La mappa è cambiata. Ricarica la vista Cluster.")
        if view == "embedding":
            source = snapshot.parent.parent / "semantic" / snapshot.name / "embeddings.json"
            if sha256_file(source) != identity["embeddings_sha256"]:
                raise IncompatibleClusters("Gli embedding della mappa appartengono a un’altra pubblicazione.")
        elif active["scope"] == "full":
            from src.lexical.metadata_graph import FILE

            source = (snapshot / FILE).stat()
            if identity["source_stamp"] != [source.st_size, source.st_mtime_ns]:
                raise IncompatibleClusters("Il grafo della mappa è cambiato.")
        path = location / f"{view}-{current}.sqlite"
        if not path.is_file():
            raise IncompatibleClusters("Il file della mappa pubblicata è assente.")
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise IncompatibleClusters("Il manifest della mappa è incompleto o non valido.") from error
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        yield db, current


def overview_data(db):
    row = db.execute("SELECT payload FROM overview").fetchone()
    if row is None:
        raise IncompatibleClusters("La mappa non contiene il riepilogo.")
    return json.loads(row[0])


def read_coverage(db):
    result = overview_data(db)
    counts = {key: result[key] for key in ("seeds", "considered", "assigned", "isolated", "missing_vectors", "total")}
    if result["scope"] == "full" and "pending_tables" in result:
        counts.update(pending_tables=result["pending_tables"], skipped_tables=result["skipped_tables"])
    if (result["scope"] not in ("sample", "full") or any(type(value) is not int or value < 0 for value in counts.values())
            or counts["assigned"] + counts["isolated"] != counts["considered"]):
        raise IncompatibleClusters("La mappa non contiene conteggi di copertura validi.")
    return {"scope": result["scope"], **counts}


def read_overview(db, offset, limit=PAGE_SIZE):
    result = overview_data(db)
    return result | {"items": read_page(db, "SELECT summary FROM clusters ORDER BY rank", (), offset, limit)}


def read_detail(db, cluster, offset):
    row = db.execute("SELECT detail FROM clusters WHERE id = ?", (cluster,)).fetchone()
    if row is None:
        raise KeyError(cluster)
    return json.loads(row[0]) | {"items": read_page(
        db, "SELECT payload FROM members WHERE cluster = ? ORDER BY position", (cluster,), offset)}


def read_table(db, cluster, table, offset):
    row = db.execute("SELECT title FROM tables WHERE id = ? AND cluster = ?", (table, cluster)).fetchone()
    if row is None:
        raise KeyError(table)
    total = db.execute("SELECT COUNT(*) FROM columns WHERE table_id = ?", (table,)).fetchone()[0]
    return {"table_id": table, "title": row[0], "total": total, "items": read_page(
        db, "SELECT payload FROM columns WHERE table_id = ? ORDER BY position", (table,), offset)}


def locate_table(db, table):
    row = db.execute("""SELECT t.title, c.summary FROM tables t JOIN clusters c ON c.id = t.cluster
                        WHERE t.id = ?""", (table,)).fetchone()
    if row is None:
        return {"cluster": None}
    return {"table": {"id": table, "title": row[0]}, "cluster": json.loads(row[1])}


def read_page(db, statement, params, offset, limit=PAGE_SIZE):
    return [json.loads(row[0]) for row in db.execute(
        statement + " LIMIT ? OFFSET ?", (*params, limit, offset))]
