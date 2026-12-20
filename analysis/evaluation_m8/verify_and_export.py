"""Independent scalar/Fraction verification and aggregate export of an M8 run.

No calls to the estimator implementation; human rows remain private.
"""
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
    r = json.loads((a.run / "metrics.json").read_text(encoding="utf-8"))
    if a.output.exists():
        raise FileExistsError(a.output)
    for path, digest in r["inputs_sha256"].items():
        assert sha256_file(Path(path)) == digest, path
    c = json.loads((a.run / "complete.json").read_text(encoding="utf-8"))
    for name, digest in c["artifacts"].items():
        assert sha256_file(a.run / name) == digest, name
    files = list(map(Path, r["inputs_sha256"]))
    pool_file = next(f for f in files if f.name == "pool.parquet" and "m7-twenty" in str(f))
    pool = pq.read_table(pool_file).to_pylist()
    terra = {}
    for f in files:
        if f.name == "judgments_llm.parquet":
            terra.update({(x["query_id"], x["candidate_column_id"]): x["relevant"] for x in pq.read_table(f).to_pylist()})
    luna = {(x["query_id"], x["candidate_column_id"]): x["semantic_label"]
            for x in pq.read_table(a.run / "judgments_semantic_llm.parquet").to_pylist()}
    queue = next(f for f in files if f.name == "queue.sqlite")
    with sqlite3.connect(f"file:{queue.resolve().as_posix()}?mode=ro", uri=True) as db:
        human = {(q, col): (y, s) for q, col, y, s in db.execute(
            "SELECT t.query_id,t.candidate_id,f.label,f.semantic_label FROM tasks t JOIN final_judgments f USING(task_id)")}
    checked = 0

    def close(x, y):
        nonlocal checked
        checked += 1
        if x is None or y is None:
            assert x is None and y is None, (x, y)
        else:
            assert math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-10), (x, y)

    def ideal(total, k):
        total = min(k, max(0, total))
        return sum(min(1, max(0, total - j + 1)) / math.log2(j + 1) for j in range(1, k + 1))

    records = []
    for ri, rubric in enumerate(("joinability", "semantic_relevance")):
        target = r["rubrics"][rubric]
        strata = {s["group"]: s for s in target["base_intervals"]}
        predictor = terra if ri == 0 else luna

        def point(method, query=None, engine=None, k=None, dcg=False):
            total = 0.0 if dcg else Fraction(0)
            for row in pool:
                if query is not None and row["query_id"] != query:
                    continue
                rank = row["ranks"][engine] if engine else None
                if engine and (rank is None or rank > k):
                    continue
                key = row["query_id"], row["candidate_column_id"]
                f = predictor[key]
                g = ("G1" if terra[key] else "G2") if row["top10"] else ("G3" if terra[key] else "G4")
                s = strata[g]
                v = Fraction(f) if method != "ht" else Fraction(0)
                if method != "llm" and key in human:
                    v += Fraction(s["M"], s["m"]) * (human[key][ri] - (f if method == "ppi" else 0))
                total += float(v) / math.log2(rank + 1) if dcg else v
            return float(total)

        for engine, ks in target["engines"].items():
            for k_str, entry in ks.items():
                k = int(k_str)
                record = dict(rubric=rubric, engine=engine, k=k)
                for method, values in entry["estimates"].items():
                    R, T = point(method), point(method, engine=engine, k=k)
                    close(R, values["R_raw"])
                    close(T, values["T_raw"])
                    close(T / (20 * k), values["precision"])
                    close(T / R if R > 0 else None, values["pooled_recall"])
                    close(2 * T / (20 * k + R) if 20 * k + R > 0 else None, values["f1"])
                    ndcgs = []
                    for q in entry["per_query"]:
                        qid = q["query_id"]
                        rq, d = point(method, query=qid), point(method, query=qid, engine=engine, k=k, dcg=True)
                        close(rq, q["estimates"][method]["R_raw"])
                        close(d, q["estimates"][method]["DCG_raw"])
                        positives = sum(y[ri] for key, y in human.items() if key[0] == qid)
                        I = ideal(k if method != "llm" and (positives >= k or q["R_ci"][0] >= k) else rq, k)
                        n = d / I if I else (0.0 if d == 0 and rq == 0 else None)
                        close(n, q["estimates"][method]["ndcg_raw"])
                        ndcgs.append(n)
                    close(sum(ndcgs) / 20 if all(n is not None for n in ndcgs) else None, values["ndcg"])
                    for metric in ("precision", "pooled_recall", "f1", "ndcg"):
                        record[f"{metric}_{method}_raw"] = values[metric]
                        record[f"{metric}_{method}_projected"] = values["projected"][metric]
                for metric, ci in entry["ci95_simultaneous"].items():
                    record[f"{metric}_ci_low"], record[f"{metric}_ci_high"] = ci if ci is not None else (None, None)
                records.append(record)
    for path, digest in r["inputs_sha256"].items():
        assert sha256_file(Path(path)) == digest, path
    a.output.mkdir(parents=True)
    public = copy.deepcopy(r)
    del public["inputs_sha256"]
    for rubric in public["rubrics"].values():
        for ks in rubric["engines"].values():
            for entry in ks.values():
                del entry["per_query"]
    public["private_metrics_sha256"] = sha256_file(a.run / "metrics.json")
    (a.output / "metrics.json").write_text(json.dumps(public, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (a.output / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)
    report = dict(status="passed", independent_scalar_comparisons=checked,
        input_files_unchanged=len(r["inputs_sha256"]), public_rows=len(records),
        private_metrics_sha256=sha256_file(a.run / "metrics.json"),
        public_artifacts={name: sha256_file(a.output / name) for name in ("metrics.json", "metrics.csv")},
        method="Independent scalar Fraction arithmetic from original pool, predictions and final SQLite labels; no estimator calls")
    (a.output / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
