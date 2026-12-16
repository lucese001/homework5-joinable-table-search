"""Verify and switch both Cluster views for one snapshot."""

import argparse
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import sys

from src.clustering.artifact import VERSION, directory, read_coverage
from src.clustering.full import stamp
from src.data.pipeline import sha256_file
from src.lexical.generation import generation_path, read_manifest, write_json
from src.lexical.metadata_graph import FILE
from src.semantic.embedding_batches import load_json, single_writer
from src.semantic.vector_index import directory as semantic_directory, load_publication


def verify(path, catalog_count, snapshot_hash, view, build):
    if re.fullmatch(r"[a-f0-9]{64}", build) is None:
        raise ValueError(f"ID build {view} non valido.")
    location = directory(path) / "full"
    candidate = location / f"{view}-{build}"
    identity = load_json(candidate.with_suffix(".json"))
    report = load_json(location / f"report-{view}-{build}.json")
    expected = {"build": build, "generation": path.name, "view": view,
                "scope": "full", "snapshot_sha256": snapshot_hash}
    if (identity["version"] != VERSION or any(identity[key] != value or report[key] != value
                                               for key, value in expected.items())):
        raise ValueError(f"Build {view} incompatibile con lo snapshot.")
    database = candidate.with_suffix(".sqlite")
    if sha256_file(database) != build:
        raise ValueError(f"Il database {view} non corrisponde al digest della build.")
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if (db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
                or db.execute("PRAGMA foreign_key_check").fetchone() is not None):
            raise ValueError(f"Database {view} non integro.")
        coverage = read_coverage(db)
        if (coverage["scope"] != "full" or coverage["seeds"] != catalog_count
                or coverage["considered"] + coverage["missing_vectors"] != catalog_count
                or db.execute("SELECT COUNT(*) FROM members").fetchone()[0] != coverage["assigned"]
                or db.execute("SELECT COUNT(*) FROM clusters").fetchone()[0] != coverage["total"]):
            raise ValueError(f"Copertura full {view} incompatibile.")
        if view == "embedding":
            if (db.execute("SELECT COUNT(*) FROM tables").fetchone()[0] != coverage["assigned"]
                    or db.execute("SELECT COUNT(*) FROM columns").fetchone()[0] != report["columns"]):
                raise ValueError("Le anteprime semantiche non coprono i record attesi.")
    if view == "kg":
        source = path / FILE
        expected_hash = identity["graph_sha256"]
        if coverage["missing_vectors"]:
            raise ValueError("Il KG deve coprire l'intero catalogo.")
    else:
        public = semantic_directory(path.parent, path.name)
        publication = load_publication(public, path.name, snapshot_hash)
        source = public / "embeddings.json"
        expected_hash = identity["embeddings_sha256"]
        if (coverage["assigned"] != publication["counts"]["tables"]
                or report["columns_with_vectors"] != publication["counts"]["columns"]):
            raise ValueError("La build semantica non copre la pubblicazione.")
        if "coverage" in publication:
            published = publication["coverage"]
            missing = ("pending_tables", "skipped_tables")
            if (published["catalog_tables"] != catalog_count
                    or any(coverage[key] != published[key] for key in missing)
                    or sum(coverage[key] for key in missing) != coverage["missing_vectors"]):
                raise ValueError("I conteggi delle tabelle senza embedding non corrispondono alla pubblicazione.")
    if (stamp(source) != identity["source_stamp"] or sha256_file(source) != expected_hash
            or stamp(source) != identity["source_stamp"]):
        raise ValueError(f"La sorgente {view} non corrisponde alla build.")
    return identity, source


def activate(path, *, kg=None, embedding=None):
    location = directory(path)
    if bool(kg) != bool(embedding):
        raise ValueError("Specificare entrambe le build full.")
    with single_writer(location / ".activation.lock"):
        if not kg:
            write_json(location / "active.json", {"scope": "sample"})
            return
        snapshot_hash = sha256_file(path / "manifest.json")
        catalog_count = read_manifest(path)["totals"]["accepted_tables"]
        builds = {view: verify(path, catalog_count, snapshot_hash, view, build)
                  for view, build in (("kg", kg), ("embedding", embedding))}
        if (sha256_file(path / "manifest.json") != snapshot_hash
                or any(stamp(source) != identity["source_stamp"] for identity, source in builds.values())):
            raise ValueError("Le sorgenti sono cambiate durante la verifica.")
        write_json(location / "active.json", {"scope": "full",
                   "views": {view: identity for view, (identity, _) in builds.items()}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--root", type=Path, default=Path("data/processed/lexical"))
    parser.add_argument("--kg-build")
    parser.add_argument("--embedding-build")
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    if (args.sample and (args.kg_build or args.embedding_build)
            or not args.sample and not (args.kg_build and args.embedding_build)):
        parser.error("Specificare --sample oppure entrambe le build full.")
    try:
        activate(generation_path(args.root, args.generation), kg=args.kg_build, embedding=args.embedding_build)
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error) as error:
        print(f"Attivazione Cluster interrotta. {error}", file=sys.stderr)
        return 1
    print(f"Cluster attivo - {'sample' if args.sample else 'full'} - {args.generation}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
