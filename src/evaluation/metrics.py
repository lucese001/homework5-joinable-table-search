"""M8 offline evaluation of frozen pools, both rubrics, and final human audit."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.audit import load_predictions, sample
from src.evaluation.estimators import AuditEstimator, evaluate
from src.evaluation.import_human import check_history, require, rows_by_id, state, verify_inputs, verify_evidence
from src.evaluation.semantic_results import collect


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def run(generation, queue, predictions, semantic_run, output):
    if output.exists():
        raise FileExistsError(output)
    complete = json.loads((generation / "complete.json").read_text(encoding="utf-8"))
    require(complete["status"] == "complete" and complete["m4_complete"], "Incomplete pool generation")
    hashes = {str((generation / "complete.json").resolve()): sha256_file(generation / "complete.json")}
    for name, entry in complete["artifacts"].items():
        require(sha256_file(generation / name) == entry["sha256"], "Changed pool artifact: " + name)
        hashes[str((generation / name).resolve())] = entry["sha256"]
    pool = pq.read_table(generation / "pool.parquet").to_pylist()
    key = lambda r: (r["query_id"], r["candidate_column_id"])
    keys = [key(r) for r in pool]
    require(len(set(keys)) == len(pool) == 8000 and
            sorted(Counter(r["query_id"] for r in pool).values()) == [400] * 20, "Invalid pool coverage")
    queries = {r["query_id"]: r for r in pq.read_table(generation / "queries.parquet").to_pylist()}
    require(set(queries) == {r["query_id"] for r in pool} and
            all(r["table_id"] != queries[r["query_id"]]["table_id"] for r in pool), "Source exclusion mismatch")
    dev = {key(r) for r in pq.read_table(generation / "development.parquet").to_pylist()}
    require(not dev.intersection(keys), "Development/test overlap")
    before_queue = sha256_file(queue)
    with closing(sqlite3.connect(f"file:{queue.resolve().as_posix()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        baseline = state(db)
        meta = json.loads(baseline["metadata"][0]["payload"])
        tasks = rows_by_id(baseline["tasks"])
        originals = rows_by_id(baseline["judgments"])
        lexical = verify_inputs(queue, meta, tasks)
        history = check_history(originals, baseline["revisions"], tasks)
        verify_evidence(lexical, meta["human_session"], tasks,
                        [*originals.values(), *baseline["revisions"]])
        final = [dict(r) for r in db.execute("SELECT t.task_id,t.query_id,t.candidate_id,t.annotator,f.label,f.semantic_label "
                 "FROM tasks t JOIN final_judgments f USING(task_id)")]
        require(all((r["label"], r["semantic_label"]) == history[r["task_id"]][:2] for r in final),
                "Final judgment view differs from immutable history")
    require(len(final) == len(tasks) == 420 and len(baseline["revisions"]) == 4
            and Counter(r["annotator"] for r in final) == {"Luca": 140, "Forest": 140, "Dragos": 140},
            "Incomplete M7 final judgments")
    require(meta["snapshot_sha256"] == complete["snapshot_sha256"] and
            meta["pool_complete_sha256"] == hashes[str((generation / "complete.json").resolve())], "Audit pool mismatch")
    terra, th = load_predictions(predictions, complete["snapshot_sha256"])
    hashes.update(th)
    selected, group_sizes = sample(pool, terra, pairs=420, seed=meta["seed"])
    assignments = pq.read_table(queue.parent / "audit_manifest.parquet").to_pylist()
    require({key(r) for r in selected} == {key(r) for r in assignments} and
            group_sizes == meta["groups"], "Audit random sample cannot be reproduced")
    tp = {key(r): r["relevant"] for r in terra}
    sp, semantic_report = collect(semantic_run)
    require(json.loads((semantic_run / "manifest.json").read_text(encoding="utf-8"))["snapshot_sha256"]
            == complete["snapshot_sha256"], "Semantic snapshot mismatch")
    sf = {key(r): r["semantic_label"] for r in sp}
    require(len(sf) == len(sp) == 8000 and set(sf) == set(keys), "Semantic coverage mismatch")
    require(all(r["source_column_id"] == queries[r["query_id"]]["column_id"] for r in sp), "Semantic source mismatch")
    human = {(r["query_id"], r["candidate_id"]): r for r in final}
    groups = [("G1" if tp[k] else "G2") if r["top10"] else ("G3" if tp[k] else "G4")
              for k, r in zip(keys, pool)]
    require(Counter(groups) == {g: v["population"] for g, v in group_sizes.items()}, "Population strata mismatch")
    require(all(groups[keys.index(key(r))] == r["audit_group"] for r in assignments), "Audit stratum changed")
    runs = pq.read_table(generation / "runs.parquet").to_pylist()
    engines = sorted({r["engine"] for r in runs})
    require(engines == ["hybrid", "lexical", "semantic"], "Unexpected engines")
    # Validate both uniqueness and all available top-30 against the frozen pool ranks.
    lookup = {}
    for r in runs:
        rk = (r["query_id"], r["engine"], r["rank"])
        require(rk not in lookup, "Duplicate frozen rank")
        lookup[rk] = r["candidate_column_id"]
        if r["rank"] <= 30:
            require(key(r) in set(keys) and pool[keys.index(key(r))]["ranks"][r["engine"]] == r["rank"],
                    "Frozen top-30 missing or rank changed")
    rank_arrays = {e: [r["ranks"][e] or 0 for r in pool] for e in engines}
    for e in engines:
        require(all(not r["ranks"][e] or lookup.get((r["query_id"], e, r["ranks"][e])) == r["candidate_column_id"]
                    for r in pool), "Pool rank not in frozen run")
    result = dict(stage="M8", status="complete", created_at_utc=datetime.now(timezone.utc).isoformat(),
        code_commit_base=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        snapshot_sha256=complete["snapshot_sha256"], population=8000, audit_pairs=420,
        conventions=dict(primary_k=10, secondary_k=5, precision="macro fixed Qk; missing positions zero",
            recall="micro within candidate pool only", f1="micro", ndcg="macro binary; pool ideal; Rq=0 gives zero",
            intervals="Human-label hypergeometric bounds, Bonferroni within each rubric; not centered on PPI",
            coverage="At least 95% simultaneously per rubric, conditional on frozen queries/pools and correct human labels; no joint 95% claim across rubrics",
            semantic_ppi="Four audit examples in Luna prompt. Negligible dependence is an assumption for PPI point estimates, not proven. Human-only design intervals do not depend on Luna.",
            scope="M8 only; no ablation or M9 interpretation"), rubrics={})
    for rubric, column, predictor in [("joinability", "label", tp), ("semantic_relevance", "semantic_label", sf)]:
        y = [human[k][column] if k in human else -1 for k in keys]
        est = AuditEstimator(groups, y, [predictor[k] for k in keys])
        result["rubrics"][rubric] = dict(base_intervals=est.strata,
            pool_total=dict(llm=est.estimate(np.ones(8000), "llm"), ppi=est.estimate(np.ones(8000)),
                            ht=est.estimate(np.ones(8000), "ht"), ci95=est.bounds(np.ones(8000))),
            engines={e: {str(k): evaluate(est, [r["query_id"] for r in pool], rank_arrays[e], k)
                         for k in (5, 10)} for e in engines})
    hashes.update(semantic_report["inputs_sha256"])
    hashes[str(queue.resolve())] = before_queue
    hashes[str((queue.parent / "audit_manifest.parquet").resolve())] = meta["audit_manifest_sha256"]
    result["inputs_sha256"] = hashes
    result["code_sha256"] = {str(p): sha256_file(p) for p in
        map(Path, ["src/evaluation/estimators.py", "src/evaluation/metrics.py", "src/evaluation/semantic_results.py"])}
    require(all(sha256_file(Path(p)) == digest for p, digest in hashes.items()), "Input changed during M8")
    output.mkdir(parents=True, exist_ok=False)
    pq.write_table(pa.Table.from_pylist(sp), output / "judgments_semantic_llm.parquet", compression="zstd")
    with (output / "judgments_semantic_llm.jsonl").open("w", encoding="utf-8") as stream:
        for r in sp:
            stream.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_json(output / "semantic-consolidation.json", semantic_report)
    write_json(output / "metrics.json", result)
    write_json(output / "complete.json", dict(status="complete", stage="M8", artifacts={
        p.name: sha256_file(p) for p in output.iterdir() if p.is_file()}))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("generation", "queue", "semantic-run", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--predictions", type=Path, nargs="+", required=True)
    a = p.parse_args()
    r = run(a.generation, a.queue, a.predictions, a.semantic_run, a.output)
    print(json.dumps({"status": r["status"], "output": str(a.output),
                      "totals": {k: v["pool_total"] for k, v in r["rubrics"].items()}}))


if __name__ == "__main__":
    main()
