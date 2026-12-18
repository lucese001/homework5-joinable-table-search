"""Independent corruptions for M1b, before scanning the real generation."""

import copy
from contextlib import closing
import sqlite3
from types import SimpleNamespace

import pyarrow as pa
import pytest

from src.evaluation.verification import Audit, collect, contains, live, reconcile_vectors
from src.semantic.embedding_inputs import VECTOR
from test_evaluation_inventory import inventory_fixture
from src.evaluation.inventory import load
from src.lexical.indexes import mapping
from src.semantic.vector_index import mappings


def vector_fixture(tmp_path):
    db = sqlite3.connect(":memory:")
    db.executescript("""ATTACH DATABASE ':memory:' AS source;
        CREATE TABLE source.catalog(table_id TEXT); INSERT INTO source.catalog VALUES ('t1');
        CREATE TABLE source.columns(column_id TEXT,table_id TEXT,column_index INTEGER);
        INSERT INTO source.columns VALUES ('c1','t1',0);""")
    rows = [dict(role="tables", id="t1", table_id="t1", vector=[1.] * 256),
            dict(role="columns", id="c1", table_id="t1", column_id="c1", column_index=0, vector=[1.] * 256)]
    return db, rows


@pytest.mark.parametrize("corruption,failed", [
    ("none", None), ("nan", "vectors.invalid"), ("zero", "vectors.invalid"),
    ("orphan", "vectors.column_ids"), ("wrong_index", "vectors.column_ids"),
    ("missing", "vectors.complete_columns_for_tables"), ("wrong_table_id", "vectors.table_ids"),
])
def test_vector_reconciliation(tmp_path, corruption, failed):
    db, rows = vector_fixture(tmp_path)
    if corruption == "nan":
        rows[1]["vector"][0] = float("nan")
    elif corruption == "zero":
        rows[1]["vector"] = [0.] * 256
    elif corruption == "orphan":
        rows[1]["table_id"] = "missing"
    elif corruption == "wrong_index":
        rows[1]["column_index"] = 1
    elif corruption == "missing":
        rows.pop()
    elif corruption == "wrong_table_id":
        rows[0]["id"] = "wrong"
    audit = Audit()
    with db:
        reconcile_vectors(audit, db, pa.Table.from_pylist(rows, schema=VECTOR).to_batches(), {"tables": 1, "columns": 1})
    report = audit.finish()
    assert (report["failed_checks"] == 0) == (failed is None)
    if failed:
        assert any(c["name"] == failed and c["status"] == "failed" for c in report["checks"])
    db.close()


def test_duplicate_vector_is_rejected(tmp_path):
    db, rows = vector_fixture(tmp_path)
    with db, pytest.raises(sqlite3.IntegrityError):
        reconcile_vectors(Audit(), db, pa.Table.from_pylist(rows + rows[:1], schema=VECTOR).to_batches(), {})
    db.close()


class FakeClient:
    def __init__(self, root):
        lexical = root / "data/processed/lexical/fixture"
        manifest = load(lexical / "manifest.json")
        manifest["raw_sha256"] = "raw"
        # M1a fixture does not need the raw hash; the M1b live contract does.
        import json
        (lexical / "manifest.json").write_text(json.dumps(manifest))
        public = load(root / "data/processed/semantic/fixture/embeddings.json")
        self.settings, self.mapping, self.counts = {}, {}, {}
        for role, entry in load(lexical / "indexes.json")["indexes"].items():
            name = entry["index"]
            self.settings[name] = {"uuid": entry["uuid"], "blocks": {"write": "true"}}
            self.mapping[name] = mapping(role, "fixture", "raw")
            self.counts[name] = entry["documents"]
        for role, entry in public["indexes"].items():
            name = entry["index"]
            self.settings[name] = {"uuid": entry["uuid"], "blocks": {"write": "true"}}
            self.mapping[name] = mappings(public["identity"], role)
            self.counts[name] = public["counts"][role]
        self.indices = SimpleNamespace(get_settings=self.get_settings, get_mapping=self.get_mapping)

    def get_settings(self, index):
        return {index: {"settings": {"index": self.settings[index]}}}

    def get_mapping(self, index):
        mapping = copy.deepcopy(self.mapping[index])
        for field in mapping["properties"].values():
            if field.get("type") == "keyword":
                field.pop("norms", None)
                field.pop("index_options", None)
            if field.get("type") == "text" and field.get("index") is True:
                del field["index"]
        return {index: {"mappings": mapping}}

    def count(self, index):
        return {"count": self.counts[index], "_shards": {"failed": 0}}


