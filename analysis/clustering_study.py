"""Run M2a against immutable local inputs; never publish or activate maps."""

import argparse
import gc
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from heapq import nsmallest
from importlib.metadata import version
import json
from pathlib import Path
from random import Random
import sqlite3
import subprocess
from time import perf_counter

import igraph as ig
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from threadpoolctl import threadpool_limits

from src.clustering.algorithms import unit
from src.clustering.full import kg_edges
from src.clustering.study import Budget, choose, heldout_split, preflight, sizes, stability, sweep
from src.data.pipeline import sha256_file
from src.evaluation.inventory import load, readonly
from src.lexical.generation import generation_path, read_manifest
from src.semantic.embedding_batches import fragments
from src.semantic.embedding_inputs import VECTOR


def digest_ids(ids):
    return sha256(json.dumps(list(ids), ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def split(n, fraction, seed):
    permutation = np.random.default_rng(seed).permutation(n)
    evaluation = permutation[:max(1, int(n * fraction))]
    return permutation[len(evaluation):], evaluation


def read_vectors(work, public, ids, budget, *, all_tables=False):
    plan = load(work / "plan/manifest.json")
    if any(plan[key] != public[key] for key in ("identity", "counts", "run", "coverage")):
        raise ValueError("Archive/publication mismatch")
    selected = pa.array(ids)
    index = {oid: i for i, oid in enumerate(ids)}
    matrix = np.zeros((len(ids), public["identity"]["dimensions"]), dtype=np.float32)
    seen, fragment_hashes = set(), {}
    with readonly(work / "checkpoint.sqlite") as db:
        db.row_factory = sqlite3.Row
        for path, count in fragments(work, db, plan):
            outcome = load(path.parent / "outcome.json")
            fragment_hashes[path.parent.name] = outcome["sha256"]
            with pq.ParquetFile(path) as file:
                metadata = file.schema_arrow.metadata or {}
                if (file.metadata.num_rows != count or not file.schema_arrow.equals(VECTOR, check_metadata=False)
                    or metadata.get(b"run", b"").decode() != public["run"]):
                    raise ValueError("Invalid fragment identity/schema")
                for batch in file.iter_batches(batch_size=2048, columns=["role", "table_id", "vector"]):
                    mask = pc.equal(batch.column("role"), "tables")
                    if not all_tables:
                        mask = pc.and_(mask, pc.is_in(batch.column("table_id"), value_set=selected))
                    found = batch.filter(mask)
                    if not found.num_rows:
                        continue
                    vectors = unit(found.column("vector").flatten().to_numpy().reshape(found.num_rows, -1))
                    for oid, vector in zip(found.column("table_id").to_pylist(), vectors, strict=True):
                        if oid in seen:
                            raise ValueError("Duplicate table vector")
                        seen.add(oid)
                        matrix[index[oid]] = vector
            budget.check()
            if len(fragment_hashes) % 25 == 0:
                print(f"Read verified fragments: {len(fragment_hashes)}", flush=True)
    present = np.asarray([oid in seen for oid in ids])
    return [oid for oid in ids if oid in seen], matrix[present], fragment_hashes


def bipartite_graph(n_tables, left, right, weights):
    keep = np.bincount(right, minlength=int(right.max()) + 1 if len(right) else 0)[right] > 1
    left, right, weights = left[keep], right[keep], weights[keep]
    active_tables, left = np.unique(left, return_inverse=True)
    active_anchors, right = np.unique(right, return_inverse=True)
    graph = ig.Graph(n=len(active_tables) + len(active_anchors),
                     edges=np.column_stack((left, right + len(active_tables))), directed=False)
    return graph, weights, active_tables, {"sample_tables": n_tables, "connected_tables": len(active_tables),
        "isolated_tables": n_tables - len(active_tables), "anchors": len(active_anchors),
        "vertices": graph.vcount(), "edges": graph.ecount()}


def graph_sweep(graph, weights, active_tables, n, evaluation, plan, budget):
    results, assignments = [], {}
    connected_evaluation = np.intersect1d(active_tables, evaluation)
    if not graph.ecount():
        return [{"resolution": r, "accepted": False, "reasons": ["no_connected_edges"], "seeds": []}
                for r in plan["kg_resolution"]], {}, None
    for resolution in plan["kg_resolution"]:
        row = {"resolution": resolution, "seeds": [], "accepted": False, "reasons": []}
        labels_by_seed = {}
        print(f"KG resolution={resolution}", flush=True)
        with budget.measure() as resources:
            for seed in plan["seeds"]:
                with budget.measure() as seed_resources:
                    ig.set_random_number_generator(Random(seed))
                    try:
                        labels = graph.community_leiden(objective_function="modularity", weights=weights,
                            resolution=resolution, n_iterations=plan["leiden_iterations"]).membership
                    finally:
                        ig.set_random_number_generator(None)
                    table_labels = np.full(n, -1, dtype=int)
                    table_labels[active_tables] = np.asarray(labels[:len(active_tables)])
                    labels_by_seed[seed] = table_labels
                    summary = sizes(table_labels)
                    row["seeds"].append({"seed": seed, "sizes": summary,
                        "connected_coverage": summary["assigned"] / len(active_tables) if len(active_tables) else 0.,
                        "anchor_only_communities": len(set(labels)) - summary["groups"],
                        "modularity_at_1": float(graph.modularity(labels, weights=weights, resolution=1, directed=False)),
                        "objective_modularity": float(graph.modularity(labels, weights=weights, resolution=resolution, directed=False)),
                        "resources": seed_resources})
        row["resources"] = resources
        row["ari_pairs"], row["ari_min"] = stability(labels_by_seed, connected_evaluation)
        row["modularity_mean_at_1"] = float(np.mean([s["modularity_at_1"] for s in row["seeds"]]))
        if len(connected_evaluation) < 2:
            row["reasons"].append("insufficient_evaluation")
        if row["ari_min"] < plan["kg_constraints"]["minimum_ari"]:
            row["reasons"].append("stability")
        if any(s["sizes"]["minimum"] < plan["kg_constraints"]["minimum_size_absolute"] for s in row["seeds"]):
            row["reasons"].append("minimum_size")
        if any(s["connected_coverage"] < plan["kg_constraints"]["minimum_connected_coverage"] for s in row["seeds"]):
            row["reasons"].append("coverage")
        row["accepted"] = not row["reasons"]
        assignments[resolution] = labels_by_seed
        results.append(row)
    eligible = [r for r in results if r["accepted"]]
    best = max(eligible, key=lambda r: (r["modularity_mean_at_1"], r["ari_min"],
        -np.mean([s["sizes"]["groups"] for s in r["seeds"]]), -r["resolution"])) if eligible else None
    return results, assignments, best


def run(root, config, output, *, full=False):
    plan = load(config)
    if full:
        if not plan["full_run_authorized"] or plan["sample_size"] is not None:
            raise ValueError("Expected an explicitly frozen full configuration")
        experiments = root / "data/processed/clusters" / plan["generation"] / "experiments"
        if not output.resolve().is_relative_to(experiments.resolve()) or output.resolve() == experiments.resolve():
            raise ValueError("Full outputs must be a new generation under the experiments directory")
        gate = preflight(plan["resources"], minimum_ram=plan["minimum_available_ram_bytes"],
                         minimum_disk=plan["minimum_available_disk_bytes"], path=root)
        if gate["status"] != "ready":
            raise RuntimeError("Full preflight blocked; original inputs and output directory untouched")
    elif plan["full_run_authorized"] or not 1 < plan["sample_size"] <= 8192:
        raise ValueError("This command is limited to the frozen M2a sample scope")
    budget = Budget(plan["resources"])
    output.mkdir(parents=True, exist_ok=False)
    save(output / "plan.json", plan)
    config_hash = sha256_file(config)
    snapshot = generation_path(root / "data/processed/lexical", plan["generation"])
    semantic = root / "data/processed/semantic" / plan["generation"]
    clusters = root / "data/processed/clusters" / plan["generation"]
    manifest = read_manifest(snapshot)
    public = load(semantic / "embeddings.json")
    m1 = load(root / "results/validation/evaluation-m1b-20261219.json")
    snapshot_hash = sha256_file(snapshot / "manifest.json")
    if not m1["m1_complete"] or m1["snapshot_sha256"] != snapshot_hash or public["identity"]["snapshot_sha256"] != snapshot_hash:
        raise ValueError("M1/snapshot mismatch")
    publication_hash = sha256_file(semantic / "embeddings.json")
    expected_publication = next(c["actual"] for c in m1["metadata_inventory"]["checks"] if c["name"] == "clusters.embedding.publication")
    if publication_hash != expected_publication:
        raise ValueError("Embedding publication changed since M1")
    source_paths = [snapshot / "manifest.json", snapshot / "lookup.sqlite", snapshot / "metadata-kg.sqlite",
                    semantic / "embeddings.json", semantic / "embeddings/plan/manifest.json",
                    semantic / "embeddings/checkpoint.sqlite", clusters / "active.json"]
    source_paths.extend(p for p in (semantic / "embeddings").rglob("*") if p.is_file())
    active = load(clusters / "active.json")
    parent_path = clusters / "full" / f"embedding-{active['views']['embedding']['build']}.sqlite"
    source_paths.append(parent_path)
    stamps = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in source_paths}
    if sha256_file(parent_path) != m1["offline"]["artifacts"]["embedding"]["sha256"]:
        raise ValueError("Parent map changed since M1")
    if sha256_file(snapshot / "metadata-kg.sqlite") != m1["offline"]["artifacts"]["graph"]["sha256"]:
        raise ValueError("KG changed since M1")
    for path, key in ((snapshot / "lookup.sqlite", "lexical.lookup.sqlite"),
                      (semantic / "embeddings/plan/manifest.json", "archive.plan"),
                      (semantic / "embeddings/checkpoint.sqlite", "archive.checkpoint")):
        if sha256_file(path) != m1["offline"]["artifacts"][key]["sha256"]:
            raise ValueError("Sampling/archive input changed since M1")
    with readonly(snapshot / "lookup.sqlite") as db:
        rows = (row[0] for row in db.execute("SELECT table_id FROM catalog"))
        key = lambda oid: (sha256(f"{plan['sampling_seed']}:{oid}".encode()).digest(), oid)
        ids = sorted(rows if full else nsmallest(plan["sample_size"], rows, key=key))
    if full and len(ids) != manifest["totals"]["accepted_tables"]:
        raise ValueError("Full catalog coverage mismatch")
    save(output / ("catalog-full-ids.json" if full else "catalog-sample-ids.json"), ids)
    with budget.measure() as extraction_resources:
        vector_ids, matrix, fragment_hashes = read_vectors(semantic / "embeddings", public, ids, budget, all_tables=full)
    if full and len(matrix) != public["counts"]["tables"]:
        raise ValueError("Full table vector coverage mismatch")
    training, evaluation = (heldout_split(len(matrix), plan["evaluation_fraction"], plan["sampling_seed"], plan["evaluation_parent_cap"])
                            if full else split(len(matrix), plan["evaluation_fraction"], plan["sampling_seed"]))
    np.savez_compressed(output / ("full-vectors.npz" if full else "sample-vectors.npz"), ids=np.asarray(vector_ids), vectors=matrix,
                        training=training, evaluation=evaluation)
    report = {"version": plan["version"], "stage": "M2b" if full else "M2a", "m2_complete": False,
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "snapshot_sha256": snapshot_hash,
        "generation": plan["generation"], "config_sha256": config_hash,
        "driver_sha256": sha256_file(Path(__file__)),
        "study_source_sha256": sha256_file(root / "src/clustering/study.py"),
        "code_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip(),
        "m1_attestation_sha256": sha256_file(root / "results/validation/evaluation-m1b-20261219.json"),
        "publication_sha256": publication_hash, "archive_fragment_sha256": fragment_hashes,
        "versions": {name: version(name) for name in ("numpy", "scikit-learn", "igraph", "pyarrow", "threadpoolctl")},
        "sample": {"catalog_tables": len(ids), "embedded_tables": len(matrix), "missing_vectors": len(ids) - len(matrix),
            "embedding_coverage": len(matrix) / len(ids), "training": len(training), "evaluation": len(evaluation),
            "catalog_ids_sha256": digest_ids(ids), "embedding_ids_sha256": digest_ids(vector_ids),
            "training_ids_sha256": digest_ids(np.asarray(vector_ids)[training]),
            "evaluation_ids_sha256": digest_ids(np.asarray(vector_ids)[evaluation]),
            "extraction_resources": extraction_resources}}
    with threadpool_limits(limits=plan["threads"]):
        parents, assignments = sweep(matrix, training, evaluation, plan["parent_k"], plan["seeds"],
                                      plan["parent_constraints"], plan["kmeans"], budget)
        best = choose(parents)
        report["embedding_parents"] = {"candidates": parents, "selected_k": best["k"] if best else None}
        save(output / "parent-results.json", report["embedding_parents"])
        if best:
            reference = assignments[best["k"]][plan["parent_seed_for_children"]]
            parent_names = [f"{'full' if full else 'sample'}-k{best['k']}-g{i}" for i in sorted(set(reference))]
            report["children_parent_source"] = "selected_full_model_seed_42" if full else "selected_sample_model_seed_42"
        else:
            with readonly(parent_path) as db:
                membership = dict(db.execute("SELECT id,cluster FROM tables"))
                parent_names = [r[0] for r in db.execute("SELECT id FROM clusters ORDER BY rank")]
            group_index = {name: i for i, name in enumerate(parent_names)}
            reference = np.asarray([group_index[membership[oid]] for oid in vector_ids])
            report["children_parent_source"] = "diagnostic_existing_map_no_admissible_new_parent"
        children, saved_assignments = [], {"parent_reference": reference}
        train_set = set(training.tolist())
        for group, name in enumerate(parent_names):
            selected = np.flatnonzero(reference == group)
            if full and len(selected):
                local_training, local_evaluation = heldout_split(len(selected), plan["evaluation_fraction"],
                    plan["sampling_seed"], plan["evaluation_child_cap"])
            else:
                local_training = np.asarray([i for i, global_i in enumerate(selected) if global_i in train_set], dtype=int)
                local_evaluation = np.asarray([i for i, global_i in enumerate(selected) if global_i not in train_set], dtype=int)
            print(f"Children {group + 1}/{len(parent_names)}: {len(selected)} tables", flush=True)
            candidates, child_assignments = sweep(matrix[selected], local_training, local_evaluation, plan["child_k"], plan["seeds"],
                plan["child_constraints"], plan["kmeans"], budget)
            child_best = choose(candidates)
            child = {"parent": name, "tables": len(selected), "training": len(local_training), "evaluation": len(local_evaluation),
                "evaluation_ids_sha256": digest_ids(np.asarray(vector_ids)[selected[local_evaluation]]),
                "no_split": {"k": 1, "sizes": sizes(np.zeros(len(selected), dtype=int), 1), "silhouette": None, "ari": 1.,
                    "reason": "default_if_no_admissible_split"},
                "candidates": candidates, "selected_k": child_best["k"] if child_best else 1,
                "decision": "split" if child_best else "no_admissible_split"}
            if child_best:
                saved_assignments[f"child_{group}"] = child_assignments[child_best["k"]][42]
            children.append(child)
            save(output / f"child-results-{group:03d}.json", child)
        report["embedding_children"] = children
        for k, by_seed in assignments.items():
            for seed, labels in by_seed.items():
                saved_assignments[f"parent_k{k}_seed{seed}"] = labels
        np.savez_compressed(output / "embedding-assignments.npz", **saved_assignments)
        if full:
            # The graph phase does not need vectors or the embedding partitions in RAM.
            del matrix, assignments, saved_assignments, reference
            if not best:
                del membership
            gc.collect()
        with budget.measure() as graph_resources:
            _, anchors, left, right, weights, kinds, observed = kg_edges(snapshot, manifest, ids)
            graph, weights, active_tables, graph_info = bipartite_graph(len(ids), left, right, weights)
            del anchors, left, right, kinds
        _, kg_evaluation = (heldout_split(len(ids), plan["evaluation_fraction"], plan["sampling_seed"], plan["evaluation_parent_cap"])
                            if full else split(len(ids), plan["evaluation_fraction"], plan["sampling_seed"]))
        kg_results, kg_assignments, kg_best = graph_sweep(graph, weights, active_tables, len(ids), kg_evaluation, plan, budget)
        report["kg"] = {"graph": graph_info, "observed_relations": observed, "extraction_resources": graph_resources,
            "evaluation_ids_sha256": digest_ids(np.asarray(ids)[np.intersect1d(active_tables, kg_evaluation)]),
            "candidates": kg_results, "selected_resolution": kg_best["resolution"] if kg_best else None,
            "hierarchy": "absent", "evaluation": "transductive graph; ARI on fixed connected evaluation IDs"}
        np.savez_compressed(output / "kg-assignments.npz", **{f"r{resolution}_seed{seed}": labels
            for resolution, seeds in kg_assignments.items() for seed, labels in seeds.items()})
    budget.check()
    if sha256_file(config) != config_hash or any((p.stat().st_size, p.stat().st_mtime_ns) != stamp for p, stamp in stamps.items()):
        raise ValueError("Configuration or immutable input changed during study")
    report["input_stamps_unchanged"] = True
    report["scope"] = "full" if full else "sample"
    if full:
        report["population"] = report.pop("sample")
        report["kg"]["graph"]["population_tables"] = report["kg"]["graph"].pop("sample_tables")
    report["status"] = "full_study_complete" if full else "sample_study_complete"
    report["m2_complete"] = full
    report["resources"] = {"elapsed_seconds": perf_counter() - budget.started, "peak_rss_bytes": budget.peak,
        "system_peak_wset_bytes": getattr(budget.process.memory_info(), "peak_wset", None)}
    report["artifacts"] = {p.name: {"sha256": sha256_file(p), "bytes": p.stat().st_size} for p in output.iterdir() if p.is_file()}
    if sum(a["bytes"] for a in report["artifacts"].values()) > plan["resources"]["max_output_bytes"]:
        raise RuntimeError("Output budget exceeded")
    # Include the final report itself in the output budget check.
    if sum(a["bytes"] for a in report["artifacts"].values()) + len(json.dumps(report, ensure_ascii=False).encode()) > plan["resources"]["max_output_bytes"]:
        raise RuntimeError("Output budget exceeded")
    save(output / "report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("config/clustering_study.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.root.resolve(), args.config, args.output)
    print(json.dumps({"status": report["status"], "parent_k": report["embedding_parents"]["selected_k"],
        "split_parents": sum(c["selected_k"] > 1 for c in report["embedding_children"]),
        "kg_resolution": report["kg"]["selected_resolution"], "resources": report["resources"]}))


if __name__ == "__main__":
    main()
