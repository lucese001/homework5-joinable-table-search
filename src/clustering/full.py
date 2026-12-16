"""Build offline full cluster candidates from one lexical snapshot."""

import argparse
from array import array
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
from heapq import nsmallest
from itertools import groupby
from pathlib import Path
from random import Random
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import igraph as ig
import numpy as np
import psutil
import pyarrow as pa
from threadpoolctl import threadpool_limits

from src.clustering import algorithms as algo
from src.clustering.artifact import MAP_LIMIT, VIEWS, directory, publish
from src.clustering.build import archive_batches, describe, project_columns, sample_key, short
from src.data.pipeline import sha256_file
from src.lexical.generation import generation_path, read_manifest, write_json
from src.lexical.indexes import parquet_rows, sqlite_lookup
from src.lexical.metadata_graph import FILE, identity as graph_identity, open_graph
from src.semantic.embedding_batches import single_writer
from src.semantic.vector_index import directory as semantic_directory, load_publication


class Timings:
    def __init__(self):
        self.started = self.last = perf_counter()
        self.phases = {}

    def done(self, phase):
        now = perf_counter()
        self.phases[phase] = round(now - self.last, 2)
        self.last = now
        print(f"{phase} - {self.phases[phase]:.2f} s", flush=True)


def catalog_ids(path, manifest, limit):
    rows = (row["table_id"] for row in parquet_rows(path / "catalog.parquet", ["table_id"]))
    ids = sorted(nsmallest(limit, rows, key=sample_key) if limit else rows)
    if not ids or len(ids) != len(set(ids)) or (limit is None and len(ids) != manifest["totals"]["accepted_tables"]):
        raise ValueError("ID del catalogo Cluster incompatibili con il manifest.")
    return ids


def kg_edges(path, manifest, ids):
    tables = {oid: index for index, oid in enumerate(ids)}
    anchors = {}
    left, right, weights = array("I"), array("I"), array("d")
    kinds = bytearray()
    queries = (
        """SELECT t.table_id, t.article, 1 FROM selected s
           CROSS JOIN tables t ON t.table_id = s.id WHERE t.article IS NOT NULL ORDER BY s.id""",
        """SELECT DISTINCT t.table_id, l.article, 1 FROM selected s
           CROSS JOIN tables t ON t.table_id = s.id CROSS JOIN links l ON l.table_id = t.table_id
           JOIN articles a ON a.article = l.article
           WHERE l.article IS NOT NULL AND a.degree > 0 AND l.article IS NOT t.article
           ORDER BY t.table_id, l.article""",
        """SELECT DISTINCT h.table_id, h.header, n.degree FROM selected s
           CROSS JOIN table_headers h ON h.table_id = s.id JOIN headers n ON n.header = h.header
           WHERE n.degree > 1 ORDER BY h.table_id, h.header""",
    )
    with open_graph(path, graph_identity(path, manifest)) as db:
        db.execute("CREATE TEMP TABLE selected (id TEXT PRIMARY KEY) WITHOUT ROWID")
        db.executemany("INSERT INTO selected VALUES (?)", ((oid,) for oid in ids))
        titles = dict(db.execute("""SELECT t.table_id, t.article FROM selected s
                                    CROSS JOIN tables t ON t.table_id = s.id"""))
        if titles.keys() != tables.keys():
            raise ValueError("Il grafo non contiene tutte le tabelle attese nello snapshot.")
        observed = {}
        for kind_id, kind in enumerate(("source", "link", "header")):
            start = len(left)
            for oid, anchor, degree in db.execute(queries[kind_id]):
                key = (kind == "header", anchor)
                left.append(tables[oid])
                right.append(anchors.setdefault(key, len(anchors)))
                weights.append(algo.weight(kind, degree))
                kinds.append(kind_id)
            observed[kind] = len(left) - start
            print(f"Relazioni {kind} - {observed[kind]:,}", flush=True)
    return (titles, list(anchors), np.asarray(left), np.asarray(right),
            np.asarray(weights), np.frombuffer(kinds, dtype=np.uint8), observed)


