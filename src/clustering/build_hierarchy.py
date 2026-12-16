"""Build, verify and activate one level of embedding subclusters."""

import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import pyarrow as pa
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.metrics.pairwise import cosine_distances
from threadpoolctl import threadpool_limits

from src.clustering import algorithms as algo
from src.clustering.artifact import directory, encode, open_map, read_coverage
from src.clustering.build import archive_batches, describe
from src.clustering.hierarchy import SCHEMA, VERSION, selection, validate
from src.data.pipeline import sha256_file
from src.lexical.generation import generation_path, write_json
from src.semantic.embedding_batches import single_writer
from src.semantic.vector_index import directory as semantic_directory, load_publication


def subdivide(matrix):
    n = len(matrix)
    if n < 50 or not (matrix != matrix[0]).any():
        return None, []
    rng = np.random.default_rng(algo.SEED)
    permutation = rng.permutation(n)
    heldout = permutation[:min(1024, n // 5)]
    train = matrix[permutation[len(heldout):]]
    evaluation = matrix[heldout]
    distances = cosine_distances(evaluation)
    minimum_size = max(25, (n + 99) // 100)
    best = None
    results = []
    for k in range(2, min(8, n // minimum_size) + 1):
        centers = []
        for seed in (algo.SEED, algo.SEED + 1):
            estimator = MiniBatchKMeans(n_clusters=k, batch_size=512, n_init=5, random_state=seed)
            estimator.fit(train)
            fitted = estimator.cluster_centers_
            if not (np.linalg.norm(fitted, axis=1) > 0).all():
                break
            centers.append(algo.unit(fitted))
        if len(centers) != 2:
            results.append({"k": k, "accepted": False, "reason": "empty_centroid"})
            continue
        scores = matrix @ centers[0].T
        labels = scores.argmax(axis=1)
        sizes = np.bincount(labels, minlength=k)
        evaluated = labels[heldout]
        alternate_eval = (evaluation @ centers[1].T).argmax(axis=1)
        alternate_sizes = np.bincount((matrix @ centers[1].T).argmax(axis=1), minlength=k)
        silhouette = (float(silhouette_score(distances, evaluated, metric="precomputed"))
                      if len(np.unique(evaluated)) == k else None)
        stability = float(adjusted_rand_score(evaluated, alternate_eval))
        accepted = (silhouette is not None and silhouette >= .08 and stability >= .70
                    and min(sizes.min(), alternate_sizes.min()) >= minimum_size)
        results.append({"k": k, "silhouette": silhouette, "stability": stability, "accepted": bool(accepted),
                        "sizes": sizes.tolist(), "alternate_sizes": alternate_sizes.tolist()})
        if accepted and (best is None or silhouette > best[0]):
            best = (silhouette, labels, scores.max(axis=1), centers[0])
    return best, results


def load_table_vectors(work, publication, parents):
    index = {oid: i for i, oid in enumerate(parents)}
    matrix = np.empty((len(index), publication["identity"]["dimensions"]), dtype=np.float32)
    terms = {}
    seen = set()
    counts = Counter()
    for batch in archive_batches(work, publication, counts):
        mask = pa.array([role == "tables" for role in batch.column("role").to_pylist()], type=pa.bool_())
        batch = batch.filter(mask)
        if not batch.num_rows:
            continue
        values = algo.unit(batch.column("vector").flatten().to_numpy().reshape(batch.num_rows, -1))
        for row, value in zip(batch.drop_columns(["vector"]).to_pylist(), values, strict=True):
            oid = row["table_id"]
            if oid not in index or oid in seen or row["column_id"] is not None:
                raise ValueError(f"Vettore tabella incompatibile con la mappa padre: {oid}.")
            seen.add(oid)
            matrix[index[oid]] = value
            terms[oid] = algo.words(f'{row["title"] or ""} {row["description"] or ""}')
            for header in row["headers"] or ():
                if header:
                    terms[oid].update(algo.phrases(header))
    if len(seen) != publication["counts"]["tables"] or seen != parents.keys():
        raise ValueError("Gli embedding delle tabelle non coincidono con la mappa padre.")
    return matrix, index, terms


def build(path, *, work=None):
    started = perf_counter()
    location = directory(path)
    snapshot_hash = sha256_file(path / "manifest.json")
    public = semantic_directory(path.parent, path.name)
    source = public / "embeddings.json"
    source_hash = sha256_file(source)
    publication = load_publication(public, path.name, snapshot_hash)
    with open_map(path, snapshot_hash, "embedding") as (base, parent_build):
        if read_coverage(base)["scope"] != "full":
            raise ValueError("Attivare una mappa embedding full prima della build.")
        parent_ids = [row[0] for row in base.execute("SELECT id FROM clusters ORDER BY rank")]
        parents = {oid: (parent, title) for oid, parent, title in base.execute(
            "SELECT id, cluster, title FROM tables ORDER BY id")}
    if not parent_ids:
        raise ValueError("La mappa padre non contiene cluster.")
    parent_path = location / "full" / f"embedding-{parent_build}.sqlite"
    groups = {parent: [] for parent in parent_ids}
    for oid, (parent, _) in parents.items():
        groups[parent].append(oid)
    print(f"Lettura embedding per {len(parent_ids)} gruppi", flush=True)
    matrix, index, terms = load_table_vectors(work or public / "embeddings", publication, parents)
    outcomes = []
    with TemporaryDirectory(prefix=".hierarchy-", dir=location / "full") as scratch:
        staging = Path(scratch) / "hierarchy.sqlite"
        with closing(sqlite3.connect(staging, uri=True)) as db:
            db.executescript(SCHEMA)
            with db:
                for rank, (parent, ids) in enumerate(groups.items(), start=1):
                    vectors = matrix[[index[oid] for oid in ids]]
                    best, candidates = subdivide(vectors)
                    db.execute("INSERT INTO parents VALUES (?, ?)", (parent, int(best is not None)))
                    outcome = {"parent": parent, "tables": len(ids), "children": 0, "candidates": candidates}
                    if best is not None:
                        _, labels, strengths, centers = best
                        _, records, _ = describe(
                            "sub", dict(zip(ids, labels, strict=True)), dict(zip(ids, strengths, strict=True)),
                            {oid: parents[oid][1] for oid in ids}, {oid: terms[oid] for oid in ids},
                            vectors=dict(zip(ids, vectors, strict=True)), coords=algo.positions(centers))
                        outcome["children"] = len(records)
                        outcome["selected_k"] = len(centers)
                        for position, (summary, detail, members) in enumerate(records):
                            child = summary["id"]
                            db.execute("INSERT INTO children VALUES (?, ?, ?, ?, ?)",
                                       (parent, child, position, encode(summary), encode(detail)))
                            db.executemany("INSERT INTO members VALUES (?, ?, ?, ?, ?)",
                                           ((parent, child, i, item["id"], encode(item))
                                            for i, item in enumerate(members)))
                    outcomes.append(outcome)
                    print(f"{rank}/{len(groups)} · {len(ids):,} tabelle · {outcome['children']} sottocluster", flush=True)
            validate(db, parent_path)
        build_id = sha256_file(staging)
        candidate = parent_path.with_name(f"hierarchy-{build_id}.sqlite")
        if not candidate.is_file() or sha256_file(candidate) != build_id:
            staging.replace(candidate)
    identity = {"version": VERSION, "build": build_id, "parent_build": parent_build,
                "snapshot_sha256": snapshot_hash, "embeddings_sha256": source_hash}
    report = identity | {"parents": outcomes, "split_parents": sum(item["children"] > 0 for item in outcomes),
                         "covered_tables": sum(item["tables"] for item in outcomes if item["children"]),
                         "elapsed_seconds": round(perf_counter() - started, 2)}
    write_json(candidate.with_name(f"report-hierarchy-{build_id}.json"), report)
    with single_writer(location / ".activation.lock"):
        active = selection(path)
        if (active.get("scope") != "full" or active["views"]["embedding"]["build"] != parent_build
                or sha256_file(path / "manifest.json") != snapshot_hash or sha256_file(source) != source_hash
                or sha256_file(parent_path) != parent_build):
            raise ValueError("La mappa padre o gli embedding sono cambiati. Candidato conservato.")
        write_json(location / "active.json", active | {"hierarchy": identity})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--root", type=Path, default=Path("data/processed/lexical"))
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--embedding-work-dir", type=Path)
    options.add_argument("--disable", action="store_true")
    args = parser.parse_args()
    try:
        path = generation_path(args.root, args.generation)
        location = directory(path)
        if args.disable:
            with single_writer(location / ".activation.lock"):
                active = selection(path)
                if active.pop("hierarchy", None) is not None:
                    write_json(location / "active.json", active)
            print("Gerarchia disattivata.")
        else:
            with single_writer(location / ".hierarchy.lock"), threadpool_limits(limits=4):
                report = build(path, work=args.embedding_work_dir)
            print(f"Gerarchia {report['build']} attiva · {report['split_parents']} gruppi suddivisi "
                  f"· {report['elapsed_seconds']:.2f} s")
    except (OSError, ValueError, RuntimeError, KeyError, sqlite3.Error) as error:
        print(f"Build sottocluster interrotta. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
