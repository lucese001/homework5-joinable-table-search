"""Read and validate the optional second level of a full embedding map."""

from contextlib import closing, contextmanager
import json
import re
import sqlite3

from src.clustering.artifact import IncompatibleClusters, StaleClusters, directory, read_page


VERSION = 1
SCHEMA = """
CREATE TABLE parents (id TEXT PRIMARY KEY, split INTEGER NOT NULL CHECK (split IN (0, 1)));
CREATE TABLE children (parent TEXT REFERENCES parents, id TEXT, rank INTEGER, summary TEXT NOT NULL,
    detail TEXT NOT NULL, PRIMARY KEY (parent, id), UNIQUE (parent, rank)) WITHOUT ROWID;
CREATE TABLE members (parent TEXT, child TEXT, position INTEGER, table_id TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL, PRIMARY KEY (parent, child, position),
    FOREIGN KEY (parent, child) REFERENCES children(parent, id)) WITHOUT ROWID;
"""


def readonly(path):
    return path.resolve().as_uri() + "?mode=ro&immutable=1"


def selection(snapshot):
    try:
        return json.loads((directory(snapshot) / "active.json").read_bytes())
    except FileNotFoundError:
        return {"scope": "sample"}
    except json.JSONDecodeError as error:
        raise IncompatibleClusters("Selezione Cluster incompatibile.") from error


@contextmanager
def open_hierarchy(snapshot, parent_build, revision=None):
    active = selection(snapshot)
    identity = active.get("hierarchy") if active.get("scope") == "full" else None
    if not identity or identity.get("parent_build") != parent_build:
        if revision is not None:
            raise StaleClusters("I sottocluster sono cambiati. Ricarica la vista Cluster.")
        yield None, None
        return
    build = identity.get("build", "")
    if identity.get("version") != VERSION or not re.fullmatch(r"[a-f0-9]{64}", build):
        raise IncompatibleClusters("Manifest dei sottocluster incompatibile.")
    if revision is not None and revision != build:
        raise StaleClusters("I sottocluster sono cambiati. Ricarica la vista Cluster.")
    path = directory(snapshot) / "full" / f"hierarchy-{build}.sqlite"
    if not path.is_file():
        raise IncompatibleClusters("Il database dei sottocluster è assente.")
    with closing(sqlite3.connect(readonly(path), uri=True)) as db:
        yield db, build


def children(db, parent):
    if db is None:
        return []
    return read_page(db, "SELECT summary FROM children WHERE parent = ? ORDER BY rank", (parent,), 0)


def child_detail(db, parent, child, offset):
    row = db.execute("SELECT detail FROM children WHERE parent = ? AND id = ?", (parent, child)).fetchone()
    if row is None:
        raise KeyError(child)
    return json.loads(row[0]) | {"parent": parent, "items": read_page(
        db, "SELECT payload FROM members WHERE parent = ? AND child = ? ORDER BY position",
        (parent, child), offset)}


def locate_child(db, parent, table):
    if db is None:
        return None
    row = db.execute("""SELECT c.summary FROM members m JOIN children c
                        ON c.parent = m.parent AND c.id = m.child
                        WHERE m.table_id = ? AND m.parent = ?""", (table, parent)).fetchone()
    return json.loads(row[0]) if row is not None else None


def validate(db, parent_path):
    db.execute("ATTACH DATABASE ? AS base", (readonly(parent_path),))
    checks = (
        "SELECT id FROM base.clusters EXCEPT SELECT id FROM parents",
        "SELECT id FROM parents EXCEPT SELECT id FROM base.clusters",
        """SELECT 1 FROM parents p WHERE p.split != EXISTS
           (SELECT 1 FROM children c WHERE c.parent = p.id)""",
        """SELECT 1 FROM members m LEFT JOIN base.tables t ON t.id = m.table_id
           WHERE t.id IS NULL OR t.cluster != m.parent""",
        """SELECT 1 FROM base.tables t JOIN parents p ON p.id = t.cluster AND p.split
           LEFT JOIN members m ON m.table_id = t.id WHERE m.table_id IS NULL""",
        """SELECT 1 FROM children c LEFT JOIN members m ON m.parent = c.parent AND m.child = c.id
           GROUP BY c.parent, c.id HAVING count(m.table_id) != json_extract(c.summary, '$.count')""",
    )
    if (db.execute("PRAGMA main.integrity_check").fetchone() != ("ok",)
            or db.execute("PRAGMA main.foreign_key_check").fetchone() is not None
            or any(db.execute(query).fetchone() is not None for query in checks)):
        raise IncompatibleClusters("La gerarchia non corrisponde alla mappa padre.")