def kg_partition(ids, anchors, left, right, weights, kinds):
    keep = np.bincount(right, minlength=len(anchors))[right] > 1
    left, right, weights, kinds = left[keep], right[keep], weights[keep], kinds[keep]
    if not len(left):
        return {}, Counter(), {}, Counter(), {}
    active_tables, left = np.unique(left, return_inverse=True)
    active_anchors, right = np.unique(right, return_inverse=True)
    right += len(active_tables)
    graph = ig.Graph(n=len(active_tables) + len(active_anchors), edges=np.column_stack((left, right)))
    ig.set_random_number_generator(Random(algo.SEED))
    try:
        labels = graph.community_leiden(objective_function="modularity", weights=weights,
                                        resolution=1., n_iterations=4).membership
    finally:
        ig.set_random_number_generator(None)
    table_ids = [ids[index] for index in active_tables]
    membership = dict(zip(table_ids, labels[:len(table_ids)], strict=True))
    valid = set(membership.values())
    strengths, bridges = Counter(), Counter()
    evidence, terms = defaultdict(Counter), defaultdict(set)
    phrases = lru_cache(maxsize=16384)(algo.phrases)
    names = ("source", "link", "header")
    for table, anchor, weight, kind in zip(left, right, weights, kinds, strict=True):
        group, peer = labels[table], labels[anchor]
        evidence[group][names[kind]] += 1
        if group == peer:
            oid = table_ids[table]
            strengths[oid] += weight
            terms[oid].update(phrases(anchors[active_anchors[anchor - len(table_ids)]][1]))
        elif peer in valid:
            bridges[tuple(sorted((group, peer)))] += 1
    return membership, strengths, evidence, bridges, terms


def stage_vectors(db, work, publication, ids, pilot):
    # Keep a 256-float vector and its keys on the same SQLite page.
    db.execute("PRAGMA page_size = 8192")
    db.execute("""CREATE TABLE vectors (table_id TEXT, column_id TEXT, label TEXT, vector BLOB,
                  PRIMARY KEY (table_id, column_id)) WITHOUT ROWID""")
    index = {oid: i for i, oid in enumerate(ids)}
    matrix = np.empty((len(ids), publication["identity"]["dimensions"]), dtype=np.float32)
    titles, terms = {}, {}
    counts, roles = Counter(), Counter()
    with db:
        for batch in archive_batches(work, publication, counts):
            if pilot:
                mask = pa.array([oid in index for oid in batch.column("table_id").to_pylist()], type=pa.bool_())
                batch = batch.filter(mask)
            if not batch.num_rows:
                continue
            vectors = batch.column("vector").flatten().to_numpy().reshape(batch.num_rows, -1)
            vectors = algo.unit(vectors)
            columns = []
            for row, vector in zip(batch.drop_columns(["vector"]).to_pylist(), vectors, strict=True):
                oid, role, column = row["table_id"], row["role"], row["column_id"]
                if oid not in index:
                    raise ValueError("L'archivio contiene tabelle fuori catalogo.")
                if role == "tables" and column is None and oid not in titles:
                    matrix[index[oid]] = vector
                    titles[oid] = short(row["title"] or oid)
                    terms[oid] = algo.words(f'{titles[oid]} {row["description"] or ""}')
                    for header in row["headers"] or ():
                        if header:
                            terms[oid].update(algo.phrases(header))
                elif role == "columns" and column:
                    columns.append((oid, column, row["label"], vector.tobytes()))
                else:
                    raise ValueError(f"Record semantico duplicato o incompatibile: {oid}.")
                roles[role] += 1
            db.executemany("INSERT INTO vectors VALUES (?, ?, ?, ?)", columns)
            processed = sum(roles.values())
            if processed // 250_000 > (processed - batch.num_rows) // 250_000:
                print(f"Record embedding selezionati - {processed:,}", flush=True)
    if not pilot and dict(roles) != publication["counts"]:
        raise ValueError("Conteggi semantici diversi dalla pubblicazione.")
    embedded = sorted(titles)
    if not embedded:
        raise ValueError("La selezione non contiene embedding di tabelle.")
    return embedded, matrix[[index[oid] for oid in embedded]], titles, terms, counts, roles


