"""Freeze and evaluate the 0/10-shot development pilot; never touches test labels."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.amendments import labels
from src.evaluation.build_pools import write_new
from src.evaluation.human import Queue, Review
from src.evaluation.judge_inputs import body, column_evidence


def bound(request, config):
    # UTF-8 bytes bound BPE text tokens; reserve 16,384 tokens for message/schema framing.
    raw = json.dumps(request["body"], ensure_ascii=False).encode("utf-8")
    upper = len(raw) + 16384
    if upper > 272000:
        raise ValueError("Conservative context bound exceeds short-context pricing")
    price = (upper * float(config["batch_input_usd_per_million"]) +
             request["body"]["max_output_tokens"] * float(config["batch_output_usd_per_million"])) / 1e6
    return {"input_token_upper_bound": upper,
        "reserved_usd": price * float(config["billing_reserve_multiplier"])}


def prepare(root, generation, queue, output):
    if output.exists():
        raise FileExistsError(output)
    config_path = root / "config/evaluation_pilot.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    main = json.loads((root / "config/evaluation.json").read_text(encoding="utf-8"))
    if main["judge"]["model"] != "gpt-6.1-terra" or main["judge"]["reasoning"] != "low":
        raise ValueError("Approved model or effort changed")
    complete = json.loads((generation / "complete.json").read_text(encoding="utf-8"))
    if complete.get("status") != "complete" or not complete.get("m4_complete"):
        raise ValueError("Incomplete M4")
    for name in ("queries.parquet", "development.parquet", "pool.parquet"):
        if sha256_file(generation / name) != complete["artifacts"][name]["sha256"]:
            raise ValueError("Changed M4 artifact")
    humans, amendments = labels(queue)
    human_map = {(r["query_id"], r["candidate_id"]): r for r in humans}
    dev = pq.read_table(generation / "development.parquet").to_pylist()
    frozen_pairs = {(r["query_id"], r["candidate_column_id"]) for r in dev}
    test = {(r["query_id"], r["candidate_column_id"]) for r in pq.read_table(generation / "pool.parquet").to_pylist()}
    examples = [tuple(p) for p in config["fewshot_pairs"]]
    if (len(humans) != 50 or len(human_map) != 50 or set(human_map) != frozen_pairs or frozen_pairs & test
            or len(examples) != 10 or len(set(examples)) != 10 or not set(examples) <= frozen_pairs):
        raise ValueError("Human labels or development/example split mismatch")
    if Counter(human_map[p]["label"] for p in examples) != {0: 5, 1: 5}:
        raise ValueError("Few-shot examples must be exactly five positive and five negative")
    validation = sorted(frozen_pairs - set(examples))
    review = Review(Queue(queue))
    if review.meta["m4_complete_sha256"] != sha256_file(generation / "complete.json"):
        raise ValueError("Queue belongs to a different M4 generation")
    evidence = {1: {}, 2: {}}
    requests = {1: [], 2: []}
    prompt = (root / config["prompt_file"]).read_text(encoding="utf-8")
    try:
        review.check()
        for attempt in (1, 2):
            settings = dict(config)
            if attempt == 2:
                settings.update(max_cell_characters=1024, max_complete_distinct_values=200)
            for oid in sorted({r[key] for r in humans for key in ("source_id", "candidate_id")}):
                evidence[attempt][oid] = column_evidence(review.store, oid, settings)
            fewshot = [{"source": evidence[attempt][human_map[p]["source_id"]],
                "candidate": evidence[attempt][p[1]], "relevant": human_map[p]["label"]} for p in examples]
            for qid in sorted({q for q, _ in validation}):
                chosen = [p for p in validation if p[0] == qid]
                Random(f"{config['candidate_order_seed']}:{qid}").shuffle(chosen)
                source = evidence[attempt][human_map[chosen[0]]["source_id"]]
                candidates = [evidence[attempt][c] for _, c in chosen]
                for arm in (0, 10):
                    requests[attempt].append({"custom_id": f"a{attempt}-shot{arm}-{qid}", "method": "POST",
                        "url": "/v1/responses", "body": body(prompt, source, candidates, fewshot if arm else [],
                            max_output_tokens=config["max_output_tokens"] * attempt)})
        review.check()
    finally:
        review.store.close()
    reservations = {str(a): [bound(r, config) for r in requests[a]] for a in (1, 2)}
    maximum = sum(b["reserved_usd"] for group in reservations.values() for b in group)
    if maximum > float(config["budget_usd"]):
        raise ValueError("Both arms and all retries exceed the approved budget")
    output.mkdir(parents=True, exist_ok=False)
    for attempt in (1, 2):
        write_new(output / f"evidence-{attempt}.json", evidence[attempt])
        with (output / f"requests-{attempt}.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
            for request in requests[attempt]:
                stream.write(json.dumps(request, ensure_ascii=False) + "\n")
    (output / "prompt.txt").write_text(prompt, encoding="utf-8")
    write_new(output / "human-labels.json", humans)
    manifest = {"stage": "M5", "status": "prepared", "model": "gpt-6.1-terra", "reasoning": "low",
        "m4_complete_sha256": sha256_file(generation / "complete.json"), "queue_sha256": sha256_file(queue),
        "snapshot_sha256": complete["snapshot_sha256"], "config": config,
        "source_config_sha256": sha256_file(root / "config/evaluation.json"),
        "fewshot_pairs": examples, "validation_pairs": validation,
        "effective_human_counts": dict(Counter(r["label"] for r in humans)),
        "original_human_acts": 50, "authorized_amendments": amendments, "human_acts_used": 50 + amendments,
        "remaining_human_budget": 500 - 50 - amendments,
        "maximum_reserved_usd_including_one_retry": maximum, "reservations": reservations,
        "no_join_explanations": True, "selection_uses_development_labels": True,
        "artifacts": {p.name: sha256_file(p) for p in output.iterdir() if p.is_file()}}
    write_new(output / "manifest.json", manifest)
    return manifest


def summarize(output, predictions, usage):
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    humans = {(r["query_id"], r["candidate_id"]): r["label"] for r in json.loads((output / "human-labels.json").read_text(encoding="utf-8"))}
    report = {"status": "awaiting_group_choice", "arms": {}, "usage": usage,
        "human_acts_used": manifest["human_acts_used"], "remaining_human_budget": manifest["remaining_human_budget"],
        "limitations": ["Same five query sources; development data, not independent test",
            "Ten examples selected using development labels", "Three user-authorized label corrections",
            "Column compatibility with disjoint observed values still follows the pilot rubric"]}
    for arm in manifest.get("arms", (0, 10)):
        counts = Counter()
        errors = []
        for qid, candidate in manifest["validation_pairs"]:
            actual = predictions.get((arm, qid, candidate))
            truth = humans[qid, candidate]
            if actual not in (0, 1):
                counts["unresolved"] += 1
                continue
            counts["TP" if actual == truth == 1 else "TN" if actual == truth == 0 else "FP" if actual else "FN"] += 1
            if actual != truth:
                errors.append({"query_id": qid, "candidate_column_id": candidate, "human": truth, "prediction": actual})
        report["arms"][str(arm)] = {k: counts[k] for k in ("TP", "TN", "FP", "FN", "unresolved")}
        report["arms"][str(arm)].update(correct=counts["TP"] + counts["TN"], total=40, errors=errors)
    if any(v["unresolved"] for v in report["arms"].values()):
        report["status"] = "incomplete"
    if manifest.get("arms") == [4]:
        report["limitations"][1] = "Four examples selected from the original ten after the initial pilot; same forty validation pairs reused"
    return report


def prepare_extension(root, parent, output):
    """Add only the authorized four-shot arm; reuse unchanged evidence and validation."""
    if output.exists():
        raise FileExistsError(output)
    from src.evaluation.judge_batches import collect, load, projection, request_rows
    original = load(parent / "manifest.json")
    for name, digest in original["artifacts"].items():
        if sha256_file(parent / name) != digest:
            raise ValueError("Original frozen pilot changed")
    predictions, usage = collect(parent, load(parent / "batch-state.json"), original)
    baseline = summarize(parent, predictions, usage)
    baseline["projection_2000_pairs"] = projection(usage)
    if baseline != load(parent / "pilot-report.json") or baseline["status"] != "awaiting_group_choice":
        raise ValueError("Original pilot not verified or complete")
    if original.get("arms", [0, 10]) != [0, 10]:
        raise ValueError("Extension requires the original 0/10 pilot")
    # This fixed sibling name permits durable resume, not repeated paid extensions.
    config = load(root / "config/evaluation_pilot.json")
    pairs = [tuple(p) for p in config["fourshot_pairs"]]
    humans = load(parent / "human-labels.json")
    human_map = {(r["query_id"], r["candidate_id"]): r for r in humans}
    if (len(pairs) != 4 or len(set(pairs)) != 4 or not set(pairs) <= set(map(tuple, original["fewshot_pairs"]))
            or Counter(human_map[p]["label"] for p in pairs) != {0: 2, 1: 2}):
        raise ValueError("Four-shot extension must use two positives and two negatives from original examples")
    requests = {}
    for attempt in (1, 2):
        rows = [r for r in request_rows(parent / f"requests-{attempt}.jsonl") if "-shot10-" in r["custom_id"]]
        for row in rows:
            payload = json.loads(row["body"]["input"][1]["content"])
            example_map = {(e["source"]["column_id"], e["candidate"]["column_id"]): e for e in payload["examples"]}
            payload["examples"] = [example_map[human_map[p]["source_id"], p[1]] for p in pairs]
            row["custom_id"] = row["custom_id"].replace("-shot10-", "-shot4-")
            row["body"]["input"][1]["content"] = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        requests[attempt] = rows
    reservations = {str(a): [bound(r, original["config"]) for r in requests[a]] for a in (1, 2)}
    reserved = sum(v["reserved_usd"] for group in reservations.values() for v in group)
    prior = usage["billing_upper_estimate_usd"]
    if prior + reserved > float(original["config"]["budget_usd"]):
        raise ValueError("Cumulative pilot budget exceeded")
    output.mkdir(parents=True, exist_ok=False)
    for attempt in (1, 2):
        with (output / f"requests-{attempt}.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
            for row in requests[attempt]:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    (output / "prompt.txt").write_bytes((parent / "prompt.txt").read_bytes())
    write_new(output / "human-labels.json", humans)
    manifest = {**original, "arms": [4], "fewshot_pairs": pairs,
        "reserved_original_examples": original["fewshot_pairs"],
        "parent_run": str(parent.resolve()), "parent_manifest_sha256": sha256_file(parent / "manifest.json"),
        "parent_report_sha256": sha256_file(parent / "pilot-report.json"),
        "prior_spend_usd": usage["base_usd"], "prior_reserved_billing_usd": prior,
        "maximum_reserved_usd_including_one_retry": reserved, "reservations": reservations,
        "extension_authority": "user_requested_two_positive_two_negative_examples",
        "extension_config_sha256": sha256_file(root / "config/evaluation_pilot.json"),
        "artifacts": {p.name: sha256_file(p) for p in output.iterdir() if p.is_file()}}
    write_new(output / "manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--generation", type=Path)
    parser.add_argument("--queue", type=Path)
    parser.add_argument("--extend-from", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.extend_from:
        result = prepare_extension(args.root.resolve(), args.extend_from.resolve(), args.output.resolve())
    else:
        if not args.generation or not args.queue:
            parser.error("--generation and --queue are required unless --extend-from is specified")
        result = prepare(args.root.resolve(), args.generation.resolve(), args.queue.resolve(), args.output.resolve())
    print(json.dumps({k: result[k] for k in ("status", "maximum_reserved_usd_including_one_retry", "human_acts_used")}))


if __name__ == "__main__":
    main()
