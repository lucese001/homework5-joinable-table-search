"""Build immutable M4 rankings, five test pools and disjoint development pairs."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from time import perf_counter

import psutil
import pyarrow as pa
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.candidate_counts import measure
from src.evaluation.frames import Frames
from src.evaluation.pooling import build_pool, development_pairs
from src.evaluation.screening import screen_query
from src.index.identity import client_for
from src.lexical.frequencies import weights
from src.lexical.generation import read_manifest
from src.lexical.indexes import VerifiedBackend, load_indexes, manifest_hash, verify_role
from src.lexical.store import Store
from src.search.mergelist import rank_all
from src.semantic.vector_index import load_publication, verify


RUNS = pa.schema([("query_id", pa.string()), ("engine", pa.string()),
    ("candidate_column_id", pa.string()), ("rank", pa.int32()), ("score", pa.float64()),
    ("overlap", pa.int64()), ("idf_information", pa.float64())])
POOL = pa.schema([("query_id", pa.string()), ("candidate_column_id", pa.string()),
    ("table_id", pa.string()), ("layer", pa.string()), ("stratum", pa.string()),
    ("N_h", pa.int64()), ("n_h", pa.int64()), ("inclusion_probability", pa.float64()),
    ("source_mask", pa.int32()), ("ranks", pa.struct([(e, pa.int32()) for e in ("lexical", "semantic", "hybrid")])),
    ("top10", pa.bool_())])
DEVELOPMENT = pa.schema([("query_id", pa.string()), ("candidate_column_id", pa.string()),
    ("table_id", pa.string()), ("split", pa.string()), ("frame_size", pa.int64()),
    ("sample_size", pa.int64()), ("inclusion_probability", pa.float64())])
QUERIES = pa.schema([("query_id", pa.string()), ("column_id", pa.string()), ("table_id", pa.string()),
    ("title", pa.string()), ("header", pa.string()), ("focus", pa.string()), ("data_rows", pa.int64()),
    ("distinct_count", pa.int64()), ("values_sha256", pa.string()), ("values", pa.list_(pa.string()))])


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def parquet_new(path, rows, schema):
    if path.exists():
        raise FileExistsError(path)
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, compression="zstd")


def load_base(generation, snapshot, queries):
    """Reuse a frozen generation by identity, never rerank its judged queries."""
    complete = json.loads((generation / "complete.json").read_text(encoding="utf-8"))
    if not complete.get("m4_complete") or complete.get("status") != "complete" or complete["snapshot_sha256"] != snapshot:
        raise ValueError("Invalid base generation")
    for name, entry in complete["artifacts"].items():
        if sha256_file(generation / name) != entry["sha256"]:
            raise ValueError("Base artifact changed: " + name)
    registered = {q["query_id"]: q for q in queries}
    old = pq.read_table(generation / "queries.parquet").to_pylist()
    for q in old:
        if q["query_id"] not in registered or any(str(q[k]) != str(registered[q["query_id"]][k])
            for k in ("column_id", "table_id", "values_sha256")):
            raise ValueError("Base query identity changed")
    return complete, old


def run(root, output, es_url, *, config_path=None, base_generation=None):
    started = perf_counter()
    config_path = config_path or root / "config/evaluation.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    query_path = root / config["queries"]["selection_file"]
    with query_path.open(encoding="utf-8-sig", newline="") as stream:
        queries = list(csv.DictReader(stream))
    if (len(queries) != config["queries"]["test_count"] or len({q["column_id"] for q in queries}) != len(queries)
            or len({q["query_id"] for q in queries}) != len(queries)):
        raise ValueError("Invalid approved query registry")
    if config["queries"]["pilot_sources"] not in ("same_five_queries_disjoint_pairs", "same_approved_queries_disjoint_pairs"):
        raise ValueError("This generation requires the approved same-query, disjoint-pair development design")
    output.mkdir(parents=True, exist_ok=False)
    lexical = root / "data/processed/lexical" / config["generation"]
    semantic = root / "data/processed/semantic" / config["generation"]
    clusters = root / "data/processed/clusters" / config["generation"]
    manifest = read_manifest(lexical)
    snapshot_hash = manifest_hash(lexical)
    base, old_queries = load_base(base_generation, snapshot_hash, queries) if base_generation else (None, [])
    old_ids = {q["query_id"] for q in old_queries}
    exact = load_indexes(lexical, manifest)["exact"]
    publication = load_publication(semantic, config["generation"], snapshot_hash)
    active = json.loads((clusters / "active.json").read_text(encoding="utf-8"))
    embedding = active["views"]["embedding"]
    hierarchy = active.get("hierarchy")
    if (active["scope"] != "full" or embedding["snapshot_sha256"] != snapshot_hash
            or embedding["embeddings_sha256"] != sha256_file(semantic / "embeddings.json")
            or active["views"]["kg"]["snapshot_sha256"] != snapshot_hash):
        raise ValueError("Auxiliary snapshot identity mismatch")
    if hierarchy and (hierarchy["parent_build"] != embedding["build"] or hierarchy["snapshot_sha256"] != snapshot_hash):
        raise ValueError("Hierarchy parent/snapshot mismatch")
    embedding_path = clusters / "full" / f"embedding-{embedding['build']}.sqlite"
    hierarchy_path = clusters / "full" / f"hierarchy-{hierarchy['build']}.sqlite" if hierarchy else None
    checksums = {lexical / name: manifest["artifacts"][name]["sha256"]
                 for name in ("lookup.sqlite", "columns.parquet", "frequencies.parquet")}
    checksums.update({lexical / "metadata-kg.sqlite": active["views"]["kg"]["graph_sha256"],
                      embedding_path: embedding["build"]})
    if hierarchy_path:
        checksums[hierarchy_path] = hierarchy["build"]
    sources = [*checksums, config_path, query_path, lexical / "manifest.json", lexical / "indexes.json",
               semantic / "embeddings.json", clusters / "active.json"]
    if base:
        sources.extend(base_generation / n for n in ["complete.json", *base["artifacts"]])
    stamps = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in sources}
    for path, digest in checksums.items():
        print(f"Verify immutable input: {path.name}", flush=True)
        if sha256_file(path) != digest:
            raise ValueError(f"Input checksum mismatch: {path.name}")
    source_hashes = {str(p.relative_to(root)): checksums[p] if p in checksums else sha256_file(p) for p in sources}
    code = ["src/evaluation/build_pools.py", "src/evaluation/frames.py", "src/evaluation/pooling.py",
            "src/evaluation/candidate_counts.py", "src/search/mergelist.py", "src/semantic/vector_index.py"]
    provenance = {"stage": "M4", "status": "building", "generation": config["generation"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "snapshot_sha256": snapshot_hash,
        "code_commit_base": subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip(),
        "code_sha256": {name: sha256_file(root / name) for name in code}, "inputs": source_hashes,
        "indexes": {"exact": exact, "columns": publication["indexes"]["columns"]},
        "embedding_map": embedding, "hierarchy": hierarchy, "config": config,
        "graph_neighbors": "all table-article/link-anchor-table and table-header-anchor-table peers, no truncation",
        "lexical_order": "overlap_desc_then_IDF_desc_then_column_id_asc",
        "semantic": "approximate cosine kNN, k=500, num_candidates=2500, no text fusion",
        "hybrid": "RRF60 of top500 metadata BM25 and top500 kNN; final top500",
        "allocation": "75/20/5 group weights; equal within nonempty group strata; integer largest remainders; capped redistribution",
        "tie_order": "alphabetical stratum/group key for equal integer remainder",
        "sampling": "independent Algorithm R reservoirs, sorted ID traversal, per-query/stratum seed derivation",
        "development": "10 pairs per query, uniform over top500 engine union outside that query's 400 test pairs",
        "no_judgments_or_model_calls": True}
    client, store, frames = client_for(es_url, timeout=180), Store(lexical), None
    runs, pool, development, query_rows, reports = [], [], [], [], []
    if base:
        runs = pq.read_table(base_generation / "runs.parquet").to_pylist()
        pool = pq.read_table(base_generation / "pool.parquet").to_pylist()
        development = pq.read_table(base_generation / "development.parquet").to_pylist()
        query_rows, reports = old_queries, list(base["queries"])
        provenance["reused_base_complete_sha256"] = sha256_file(base_generation / "complete.json")
        provenance["reused_query_ids"] = sorted(old_ids)
        for name in base["artifacts"]:
            if name.endswith(("-manifest.json", "-rankings.json")):
                with (output / name).open("xb") as stream:
                    stream.write((base_generation / name).read_bytes())
    write_new(output / "provenance.json", provenance)
    observed_rss = [psutil.Process().memory_info().rss]
    try:
        verify_role(client, manifest, "exact", exact)
        verify(client, publication["identity"], publication["indexes"], roles=["columns"])
        print("Prepare complete auxiliary frames on disk", flush=True)
        frames = Frames(output / "working-frames.sqlite", lexical / "lookup.sqlite", lexical / "metadata-kg.sqlite",
                        embedding_path, hierarchy_path)
        metadata = dict(frames.db.execute("SELECT key,value FROM graph.metadata"))
        if (metadata.get("manifest_sha256") != snapshot_hash or metadata.get("version") != "1" or metadata.get("scope") != "full"):
            raise ValueError("KG provenance mismatch")
        if frames.population != manifest["totals"]["nonempty_columns"]:
            raise ValueError("Full eligible population mismatch")
        choices = frames.prepare_auxiliary([(q["query_id"], q["table_id"]) for q in queries if q["query_id"] not in old_ids])
        for q in queries:
            if q["query_id"] in old_ids:
                continue
            qid = q["query_id"]
            column = store.column(q["column_id"])
            values = store.distinct(column)
            value_hash = hashlib.sha256(json.dumps(sorted(values), ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
            if column["table_id"] != q["table_id"] or len(values) != int(q["distinct_count"]) or value_hash != q["values_sha256"]:
                raise ValueError("Approved source column changed")
            print(f"{qid}: complete lexical postings and 500 semantic/hybrid results", flush=True)
            excluded = [r["column_id"] for r in store.sql("SELECT column_id FROM columns WHERE table_id=?", (q["table_id"],))]
            lexical_result = rank_all(VerifiedBackend(client, exact, store, timeout=180, batch_size=16), values,
                                      excluded_ids=excluded, weights=weights(lexical, manifest, values))
            discovered = measure(client, exact, publication["indexes"]["columns"], column, values)
            if len(lexical_result.rows) != discovered["lexical_total_complete"]:
                raise ValueError("Exact ranking/count mismatch")
            rankings = {"lexical": [oid for oid, _ in lexical_result.rows[:500]],
                        "semantic": discovered["semantic_ids"], "hybrid": discovered["hybrid_ids"]}
            screened = screen_query(rankings)
            if not screened["eligible"]:
                raise ValueError("Engine union does not meet screening")
            for rank, (oid, overlap) in enumerate(lexical_result.rows[:500], 1):
                runs.append({"query_id": qid, "engine": "lexical", "candidate_column_id": oid, "rank": rank,
                             "score": float(overlap), "overlap": overlap, "idf_information": lexical_result.information[oid]})
            for engine in ("semantic", "hybrid"):
                for rank, (oid, score) in enumerate(zip(rankings[engine], discovered[f"{engine}_scores"], strict=True), 1):
                    runs.append({"query_id": qid, "engine": engine, "candidate_column_id": oid, "rank": rank, "score": score})
            counts, masks, available = frames.select(qid, q["table_id"], rankings)
            print(f"{qid}: sample 400 from {available:,} eligible columns", flush=True)
            selected, report = build_pool(rankings, frames.rows, counts, masks, query_id=qid,
                                          seed=config["pool"]["seed"], target=config["pool"]["target"])
            dev = development_pairs(rankings, [r["candidate_column_id"] for r in selected], query_id=qid,
                                    count=config["judge"]["pilot"]["development_pairs_per_query"])
            candidates = store.columns_by_id(r["candidate_column_id"] for r in [*selected, *dev])
            for row in [*selected, *dev]:
                candidate = candidates[row["candidate_column_id"]]
                if candidate["table_id"] == q["table_id"] or candidate["distinct_count"] <= 0:
                    raise ValueError("Invalid sampled candidate")
                row["table_id"] = candidate["table_id"]
            report.update(eligible_population=available, auxiliary_selection=choices[qid],
                          lexical_total_complete=len(lexical_result.rows), engine_lengths={e: len(v) for e, v in rankings.items()},
                          engine_union=screened["distinct_available"], development_count=len(dev))
            write_new(output / f"{qid}-manifest.json", report)
            write_new(output / f"{qid}-rankings.json", {"rankings": rankings, "discovery": discovered,
                      "lexical_metrics": lexical_result.metrics.to_dict()})
            pool.extend(selected)
            development.extend(dev)
            reports.append(report)
            query_rows.append({**q, "data_rows": int(q["data_rows"]), "distinct_count": len(values), "values": values})
            observed_rss.append(psutil.Process().memory_info().rss)
            print(f"{qid}: H0={report['h0_count']}, H1={report['h1_count']}, development={len(dev)}", flush=True)
        test_pairs = {(r["query_id"], r["candidate_column_id"]) for r in pool}
        dev_pairs = {(r["query_id"], r["candidate_column_id"]) for r in development}
        if (len(test_pairs) != len(pool) or len(dev_pairs) != len(development) or test_pairs & dev_pairs
                or len(pool) != config["queries"]["test_pairs"] or len(development) != config["queries"]["development_pairs"]):
            raise ValueError("Final split size or disjointness failure")
        parquet_new(output / "queries.parquet", query_rows, QUERIES)
        parquet_new(output / "runs.parquet", runs, RUNS)
        parquet_new(output / "pool.parquet", pool, POOL)
        parquet_new(output / "development.parquet", development, DEVELOPMENT)
        verify_role(client, manifest, "exact", exact)
        verify(client, publication["identity"], publication["indexes"], roles=["columns"])
        if any((p.stat().st_size, p.stat().st_mtime_ns) != stamp for p, stamp in stamps.items()):
            raise ValueError("Immutable input changed during build")
        frames.close()
        frames = None
        (output / "working-frames.sqlite").unlink()
        complete = {**provenance, "status": "complete", "m4_complete": True,
            "input_stamps_unchanged": True, "queries": reports, "test_pairs": len(pool),
            "development_pairs": len(development), "runs": len(runs), "elapsed_seconds": perf_counter() - started,
            "observed_rss_bytes": max(observed_rss), "system_peak_wset_bytes": getattr(psutil.Process().memory_info(), "peak_wset", None),
            "artifacts": {p.name: {"sha256": sha256_file(p), "bytes": p.stat().st_size} for p in output.iterdir() if p.is_file()}}
        write_new(output / "complete.json", complete)
        print(json.dumps({key: complete[key] for key in ("status", "test_pairs", "development_pairs", "elapsed_seconds", "observed_rss_bytes")}), flush=True)
        return complete
    finally:
        if frames is not None:
            frames.close()
        store.close()
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--es-url", default="http://127.0.0.1:9220")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--base-generation", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.output.resolve(), args.es_url,
        config_path=args.config.resolve() if args.config else None,
        base_generation=args.base_generation.resolve() if args.base_generation else None)


if __name__ == "__main__":
    main()