def staged_columns(db, path, embedded, groups, membership, titles, diagnostics):
    db.execute("ATTACH DATABASE ? AS catalog", ((path / "lookup.sqlite").resolve().as_uri() + "?mode=ro&immutable=1",))
    db.execute("CREATE TEMP TABLE embedded (id TEXT PRIMARY KEY) WITHOUT ROWID")
    db.executemany("INSERT INTO embedded VALUES (?)", ((oid,) for oid in embedded))
    if db.execute("""SELECT 1 FROM vectors v
                     LEFT JOIN embedded e ON e.id = v.table_id
                     LEFT JOIN catalog.columns c ON c.column_id = v.column_id AND c.table_id = v.table_id
                     WHERE e.id IS NULL OR c.column_id IS NULL LIMIT 1""").fetchone():
        raise ValueError("Colonne semantiche fuori catalogo o prive di embedding della tabella.")
    rows = db.execute("""SELECT c.table_id, c.column_id, c.column_index, c.header, v.label, v.vector
                         FROM embedded e CROSS JOIN catalog.columns c ON c.table_id = e.id
                         LEFT JOIN vectors v ON v.table_id = c.table_id AND v.column_id = c.column_id
                         ORDER BY e.id, c.column_index""")
    index = 0
    for index, (oid, grouped) in enumerate(groupby(rows, key=lambda row: row["table_id"]), start=1):
        existing, vectors = [], {}
        for row in grouped:
            existing.append(row)
            if row["vector"] is not None:
                vectors[row["column_id"]] = {"vector": np.frombuffer(row["vector"], dtype=np.float32),
                                             "label": row["label"]}
        diagnostics["columns"] += len(existing)
        yield oid, groups[membership[oid]], titles[oid], project_columns(oid, existing, vectors)
        if index % 50_000 == 0:
            print(f"Anteprime - {index:,}/{len(embedded):,}", flush=True)
    if index != len(embedded):
        raise ValueError("Il catalogo non contiene le colonne di tutte le tabelle con embedding.")


def stamp(path):
    info = path.stat()
    return [info.st_size, info.st_mtime_ns]


