import json
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.pipeline import sha256_file
from src.evaluation.inventory import collect, readonly
from src.lexical.generation import FILES


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def database(path, sql):
    with sqlite3.connect(path) as db:
        db.executescript(sql)


@pytest.fixture
def inventory_fixture(tmp_path):
    generation = "fixture"
    lexical, semantic, clusters = [tmp_path / "data/processed" / family / generation
                                   for family in ("lexical", "semantic", "clusters")]
    for path in (lexical, semantic, clusters / "full"):
        path.mkdir(parents=True)
    totals = {"accepted_tables": 2, "columns": 3, "nonempty_columns": 2, "cells": 2, "vocabulary": 2}
    for filename, rows in (("registry", 2), ("catalog", 2), ("columns", 3), ("cells", 2), ("frequencies", 2)):
        pq.write_table(pa.table({"id": list(range(rows))}), lexical / f"{filename}.parquet")
    (lexical / "rejections.jsonl").write_text("")
    database(lexical / "lookup.sqlite", """
        CREATE TABLE catalog(table_id TEXT PRIMARY KEY, column_count INTEGER);
        INSERT INTO catalog VALUES ('t1', 1), ('t2', 2);
        CREATE TABLE columns(column_id TEXT PRIMARY KEY, table_id TEXT, distinct_count INTEGER);
        INSERT INTO columns VALUES ('c1','t1',1), ('c2','t2',2), ('c3','t2',0);
    """)
    write(lexical / "manifest.json", {
        "version": "mentor-lexical-v1", "normalization": "trim-case-sensitive-v1",
        "id_version": "mentor-oid-column-v1", "generation": generation, "totals": totals,
        "artifacts": {name: {"bytes": (lexical / name).stat().st_size,
                              "sha256": sha256_file(lexical / name)} for name in FILES},
    })
    snapshot = sha256_file(lexical / "manifest.json")
    write(lexical / "indexes.json", {"generation": generation, "manifest_sha256": snapshot,
        "indexes": {"catalog": {"index": "catalog", "uuid": "u1", "documents": 2},
                    "exact": {"index": "exact", "uuid": "u2", "documents": 2}}})
    pq.write_table(pa.table({"id": ["t1"]}), semantic / "profiles.parquet")
    write(semantic / "report.json", {"fixture": True})
    write(semantic / "embeddings.json", {
        "identity": {"generation": generation, "snapshot_sha256": snapshot,
                     "profiles_sha256": sha256_file(semantic / "profiles.parquet"),
                     "report_sha256": sha256_file(semantic / "report.json")},
        "coverage": {"catalog_tables": 2, "catalog_columns": 3, "profiled_tables": 1,
                     "pending_tables": 1, "skipped_tables": 0},
        "counts": {"tables": 1, "columns": 2},
        "indexes": {role: {"index": role, "uuid": role} for role in ("tables", "columns")},
    })
    graph = lexical / "metadata-kg.sqlite"
    database(graph, f"""CREATE TABLE metadata(key TEXT, value TEXT);
        INSERT INTO metadata VALUES ('manifest_sha256','{snapshot}');
        CREATE TABLE tables(table_id TEXT PRIMARY KEY);
        INSERT INTO tables VALUES ('t1'),('t2');""")
    active = {"scope": "full", "views": {}}
    for view, build in (("kg", "a" * 64), ("embedding", "b" * 64)):
        source = graph if view == "kg" else semantic / "embeddings.json"
        entry = {"generation": generation, "snapshot_sha256": snapshot, "build": build,
                 "source_stamp": [source.stat().st_size, source.stat().st_mtime_ns]}
        if view == "embedding":
            entry["embeddings_sha256"] = sha256_file(source)
        active["views"][view] = entry
        write(clusters / "full" / f"{view}-{build}.json", entry)
        coverage = {"scope": "full", "seeds": 2, "considered": 2 if view == "kg" else 1,
                    "assigned": 1, "isolated": 1 if view == "kg" else 0,
                    "missing_vectors": 0 if view == "kg" else 1, "total": 1}
        database(clusters / "full" / f"{view}-{build}.sqlite", """
            CREATE TABLE clusters(id TEXT); INSERT INTO clusters VALUES ('g1');
            CREATE TABLE members(id TEXT); INSERT INTO members VALUES ('t1');
            CREATE TABLE tables(id TEXT); INSERT INTO tables VALUES ('t1');
            CREATE TABLE overview(payload TEXT);
        """)
        with sqlite3.connect(clusters / "full" / f"{view}-{build}.sqlite") as db:
            db.execute("INSERT INTO overview VALUES (?)", (json.dumps(coverage),))
            if view == "kg":
                db.execute("DELETE FROM tables")  # Full KG has no materialized table previews.
    active["hierarchy"] = {"build": "c" * 64, "parent_build": "b" * 64,
                           "snapshot_sha256": snapshot,
                           "embeddings_sha256": sha256_file(semantic / "embeddings.json")}
    database(clusters / "full" / f"hierarchy-{'c' * 64}.sqlite", """
        CREATE TABLE parents(id TEXT); INSERT INTO parents VALUES ('g1');
        CREATE TABLE children(id TEXT); CREATE TABLE members(id TEXT);
    """)
    write(clusters / "active.json", active)
    return tmp_path


