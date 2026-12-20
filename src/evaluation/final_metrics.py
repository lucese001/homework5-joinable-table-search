"""Selected M8 protocol: ordinary P@10, one explicit exclusion, and NDCG@10."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

import numpy as np

from src.data.pipeline import sha256_file
from src.evaluation.estimators import AuditEstimator
from src.evaluation.import_human import require
from src.evaluation.metrics import write_json
from src.evaluation.normalized_metrics import load_baseline


def precision_at_k(estimator, query_ids, ranks, k=10, excluded=()):
    qids, ranks = np.asarray(query_ids), np.asarray(ranks, dtype=float)
    queries, excluded = set(query_ids), set(excluded)
    if (qids.shape != estimator.groups.shape or ranks.shape != qids.shape
            or type(k) is not int or k < 1 or not excluded <= queries
            or not queries - excluded or not np.isfinite(ranks).all()
            or (ranks < 0).any() or (ranks != np.floor(ranks)).any()):
        raise ValueError("Invalid query/rank frame or exclusion")
    for q in queries:
        present = ranks[(qids == q) & (ranks > 0)]
        if len(present) != len(set(present)):
            raise ValueError("Duplicate ranks within query")
    weights = ((ranks > 0) & (ranks <= k) & ~np.isin(qids, list(excluded))).astype(float)
    denominator = k * len(queries - excluded)
    bounds = estimator.bounds(weights)
    return dict(k=k, eligible_queries=sorted(queries - excluded), excluded_queries=sorted(excluded),
        positions=denominator, returned=int(weights.sum()), relevant_total_ci95=bounds,
        ci95_simultaneous=[x / denominator for x in bounds],
        estimates={m: dict(relevant_total_raw=estimator.estimate(weights, m),
                           precision_raw=estimator.estimate(weights, m) / denominator)
                   for m in ("llm", "ppi", "ht")}), weights


def judge_errors(estimator, domain=None):
    """Direct HT error indicators, consistent with the residual used by PPI."""
    w = np.ones(len(estimator.human)) if domain is None else estimator.weights(domain)
    if not np.isin(w, [0, 1]).all() or not w.sum():
        raise ValueError("Nonempty indicator domain required")
    obs = estimator.observed & (w > 0)
    f, y, rho = estimator.prediction[obs], estimator.human[obs], estimator.rho[obs]
    observed = dict(TP=int(np.sum((f == 1) & (y == 1))), FP=int(np.sum((f == 1) & (y == 0))),
                    FN=int(np.sum((f == 0) & (y == 1))), TN=int(np.sum((f == 0) & (y == 0))))
    FP, FN = float(np.sum(f * (1 - y) / rho)), float(np.sum((1 - f) * y / rho))
    predicted_positive = float(w @ estimator.prediction)
    tp_bounds = estimator.bounds(w * estimator.prediction)
    fp_bounds = [predicted_positive - tp_bounds[1], predicted_positive - tp_bounds[0]]
    fn_bounds = estimator.bounds(w * (1 - estimator.prediction))
    error_bounds = [fp_bounds[i] + fn_bounds[i] for i in (0, 1)]
    size, sample = int(w.sum()), int(obs.sum())
    corrected = predicted_positive - FP + FN
    require(np.isclose(corrected, estimator.estimate(w, "ppi")), "Error correction differs from PPI")
    return dict(population=size, audited=sample, observed=observed,
        observed_disagreements=observed["FP"] + observed["FN"],
        observed_error_rate=(observed["FP"] + observed["FN"]) / sample if sample else None,
        ht_false_positives=FP, ht_false_negatives=FN, ht_error_total=FP + FN,
        false_positives_ci95=fp_bounds, false_negatives_ci95=fn_bounds,
        error_total_ci95=error_bounds, ht_error_rate=(FP + FN) / size,
        error_rate_ci95=[x / size for x in error_bounds],
        ht_accuracy=1 - (FP + FN) / size,
        accuracy_ci95=[1 - error_bounds[1] / size, 1 - error_bounds[0] / size],
        predicted_positive=predicted_positive, ppi_positive_from_errors=corrected,
        complement_of_ht_true_positives=predicted_positive - estimator.estimate(w * estimator.prediction, "ht"),
        method="FP=sum_audit w*f*(1-Y)/rho; FN=sum_audit w*(1-f)*Y/rho; true-positive PPI correction = known predicted positives-FP+FN")


def run(baseline, output):
    if output.exists():
        raise FileExistsError(output)
    old, hashes, pool, keys, groups, human, terra, luna = load_baseline(baseline)
    result = dict(stage="M8-selected-metrics", status="complete", created_at_utc=datetime.now(timezone.utc).isoformat(),
        code_commit_base=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        snapshot_sha256=old["snapshot_sha256"], universe=8000, audit_pairs=420,
        conventions=dict(metrics=["precision_at_10", "ndcg_at_10"], precision="Ordinary macro precision; fixed ten positions/query; missing results zero",
            precision_exclusions={"joinability": ["T07"], "semantic_relevance": []},
            exclusion_reason="T07 North American Numbering Plan has about one expected joinable candidate; excluded only from joinability P@10",
            exclusion_stage="Explicit user choice after inspecting results, not preregistered; original audits/groups/probabilities unchanged",
            ndcg="Original macro binary NDCG@10 on all 20 queries, including T07; raw and projected estimates retained",
            error_scope="Whole 8000-pair pool and all 420 human audit pairs; separately, each precision top-10 domain",
            error_estimator="Direct HT of false-positive and false-negative indicators; same residual correction as PPI",
            previous_error_estimator="Earlier chat used known predicted positives minus HT true positives for Luna FP. That alternative gives different point estimates; direct HT is used consistently here.",
            coverage=old["conventions"]["coverage"], semantic_ppi=old["conventions"]["semantic_ppi"],
            intervals="Original four human base intervals per rubric, deterministically propagated; no new tests",
            model_calls=0, new_human_judgments=0), rubrics={})
    qids = [p["query_id"] for p in pool]
    for j, (rubric, predictor) in enumerate((("joinability", terra), ("semantic_relevance", luna))):
        e = AuditEstimator(groups, [human[k][j] if k in human else -1 for k in keys], [predictor[k] for k in keys])
        require(e.strata == old["rubrics"][rubric]["base_intervals"], "Original interval family changed")
        target = dict(base_intervals=e.strata, pool_total=old["rubrics"][rubric]["pool_total"],
                      judge_errors=judge_errors(e), engines={})
        for engine in ("lexical", "semantic", "hybrid"):
            precision, weights = precision_at_k(e, qids, [p["ranks"][engine] or 0 for p in pool],
                                                excluded=("T07",) if rubric == "joinability" else ())
            ndcg_old = old["rubrics"][rubric]["engines"][engine]["10"]
            ndcg = dict(k=10, queries=20, excluded_queries=[],
                ci95_simultaneous=ndcg_old["ci95_simultaneous"]["ndcg"],
                estimates={m: dict(raw=ndcg_old["estimates"][m]["ndcg"],
                    projected=ndcg_old["estimates"][m]["projected"]["ndcg"],
                    unstable_queries=ndcg_old["estimates"][m]["unstable_queries"])
                    for m in ("llm", "ppi", "ht")})
            target["engines"][engine] = dict(precision_at_10=precision, ndcg_at_10=ndcg,
                top10_judge_errors=judge_errors(e, weights),
                previous_all_queries_precision=ndcg_old["estimates"]["ppi"]["precision"])
        result["rubrics"][rubric] = target
    result["inputs_sha256"] = hashes
    result["code_sha256"] = {str(p): sha256_file(p) for p in map(Path, ["src/evaluation/final_metrics.py"])}
    require(all(sha256_file(Path(path)) == digest for path, digest in hashes.items()), "Input changed during calculation")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "metrics.json", result)
    write_json(output / "complete.json", dict(status="complete", stage=result["stage"],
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
