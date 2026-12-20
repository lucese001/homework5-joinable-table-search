"""Recalculate M8 using macro capped recall / normalized precision, entirely offline."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.estimators import AuditEstimator
from src.evaluation.import_human import require
from src.evaluation.metrics import write_json
from src.evaluation.normalized_estimators import evaluate_normalized


def load_baseline(baseline):
    original = json.loads((baseline / "metrics.json").read_text(encoding="utf-8"))
    complete = json.loads((baseline / "complete.json").read_text(encoding="utf-8"))
    require(original["status"] == complete["status"] == "complete" and original["stage"] == "M8",
            "Completed original M8 required")
    hashes = dict(original["inputs_sha256"])
    hashes[str((baseline / "complete.json").resolve())] = sha256_file(baseline / "complete.json")
    for name, digest in complete["artifacts"].items():
        hashes[str((baseline / name).resolve())] = digest
    require(all(sha256_file(Path(path)) == digest for path, digest in hashes.items()), "Changed M8 source")
    require(all(sha256_file(Path(path)) == digest for path, digest in original["code_sha256"].items()),
            "Original estimator implementation changed")
    files = list(map(Path, original["inputs_sha256"]))
    pool_file = next(f for f in files if f.name == "pool.parquet" and "m7-twenty" in str(f))
    pool = pq.read_table(pool_file).to_pylist()
    terra = {}
    for f in files:
        if f.name == "judgments_llm.parquet":
            for row in pq.read_table(f).to_pylist():
                key = row["query_id"], row["candidate_column_id"]
                require(key not in terra, "Duplicate Terra pair")
                terra[key] = row["relevant"]
    semantic = pq.read_table(baseline / "judgments_semantic_llm.parquet").to_pylist()
    luna = {(r["query_id"], r["candidate_column_id"]): r["semantic_label"] for r in semantic}
    queue = next(f for f in files if f.name == "queue.sqlite")
    with closing(sqlite3.connect(f"file:{queue.resolve().as_posix()}?mode=ro", uri=True)) as db:
        human = {(q, col): (y, s) for q, col, y, s in db.execute(
            "SELECT t.query_id,t.candidate_id,f.label,f.semantic_label FROM tasks t JOIN final_judgments f USING(task_id)")}
    keys = [(p["query_id"], p["candidate_column_id"]) for p in pool]
    require(len(keys) == len(set(keys)) == len(terra) == len(luna) == len(semantic) == 8000,
            "Invalid pair counts")
    require(set(keys) == set(terra) == set(luna) and set(human) <= set(keys) and len(human) == 420,
            "Incomplete human or automatic labels")
    groups = [("G1" if terra[k] else "G2") if p["top10"] else ("G3" if terra[k] else "G4")
              for k, p in zip(keys, pool)]
    return original, hashes, pool, keys, groups, human, terra, luna


def run(baseline, output):
    if output.exists():
        raise FileExistsError(output)
    original, hashes, pool, keys, groups, human, terra, luna = load_baseline(baseline)
    result = dict(stage="M8-normalized", status="complete", created_at_utc=datetime.now(timezone.utc).isoformat(),
        code_commit_base=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        snapshot_sha256=original["snapshot_sha256"], population=8000, queries=20, audit_pairs=420,
        previous_metrics_sha256=sha256_file(baseline / "metrics.json"),
        conventions=dict(universe="Frozen 8000 query/candidate pairs; 400 candidates per query; no inference outside pool",
            primary_k=10, secondary_k=5, aggregation="Equal-weight macro over queries with at least one relevant candidate",
            normalized_score="mean_q T_qk/min(k,R_q)",
            aliases={"precision_normalized": "normalized_score", "capped_recall": "normalized_score", "f1_normalized": "normalized_score"},
            f1="Harmonic mean of equal normalized precision and capped recall equals their common value; not an independent metric",
            empty_queries="Certified zero-relevance queries excluded and reported separately; possibly-empty membership bounded conservatively",
            estimates="Raw plug-ins preserved. Projected plug-ins clip R then T to the physical region consistent with observed positives/negatives inside and outside top-k; no rounding",
            projection_bias="Projected points are descriptive and may be biased; confidence bounds never use projection",
            intervals="Same four human hypergeometric intervals per rubric; per-query capped denominators and macro endpoints propagated deterministically",
            coverage=original["conventions"]["coverage"], semantic_ppi=original["conventions"]["semantic_ppi"],
            ndcg="Unchanged from original M8, including raw/projected points and simultaneous intervals",
            method_change="User-requested after inspecting original M8 results; original protocol and outputs preserved",
            reference="Thakur et al., BEIR (NeurIPS 2021), Appendix G, https://arxiv.org/html/2104.08663v4#A7",
            model_calls=0, new_human_judgments=0), rubrics={})
    for j, (rubric, predictor) in enumerate((("joinability", terra), ("semantic_relevance", luna))):
        y = [human[k][j] if k in human else -1 for k in keys]
        est = AuditEstimator(groups, y, [predictor[k] for k in keys])
        require(est.strata == original["rubrics"][rubric]["base_intervals"], "Base confidence family changed")
        engines = {}
        for engine, old_ks in original["rubrics"][rubric]["engines"].items():
            engines[engine] = {}
            for k_str, old in old_ks.items():
                entry = evaluate_normalized(est, [p["query_id"] for p in pool],
                                            [p["ranks"][engine] or 0 for p in pool], int(k_str))
                previous = {q["query_id"]: q for q in old["per_query"]}
                for q in entry["per_query"]:
                    for method in ("llm", "ppi", "ht"):
                        require(q["estimates"][method]["R_raw"] == previous[q["query_id"]]["estimates"][method]["R_raw"],
                                "Original additive estimate changed")
                entry["ndcg_ci95_simultaneous"] = old["ci95_simultaneous"]["ndcg"]
                for method in ("llm", "ppi", "ht"):
                    entry["estimates"][method].update(ndcg_raw=old["estimates"][method]["ndcg"],
                        ndcg_projected=old["estimates"][method]["projected"]["ndcg"])
                entry["previous_ordinary_metrics"] = {key: value for key, value in old.items() if key != "per_query"}
                engines[engine][k_str] = entry
        result["rubrics"][rubric] = dict(base_intervals=est.strata,
            pool_total=original["rubrics"][rubric]["pool_total"], engines=engines)
    result["inputs_sha256"] = hashes
    result["code_sha256"] = {str(p): sha256_file(p) for p in map(Path,
        ["src/evaluation/normalized_estimators.py", "src/evaluation/normalized_metrics.py"])}
    require(all(sha256_file(Path(path)) == digest for path, digest in hashes.items()), "Input changed during recalculation")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "metrics.json", result)
    write_json(output / "complete.json", dict(stage="M8-normalized", status="complete",
        artifacts={"metrics.json": sha256_file(output / "metrics.json")}))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    r = run(a.baseline, a.output)
    print(json.dumps({"status": r["status"], "output": str(a.output)}))


if __name__ == "__main__":
    main()
