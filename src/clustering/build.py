"""Build reproducible cluster maps from a lexical generation and its local artifacts."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from heapq import nsmallest
from importlib.metadata import version
from math import cos, pi, sin, sqrt
from pathlib import Path
from random import Random
import sqlite3
import sys
import time

import numpy as np
import psutil
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from threadpoolctl import threadpool_limits

from src.clustering import algorithms as algo
from src.clustering.artifact import MAP_LIMIT, VIEWS, directory, publish
from src.data.pipeline import sha256_file
from src.lexical.generation import generation_path, read_manifest, write_json
from src.lexical.indexes import parquet_rows, sqlite_lookup
from src.lexical.metadata_graph import FILE as GRAPH_FILE, identity as graph_identity, open_graph
from src.semantic.embedding_batches import fragments, load_json, single_writer
from src.semantic.embedding_inputs import VECTOR
from src.semantic.vector_index import directory as semantic_directory, load_publication


SAMPLE_SIZE = 4096
POINT_LIMIT = 36


def sample_key(oid):
    return sha256(f"{algo.SEED}:{oid}".encode()).digest(), oid


def sampled_queries(db, ids, query):
    for start in range(0, len(ids), 450):
        batch = ids[start:start + 450]
        marks = ",".join("?" for _ in batch)
        yield from db.execute(query.format(marks=marks), batch)


def graph_inputs(path, manifest, seeds):
    with open_graph(path, graph_identity(path, manifest)) as db:
        neighbors = set()
        for seed in seeds:
            found = db.execute("""
                SELECT (SELECT table_id FROM tables t WHERE t.article = a.article AND t.table_id <> ?
                        ORDER BY table_id LIMIT 1) AS neighbor
                FROM (SELECT DISTINCT article FROM links WHERE table_id = ? AND article IS NOT NULL) l
                JOIN articles a USING (article) WHERE a.degree > 0
                ORDER BY a.article LIMIT 3
                """, (seed, seed))
            neighbors.update(row[0] for row in found if row[0])
        ids = sorted(set(seeds) | neighbors)
        articles = dict(sampled_queries(db, ids, "SELECT table_id, article FROM tables WHERE table_id IN ({marks})"))
        links = sampled_queries(db, ids, """
            SELECT DISTINCT l.table_id, l.article FROM links l JOIN articles a USING(article)
            WHERE l.table_id IN ({marks}) AND l.article IS NOT NULL AND a.degree > 0
            ORDER BY l.table_id, l.article""")
        relations = [(oid, ("article", article), "source", algo.weight("source"))
                     for oid, article in sorted(articles.items()) if article]
        relations.extend((oid, ("article", article), "link", algo.weight("link"))
                         for oid, article in links if article != articles.get(oid))
        headers = sampled_queries(db, ids, """
            SELECT DISTINCT h.table_id, h.header, names.degree FROM table_headers h
            JOIN headers names USING(header) WHERE h.table_id IN ({marks}) AND names.degree > 1
            ORDER BY h.table_id, h.header""")
        relations.extend((oid, ("header", header), "header", algo.weight("header", degree))
                         for oid, header, degree in headers)
    if set(articles) != set(ids):
        raise ValueError("Il grafo non contiene tutte le tabelle attese nello snapshot.")
    titles = {oid: article.replace("_", " ") if article else oid for oid, article in articles.items()}
    return ids, titles, relations


def archive_batches(work, publication, counts):
    plan = load_json(work / "plan" / "manifest.json")
    if any(plan[key] != publication[key] for key in ("run", "identity", "counts")):
        raise ValueError("L’archivio locale appartiene a un’altra pubblicazione semantica.")
    fields = ["role", "table_id", "column_id", "title", "headers", "description", "label", "vector"]
    with closing(sqlite_lookup(work / "checkpoint.sqlite")) as db:
        for filename, count in fragments(work, db, plan):
            with pq.ParquetFile(filename) as file:
                metadata = file.schema_arrow.metadata or {}
                if (file.metadata.num_rows != count or not file.schema_arrow.equals(VECTOR, check_metadata=False)
                        or metadata.get(b"run", b"").decode() != plan["run"]
                        or metadata.get(b"model", b"").decode() != publication["identity"]["model"]
                        or metadata.get(b"representation", b"").decode() != publication["identity"]["representation"]):
                    raise ValueError(f"Frammento semantico incompatibile: {filename.name}")
                yield from file.iter_batches(batch_size=2048, columns=fields)
            counts["records"] += count
            counts["fragments"] += 1
    if counts["records"] != sum(publication["counts"].values()):
        raise ValueError("I frammenti non coprono i record attesi nella pubblicazione.")


def archive_sample(work, publication, seeds):
    selected = pa.array(seeds, type=pa.string())
    tables, columns = {}, defaultdict(dict)
    counts = Counter()
    for batch in archive_batches(work, publication, counts):
        match = pc.is_in(batch.column("table_id"), value_set=selected)
        for row in batch.filter(match).to_pylist():
            oid = row.pop("table_id")
            role = row.pop("role")
            if role == "tables" and oid not in tables:
                tables[oid] = row
            elif role == "columns" and row["column_id"] and row["column_id"] not in columns[oid]:
                columns[oid][row["column_id"]] = row
            else:
                raise ValueError(f"Record semantico duplicato o incompatibile: {oid}.")
    if not set(columns) <= tables.keys():
        raise ValueError("I frammenti non coprono i record attesi nella pubblicazione.")
    if not tables:
        raise ValueError("Il campione non contiene tabelle con embedding.")
    return tables, columns, dict(counts)


def column_rows(path, ids, embeddings):
    with closing(sqlite_lookup(path / "lookup.sqlite")) as db:
        rows = defaultdict(list)
        for row in sampled_queries(db, sorted(ids), """
            SELECT table_id, column_id, column_index, header FROM columns
            WHERE table_id IN ({marks}) ORDER BY table_id, column_index"""):
            rows[row["table_id"]].append(row)
    for oid in ids:
        vectors = embeddings.get(oid, {})
        existing = rows[oid]
        yield oid, project_columns(oid, existing, vectors)


def project_columns(oid, existing, vectors):
    with_vectors = [row["column_id"] for row in existing if row["column_id"] in vectors]
    if set(with_vectors) != vectors.keys():
        raise ValueError(f"Colonne semantiche fuori catalogo: {oid}.")
    coordinates = dict(zip(with_vectors, algo.positions(algo.unit(
        [vectors[column]["vector"] for column in with_vectors])) if with_vectors else [], strict=True))
    return [{"id": row["column_id"], "index": row["column_index"],
             "title": short(row["header"] or vectors.get(row["column_id"], {}).get("label")
                            or f"Colonna {row['column_index'] + 1}"),
             "position": coordinates.get(row["column_id"])} for row in existing]


def short(text, limit=120):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def map_positions(groups, bridges):
    import igraph as ig

    n = len(groups)
    if n < 2:
        return [(0., 0.)] * n
    index = {group: position for position, group in enumerate(groups)}
    edges = [(index[left], index[right], sqrt(count)) for (left, right), count in sorted(bridges.items())
             if left in index and right in index]
    circle = [(cos(2 * pi * i / n), sin(2 * pi * i / n)) for i in range(n)]
    if not edges:
        return algo.scaled(circle)
    graph = ig.Graph(n=n, edges=[(left, right) for left, right, _ in edges])
    ig.set_random_number_generator(Random(algo.SEED))
    try:
        layout = graph.layout_fruchterman_reingold(
            seed=circle, weights=[count for _, _, count in edges], grid="nogrid")
    finally:
        ig.set_random_number_generator(None)
    return algo.scaled(layout.coords)


def spiral(count):
    return [(round(sqrt(i / count) * cos(i * 2.4), 6), round(sqrt(i / count) * sin(i * 2.4), 6))
            for i in range(count)]


def describe(view, membership, strengths, labels, terms, *, evidence=None, bridges=None, vectors=None, coords=None):
    groups = defaultdict(list)
    for oid, group in membership.items():
        groups[group].append(oid)
    ordered = sorted(groups, key=lambda group: (-len(groups[group]), min(groups[group])))
    shown = ordered[:MAP_LIMIT]
    overview = dict(zip(shown, map_positions(shown, bridges or {}), strict=True)) if coords is None else {}
    terms_by_group = algo.keywords(groups, terms)
    ids = {group: f"{view}-{sha256(min(groups[group]).encode()).hexdigest()[:16]}" for group in ordered}
    records = []
    for group in ordered:
        members = sorted(groups[group], key=lambda oid: (-strengths.get(oid, 0), oid))
        words = [short(term) for term in terms_by_group[group]]
        title = short(" · ".join(words[:2]), 62) if words else short(labels[members[0]], 62)
        count = len(members)
        samples = members[:POINT_LIMIT]
        points = algo.positions([vectors[oid] for oid in samples]) if vectors is not None else spiral(len(samples))
        summary = {"id": ids[group], "title": title, "count": count,
                   "position": (coords[group] if coords is not None else overview.get(group)) if group in shown else None}
        description = ("Comunità di tabelle collegate da metadati osservati." if view == "kg"
                       else "Tabelle vicine nello spazio degli embedding del motore semantico.")
        if words:
            description += f" Temi ricorrenti: {', '.join(words[:4])}."
        rows = [{"id": oid, "title": labels[oid]} for oid in members]
        detail = summary | {"description": description, "terms": words,
                            "relations": dict((evidence or {}).get(group, {})),
                            "points": [row | {"position": position}
                                       for row, position in zip(rows[:POINT_LIMIT], points, strict=True)]}
        records.append((summary, detail, rows))
    available = set(shown)
    edges = [{"from": ids[left], "to": ids[right], "count": count}
             for (left, right), count in sorted((bridges or {}).items(), key=lambda item: (-item[1], item[0]))
             if left in available and right in available][:MAP_LIMIT * 3]
    return ids, records, edges


def build_view(path, manifest, seeds, view, work=None):
    started = time.perf_counter()
    snapshot_hash = sha256_file(path / "manifest.json")
    identity = {"generation": manifest["generation"], "snapshot_sha256": snapshot_hash, "view": view}
    tables = []
    diagnostics = {}
    if view == "kg":
        source = path / GRAPH_FILE
        stamp = source.stat()
        identity["graph_sha256"] = sha256_file(source)
        ids, titles, relations = graph_inputs(path, manifest, seeds)
        membership, strengths, evidence, edges, metadata = algo.communities(ids, relations)
        terms = {oid: algo.words(titles[oid]) | metadata.get(oid, set()) for oid in ids}
        _, records, edges = describe(view, membership, strengths, {oid: short(title) for oid, title in titles.items()},
                                     terms, evidence=evidence, bridges=edges)
        diagnostics["observed_relations"] = dict(Counter(kind for _, _, kind, _ in relations))
    else:
        public = semantic_directory(path.parent, path.name)
        source = public / "embeddings.json"
        stamp = source.stat()
        identity["embeddings_sha256"] = sha256_file(source)
        publication = load_publication(public, path.name, snapshot_hash)
        data, embedded_columns, diagnostics = archive_sample(work or public / "embeddings", publication, seeds)
        ids = sorted(data)
        matrix = algo.unit([data[oid]["vector"] for oid in ids])
        labels, similarities, coords, scores = algo.semantic_partition(matrix)
        membership = dict(zip(ids, labels, strict=True))
        titles = {oid: short(data[oid]["title"] or oid) for oid in ids}
        terms = {oid: algo.words(" ".join((titles[oid], data[oid]["description"] or "")))
                 | {term for header in data[oid]["headers"] or [] if header for term in algo.phrases(header)}
                 for oid in ids}
        groups, records, edges = describe(view, membership, dict(zip(ids, similarities, strict=True)), titles, terms,
                                          vectors=dict(zip(ids, matrix, strict=True)), coords=coords)
        tables = [(oid, groups[membership[oid]], titles[oid], rows) for oid, rows in
                  column_rows(path, ids, embedded_columns)]
        diagnostics.update(silhouette=scores, columns=sum(len(rows) for _, _, _, rows in tables),
                           columns_with_vectors=sum(len(rows) for rows in embedded_columns.values()))
    overview = {"scope": "sample", "seed": algo.SEED, "seeds": len(seeds), "considered": len(ids),
                "assigned": len(membership), "isolated": len(ids) - len(membership),
                "missing_vectors": len(seeds) - len(ids) if view == "embedding" else 0,
                "total": len(records), "map": [record[0] for record in records[:MAP_LIMIT]], "edges": edges}
    with publish(path, identity, overview, records, tables) as build:
        current = source.stat()
        if ((stamp.st_size, stamp.st_mtime_ns) != (current.st_size, current.st_mtime_ns)
                or sha256_file(path / "manifest.json") != snapshot_hash):
            raise ValueError("La sorgente è cambiata durante la build.")
    memory = psutil.Process().memory_info()
    report = identity | diagnostics | {"build": build, "seed": algo.SEED, "sample_order": seeds,
        "sample_ids": ids, "counts": {key: value for key, value in overview.items() if isinstance(value, int)},
        "cluster_sizes": [record[0]["count"] for record in records],
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "peak_rss_bytes": getattr(memory, "peak_wset", None),
        "versions": {package: version(package) for package in ("igraph", "scikit-learn", "numpy")}}
    write_json(directory(path) / f"report-{view}.json", report)
    return {key: report[key] for key in ("build", "counts", "elapsed_seconds", "peak_rss_bytes")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--root", type=Path, default=Path("data/processed/lexical"))
    parser.add_argument("--view", choices=(*VIEWS, "all"), default="all")
    parser.add_argument("--embedding-work-dir", type=Path)
    parser.add_argument("--sample-size", type=int, default=SAMPLE_SIZE)
    args = parser.parse_args()
    if not 1 <= args.sample_size <= SAMPLE_SIZE:
        parser.error(f"--sample-size deve essere compreso tra 1 e {SAMPLE_SIZE}.")
    try:
        path = generation_path(args.root, args.generation)
        manifest = read_manifest(path)
        seeds = nsmallest(args.sample_size, (row["table_id"] for row in parquet_rows(
            path / "catalog.parquet", ["table_id"])), key=sample_key)
        if not seeds:
            raise ValueError("Il catalogo non contiene tabelle.")
        location = directory(path)
        location.mkdir(parents=True, exist_ok=True)
        failed = False
        with single_writer(location / ".writer.lock"), threadpool_limits(limits=4):
            for view in VIEWS if args.view == "all" else (args.view,):
                print(f"Build Cluster · {view} · {len(seeds)} tabelle iniziali", flush=True)
                try:
                    result = build_view(path, manifest, seeds, view, work=args.embedding_work_dir)
                    print(result, flush=True)
                except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
                    print(f"Build Cluster interrotta per {view}. {error}", file=sys.stderr)
                    failed = True
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        print(f"Build Cluster interrotta. {error}", file=sys.stderr)
        return 1
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
