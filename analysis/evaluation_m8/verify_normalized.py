"""Independent scalar checks and aggregate export for normalized M8."""
import argparse
import copy
import csv
from fractions import Fraction
import json
import math
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    r = json.loads((a.run / "metrics.json").read_text(encoding="utf-8"))
    complete = json.loads((a.run / "complete.json").read_text(encoding="utf-8"))
    assert sha256_file(a.run / "metrics.json") == complete["artifacts"]["metrics.json"]
    for path, digest in r["inputs_sha256"].items():
        assert sha256_file(Path(path)) == digest, path
    files = list(map(Path, r["inputs_sha256"]))
    pool_file = next(f for f in files if f.name == "pool.parquet" and "m7-twenty" in str(f))
    pool = pq.read_table(pool_file).to_pylist()
    keys = [(x["query_id"], x["candidate_column_id"]) for x in pool]
    terra = {}
    for f in files:
        if f.name == "judgments_llm.parquet":
            terra.update({(x["query_id"], x["candidate_column_id"]): x["relevant"] for x in pq.read_table(f).to_pylist()})
    semantic_file = next(f for f in files if f.name == "judgments_semantic_llm.parquet")
    luna = {(x["query_id"], x["candidate_column_id"]): x["semantic_label"] for x in pq.read_table(semantic_file).to_pylist()}
    queue = next(f for f in files if f.name == "queue.sqlite")
    with sqlite3.connect(f"file:{queue.resolve().as_posix()}?mode=ro", uri=True) as db:
        human = {(q, col): (y, s) for q, col, y, s in db.execute(
            "SELECT t.query_id,t.candidate_id,f.label,f.semantic_label FROM tasks t JOIN final_judgments f USING(task_id)")}
    groups = [("G1" if terra[k] else "G2") if row["top10"] else ("G3" if terra[k] else "G4")
              for k, row in zip(keys, pool)]
    checked, records = 0, []

    def close(x, y):
        nonlocal checked
        checked += 1
        if x is None or y is None:
            assert x is None and y is None, (x, y)
        else:
            assert math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-10), (x, y)

    for j, (rubric, predictor) in enumerate((("joinability", terra), ("semantic_relevance", luna))):
        target = r["rubrics"][rubric]
        strata = {s["group"]: s for s in target["base_intervals"]}

        def point(method, members):
            total = Fraction(0)
            for index in members:
                key, g = keys[index], strata[groups[index]]
                v = Fraction(predictor[key]) if method != "ht" else Fraction(0)
                if key in human and method != "llm":
                    v += Fraction(g["M"], g["m"]) * (human[key][j] - (predictor[key] if method == "ppi" else 0))
                total += v
            return float(total)

        def bounds(members):
            # Independent indicator-domain counting, without sorted-weight implementation.
            lo = hi = 0
            for name, g in strata.items():
                known = sum(human[keys[i]][j] for i in members if groups[i] == name and keys[i] in human)
                unseen_inside = sum(1 for i in members if groups[i] == name and keys[i] not in human)
                unseen_total = g["M"] - g["m"]
                lo += known + max(0, g["L"] - g["x"] - (unseen_total - unseen_inside))
                hi += known + min(g["U"] - g["x"], unseen_inside)
            return [lo, hi]

        for engine, ks in target["engines"].items():
            for k_str, entry in ks.items():
                k = int(k_str)
                assert entry["known_positive_queries"] == 20 and entry["possibly_empty_queries"] == entry["known_empty_queries"] == 0
                aggregate = {m: {"raw": [], "projected": []} for m in ("llm", "ppi", "ht")}
                per_ci, saturated_members = [], set()
                for query in entry["per_query"]:
                    qid = query["query_id"]
                    domain = {i for i, row in enumerate(pool) if row["query_id"] == qid}
                    top = {i for i in domain if pool[i]["ranks"][engine] and pool[i]["ranks"][engine] <= k}
                    rb, tb = bounds(domain), bounds(top)
                    for x, y in zip(rb, query["R_ci"]):
                        close(x, y)
                    for x, y in zip(tb, query["T_ci"]):
                        close(x, y)
                    ci = [tb[0] / min(k, rb[1]), min(1, tb[1] / min(k, max(1, rb[0])))]
                    for x, y in zip(ci, query["normalized_ci95"]):
                        close(x, y)
                    per_ci.append((rb[0] >= k, ci))
                    if rb[0] >= k:
                        saturated_members.update(top)
                    positives = sum(human[keys[i]][j] for i in domain if keys[i] in human)
                    negatives = sum(1 - human[keys[i]][j] for i in domain if keys[i] in human)
                    top_pos = sum(human[keys[i]][j] for i in top if keys[i] in human)
                    top_neg = sum(1 - human[keys[i]][j] for i in top if keys[i] in human)
                    for method in ("llm", "ppi", "ht"):
                        R, T = point(method, domain), point(method, top)
                        expected = query["estimates"][method]
                        close(R, expected["R_raw"])
                        close(T, expected["T_raw"])
                        Rp = R if method == "llm" else max(positives, min(len(domain) - negatives, R))
                        if method == "llm":
                            Tp = T
                        else:
                            outside_max = len(domain - top) - negatives + top_neg
                            bottom = max(top_pos, Rp - outside_max)
                            ceiling = min(len(top) - top_neg, Rp - positives + top_pos)
                            Tp = max(bottom, min(ceiling, T))
                        denominator = k if method != "llm" and rb[0] >= k else min(k, R)
                        raw = T / denominator if denominator > 0 else None
                        projected = Tp / min(k, Rp) if Rp > 0 else None
                        for x, field in ((Rp, "R_projected"), (Tp, "T_projected"),
                                         (raw, "normalized_raw"), (projected, "normalized_projected")):
                            close(x, expected[field])
                        aggregate[method]["raw"].append(raw)
                        aggregate[method]["projected"].append(projected)
                all_top = {i for i, row in enumerate(pool) if row["ranks"][engine] and row["ranks"][engine] <= k}
                sb = bounds(saturated_members)
                ordinary = bounds(all_top)
                lower = max(sum(b[0] for _, b in per_ci) / 20, ordinary[0] / (20 * k),
                            (sb[0] / k + sum(b[0] for sat, b in per_ci if not sat)) / 20)
                upper = min(sum(b[1] for _, b in per_ci) / 20,
                            (sb[1] / k + sum(b[1] for sat, b in per_ci if not sat)) / 20)
                close(lower, entry["normalized_ci95_simultaneous"][0])
                close(upper, entry["normalized_ci95_simultaneous"][1])
                row = dict(rubric=rubric, engine=engine, k=k)
                for method, points in aggregate.items():
                    for kind, vals in points.items():
                        expected = sum(vals) / 20 if all(v is not None for v in vals) else None
                        close(expected, entry["estimates"][method]["normalized_" + kind])
                        row[f"normalized_{method}_{kind}"] = expected
                    for metric in ("precision_normalized", "capped_recall", "f1_normalized"):
                        row[f"{metric}_{method}_projected"] = row[f"normalized_{method}_projected"]
                    previous = entry["previous_ordinary_metrics"]["estimates"][method]
                    close(entry["estimates"][method]["ndcg_raw"], previous["ndcg"])
                    close(entry["estimates"][method]["ndcg_projected"], previous["projected"]["ndcg"])
                    row[f"ndcg_{method}_raw"] = entry["estimates"][method]["ndcg_raw"]
                    row[f"ndcg_{method}_projected"] = entry["estimates"][method]["ndcg_projected"]
                row["normalized_ci_low"], row["normalized_ci_high"] = entry["normalized_ci95_simultaneous"]
                row["ndcg_ci_low"], row["ndcg_ci_high"] = entry["ndcg_ci95_simultaneous"]
                assert entry["ndcg_ci95_simultaneous"] == entry["previous_ordinary_metrics"]["ci95_simultaneous"]["ndcg"]
                records.append(row)
    for path, digest in r["inputs_sha256"].items():
        assert sha256_file(Path(path)) == digest, path
    a.output.mkdir(parents=True)
    public = copy.deepcopy(r)
    del public["inputs_sha256"]
    for target in public["rubrics"].values():
        for ks in target["engines"].values():
            for entry in ks.values():
                del entry["per_query"]
    public["private_metrics_sha256"] = sha256_file(a.run / "metrics.json")
    (a.output / "metrics.json").write_text(json.dumps(public, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (a.output / "metrics.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    verification = dict(status="passed", independent_scalar_comparisons=checked,
        input_files_unchanged=len(r["inputs_sha256"]), public_rows=len(records),
        all_queries_known_positive=True, private_metrics_sha256=sha256_file(a.run / "metrics.json"),
        method="Independent Fraction point estimates and count-domain interval arithmetic; no estimator calls",
        artifacts={name: sha256_file(a.output / name) for name in ("metrics.json", "metrics.csv")})
    (a.output / "verification.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(verification))


if __name__ == "__main__":
    main()
