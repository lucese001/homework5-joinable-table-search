"""Independent count/Fraction verification and export of the selected M8 metrics."""
import argparse
from collections import Counter
import copy
import csv
from fractions import Fraction
import json
import math
from pathlib import Path

from src.data.pipeline import sha256_file
from src.evaluation.normalized_metrics import load_baseline


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    original, _, pool, keys, groups, human, terra, luna = load_baseline(a.baseline)
    r = json.loads((a.run / "metrics.json").read_text(encoding="utf-8"))
    complete = json.loads((a.run / "complete.json").read_text(encoding="utf-8"))
    assert sha256_file(a.run / "metrics.json") == complete["artifacts"]["metrics.json"]
    comparisons = 0

    def close(x, y):
        nonlocal comparisons
        comparisons += 1
        if x is None or y is None:
            assert x is None and y is None
        else:
            assert math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-10), (x, y)

    metric_rows, error_rows = [], []
    for j, (rubric, predictor) in enumerate((("joinability", terra), ("semantic_relevance", luna))):
        target = r["rubrics"][rubric]
        strata = {s["group"]: s for s in target["base_intervals"]}
        assert target["base_intervals"] == original["rubrics"][rubric]["base_intervals"]

        def bounds(domain):
            low = high = 0
            for name, g in strata.items():
                known = sum(human[keys[i]][j] for i in domain if groups[i] == name and keys[i] in human)
                unobs_inside = sum(1 for i in domain if groups[i] == name and keys[i] not in human)
                unobs_total = g["M"] - g["m"]
                low += known + max(0, g["L"] - g["x"] - (unobs_total - unobs_inside))
                high += known + min(g["U"] - g["x"], unobs_inside)
            return [low, high]

        def verify_errors(domain, recorded, scope):
            observed = [i for i in domain if keys[i] in human]
            cm = Counter(("TP" if predictor[keys[i]] else "FN") if human[keys[i]][j]
                         else ("FP" if predictor[keys[i]] else "TN") for i in observed)
            assert recorded["observed"] == {k: cm[k] for k in ("TP", "FP", "FN", "TN")}
            fp = fn = ht_positive = Fraction(0)
            for i in observed:
                g, key = strata[groups[i]], keys[i]
                factor = Fraction(g["M"], g["m"])
                fp += factor * predictor[key] * (1 - human[key][j])
                fn += factor * (1 - predictor[key]) * human[key][j]
                ht_positive += factor * human[key][j]
            predicted = sum(predictor[keys[i]] for i in domain)
            positive_domain = {i for i in domain if predictor[keys[i]]}
            tp_bounds, fn_bounds = bounds(positive_domain), bounds(domain - positive_domain)
            fp_bounds = [predicted - tp_bounds[1], predicted - tp_bounds[0]]
            error_bounds = [fp_bounds[i] + fn_bounds[i] for i in (0, 1)]
            for field, value in (("ht_false_positives", float(fp)), ("ht_false_negatives", float(fn)),
                                 ("ht_error_total", float(fp + fn)), ("ht_error_rate", float(fp + fn) / len(domain)),
                                 ("ppi_positive_from_errors", float(predicted - fp + fn))):
                close(value, recorded[field])
            for field, expected in (("false_positives_ci95", fp_bounds), ("false_negatives_ci95", fn_bounds),
                                    ("error_total_ci95", error_bounds)):
                for x, y in zip(expected, recorded[field]):
                    close(x, y)
            assert recorded["population"] == len(domain) and recorded["audited"] == len(observed)
            for x, y in zip([v / len(domain) for v in error_bounds], recorded["error_rate_ci95"]):
                close(x, y)
            error_rows.append(dict(rubric=rubric, scope=scope, population=len(domain), audited=len(observed),
                TP_observed=cm["TP"], FP_observed=cm["FP"], FN_observed=cm["FN"], TN_observed=cm["TN"],
                observed_disagreements=cm["FP"] + cm["FN"], ht_FP=float(fp), ht_FN=float(fn),
                ht_error_rate=float(fp + fn) / len(domain),
                error_ci_low=error_bounds[0] / len(domain), error_ci_high=error_bounds[1] / len(domain)))
            return predicted, float(predicted - fp + fn), float(ht_positive)

        verify_errors(set(range(8000)), target["judge_errors"], "whole_pool")
        for engine, entry in target["engines"].items():
            excluded = {"T07"} if rubric == "joinability" else set()
            domain = {i for i, row in enumerate(pool) if row["query_id"] not in excluded
                      and row["ranks"][engine] and row["ranks"][engine] <= 10}
            estimates = verify_errors(domain, entry["top10_judge_errors"], engine + "_precision_top10")
            precision = entry["precision_at_10"]
            denominator = 190 if rubric == "joinability" else 200
            assert precision["positions"] == denominator and precision["excluded_queries"] == sorted(excluded)
            row = dict(rubric=rubric, engine=engine, precision_queries=denominator // 10,
                       precision_positions=denominator, ndcg_queries=20)
            for method, point in zip(("llm", "ppi", "ht"), estimates):
                close(point / denominator, precision["estimates"][method]["precision_raw"])
                row["precision_" + method] = point / denominator
            for x, y in zip(bounds(domain), precision["relevant_total_ci95"]):
                close(x, y)
            for x, y in zip([v / denominator for v in bounds(domain)], precision["ci95_simultaneous"]):
                close(x, y)
            row["precision_ci_low"], row["precision_ci_high"] = precision["ci95_simultaneous"]
            old = original["rubrics"][rubric]["engines"][engine]["10"]
            ndcg = entry["ndcg_at_10"]
            assert ndcg["queries"] == 20 and ndcg["excluded_queries"] == []
            assert ndcg["ci95_simultaneous"] == old["ci95_simultaneous"]["ndcg"]
            for method in ("llm", "ppi", "ht"):
                close(ndcg["estimates"][method]["raw"], old["estimates"][method]["ndcg"])
                close(ndcg["estimates"][method]["projected"], old["estimates"][method]["projected"]["ndcg"])
                row["ndcg_" + method + "_raw"] = ndcg["estimates"][method]["raw"]
                row["ndcg_" + method + "_projected"] = ndcg["estimates"][method]["projected"]
            row["ndcg_ci_low"], row["ndcg_ci_high"] = ndcg["ci95_simultaneous"]
            metric_rows.append(row)
    for path, digest in r["inputs_sha256"].items():
        assert sha256_file(Path(path)) == digest, path
    a.output.mkdir(parents=True)
    public = copy.deepcopy(r)
    del public["inputs_sha256"]
    public["private_metrics_sha256"] = sha256_file(a.run / "metrics.json")
    (a.output / "metrics.json").write_text(json.dumps(public, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for name, rows in (("metrics.csv", metric_rows), ("errors.csv", error_rows)):
        with (a.output / name).open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    verification = dict(status="passed", independent_scalar_comparisons=comparisons,
        input_files_unchanged=len(r["inputs_sha256"]), metric_rows=len(metric_rows), error_rows=len(error_rows),
        method="Independent Fraction residual counts and domain-count interval arithmetic; shared source loader, no estimator calls",
        artifacts={name: sha256_file(a.output / name) for name in ("metrics.json", "metrics.csv", "errors.csv")})
    (a.output / "verification.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(verification))


if __name__ == "__main__":
    main()