def test_inventory_passes_without_claiming_full_validation_or_changing_inputs(inventory_fixture):
    before = {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in inventory_fixture.rglob("*") if p.is_file()}
    report = collect(inventory_fixture, "fixture")
    assert report["status"] == "metadata_checks_passed"
    assert report["failed_checks"] == 0
    assert report["m1_complete"] is False
    assert report["coverage"]["clusters_kg"]["members"] == 1  # Isolated table is not assigned.
    assert report["coverage"]["clusters_kg"]["tables"] == 0  # KG preview rows are intentionally absent.
    assert report["coverage"]["lexical"]["nonempty_columns"] == 2
    assert before == {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in before}


def test_wrong_index_snapshot_is_reported(inventory_fixture):
    path = inventory_fixture / "data/processed/lexical/fixture/indexes.json"
    value = json.loads(path.read_text())
    value["manifest_sha256"] = "wrong"
    write(path, value)
    report = collect(inventory_fixture, "fixture")
    assert report["status"] == "failed"
    assert any(c["name"] == "indexes.snapshot" and c["status"] == "failed" for c in report["checks"])


def test_changed_semantic_report_is_not_silently_rebound(inventory_fixture):
    path = inventory_fixture / "data/processed/semantic/fixture/report.json"
    write(path, {"changed": True})
    report = collect(inventory_fixture, "fixture")
    assert any(c["name"] == "semantic.report.sha256" and c["status"] == "failed" for c in report["checks"])
    assert json.loads(path.read_text()) == {"changed": True}


def test_unresolvable_column_table_is_reported(inventory_fixture):
    path = inventory_fixture / "data/processed/lexical/fixture/lookup.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("UPDATE columns SET table_id='missing' WHERE column_id='c1'")
    report = collect(inventory_fixture, "fixture")
    assert any(c["name"] == "lookup.orphan_column_found" and c["status"] == "failed" for c in report["checks"])


def test_wrong_hierarchy_parent_is_reported(inventory_fixture):
    path = inventory_fixture / "data/processed/clusters/fixture/active.json"
    value = json.loads(path.read_text())
    value["hierarchy"]["parent_build"] = "a" * 64
    write(path, value)
    report = collect(inventory_fixture, "fixture")
    assert any(c["name"] == "hierarchy.parent" and c["status"] == "failed" for c in report["checks"])


def test_readonly_connection_never_creates_missing_database(tmp_path):
    missing = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        with readonly(missing):
            pass
    assert not missing.exists()


def test_readonly_connection_rejects_writes(tmp_path):
    path = tmp_path / "existing.sqlite"
    database(path, "CREATE TABLE sample(id INTEGER)")
    with readonly(path) as db, pytest.raises(sqlite3.OperationalError):
        db.execute("INSERT INTO sample VALUES (1)")


def test_generation_cannot_escape_processed_directory(tmp_path):
    with pytest.raises(ValueError):
        collect(tmp_path, "../other")
