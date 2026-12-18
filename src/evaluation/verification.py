"""M1b read-only full input verification; live Elasticsearch is reported separately."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile

import duckdb
import numpy as np
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.inventory import collect as inventory, load, readonly
from src.lexical.generation import generation_path
from src.semantic.embedding_batches import fragments
from src.semantic.embedding_inputs import VECTOR
from src.clustering.hierarchy import validate as validate_hierarchy
from src.index.identity import assert_identity, client_for
from src.lexical.indexes import mapping, verify_role
from src.semantic.vector_index import mappings, verify


class Audit:
    def __init__(self):
        self.report = {"version": "evaluation-input-verification-v1", "stage": "M1b",
                       "created_at_utc": datetime.now(timezone.utc).isoformat(),
                       "checks": [], "artifacts": {}, "coverage": {}}

    def check(self, name, actual, expected=True):
        self.report["checks"].append({"name": name, "status": "passed" if actual == expected else "failed",
                                      "actual": actual, "expected": expected})

    def inspect(self, name, action):
        print(name, flush=True)
        try:
            action()
        except Exception as error:
            # Exceptions can contain cells, credentials or private paths. Record only the type.
            self.report["checks"].append({"name": name, "status": "failed", "error_type": type(error).__name__})

    def digest(self, path, key, expected=None):
        before = path.stat()
        digest = sha256_file(path)
        after = path.stat()
        self.check(key + ".stable", (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns))
        self.report["artifacts"][key] = {"sha256": digest, "bytes": after.st_size}
        if expected is not None:
            self.check(key + ".sha256", digest, expected)
        return digest

    def finish(self):
        failed = sum(c["status"] == "failed" for c in self.report["checks"])
        self.report.update(failed_checks=failed, status="failed" if failed else "passed")
        return self.report


def attach(db, path, alias):
    db.execute(f"ATTACH DATABASE ? AS {alias}", (path.resolve().as_uri() + "?mode=ro",))


def no_rows(audit, db, name, sql):
    audit.check(name, db.execute(sql).fetchone() is None)


def reconcile_vectors(audit, db, batches, expected):
    """Stream vector records into scratch storage; never retain vectors or source text."""
    db.execute("CREATE TABLE vectors(role TEXT, id TEXT, table_id TEXT, column_id TEXT, column_index INTEGER, "
               "PRIMARY KEY(role,id)) WITHOUT ROWID")
    counts = Counter()
    invalid = 0
    for batch in batches:
        vectors = np.asarray(batch.column("vector").to_pylist(), dtype=np.float32)
        invalid += int(np.count_nonzero(~np.isfinite(vectors).all(axis=1) | ~np.any(vectors != 0, axis=1)))
        rows = batch.select(["role", "id", "table_id", "column_id", "column_index"]).to_pylist()
        db.executemany("INSERT INTO vectors VALUES (:role,:id,:table_id,:column_id,:column_index)", rows)
        counts.update(row["role"] for row in rows)
    audit.check("vectors.invalid", invalid, 0)
    audit.check("vectors.role_counts", dict(counts), expected)
    no_rows(audit, db, "vectors.table_ids", """SELECT 1 FROM vectors v LEFT JOIN source.catalog c ON c.table_id=v.table_id
        WHERE v.role='tables' AND (c.table_id IS NULL OR v.id IS NOT v.table_id OR v.column_id IS NOT NULL) LIMIT 1""")
    no_rows(audit, db, "vectors.column_ids", """SELECT 1 FROM vectors v LEFT JOIN source.columns c
        ON c.column_id=v.column_id AND c.table_id=v.table_id AND c.column_index=v.column_index
        LEFT JOIN vectors t ON t.role='tables' AND t.id=v.table_id
        WHERE v.role='columns' AND (c.column_id IS NULL OR v.id IS NOT v.column_id OR t.id IS NULL) LIMIT 1""")
    no_rows(audit, db, "vectors.complete_columns_for_tables", """SELECT 1 FROM vectors t JOIN source.columns c ON c.table_id=t.id
        LEFT JOIN vectors v ON v.role='columns' AND v.id=c.column_id
        WHERE t.role='tables' AND v.id IS NULL LIMIT 1""")


def collect(root, generation):
    root = root.resolve()
    snapshot = generation_path(root / "data/processed/lexical", generation)
    semantic = root / "data/processed/semantic" / generation
    clusters = root / "data/processed/clusters" / generation
    audit = Audit()
    report = audit.report
    report["generation"] = generation
    report["metadata_inventory"] = inventory(root, generation)
    audit.check("m1a.metadata", report["metadata_inventory"]["failed_checks"], 0)
    manifest = load(snapshot / "manifest.json")
    public = load(semantic / "embeddings.json")
    active = load(clusters / "active.json")
    report["snapshot_sha256"] = sha256_file(snapshot / "manifest.json")
    # Guard the complete input set through the whole run, including manifests and fragments.
    stamps = {}
    for directory in (snapshot, semantic, clusters):
        for path in directory.rglob("*"):
            if path.is_file():
                stamps[path] = (path.stat().st_size, path.stat().st_mtime_ns)

    def lexical_hashes():
        for name, saved in manifest["artifacts"].items():
            path = snapshot / name
            audit.check(f"lexical.{name}.bytes", path.stat().st_size, saved["bytes"])
            audit.digest(path, "lexical." + name, saved["sha256"])
    audit.inspect("lexical.hashes", lexical_hashes)

    paths = {"lookup": snapshot / "lookup.sqlite", "graph": snapshot / "metadata-kg.sqlite"}
    for view, entry in active["views"].items():
        paths[view] = clusters / "full" / f"{view}-{entry['build']}.sqlite"
    paths["hierarchy"] = clusters / "full" / f"hierarchy-{active['hierarchy']['build']}.sqlite"
    for name, path in paths.items():
        def verify_db(name=name, path=path):
            if name != "lookup":
                expected = (active["views"]["kg"]["graph_sha256"] if name == "graph" else
                            active["hierarchy"]["build"] if name == "hierarchy" else active["views"][name]["build"])
                audit.digest(path, name, expected)
            with readonly(path) as db:
                audit.check(name + ".integrity", [r[0] for r in db.execute("PRAGMA integrity_check")], ["ok"])
                no_rows(audit, db, name + ".foreign_keys", "PRAGMA foreign_key_check")
        audit.inspect(name + ".database", verify_db)

    with tempfile.TemporaryDirectory(prefix="evaluation-m1b-") as temporary:
        with closing(sqlite3.connect(Path(temporary) / "ids.sqlite", uri=True)) as db:
            attach(db, paths["lookup"], "source")
            attach(db, paths["graph"], "graph")
            def graph_ids():
                for sql in ("SELECT table_id FROM graph.tables EXCEPT SELECT table_id FROM source.catalog",
                            "SELECT table_id FROM source.catalog EXCEPT SELECT table_id FROM graph.tables"):
                    no_rows(audit, db, "graph.catalog_set." + str(len(audit.report["checks"])), sql)
                for table in ("table_headers", "links"):
                    no_rows(audit, db, "graph." + table + ".coordinates", f"""SELECT 1 FROM graph.{table} g
                        LEFT JOIN source.columns c ON c.table_id=g.table_id AND c.column_index=g.column_index
                        WHERE c.column_id IS NULL LIMIT 1""")
            audit.inspect("graph.ids", graph_ids)

            def archive():
                work = semantic / "embeddings"
                plan = load(work / "plan/manifest.json")
                for key in ("identity", "counts", "run", "coverage"):
                    audit.check("archive." + key, plan[key], public[key])
                audit.digest(work / "plan/manifest.json", "archive.plan")
                audit.digest(work / "checkpoint.sqlite", "archive.checkpoint")
                def batches():
                    count = 0
                    with readonly(work / "checkpoint.sqlite") as checkpoint:
                        checkpoint.row_factory = sqlite3.Row
                        audit.check("archive.checkpoint.integrity", [r[0] for r in checkpoint.execute("PRAGMA integrity_check")], ["ok"])
                        for path, rows in fragments(work, checkpoint, plan):
                            outcome = load(path.parent / "outcome.json")
                            # fragments() already checks each full checksum and shard coverage.
                            report["artifacts"]["archive.fragment." + path.parent.name] = {
                                "sha256": outcome["sha256"], "bytes": path.stat().st_size}
                            with pq.ParquetFile(path) as file:
                                metadata = file.schema_arrow.metadata or {}
                                if (file.metadata.num_rows != rows or not file.schema_arrow.equals(VECTOR, check_metadata=False)
                                    or any(metadata.get(k.encode(), b"").decode() != v for k, v in
                                           {"run": plan["run"], "model": public["identity"]["model"],
                                            "representation": public["identity"]["representation"]}.items())):
                                    raise ValueError("Invalid fragment schema/identity")
                                actual_ids = set()
                                for batch in file.iter_batches(batch_size=2048, columns=["role", "id", "table_id", "column_id", "column_index", "vector"]):
                                    actual_ids.update(f"{role}/{oid}" for role, oid in zip(batch.column("role").to_pylist(), batch.column("id").to_pylist()))
                                    yield batch
                                if actual_ids != set(outcome["ids"]):
                                    raise ValueError("Fragment IDs differ from outcome")
                            count += 1
                            if count % 25 == 0:
                                print(f"archive.fragments: {count}", flush=True)
                    report["coverage"]["fragments"] = count
                reconcile_vectors(audit, db, batches(), public["counts"])
                db.execute("CREATE TABLE profiles(id TEXT PRIMARY KEY) WITHOUT ROWID")
                with pq.ParquetFile(semantic / "profiles.parquet") as file:
                    for batch in file.iter_batches(columns=["table_id"]):
                        db.executemany("INSERT INTO profiles VALUES (?)", zip(batch.column(0).to_pylist()))
                for name, sql in (("missing", "SELECT id FROM profiles EXCEPT SELECT id FROM vectors WHERE role='tables'"),
                                  ("extra", "SELECT id FROM vectors WHERE role='tables' EXCEPT SELECT id FROM profiles")):
                    no_rows(audit, db, "profiles.vector_tables." + name, sql)
            audit.inspect("archive.vectors", archive)

            for view in ("kg", "embedding"):
                def memberships(view=view):
                    alias = "map_" + view
                    attach(db, paths[view], alias)
                    db.execute(f"CREATE TABLE {view}_members(id TEXT PRIMARY KEY, cluster TEXT)")
                    db.execute(f"INSERT INTO {view}_members SELECT json_extract(payload,'$.id'),cluster FROM {alias}.members")
                    no_rows(audit, db, view + ".member_ids", f"SELECT 1 FROM {view}_members m LEFT JOIN source.catalog c ON c.table_id=m.id WHERE c.table_id IS NULL LIMIT 1")
                    no_rows(audit, db, view + ".cluster_ids", f"SELECT 1 FROM {view}_members m LEFT JOIN {alias}.clusters c ON c.id=m.cluster WHERE c.id IS NULL LIMIT 1")
                    no_rows(audit, db, view + ".group_sizes", f"""SELECT 1 FROM {alias}.clusters c LEFT JOIN
                        (SELECT cluster,count(*) n FROM {view}_members GROUP BY cluster) m ON m.cluster=c.id
                        WHERE coalesce(m.n,0) != json_extract(c.summary,'$.count') LIMIT 1""")
                    if view == "embedding":
                        for name, sql in (("missing", "SELECT id FROM vectors WHERE role='tables' EXCEPT SELECT id FROM embedding_members"),
                                          ("extra", "SELECT id FROM embedding_members EXCEPT SELECT id FROM vectors WHERE role='tables'")):
                            no_rows(audit, db, "embedding.vectors." + name, sql)
                        no_rows(audit, db, "embedding.preview_tables", """SELECT 1 FROM embedding_members m LEFT JOIN map_embedding.tables t
                            ON t.id=m.id AND t.cluster=m.cluster WHERE t.id IS NULL LIMIT 1""")
                        no_rows(audit, db, "embedding.preview_columns", """SELECT 1 FROM map_embedding.columns p LEFT JOIN source.columns c
                            ON c.table_id=p.table_id AND c.column_id=json_extract(p.payload,'$.id') WHERE c.column_id IS NULL LIMIT 1""")
                    report["coverage"][view + "_members"] = db.execute(f"SELECT count(*) FROM {view}_members").fetchone()[0]
                audit.inspect(view + ".memberships", memberships)

    def hierarchy():
        with readonly(paths["hierarchy"]) as db:
            validate_hierarchy(db, paths["embedding"])
            no_rows(audit, db, "hierarchy.payload_ids", "SELECT 1 FROM members WHERE table_id IS NOT json_extract(payload,'$.id') LIMIT 1")
        audit.check("hierarchy.parent_membership", True)
    audit.inspect("hierarchy.membership", hierarchy)

    def parquet_ids():
        with closing(duckdb.connect()) as db:
            db.execute("SET memory_limit='1GB'")
            db.execute("SET threads=2")
            for name in ("catalog", "columns", "cells", "registry"):
                db.read_parquet(str(snapshot / (name + ".parquet"))).create_view("p_" + name)
            queries = {
                "catalog_unique": "SELECT table_id FROM p_catalog GROUP BY table_id HAVING count(*) != 1 OR table_id IS NULL LIMIT 1",
                "columns_unique": "SELECT column_id FROM p_columns GROUP BY column_id HAVING count(*) != 1 OR column_id IS NULL LIMIT 1",
                "column_coordinates_unique": "SELECT table_id,column_index FROM p_columns GROUP BY ALL HAVING count(*) != 1 LIMIT 1",
                "column_tables": "SELECT 1 FROM p_columns c LEFT JOIN p_catalog t USING(table_id) WHERE t.table_id IS NULL LIMIT 1",
                "cell_coordinates": "SELECT 1 FROM p_cells s LEFT JOIN p_columns c USING(table_id,column_index) WHERE c.column_id IS NULL LIMIT 1",
                "registry_catalog": "SELECT table_id FROM p_catalog EXCEPT SELECT table_id FROM p_registry",
            }
            for name, sql in queries.items():
                no_rows(audit, db, "parquet." + name, sql)
        # Compare actual Parquet coordinates with the lookup, rather than relying on counts.
        with readonly(paths["lookup"]) as source:
            for name, fields, query in (
                ("catalog", ["table_id"], "SELECT table_id FROM catalog ORDER BY table_id"),
                ("columns", ["table_id", "column_index", "column_id", "distinct_count"],
                 "SELECT table_id,column_index,column_id,distinct_count FROM columns ORDER BY table_id,column_index")):
                with pq.ParquetFile(snapshot / (name + ".parquet")) as file:
                    cursor = iter(source.execute(query))
                    same = True
                    for batch in file.iter_batches(batch_size=8192, columns=fields):
                        for row in batch.to_pylist():
                            if tuple(row[f] for f in fields) != next(cursor, None):
                                same = False
                    audit.check("parquet.lookup." + name, same and next(cursor, None) is None)
    audit.inspect("parquet.ids", parquet_ids)
    audit.check("inputs.unchanged", all(p.exists() and (p.stat().st_size, p.stat().st_mtime_ns) == stamp for p, stamp in stamps.items()))
    report["limitations"] = ["No raw re-ingestion or retrieval effectiveness evaluation.",
                              "Database integrity and IDs do not prove semantic correctness of source text.",
                              "Elasticsearch checks require a separate --live-output execution."]
    report["m1_complete"] = False
    return audit.finish()


def live(root, generation, client):
    snapshot = generation_path(root / "data/processed/lexical", generation)
    manifest = load(snapshot / "manifest.json")
    indexes = load(snapshot / "indexes.json")["indexes"]
    public = load(root / "data/processed/semantic" / generation / "embeddings.json")
    audit = Audit()
    audit.report.update(stage="M1b-Elasticsearch", generation=generation,
                        snapshot_sha256=sha256_file(snapshot / "manifest.json"))
    for family, entries in (("lexical", indexes), ("semantic", public["indexes"])):
        for role, identity in entries.items():
            def inspect_index(family=family, role=role, identity=identity):
                name = identity["index"]
                assert_identity(client, identity)
                audit.check(f"{family}.{role}.uuid_write_block", True)
                if family == "lexical":
                    verify_role(client, manifest, role, identity)
                    expected = mapping(role, generation, manifest["raw_sha256"])
                    count = identity["documents"]
                else:
                    verify(client, public["identity"], entries, roles=(role,))
                    expected = mappings(public["identity"], role)
                    count = public["counts"][role]
                response = client.indices.get_mapping(index=name)
                audit.check(f"{family}.{role}.physical_mapping", set(response) == {name})
                actual = mapping_defaults(response[name]["mappings"])
                # ES may add defaults: require every declared mapping property recursively.
                audit.check(f"{family}.{role}.mapping", contains(actual, expected))
                result = client.count(index=name)
                audit.check(f"{family}.{role}.shards", result["_shards"]["failed"], 0)
                audit.check(f"{family}.{role}.documents", result["count"], count)
                audit.report["coverage"][family + "." + role] = {
                    "index": name, "uuid": identity["uuid"], "documents": result["count"],
                    "mapping_verified": contains(actual, expected)}
            audit.inspect(family + "." + role, inspect_index)
    audit.report["m1_complete"] = False
    return audit.finish()


def contains(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and contains(actual[k], v) for k, v in expected.items())
    return actual == expected


def mapping_defaults(mapping):
    """ES omits these built-in field defaults from get_mapping responses."""
    mapping = json.loads(json.dumps(mapping))
    for field in mapping.get("properties", {}).values():
        if field.get("type") == "keyword":
            field.setdefault("norms", False)
            field.setdefault("index_options", "docs")
        if field.get("type") == "text":
            field.setdefault("index", True)
    return mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("config/evaluation.json"))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path)
    group.add_argument("--live-output", type=Path)
    parser.add_argument("--es-url", default="http://localhost:9200")
    args = parser.parse_args()
    output = args.output or args.live_output
    if output.exists():
        parser.error("Output already exists; choose a new checkpoint")
    generation = load(args.config)["generation"]
    if args.live_output:
        with client_for(args.es_url, timeout=30) as client:
            report = live(args.root.resolve(), generation, client)
    else:
        report = collect(args.root, generation)
    report["verification_source_sha256"] = sha256_file(Path(__file__))
    report["inventory_source_sha256"] = sha256_file(Path(__file__).with_name("inventory.py"))
    report["config_sha256"] = sha256_file(args.config)
    report["code_commit"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=args.root, capture_output=True, text=True, check=True).stdout.strip()
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(json.dumps({k: report[k] for k in ("stage", "status", "failed_checks")}))
    return int(bool(report["failed_checks"]))


if __name__ == "__main__":
    raise SystemExit(main())