@pytest.mark.parametrize("corruption", ["none", "uuid", "count", "mapping", "unavailable"])
def test_live_checks_each_index_independently(inventory_fixture, corruption):
    client = FakeClient(inventory_fixture)
    if corruption == "uuid":
        client.settings["exact"]["uuid"] = "wrong"
    elif corruption == "count":
        client.counts["exact"] = 0
    elif corruption == "mapping":
        client.mapping["exact"]["properties"]["column_id"]["type"] = "text"
    elif corruption == "unavailable":
        del client.settings["exact"]
    report = live(inventory_fixture, "fixture", client)
    assert (report["failed_checks"] == 0) == (corruption == "none")
    assert "semantic.columns" in report["coverage"]
    assert report["m1_complete"] is False


def test_mapping_comparison_accepts_defaults_but_not_changed_contract():
    expected = {"properties": {"vector": {"dims": 256}}}
    actual = copy.deepcopy(expected)
    actual["properties"]["vector"]["index"] = True
    assert contains(actual, expected)
    actual["properties"]["vector"]["dims"] = 128
    assert not contains(actual, expected)


def test_audit_does_not_publish_exception_data():
    audit = Audit()
    audit.inspect("private", lambda: (_ for _ in ()).throw(ValueError("private source cell")))
    assert audit.finish()["checks"] == [{"name": "private", "status": "failed", "error_type": "ValueError"}]


