"""M6: original-cell evidence, frozen four-shot Batch judgment of all test pairs."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from random import Random
import sqlite3
import subprocess
from time import perf_counter
import uuid

import psutil
import pyarrow as pa
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.build_pools import write_new
from src.evaluation.human import Queue, Review
from src.evaluation.judge_batches import collect, load, lock, next_requests, request_rows, save, submit
from src.evaluation.judge_inputs import body, column_evidence
from src.evaluation.pilot import bound
from src.semantic.openai_embeddings import OpenAI, api_key


JUDGMENTS = pa.schema([("query_id", pa.string()), ("candidate_column_id", pa.string()),
    ("table_id", pa.string()), ("relevant", pa.int8()), ("status", pa.string()),
    ("model", pa.string()), ("attempt", pa.int8()), ("custom_id", pa.string()),
    ("batch_id", pa.string()), ("response_id", pa.string()), ("request_id", pa.string()),
    ("source_evidence_sha256", pa.string()), ("candidate_evidence_sha256", pa.string()),
    ("examples_sha256", pa.string()), ("prompt_sha256", pa.string())])


def verify_inputs(output, manifest):
    for name, digest in manifest["artifacts"].items():
        if sha256_file(output / name) != digest:
            raise ValueError("Immutable M6 artifact changed: " + name)
    for path, digest in manifest["immutable_sources"].items():
        if sha256_file(Path(path)) != digest:
            raise ValueError("Frozen source changed: " + Path(path).name)
    lexical = Path(manifest["lexical_path"])
    for name, stamp in manifest["corpus_stamps"].items():
        stat = (lexical / name).stat()
        if [stat.st_size, stat.st_mtime_ns] != stamp:
            raise ValueError("Corpus changed during evaluation: " + name)


def digest(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), text


def pack(prompt, source, candidates, examples, config, attempt):
    """Keep the frozen context tier and at most ten distinct columns per request."""
    group = []
    for candidate in candidates:
        proposed = body(prompt, source, [*group, candidate], examples,
                        max_output_tokens=config["max_output_tokens"] * attempt)
        try:
            bound({"body": proposed}, config)
        except ValueError:
            if not group:
                raise
            yield body(prompt, source, group, examples, max_output_tokens=config["max_output_tokens"] * attempt)
            group = [candidate]
            bound({"body": body(prompt, source, group, examples,
                max_output_tokens=config["max_output_tokens"] * attempt)}, config)
        else:
            group.append(candidate)
        if len(group) == 10:
            yield body(prompt, source, group, examples, max_output_tokens=config["max_output_tokens"] * attempt)
            group = []
    if group:
        yield body(prompt, source, group, examples, max_output_tokens=config["max_output_tokens"] * attempt)


def prepare(root, generation, pilot, queue, output, *, base_run=None):
    if output.exists():
        raise FileExistsError(output)
    started = perf_counter()
    freeze = load(pilot / "frozen.json")
    frozen = load(pilot / "manifest.json")
    config = frozen["config"]
    if freeze.get("status") != "frozen" or freeze["chosen_arm"] != 4:
        raise ValueError("M5 four-shot freeze required")
    checks = {pilot / "manifest.json": freeze["manifest_sha256"],
        pilot / "pilot-report.json": freeze["report_sha256"], pilot / "prompt.txt": freeze["prompt_sha256"],
        root / "config/evaluation.json": freeze["final_config_sha256"],
        root / "config/evaluation_pilot.json": freeze["final_examples_config_sha256"]}
    checks.update({pilot / name: value for name, value in frozen["artifacts"].items()})
    main = load(root / "config/evaluation.json")
    if main["judge"]["final_fewshot_count"] != 4 or main["judge"]["model"] != frozen["model"]:
        raise ValueError("Final judge configuration mismatch")
    m4 = load(generation / "complete.json")
    expected_m4 = m4.get("reused_base_complete_sha256") if base_run else sha256_file(generation / "complete.json")
    if (m4.get("status") != "complete" or not m4.get("m4_complete")
            or expected_m4 != frozen["m4_complete_sha256"]):
        raise ValueError("M4 provenance mismatch")
    checks[generation / "complete.json"] = sha256_file(generation / "complete.json")
    checks[pilot / "frozen.json"] = sha256_file(pilot / "frozen.json")
    checks.update({generation / name: value["sha256"] for name, value in m4["artifacts"].items()})
    for path, value in checks.items():
        if sha256_file(path) != value:
            raise ValueError("Frozen input changed: " + path.name)
    pool = pq.read_table(generation / "pool.parquet").to_pylist()
    queries = {r["query_id"]: r for r in pq.read_table(generation / "queries.parquet").to_pylist()}
    development = {(r["query_id"], r["candidate_column_id"]) for r in
                   pq.read_table(generation / "development.parquet").to_pylist()}
    pairs = {(r["query_id"], r["candidate_column_id"]) for r in pool}
    target_pairs = 2000
    if base_run:
        base_manifest, base_complete = load(base_run/"manifest.json"),load(base_run/"complete.json")
        verify_inputs(base_run,base_manifest)
        for name,key in (("judgments_llm.parquet","judgments_sha256"),("judgments_llm.jsonl","judgments_jsonl_sha256")):
            if sha256_file(base_run/name) != base_complete[key]:
                raise ValueError("Base predictions changed")
            checks[base_run/name] = base_complete[key]
        checks[base_run/"complete.json"] = sha256_file(base_run/"complete.json")
        old = pq.read_table(base_run/"judgments_llm.parquet").to_pylist()
        old_pairs = {(r["query_id"],r["candidate_column_id"]) for r in old}
        old_ids = {q for q,c in old_pairs}
        if (len(queries)!=20 or len(pool)!=8000 or len(old)!=2000 or len(old_pairs)!=2000
                or base_complete.get("status")!="complete" or not old_pairs<=pairs
                or base_manifest["m5_freeze_sha256"] != sha256_file(pilot/"frozen.json")
                or any(r["status"]!="judged" or r["relevant"] not in (0,1) for r in old)):
            raise ValueError("Invalid extension or base predictions")
        pool = [r for r in pool if r["query_id"] not in old_ids]
        queries = {k:v for k,v in queries.items() if k not in old_ids}
        pairs = {(r["query_id"],r["candidate_column_id"]) for r in pool}
        target_pairs = 6000
    if (len(pool) != target_pairs or len(pairs) != target_pairs or pairs & development or len(queries) != target_pairs//400
            or Counter(r["query_id"] for r in pool) != {q: 400 for q in queries}):
        raise ValueError("Expected exactly five unchanged pools of 400, outside development")
    examples = {}
    for attempt in (1, 2):
        templates = request_rows(pilot / f"requests-{attempt}.jsonl")
        samples = [json.loads(t["body"]["input"][1]["content"])["examples"] for t in templates]
        if not samples or any(sample != samples[0] for sample in samples):
            raise ValueError("Inconsistent frozen examples")
        examples[attempt] = samples[0]
        if len(samples[0]) != 4 or Counter(e["relevant"] for e in samples[0]) != {0: 2, 1: 2}:
            raise ValueError("Exactly two positive and two negative examples required")
        if templates[0]["body"]["input"][0]["content"] != (pilot / "prompt.txt").read_text(encoding="utf-8"):
            raise ValueError("Frozen prompt differs from submitted M5 request")
    review = Review(Queue(queue))
    if review.meta["m4_complete_sha256"] != frozen["m4_complete_sha256"]:
        review.store.close()
        raise ValueError("Evidence store belongs to another snapshot")
    output.mkdir(parents=True, exist_ok=False)
    targets = [{"query_id": r["query_id"], "source_id": queries[r["query_id"]]["column_id"],
        "candidate_column_id": r["candidate_column_id"], "table_id": r["table_id"]}
        for r in sorted(pool, key=lambda r: (r["query_id"], r["candidate_column_id"]))]
    write_new(output / "targets.json", targets)
    request_queries, reservations, lengths = {}, {}, {}
    rss = []
    try:
        review.check()
        with closing(sqlite3.connect(output / "evidence.sqlite")) as db, db:
            db.execute("""CREATE TABLE evidence(attempt INTEGER,column_id TEXT,payload TEXT NOT NULL,
                sha256 TEXT NOT NULL,PRIMARY KEY(attempt,column_id)) WITHOUT ROWID""")
            def evidence(oid, attempt, settings):
                old = db.execute("SELECT payload FROM evidence WHERE attempt=? AND column_id=?", (attempt, oid)).fetchone()
                if old:
                    return json.loads(old[0])
                value = column_evidence(review.store, oid, settings)
                hashed, text = digest(value)
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)", (attempt, oid, text, hashed))
                return value
            for attempt in (1, 2):
                settings = dict(config)
                if attempt == 2:
                    settings.update(max_cell_characters=1024, max_complete_distinct_values=200)
                reserved, count = 0., 0
                with (output / f"requests-{attempt}.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
                    for qid, query in sorted(queries.items()):
                        source = evidence(query["column_id"], attempt, settings)
                        chosen = [r for r in targets if r["query_id"] == qid]
                        Random(f"{config['candidate_order_seed']}:{qid}:test").shuffle(chosen)
                        def candidates():
                            for row in chosen:
                                column = review.store.column(row["candidate_column_id"])
                                if (column["table_id"] != row["table_id"] or column["table_id"] == query["table_id"]
                                        or column["distinct_count"] <= 0):
                                    raise ValueError("Ineligible test candidate")
                                yield evidence(row["candidate_column_id"], attempt, settings)
                        for index, request_body in enumerate(pack((pilot / "prompt.txt").read_text(encoding="utf-8"),
                                source, candidates(), examples[attempt], config, attempt)):
                            cid = f"a{attempt}-shot4-{qid}_{index:03d}"
                            row = {"custom_id": cid, "method": "POST", "url": "/v1/responses", "body": request_body}
                            reserved += bound(row, config)["reserved_usd"]
                            request_queries[cid] = qid
                            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                            count += 1
                        db.commit()
                        rss.append(psutil.Process().memory_info().rss)
                        print(f"M6 evidence: attempt {attempt}, {qid}, 400 candidates", flush=True)
                reservations[str(attempt)] = reserved
                lengths[str(attempt)] = count
            review.check()
        (output / "prompt.txt").write_bytes((pilot / "prompt.txt").read_bytes())
        write_new(output / "examples.json", {str(a): e for a, e in examples.items()})
        for attempt in (1, 2):
            observed = []
            for request in request_rows(output / f"requests-{attempt}.jsonl"):
                payload = json.loads(request["body"]["input"][1]["content"])
                observed.extend((request_queries[request["custom_id"]], c["column_id"]) for c in payload["candidates"])
            if len(observed) != target_pairs or len(set(observed)) != target_pairs or set(observed) != pairs:
                raise ValueError("Prepared requests differ from frozen test pairs")
        code_root = Path(__file__).resolve().parents[2]
        manifest = {"stage": "M6", "status": "prepared", "model": frozen["model"], "arms": [4],
            "reasoning": "low", "config": config, "target_pairs": target_pairs, "query_count": len(queries),
            "m5_freeze_sha256": sha256_file(pilot / "frozen.json"), "snapshot_sha256": m4["snapshot_sha256"],
            "immutable_sources": {str(p.resolve()): h for p, h in checks.items()},
            "lexical_path": str(review.store.path.resolve()), "corpus_stamps": review.meta["corpus_stamps"],
            "request_queries": request_queries, "request_counts": lengths, "reservations": reservations,
            "maximum_reserved_usd_including_one_retry": sum(reservations.values()),
            "m5_pilot_total_base_usd": freeze["total_pilot_base_usd"],
            "m5_linear_test_cost_projection_usd": load(pilot / "pilot-report.json")["projection_2000_pairs"]["4"]["linear_pilot_times_50_including_retries"]["base_usd"],
            "cost_scope": f"{target_pairs} authorized pairs; at most one retry of unresolved cases; M5 pilot cap does not apply to M6",
            "prompt_sha256": freeze["prompt_sha256"], "candidate_order_seed": config["candidate_order_seed"],
            "max_candidates_per_request": 10, "no_join_explanations": True,
            "preparation_elapsed_seconds": perf_counter() - started, "observed_rss_bytes": max(rss),
            "code_commit_base": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=code_root, text=True).strip(),
            "code_sha256": {name: sha256_file(code_root / name) for name in (
                "src/evaluation/annotation_run.py", "src/evaluation/judge_batches.py", "src/evaluation/judge_inputs.py")},
            "artifacts": {p.name: sha256_file(p) for p in output.iterdir() if p.is_file()}}
        write_new(output / "manifest.json", manifest)
        return manifest
    finally:
        review.store.close()


def report_for(output, manifest, predictions, usage):
    targets = load(output / "targets.json")
    expected = {(4, r["query_id"], r["candidate_column_id"]) for r in targets}
    if not set(predictions) <= expected:
        raise ValueError("Predictions outside the frozen pool")
    counts = {}
    for qid in sorted({r["query_id"] for r in targets}):
        values = [predictions[k] for k in expected if k[1] == qid and k in predictions]
        counts[qid] = {"target": 400, "judged": len(values), "positive": values.count(1),
                       "negative": values.count(0), "unresolved": 400 - len(values)}
    return {"stage": "M6", "status": "complete" if set(predictions) == expected else "incomplete",
        "target_pairs": len(expected), "judged_pairs": len(predictions), "unresolved_pairs": len(expected - set(predictions)),
        "queries": counts, "usage": usage,
        "total_base_usd_including_m5": manifest["m5_pilot_total_base_usd"] + usage["base_usd"],
        "m5_freeze_sha256": manifest["m5_freeze_sha256"], "snapshot_sha256": manifest["snapshot_sha256"],
        "limitations": ["Automatic predictions, not independently verified truth", "Human audit M7 not yet performed"]}


def finalize(output, manifest, predictions, usage, records, state, *, write_complete=True):
    report = report_for(output, manifest, predictions, usage)
    save(output / "report.json", report)
    if report["status"] != "complete":
        return report
    targets = {(r["query_id"], r["candidate_column_id"]): r for r in load(output / "targets.json")}
    examples = load(output / "examples.json")
    with closing(sqlite3.connect(f"file:{(output / 'evidence.sqlite').resolve().as_posix()}?mode=ro", uri=True)) as db:
        rows = []
        for key in sorted(predictions):
            row = dict(records[key]); target = targets[row["query_id"], row["candidate_column_id"]]
            row.update(table_id=target["table_id"], prompt_sha256=manifest["prompt_sha256"],
                examples_sha256=digest(examples[str(row["attempt"])])[0])
            for side, oid in (("source", target["source_id"]), ("candidate", target["candidate_column_id"])):
                row[side + "_evidence_sha256"] = db.execute(
                    "SELECT sha256 FROM evidence WHERE attempt=? AND column_id=?", (row["attempt"], oid)).fetchone()[0]
            rows.append(row)
    path = output / "judgments_llm.parquet"
    if path.exists():
        if pq.read_table(path).to_pylist() != rows:
            raise ValueError("Final judgments already exist with different content")
    else:
        pq.write_table(pa.Table.from_pylist(rows, schema=JUDGMENTS), path, compression="zstd")
    jsonl = output / "judgments_llm.jsonl"
    expected = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    if jsonl.exists() and jsonl.read_text(encoding="utf-8") != expected:
        raise ValueError("Final JSONL judgments differ")
    if not jsonl.exists():
        jsonl.write_text(expected, encoding="utf-8")
    report.update(completed_at_utc=datetime.now(timezone.utc).isoformat(),
        batches=len(state["attempts"]), retry_batches=max(0, len(state["attempts"]) - 1),
        judgments_sha256=sha256_file(path), judgments_jsonl_sha256=sha256_file(jsonl),
        all_target_pairs_binary=True, duplicate_pairs=0, frozen_sources_unchanged=True)
    if manifest["target_pairs"] == 2000:
        report["all_2000_pairs_binary"] = True
    if write_complete:
        save(output / "complete.json", report)
    return report


def advance(output, provider):
    if (output / "transport/batch-state.json").exists():
        from src.evaluation.annotation_transport import advance_parts
        return advance_parts(output, provider)
    with lock(output):
        manifest = load(output / "manifest.json")
        verify_inputs(output, manifest)
        if (output / "complete.json").exists():
            complete = load(output / "complete.json")
            if (sha256_file(output / "judgments_llm.parquet") != complete["judgments_sha256"]
                    or sha256_file(output / "judgments_llm.jsonl") != complete["judgments_jsonl_sha256"]):
                raise ValueError("Completed judgments changed")
            state = load(output / "batch-state.json")
            for attempt in state["attempts"]:
                if (sha256_file(output / attempt["input_path"]) != attempt["input_sha256"]
                        or sha256_file(output / attempt["output_path"]) != attempt["output_sha256"]):
                    raise ValueError("Completed raw evidence changed")
            return complete
        state_path = output / "batch-state.json"
        state = load(state_path) if state_path.exists() else {"run_id": "m6-" + str(uuid.uuid4()), "attempts": []}
        if not state["attempts"]:
            provider.get("/v1/models/" + manifest["model"])
        for number in (1, 2):
            predictions, usage, records = collect(output, state, manifest, include_records=True)
            report = report_for(output, manifest, predictions, usage)
            if report["status"] == "complete":
                verify_inputs(output, manifest)
                return finalize(output, manifest, predictions, usage, records, state)
            if len(state["attempts"]) < number:
                rows = next_requests(output, manifest, predictions, number)
                path = output / f"submitted-{number}.jsonl"
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    for row in rows:
                        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                state["attempts"].append({"number": number, "input_path": path.name,
                    "input_sha256": sha256_file(path)})
                save(state_path, state)
            attempt = state["attempts"][number - 1]
            if sha256_file(output / attempt["input_path"]) != attempt["input_sha256"]:
                raise ValueError("Submitted payload changed")
            if attempt.get("collected"):
                continue
            submit(provider, output, state, attempt)
            batch = provider.batch(attempt["batch_id"])
            save(output / f"batch-{number}.json", batch)
            attempt["status"] = batch["status"]
            save(state_path, state)
            if batch["status"] not in ("completed", "failed", "expired", "cancelled"):
                return {"stage": "M6", "status": batch["status"], "batch_id": attempt["batch_id"],
                        "request_counts": batch.get("request_counts"), "attempt": number}
            path = output / f"raw-output-{number}.jsonl"
            lines = list(provider.output(batch["output_file_id"])) if batch.get("output_file_id") else []
            text = "\n".join(lines) + ("\n" if lines else "")
            if path.exists() and path.read_text(encoding="utf-8") != text:
                raise ValueError("Provider output changed")
            if not path.exists(): path.write_text(text, encoding="utf-8")
            if batch.get("error_file_id"):
                errors = "\n".join(provider.output(batch["error_file_id"]))
                error_path = output / f"raw-errors-{number}.jsonl"
                if not error_path.exists(): error_path.write_text(errors, encoding="utf-8")
            attempt.update(collected=True, output_path=path.name, output_sha256=sha256_file(path))
            save(state_path, state)
        predictions, usage, records = collect(output, state, manifest, include_records=True)
        verify_inputs(output, manifest)
        return finalize(output, manifest, predictions, usage, records, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--root", type=Path, default=Path("."))
    for name in ("generation", "pilot", "queue", "output"):
        prep.add_argument("--" + name, type=Path, required=True)
    prep.add_argument("--base-run", type=Path)
    run = sub.add_parser("advance")
    run.add_argument("--run", type=Path, required=True)
    run.add_argument("--segmented", action="store_true")
    run.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare":
        result = prepare(args.root.resolve(), args.generation.resolve(), args.pilot.resolve(),
                         args.queue.resolve(), args.output.resolve(),
                         base_run=args.base_run.resolve() if args.base_run else None)
        print(json.dumps({k: result[k] for k in ("stage", "status", "target_pairs", "request_counts",
            "maximum_reserved_usd_including_one_retry", "preparation_elapsed_seconds", "observed_rss_bytes")}))
    else:
        key = api_key()
        if not key: parser.error("OPENAI_API_KEY missing from environment or local .env")
        with OpenAI(key) as provider:
            while True:
                if args.segmented:
                    from src.evaluation.annotation_transport import advance_parts
                    result = advance_parts(args.run.resolve(), provider)
                else:
                    result = advance(args.run.resolve(), provider)
                print(json.dumps({k: v for k, v in result.items() if k != "usage"}, ensure_ascii=False), flush=True)
                if not args.wait or result["status"] in ("complete", "incomplete"):
                    break
                import time
                time.sleep(15)


if __name__ == "__main__":
    main()
