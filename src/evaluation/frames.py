"""Bounded-RAM frames over read-only snapshot, KG and cluster SQLite files."""

import sqlite3

from src.evaluation.pooling import GROUPS, priority_ids


CASE = """CASE WHEN (coalesce(f.mask,0) & 7) != 0
 THEN 'engine:' || (f.mask & 7)
 WHEN ((coalesce(f.mask,0) >> 3) & 3) != 0 THEN 'aux:' || ((f.mask >> 3) & 3)
 ELSE 'residual' END"""


class Frames:
    def __init__(self, path, lookup, graph, embedding, hierarchy=None):
        if path.exists():
            raise FileExistsError(path)
        self.db = sqlite3.connect(path, uri=True)
        self.db.executescript("""PRAGMA cache_size=-32768; PRAGMA temp_store=FILE;
            PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
            CREATE TABLE universe(id TEXT PRIMARY KEY, table_id TEXT NOT NULL) WITHOUT ROWID;
            CREATE INDEX universe_table ON universe(table_id);
            CREATE TABLE kg_tables(qid TEXT, table_id TEXT, PRIMARY KEY(qid,table_id)) WITHOUT ROWID;
            CREATE TABLE cluster_tables(qid TEXT, table_id TEXT, PRIMARY KEY(qid,table_id)) WITHOUT ROWID;
            CREATE TABLE flags(id TEXT PRIMARY KEY, mask INTEGER NOT NULL) WITHOUT ROWID;
            CREATE TABLE priority(id TEXT PRIMARY KEY) WITHOUT ROWID;
            CREATE TABLE query_articles(article TEXT,qid TEXT,PRIMARY KEY(article,qid)) WITHOUT ROWID;
            CREATE TABLE query_headers(header TEXT,qid TEXT,PRIMARY KEY(header,qid)) WITHOUT ROWID;
        """)
        for alias, source in (("lookup", lookup), ("graph", graph), ("embedding", embedding), ("hierarchy", hierarchy)):
            if source is not None:
                self.db.execute(f"ATTACH DATABASE ? AS {alias}", (source.resolve().as_uri() + "?mode=ro&immutable=1",))
        self.has_hierarchy = hierarchy is not None
        self.db.execute("INSERT INTO universe SELECT column_id,table_id FROM lookup.columns WHERE distinct_count>0")
        self.db.commit()
        self.population = self.db.execute("SELECT count(*) FROM universe").fetchone()[0]

    def close(self):
        self.db.close()

    def prepare_auxiliary(self, queries):
        selection = {}
        for qid, table in queries:
            source = self.db.execute("SELECT article FROM graph.tables WHERE table_id=?", (table,)).fetchone()
            if source is None:
                raise ValueError("Source table missing from KG")
            if source[0]:
                self.db.execute("INSERT OR IGNORE INTO query_articles VALUES (?,?)", (source[0], qid))
            self.db.execute("INSERT OR IGNORE INTO query_articles SELECT DISTINCT article,? FROM graph.links "
                            "WHERE table_id=? AND article IS NOT NULL", (qid, table))
            self.db.execute("INSERT OR IGNORE INTO query_headers SELECT DISTINCT header,? FROM graph.table_headers "
                            "WHERE table_id=?", (qid, table))
            parent = self.db.execute("SELECT cluster FROM embedding.tables WHERE id=?", (table,)).fetchone()
            if parent is None:
                raise ValueError("Source table missing from embedding map")
            split = self.db.execute("SELECT split FROM hierarchy.parents WHERE id=?", (parent[0],)).fetchone() if self.has_hierarchy else None
            child = None
            if split and split[0]:
                found = self.db.execute("SELECT child FROM hierarchy.members WHERE parent=? AND table_id=?", (parent[0], table)).fetchone()
                if found is None:
                    raise ValueError("Split parent has no source child membership")
                child = found[0]
                self.db.execute("INSERT INTO cluster_tables SELECT ?,table_id FROM hierarchy.members WHERE parent=? AND child=?", (qid, parent[0], child))
            else:
                self.db.execute("INSERT INTO cluster_tables SELECT ?,id FROM embedding.tables WHERE cluster=?", (qid, parent[0]))
            selection[qid] = {"parent": parent[0], "child": child, "source": "child" if child else "unsplit_parent"}
        # Table -> observed article/header anchor -> table, all peers and no LIMIT.
        self.db.execute("INSERT OR IGNORE INTO kg_tables SELECT a.qid,t.table_id FROM query_articles a "
                        "CROSS JOIN graph.tables t ON t.article=a.article")
        self.db.execute("INSERT OR IGNORE INTO kg_tables SELECT a.qid,l.table_id FROM graph.links l "
                        "CROSS JOIN query_articles a ON a.article=l.article WHERE l.article IS NOT NULL")
        self.db.execute("INSERT OR IGNORE INTO kg_tables SELECT h.qid,t.table_id FROM graph.table_headers t "
                        "CROSS JOIN query_headers h ON h.header=t.header")
        self.db.commit()
        return selection

    def select(self, query_id, source_table, rankings):
        self.source_table = source_table
        self.db.execute("DELETE FROM flags")
        self.db.execute("DELETE FROM priority")
        for bit, engine in enumerate(("lexical", "semantic", "hybrid")):
            for oid in rankings[engine]:
                eligible = self.db.execute("SELECT table_id FROM universe WHERE id=?", (oid,)).fetchone()
                if eligible is None or eligible[0] == source_table:
                    raise ValueError("Engine result is empty, outside snapshot or in source table")
                self.db.execute("INSERT INTO flags VALUES (?,?) ON CONFLICT(id) DO UPDATE SET mask=mask|excluded.mask", (oid, 1 << bit))
        for table, bit in (("kg_tables", 8), ("cluster_tables", 16)):
            self.db.execute(f"""INSERT INTO flags SELECT u.id,? FROM {table} t CROSS JOIN universe u
                ON u.table_id=t.table_id WHERE t.qid=? AND u.table_id!=?
                ON CONFLICT(id) DO UPDATE SET mask=mask|excluded.mask""", (bit, query_id, source_table))
        priority = priority_ids(rankings)
        self.db.executemany("INSERT INTO priority VALUES (?)", ((oid,) for oid in priority))
        self.db.commit()
        masks = {oid: self.db.execute("SELECT mask FROM flags WHERE id=?", (oid,)).fetchone()[0] for oid in priority}
        grouped = self.db.execute(f"""SELECT {CASE},count(*) FROM universe u LEFT JOIN flags f ON f.id=u.id
            WHERE u.table_id!=? AND NOT EXISTS(SELECT 1 FROM priority p WHERE p.id=u.id) GROUP BY 1""", (source_table,))
        counts = {s: 0 for s in GROUPS}
        counts.update(grouped)
        available = self.db.execute("SELECT count(*) FROM universe WHERE table_id!=?", (source_table,)).fetchone()[0]
        if sum(counts.values()) + len(priority) != available:
            raise ValueError("Strata are not exhaustive")
        return counts, masks, available

    def rows(self):
        return self.db.execute("""SELECT u.id,coalesce(f.mask,0) FROM universe u LEFT JOIN flags f ON f.id=u.id
            WHERE u.table_id!=? AND NOT EXISTS(SELECT 1 FROM priority p WHERE p.id=u.id) ORDER BY u.id""", (self.source_table,))
