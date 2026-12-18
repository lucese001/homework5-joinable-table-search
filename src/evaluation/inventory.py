"""M1a: read-only local identity/count inventory, without ES or full data hashes.

This is deliberately not full M1 validation. No restoration, timestamp repair,
index binding, activation, network request, or model invocation is performed.
"""

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import subprocess

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.clustering.artifact import read_coverage
from src.lexical.generation import generation_path, read_manifest


@contextmanager
def readonly(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        yield db


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def collect(root: Path, generation: str) -> dict:
    root = root.resolve()
    snapshot = generation_path(root / "data/processed/lexical", generation)
    semantic = root / "data/processed/semantic" / generation
    clusters = root / "data/processed/clusters" / generation
    report = {
        "version": "evaluation-local-inventory-v1",
        "stage": "M1a",
        "generation": generation,
        "inventory_source_sha256": sha256_file(Path(__file__)),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": [],
        "coverage": {},
        "limitations": [
            "No Elasticsearch availability, UUID, mapping or live document verification.",
            "No full checksums of lexical data, graph, cluster or hierarchy databases.",
            "No embedding fragment checksum, schema or vector-ID reconciliation.",
            "Parquet footer counts do not prove every cell or column ID is correct.",
            "No SQLite integrity_check or exhaustive cluster/hierarchy membership reconciliation.",
            "No query selection, model requests, rebuild or activation.",
        ],
    }

    def check(name, actual, expected):
        report["checks"].append({"name": name, "status": "passed" if actual == expected else "failed",
                                 "actual": actual, "expected": expected})

    def inspect(name, action):
        try:
            action()
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
            # Do not serialize arbitrary exception text or source data into the report.
            report["checks"].append({"name": name, "status": "failed", "error_type": type(error).__name__})

    def lexical_checks():
        manifest = read_manifest(snapshot)
        digest = sha256_file(snapshot / "manifest.json")
        report["snapshot_sha256"] = digest
        report["coverage"]["lexical"] = manifest["totals"]
        check("lexical.id_version", manifest["id_version"], "mentor-oid-column-v1")
        for filename, key in (("catalog.parquet", "accepted_tables"), ("columns.parquet", "columns"),
                              ("cells.parquet", "cells"), ("frequencies.parquet", "vocabulary")):
            with pq.ParquetFile(snapshot / filename) as parquet:
                check(f"lexical.{filename}.rows", parquet.metadata.num_rows, manifest["totals"][key])
        with readonly(snapshot / "lookup.sqlite") as db:
            tables = db.execute("SELECT count(*) FROM catalog").fetchone()[0]
            columns, nonempty = db.execute("SELECT count(*), coalesce(sum(distinct_count > 0), 0) FROM columns").fetchone()
            check("lookup.tables", tables, manifest["totals"]["accepted_tables"])
            check("lookup.columns", columns, manifest["totals"]["columns"])
            check("lookup.nonempty_columns", nonempty, manifest["totals"]["nonempty_columns"])
            orphan = db.execute("SELECT 1 FROM columns c LEFT JOIN catalog t USING(table_id) WHERE t.table_id IS NULL LIMIT 1").fetchone()
            check("lookup.orphan_column_found", orphan is not None, False)
            mismatch = db.execute("""SELECT 1 FROM catalog t LEFT JOIN
                (SELECT table_id, count(*) AS n FROM columns GROUP BY table_id) c USING(table_id)
                WHERE coalesce(c.n, 0) != t.column_count LIMIT 1""").fetchone()
            check("lookup.table_column_count_mismatch", mismatch is not None, False)
        indexes = load(snapshot / "indexes.json")
        check("indexes.generation", indexes["generation"], generation)
        check("indexes.snapshot", indexes["manifest_sha256"], digest)
        for role, key in (("catalog", "accepted_tables"), ("exact", "nonempty_columns")):
            entry = indexes["indexes"][role]
            check(f"indexes.{role}.declared_documents", entry["documents"], manifest["totals"][key])
            check(f"indexes.{role}.identity_present", bool(entry.get("index") and entry.get("uuid")), True)
        report["declared_lexical_indexes"] = {
            role: {key: entry[key] for key in ("index", "uuid", "documents")}
            for role, entry in indexes["indexes"].items()
        }

    def semantic_checks():
        public = load(semantic / "embeddings.json")
        identity = public["identity"]
        check("semantic.generation", identity["generation"], generation)
        check("semantic.snapshot", identity["snapshot_sha256"], report["snapshot_sha256"])
        for name in ("profiles", "report"):
            path = semantic / ("profiles.parquet" if name == "profiles" else "report.json")
            check(f"semantic.{name}.sha256", sha256_file(path), identity[f"{name}_sha256"])
        coverage = public["coverage"]
        totals = report["coverage"]["lexical"]
        check("semantic.catalog_tables", coverage["catalog_tables"], totals["accepted_tables"])
        check("semantic.catalog_columns", coverage["catalog_columns"], totals["columns"])
        check("semantic.coverage_partition", sum(coverage[key] for key in
              ("profiled_tables", "pending_tables", "skipped_tables")), totals["accepted_tables"])
        check("semantic.published_tables", public["counts"]["tables"], coverage["profiled_tables"])
        for role in ("tables", "columns"):
            entry = public["indexes"][role]
            check(f"semantic.{role}.identity_present", bool(entry.get("index") and entry.get("uuid")), True)
        report["coverage"]["semantic"] = coverage | {"vectors": public["counts"]}
        report["embedding_identity"] = identity
        report["declared_semantic_indexes"] = public["indexes"]

    def graph_checks():
        with readonly(snapshot / "metadata-kg.sqlite") as db:
            metadata = dict(db.execute("SELECT key, value FROM metadata"))
            check("graph.snapshot", metadata["manifest_sha256"], report["snapshot_sha256"])
            count = db.execute("SELECT count(*) FROM tables").fetchone()[0]
            check("graph.tables", count, report["coverage"]["lexical"]["accepted_tables"])
            report["coverage"]["graph"] = {"tables": count}

    def cluster_checks():
        active = load(clusters / "active.json")
        check("clusters.scope", active["scope"], "full")
        publication_hash = sha256_file(semantic / "embeddings.json")
        for view in ("kg", "embedding"):
            identity = active["views"][view]
            build = identity["build"]
            if re.fullmatch(r"[a-f0-9]{64}", build) is None:
                raise ValueError("Invalid cluster build")
            check(f"clusters.{view}.generation", identity["generation"], generation)
            check(f"clusters.{view}.snapshot", identity["snapshot_sha256"], report["snapshot_sha256"])
            candidate = load(clusters / "full" / f"{view}-{build}.json")
            check(f"clusters.{view}.selection_identity", candidate, identity)
            if view == "embedding":
                check("clusters.embedding.publication", identity["embeddings_sha256"], publication_hash)
            source = snapshot / "metadata-kg.sqlite" if view == "kg" else semantic / "embeddings.json"
            stat = source.stat()
            check(f"clusters.{view}.source_stamp", [stat.st_size, stat.st_mtime_ns], identity["source_stamp"])
            with readonly(clusters / "full" / f"{view}-{build}.sqlite") as db:
                counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                          for table in ("clusters", "members", "tables")}
                coverage = read_coverage(db)
                check(f"clusters.{view}.members", counts["members"], coverage["assigned"])
                check(f"clusters.{view}.groups", counts["clusters"], coverage["total"])
                check(f"clusters.{view}.catalog_partition", coverage["considered"] + coverage["missing_vectors"],
                      report["coverage"]["lexical"]["accepted_tables"])
                if view == "embedding":
                    # The KG map intentionally stores only member payloads; its
                    # preview tables/columns are empty in full builds.
                    check("clusters.embedding.member_table_counts", counts["members"], counts["tables"])
                    check("clusters.embedding.vector_tables", counts["tables"], report["coverage"]["semantic"]["vectors"]["tables"])
                report["coverage"][f"clusters_{view}"] = counts | {"declared_coverage": coverage}
        hierarchy = active["hierarchy"]
        build = hierarchy["build"]
        if re.fullmatch(r"[a-f0-9]{64}", build) is None:
            raise ValueError("Invalid hierarchy build")
        check("hierarchy.parent", hierarchy["parent_build"], active["views"]["embedding"]["build"])
        check("hierarchy.snapshot", hierarchy["snapshot_sha256"], report["snapshot_sha256"])
        check("hierarchy.publication", hierarchy["embeddings_sha256"], publication_hash)
        with readonly(clusters / "full" / f"hierarchy-{build}.sqlite") as db:
            report["coverage"]["hierarchy"] = {
                table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("parents", "children", "members")
            }
        report["cluster_builds"] = {view: entry["build"] for view, entry in active["views"].items()}
        report["hierarchy_build"] = build

    for name, action in (("lexical", lexical_checks), ("semantic", semantic_checks),
                         ("graph", graph_checks), ("clusters", cluster_checks)):
        inspect(name, action)
    report["failed_checks"] = sum(check["status"] == "failed" for check in report["checks"])
    report["status"] = "failed" if report["failed_checks"] else "metadata_checks_passed"
    report["m1_complete"] = False
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("config/evaluation.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = load(args.config)
    report = collect(args.root, config["generation"])
    report["config_sha256"] = sha256_file(args.config)
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=args.root, capture_output=True, text=True, check=True)
    report["code_commit"] = revision.stdout.strip()
    # Never overwrite an earlier checkpoint, even if an input is incompatible.
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({key: report[key] for key in ("stage", "status", "failed_checks", "m1_complete")}))
    return int(bool(report["failed_checks"]))


if __name__ == "__main__":
    raise SystemExit(main())