@pytest.fixture
def full_fixture(inventory_fixture, monkeypatch):
    import json
    import gc
    gc.collect()  # Release handles left by the M1a fixture on Windows.
    import pyarrow.parquet as pq
    from src.data.pipeline import sha256_file
    from src.clustering.artifact import SCHEMA as MAP_SCHEMA
    from src.clustering.hierarchy import SCHEMA as HIERARCHY_SCHEMA
    from src.semantic.embedding_inputs import MODEL, REPRESENTATION
    root = inventory_fixture
    lex = root / "data/processed/lexical/fixture"
    sem = root / "data/processed/semantic/fixture"
    cl = root / "data/processed/clusters/fixture"
    def write(path, value):
        path.write_text(json.dumps(value), encoding="utf-8")
    tables = pa.table({"table_id": ["t1", "t2"]})
    pq.write_table(tables, lex / "catalog.parquet")
    pq.write_table(tables, lex / "registry.parquet")
    pq.write_table(pa.table({"column_id": ["c1", "c2", "c3"], "table_id": ["t1", "t2", "t2"],
                             "column_index": [0, 0, 1], "distinct_count": [1, 2, 0]}), lex / "columns.parquet")
    pq.write_table(pa.table({"table_id": ["t1", "t2"], "column_index": [0, 0]}), lex / "cells.parquet")
    with closing(sqlite3.connect(lex / "lookup.sqlite")) as db, db:
        db.execute("ALTER TABLE columns ADD COLUMN column_index INTEGER")
        db.execute("UPDATE columns SET column_index=CASE WHEN column_id='c3' THEN 1 ELSE 0 END")
    manifest = load(lex / "manifest.json")
    for name in manifest["artifacts"]:
        manifest["artifacts"][name] = {"sha256": sha256_file(lex / name), "bytes": (lex / name).stat().st_size}
    write(lex / "manifest.json", manifest)
    snapshot = sha256_file(lex / "manifest.json")
    indexes = load(lex / "indexes.json")
    indexes["manifest_sha256"] = snapshot
    write(lex / "indexes.json", indexes)
    pq.write_table(pa.table({"table_id": ["t1"]}), sem / "profiles.parquet")
    public = load(sem / "embeddings.json")
    public["identity"].update(snapshot_sha256=snapshot, profiles_sha256=sha256_file(sem / "profiles.parquet"),
                               model=MODEL, representation=REPRESENTATION, dimensions=256)
    public.update(run="fixture-run", counts={"tables": 1, "columns": 1})
    write(sem / "embeddings.json", public)
    graph = lex / "metadata-kg.sqlite"
    with closing(sqlite3.connect(graph)) as db, db:
        db.execute("UPDATE metadata SET value=? WHERE key='manifest_sha256'", (snapshot,))
        db.execute("CREATE TABLE links(table_id TEXT,column_index INTEGER)")
        db.execute("CREATE TABLE table_headers(table_id TEXT,column_index INTEGER)")
    active = load(cl / "active.json")
    for view in ("kg", "embedding"):
        entry = active["views"][view]
        old = cl / "full" / f"{view}-{entry['build']}.sqlite"
        old.unlink()
        with closing(sqlite3.connect(old)) as db, db:
            db.executescript(MAP_SCHEMA)
            db.execute("CREATE TABLE unused(value TEXT)")
            coverage = {"scope": "full", "seeds": 2, "considered": 2 if view == "kg" else 1,
                        "assigned": 1, "isolated": int(view == "kg"), "missing_vectors": int(view == "embedding"), "total": 1}
            db.execute("INSERT INTO overview VALUES (?)", (json.dumps(coverage),))
            db.execute("INSERT INTO clusters VALUES ('g1',0,?, '{}')", (json.dumps({"count": 1}),))
            db.execute("INSERT INTO members VALUES ('g1',0,?)", (json.dumps({"id": "t1"}),))
            if view == "embedding":
                db.execute("INSERT INTO tables VALUES ('t1','g1','title')")
                db.execute("INSERT INTO columns VALUES ('t1',0,?)", (json.dumps({"id": "c1"}),))
        entry.update(build=sha256_file(old), snapshot_sha256=snapshot)
        source = graph if view == "kg" else sem / "embeddings.json"
        entry["source_stamp"] = [source.stat().st_size, source.stat().st_mtime_ns]
        entry["graph_sha256" if view == "kg" else "embeddings_sha256"] = sha256_file(source)
        old.rename(cl / "full" / f"{view}-{entry['build']}.sqlite")
        write(cl / "full" / f"{view}-{entry['build']}.json", entry)
    old = cl / "full" / f"hierarchy-{active['hierarchy']['build']}.sqlite"
    old.unlink()
    with closing(sqlite3.connect(old)) as db, db:
        db.executescript(HIERARCHY_SCHEMA)
        db.execute("INSERT INTO parents VALUES ('g1',0)")
    active["hierarchy"].update(build=sha256_file(old), parent_build=active["views"]["embedding"]["build"],
                                snapshot_sha256=snapshot, embeddings_sha256=sha256_file(sem / "embeddings.json"))
    old.rename(cl / "full" / f"hierarchy-{active['hierarchy']['build']}.sqlite")
    write(cl / "active.json", active)
    work = sem / "embeddings"
    (work / "plan").mkdir(parents=True)
    (work / "fragments/0000-00").mkdir(parents=True)
    write(work / "plan/manifest.json", public)
    with closing(sqlite3.connect(work / "checkpoint.sqlite")) as db, db:
        db.execute("CREATE TABLE jobs(id TEXT)")
    rows = [dict(role="tables", id="t1", table_id="t1", vector=[1.] * 256),
            dict(role="columns", id="c1", table_id="t1", column_id="c1", column_index=0, vector=[1.] * 256)]
    fragment = work / "fragments/0000-00/vectors.parquet"
    schema = VECTOR.with_metadata({"run": "fixture-run", "model": MODEL, "representation": REPRESENTATION})
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), fragment)
    write(fragment.parent / "outcome.json", {"ids": ["tables/t1", "columns/c1"], "sha256": sha256_file(fragment)})
    # Transport/checkpoint enumeration is tested by the existing embedding batch tests.
    monkeypatch.setattr("src.evaluation.verification.fragments", lambda *args: iter([(fragment, 2)]))
    return root


@pytest.mark.parametrize("corruption", ["none", "hash", "member", "cell", "fragment_ids"])
def test_full_scan_and_input_preservation(full_fixture, corruption):
    import json
    import pyarrow.parquet as pq
    from src.data.pipeline import sha256_file
    root = full_fixture
    lex = root / "data/processed/lexical/fixture"
    if corruption == "hash":
        (lex / "rejections.jsonl").write_text("altered")
    elif corruption == "member":
        active = load(root / "data/processed/clusters/fixture/active.json")
        path = root / "data/processed/clusters/fixture/full" / f"kg-{active['views']['kg']['build']}.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE members SET payload=?", (json.dumps({"id": "missing"}),))
    elif corruption == "cell":
        pq.write_table(pa.table({"table_id": ["missing"], "column_index": [0]}), lex / "cells.parquet")
    elif corruption == "fragment_ids":
        path = root / "data/processed/semantic/fixture/embeddings/fragments/0000-00/outcome.json"
        value = load(path)
        value["ids"][0] = "tables/wrong"
        path.write_text(json.dumps(value))
    before = {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in root.rglob("*") if p.is_file()}
    report = collect(root, "fixture")
    assert (report["failed_checks"] == 0) == (corruption == "none"), report["checks"]
    assert before == {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in before}
    assert report["m1_complete"] is False