def build_full(path, manifest, view, location, *, work=None, pilot=None):
    timer = Timings()
    snapshot_hash = sha256_file(path / "manifest.json")
    inputs = ["catalog.parquet"] if view == "kg" else ["catalog.parquet", "lookup.sqlite"]
    input_stamps = {name: stamp(path / name) for name in inputs}
    for name in inputs:
        if sha256_file(path / name) != manifest["artifacts"][name]["sha256"]:
            raise ValueError(f"{name} non corrisponde al manifest.")
    ids = catalog_ids(path, manifest, pilot)
    timer.done("Catalogo")
    public = semantic_directory(path.parent, path.name)
    source = path / FILE if view == "kg" else public / "embeddings.json"
    identity = {"generation": path.name, "snapshot_sha256": snapshot_hash, "view": view,
                "source_stamp": stamp(source), "scope": "pilot" if pilot else "full"}
    identity["graph_sha256" if view == "kg" else "embeddings_sha256"] = sha256_file(source)
    timer.done("Identità sorgente")
    diagnostics = {}
    with TemporaryDirectory(prefix=f".{view}-", dir=location) as temporary, closing(
            sqlite3.connect(Path(temporary) / "vectors.sqlite", uri=True)) as db:
        db.row_factory = sqlite3.Row
        tables = ()
        considered = len(ids)
        missing = 0
        coverage = {}
        if view == "kg":
            titles, anchors, left, right, weights, kinds, observed = kg_edges(path, manifest, ids)
            diagnostics["observed_relations"] = observed
            timer.done("Estrazione relazioni")
            membership, strengths, evidence, bridges, metadata = kg_partition(
                ids, anchors, left, right, weights, kinds)
            del anchors, left, right, weights, kinds
            timer.done("Leiden")
            titles = {oid: short((titles[oid] or oid).replace("_", " ")) for oid in membership}
            terms = {oid: algo.words(title) | metadata.pop(oid, set()) for oid, title in titles.items()}
            _, records, edges = describe(view, membership, strengths, titles, terms,
                                         evidence=evidence, bridges=bridges)
        else:
            publication = load_publication(public, path.name, snapshot_hash)
            embedded, matrix, titles, terms, counts, roles = stage_vectors(
                db, work or public / "embeddings", publication, ids, pilot)
            considered = len(embedded)
            missing = len(ids) - considered
            if pilot is None and "coverage" in publication:
                semantic = publication["coverage"]
                coverage = {key: semantic[key] for key in ("pending_tables", "skipped_tables")}
                if semantic["catalog_tables"] != len(ids) or sum(coverage.values()) != missing:
                    raise ValueError("Copertura semantica incompatibile con il catalogo.")
            timer.done("Scansione e staging embedding")
            labels, strengths, coords, scores = algo.semantic_partition(matrix)
            timer.done("Clustering embedding")
            membership = dict(zip(embedded, labels, strict=True))
            groups, records, edges = describe(view, membership, dict(zip(embedded, strengths, strict=True)),
                                              titles, terms, vectors=dict(zip(embedded, matrix, strict=True)),
                                              coords=coords)
            diagnostics.update(counts, silhouette=scores, columns=0, columns_with_vectors=roles["columns"])
            tables = staged_columns(db, path, embedded, groups, membership, titles, diagnostics)
        timer.done("Riepiloghi")
        overview = {"scope": "sample" if pilot else "full", "seed": algo.SEED,
                    "seeds": len(ids), "considered": considered, "assigned": len(membership),
                    "isolated": considered - len(membership), "missing_vectors": missing,
                    "total": len(records), "map": [record[0] for record in records[:MAP_LIMIT]],
                    "edges": edges} | coverage
        with publish(path, identity, overview, records, tables, staged=location) as build:
            if (stamp(source) != identity["source_stamp"] or sha256_file(path / "manifest.json") != snapshot_hash
                    or any(stamp(path / name) != expected for name, expected in input_stamps.items())):
                raise ValueError("La sorgente è cambiata durante la build.")
        timer.done("Anteprime e pubblicazione candidata")
    memory = psutil.Process().memory_info()
    report = identity | diagnostics | {"build": build, "counts": {
        key: value for key, value in overview.items() if type(value) is int}, "phases_seconds": timer.phases,
        "elapsed_seconds": round(perf_counter() - timer.started, 2),
        "peak_rss_bytes": getattr(memory, "peak_wset", None)}
    write_json(location / f"report-{view}-{build}.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--root", type=Path, default=Path("data/processed/lexical"))
    parser.add_argument("--view", required=True, choices=VIEWS)
    parser.add_argument("--embedding-work-dir", type=Path)
    parser.add_argument("--pilot-size", type=int)
    args = parser.parse_args()
    if args.pilot_size is not None and args.pilot_size < 1:
        parser.error("--pilot-size deve essere positivo.")
    try:
        path = generation_path(args.root, args.generation)
        manifest = read_manifest(path)
        location = directory(path) / (f"pilot-{args.pilot_size}" if args.pilot_size else "full")
        location.mkdir(parents=True, exist_ok=True)
        with single_writer(location / f".{args.view}.lock"), threadpool_limits(limits=4):
            report = build_full(path, manifest, args.view, location,
                                work=args.embedding_work_dir, pilot=args.pilot_size)
        print(f"{args.view} - build {report['build']} - {report['elapsed_seconds']:.2f} s", flush=True)
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error) as error:
        print(f"Build Cluster {args.view} interrotta. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
