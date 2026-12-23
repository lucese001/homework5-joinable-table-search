"""Offline M8 update: completed head census plus the unchanged probability tail audit."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime, timezone
from fractions import Fraction
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.estimators import AuditEstimator, evaluate
from src.evaluation.final_metrics import precision_at_k
from src.evaluation.import_human import check_history, require, rows_by_id, state, verify_evidence
from src.evaluation.normalized_metrics import load_baseline
from src.evaluation.precision_intervals import normal_ppi_interval


def run(baseline, queue, output):
    baseline, queue, output = (Path(p).resolve() for p in (baseline, queue, output))
    if output.exists():
        raise FileExistsError(output)
    old, hashes, pool, keys, groups, human, terra, luna = load_baseline(baseline)
    hashes[str(queue)] = sha256_file(queue)
    manifest_path = queue.parent / "census_manifest.parquet"
    hashes[str(manifest_path)] = sha256_file(manifest_path)
    with closing(sqlite3.connect(queue.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        s = state(db)
        meta = json.loads(s["metadata"][0]["payload"])
        tasks, originals = rows_by_id(s["tasks"]), rows_by_id(s["judgments"])
        current = check_history(originals, s["revisions"], tasks)
        final = [dict(r) for r in db.execute("SELECT t.task_id,t.query_id,t.source_id,t.candidate_id,t.annotator,"
                 "f.label,f.semantic_label FROM tasks t JOIN final_judgments f USING(task_id)")]
    require(meta["stage"] == "top10_completion" and meta["dual_labels"], "Wrong supplementary queue")
    require(meta["snapshot_sha256"] == old["snapshot_sha256"], "Snapshot mismatch")
    require(sha256_file(Path(meta["source_audit"])) == meta["source_audit_sha256"], "Original audit changed")
    require(hashes[str(manifest_path)] == meta["census_manifest_sha256"], "Census manifest changed")
    require(len(final) == len(tasks) == len(originals) == meta["pairs"] == 270, "Census is incomplete")
    require(all((r["label"], r["semantic_label"]) == current[r["task_id"]][:2] for r in final), "Revision view mismatch")
    assignments = pq.read_table(manifest_path).to_pylist()
    require(Counter((r["query_id"], r["source_id"], r["candidate_column_id"], r["annotator"]) for r in assignments)
            == Counter((r["query_id"], r["source_id"], r["candidate_id"], r["annotator"]) for r in final),
            "Census assignment mismatch")
    head = {key for key, row in zip(keys, pool) if row["top10"]}
    added = {(r["query_id"], r["candidate_id"]): (r["label"], r["semantic_label"]) for r in final}
    require(len(added) == len(final) and set(added) == head - set(human), "Missing/duplicate/non-head pair")
    for name, stamp in meta["corpus_stamps"].items():
        stat = (Path(meta["lexical_path"]) / name).stat()
        require([stat.st_size, stat.st_mtime_ns] == stamp, "Attested corpus changed")
    receipts = verify_evidence(Path(meta["lexical_path"]), meta["human_session"], tasks,
                               [*originals.values(), *s["revisions"]])
    human.update(added)
    require(len(human) == 690 and len(head) == 481 and head <= set(human), "Incomplete union-head census")
    result = dict(stage="M8-after-top10-census", status="complete", created_at_utc=datetime.now(timezone.utc).isoformat(),
        snapshot_sha256=old["snapshot_sha256"], population=8000, queries=20, human_pairs=690,
        census_head=481, original_tail_audit=209, new_human_pairs=270, new_revisions=len(s["revisions"]),
        conventions=dict(precision="Fixed Q*k; exclude T07 only for joinability Precision at both k; all-query comparison retained",
            recall="Candidate-pool micro recall on all 20 queries, not corpus recall", f1="Micro F1 on all 20 queries",
            ndcg="Macro binary on all 20 queries; pool IDCG; retain raw and projected estimates",
            estimation="Exact head contribution plus original SRSWOR tail: census rho=1 in G1/G2; original rho in G3/G4",
            intervals="Exact hypergeometric bounds on G3/G4, alpha=.025 each; at least 95% simultaneous per rubric; no joint claim across rubrics",
            normal="Precision sensitivity only; zero observed tail residuals do not establish zero uncertainty",
            semantic_ppi=old["conventions"]["semantic_ppi"], model_calls=0), rubrics={})
    qids = [r["query_id"] for r in pool]
    flat, checks = [], 0
    for j, (rubric, predictor) in enumerate((("joinability", terra), ("semantic_relevance", luna))):
        est = AuditEstimator(groups, [human[key][j] if key in human else -1 for key in keys],
                             [predictor[key] for key in keys])
        for g in est.strata:
            previous = next(x for x in old["rubrics"][rubric]["base_intervals"] if x["group"] == g["group"])
            require(g["rho"] == (1 if g["group"] in ("G1", "G2") else previous["rho"]), "Audit design changed")
        total = dict(ppi=est.estimate(np.ones(8000)), ht=est.estimate(np.ones(8000), "ht"),
                     llm=est.estimate(np.ones(8000), "llm"), ci95=est.bounds(np.ones(8000)))
        target = dict(base_intervals=est.strata, pool_total=total, engines={})
        for engine in ("lexical", "semantic", "hybrid"):
            target["engines"][engine] = {}
            ranks = [r["ranks"][engine] or 0 for r in pool]
            for k in (10, 20):
                entry = evaluate(est, qids, ranks, k)
                selected, weights = precision_at_k(est, qids, ranks, k,
                    excluded=("T07",) if rubric == "joinability" else ())
                entry["selected_precision"] = selected
                entry["normal_precision_sensitivity"] = normal_ppi_interval(est, weights, selected["positions"])
                entry["audited_topk"] = sum(key in human for key, rank in zip(keys, ranks) if 0 < rank <= k)
                entry["idcg_identified_queries"] = [q["query_id"] for q in entry["per_query"]
                                                    if q["R_ci"][0] >= k or q["R_ci"][0] == q["R_ci"][1]]
                # Independent scalar/Fraction checks; no call to the estimator for reference totals.
                for domain, expected in ((None, total["ppi"]), (k, entry["estimates"]["ppi"]["T_raw"])):
                    reference = Fraction(0)
                    for row, key, group in zip(pool, keys, groups):
                        if domain is not None and not (row["ranks"][engine] and row["ranks"][engine] <= domain):
                            continue
                        reference += predictor[key]
                        if key in human:
                            rho = Fraction(1) if group in ("G1", "G2") else Fraction(
                                next(g["m"] for g in est.strata if g["group"] == group),
                                next(g["M"] for g in est.strata if g["group"] == group))
                            reference += Fraction(human[key][j] - predictor[key]) / rho
                    require(math.isclose(float(reference), expected, abs_tol=1e-10), "Independent PPI mismatch")
                    checks += 1
                if k == 10:
                    require(entry["audited_topk"] == entry["returned"], "Unaudited top-10")
                    known = sum(human[key][j] for key, rank in zip(keys, ranks) if 0 < rank <= k)
                    require(entry["T_ci"] == [known, known], "Census numerator has uncertainty")
                target["engines"][engine][str(k)] = entry
                point, ci = entry["estimates"]["ppi"], entry["ci95_simultaneous"]
                p = selected["estimates"]["ppi"]["precision_raw"]
                row = dict(rubric=rubric, engine=engine, k=k, returned=entry["returned"], audited=entry["audited_topk"],
                           precision_queries=len(selected["eligible_queries"]), ndcg_queries=20)
                for metric, value, bounds in (("ndcg", point["ndcg"], ci["ndcg"]),
                        ("precision", p, selected["ci95_simultaneous"]),
                        ("recall", point["pooled_recall"], ci["pooled_recall"]), ("f1", point["f1"], ci["f1"])):
                    row.update({metric: value, metric + "_low": bounds[0], metric + "_high": bounds[1]})
                flat.append(row)
        result["rubrics"][rubric] = target
    require(all(sha256_file(Path(p)) == digest for p, digest in hashes.items()), "Input changed during calculation")
    result["inputs_sha256"] = hashes
    result["verification"] = dict(supplementary_evidence_receipts=receipts, independent_point_checks=checks,
        original_audit_unchanged=True, all_heads_human=True, tail_probabilities_unchanged=True)
    output.mkdir(parents=True, exist_ok=False)
    (output / "metrics.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    with (output / "metrics.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(flat[0])); writer.writeheader(); writer.writerows(flat)
    (output / "complete.json").write_text(json.dumps(dict(status="complete", stage=result["stage"],
        verification=result["verification"], code_sha256=sha256_file(Path(__file__)),
        artifacts={name: sha256_file(output / name) for name in ("metrics.json", "metrics.csv")}), indent=2) + "\n", encoding="utf-8")
    for row in flat:
        print(json.dumps({key: value for key, value in row.items() if key not in ("precision_queries", "ndcg_queries")}, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.baseline, args.queue, args.output)
