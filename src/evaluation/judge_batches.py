"""Durable, budget-bounded Responses Batch pilot, with at most one retry."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import uuid

from src.data.pipeline import sha256_file
from src.evaluation.judge_inputs import parse_response
from src.evaluation.pilot import summarize
from src.semantic.openai_embeddings import OpenAI, api_key


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


@contextmanager
def lock(output):
    path = output / "batch.lock"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink()


def request_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def usage_cost(usage, config):
    inp, out = usage["input_tokens"], usage["output_tokens"]
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
    reasoning = (usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0)
    if any(type(n) is not int or n < 0 for n in (inp, out, cached, reasoning)) or cached > inp or reasoning > out:
        raise ValueError("Invalid token usage")
    # Reasoning is already part of output_tokens, never added twice.
    cost = ((inp - cached) * float(config["batch_input_usd_per_million"]) +
            cached * float(config["batch_cached_input_usd_per_million"]) +
            out * float(config["batch_output_usd_per_million"])) / 1e6
    return {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out,
        "reasoning_tokens": reasoning, "base_usd": cost,
        "reserved_billing_usd": cost * float(config["billing_reserve_multiplier"])}


def collect(output, state, manifest, *, include_records=False):
    predictions, usages, returned_models, records = {}, [], set(), {}
    for attempt in state["attempts"]:
        if not attempt.get("collected"):
            continue
        expected = {r["custom_id"]: r for r in request_rows(output / attempt["input_path"])}
        seen = set()
        if sha256_file(output / attempt["output_path"]) != attempt["output_sha256"]:
            raise ValueError("Preserved provider output changed")
        for line in (output / attempt["output_path"]).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            cid = row["custom_id"]
            if cid not in expected or cid in seen:
                raise ValueError("Unknown or duplicate Batch request")
            seen.add(cid)
            response = row.get("response") or {}
            result = response.get("body") or {}
            if response.get("status_code") == 200 and not result.get("usage"):
                raise ValueError("Missing billed token usage; do not finalize or submit retries")
            if result.get("usage"):
                usage = usage_cost(result["usage"], manifest["config"])
                request = expected[cid]
                from src.evaluation.pilot import bound
                reservation = bound(request, manifest["config"])
                if (usage["input_tokens"] > reservation["input_token_upper_bound"]
                        or usage["output_tokens"] > request["body"]["max_output_tokens"]):
                    raise ValueError("Provider usage exceeds reservation; do not submit retries")
                usages.append({"custom_id": cid, "arm": int(cid.split("-shot")[1].split("-")[0]), **usage})
                returned_models.add(result.get("model"))
            if response.get("status_code") != 200:
                continue
            if result.get("model") != manifest["model"] and not str(result.get("model", "")).startswith(manifest["model"] + "-"):
                raise ValueError("Unexpected returned model")
            wanted = json.loads(expected[cid]["body"]["input"][1]["content"])["candidates"]
            try:
                parsed = parse_response(result, {c["column_id"] for c in wanted})
            except (ValueError, KeyError, TypeError):
                continue  # Raw response preserved; never impute invalid output as 0.
            _, arm_text, qid = cid.split("-")
            qid = manifest.get("request_queries", {}).get(cid, qid)
            arm = int(arm_text.removeprefix("shot"))
            for item in parsed:
                if item["status"] == "judged":
                    key = arm, qid, item["candidate_column_id"]
                    predictions[key] = item["relevant"]
                    if include_records:
                        records[key] = {"query_id": qid, "candidate_column_id": item["candidate_column_id"],
                            "relevant": item["relevant"], "status": "judged", "model": result["model"],
                            "attempt": attempt["number"], "custom_id": cid, "batch_id": attempt["batch_id"],
                            "response_id": result.get("id"), "request_id": response.get("request_id")}
    usage = {"requests": usages, "base_usd": sum(u["base_usd"] for u in usages),
        "billing_upper_estimate_usd": sum(u["reserved_billing_usd"] for u in usages),
        "returned_models": sorted(str(m) for m in returned_models)}
    return (predictions, usage, records) if include_records else (predictions, usage)


def next_requests(output, manifest, predictions, number):
    rows = request_rows(output / f"requests-{number}.jsonl")
    if number == 1:
        return rows
    chosen = []
    for row in rows:
        _, arm_text, qid = row["custom_id"].split("-")
        qid = manifest.get("request_queries", {}).get(row["custom_id"], qid)
        arm = int(arm_text.removeprefix("shot"))
        payload = json.loads(row["body"]["input"][1]["content"])
        payload["candidates"] = [c for c in payload["candidates"] if (arm, qid, c["column_id"]) not in predictions]
        if payload["candidates"]:
            row["body"]["input"][1]["content"] = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            chosen.append(row)
    return chosen


def submit(provider, output, state, attempt):
    state_path = output / "batch-state.json"
    if "file_id" not in attempt:
        attempt["file_id"] = provider.upload(output / attempt["input_path"])
        save(state_path, state)
    if "batch_id" in attempt:
        return
    if attempt.get("submission_started"):
        found = provider.find_batch(attempt["file_id"], state["run_id"], str(attempt["number"]))
        if not found:
            raise RuntimeError("Uncertain submission: reconcile remotely before any new paid request")
        attempt["batch_id"] = found
        save(state_path, state)
        return
    attempt["submission_started"] = True
    save(state_path, state)
    response = provider.client.post("/v1/batches", json={"input_file_id": attempt["file_id"],
        "endpoint": "/v1/responses", "completion_window": "24h",
        "metadata": {"mentor_run": state["run_id"], "mentor_attempt": str(attempt["number"])}})
    provider.check(response)
    attempt["batch_id"] = response.json()["id"]
    save(state_path, state)


def advance(output, provider):
    with lock(output):
        manifest = load(output / "manifest.json")
        for name, digest in manifest["artifacts"].items():
            if sha256_file(output / name) != digest:
                raise ValueError("Frozen pilot input changed: " + name)
        if manifest["maximum_reserved_usd_including_one_retry"] + manifest.get("prior_reserved_billing_usd", 0) > float(manifest["config"]["budget_usd"]):
            raise ValueError("Unapproved budget")
        state_path = output / "batch-state.json"
        state = load(state_path) if state_path.exists() else {"run_id": str(uuid.uuid4()), "attempts": []}
        # Free access check before first upload; no generated tokens.
        if not state["attempts"]:
            provider.get("/v1/models/" + manifest["model"])
        for number in (1, 2):
            predictions, usage = collect(output, state, manifest)
            report = summarize(output, predictions, usage)
            if report["status"] == "awaiting_group_choice":
                report["projection_2000_pairs"] = projection(usage)
                save(output / "pilot-report.json", report)
                return report
            if len(state["attempts"]) < number:
                rows = next_requests(output, manifest, predictions, number)
                path = f"submitted-{number}.jsonl"
                with (output / path).open("x", encoding="utf-8", newline="\n") as stream:
                    for row in rows:
                        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                state["attempts"].append({"number": number, "input_path": path,
                    "input_sha256": sha256_file(output / path)})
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
                return {"status": batch["status"], "batch_id": attempt["batch_id"], "attempt": number,
                    "budget_upper_bound_usd": manifest["maximum_reserved_usd_including_one_retry"]}
            output_path = output / f"raw-output-{number}.jsonl"
            # Safe re-download after interruption: raw artifacts with identical content only.
            lines = list(provider.output(batch["output_file_id"])) if batch.get("output_file_id") else []
            text = "\n".join(lines) + ("\n" if lines else "")
            if output_path.exists() and output_path.read_text(encoding="utf-8") != text:
                raise ValueError("Provider output changed")
            if not output_path.exists():
                output_path.write_text(text, encoding="utf-8")
            if batch.get("error_file_id"):
                errors = "\n".join(provider.output(batch["error_file_id"]))
                error_path = output / f"raw-errors-{number}.jsonl"
                if not error_path.exists(): error_path.write_text(errors, encoding="utf-8")
            attempt.update(collected=True, output_path=output_path.name, output_sha256=sha256_file(output_path))
            save(state_path, state)
        predictions, usage = collect(output, state, manifest)
        report = summarize(output, predictions, usage)
        report["projection_2000_pairs"] = projection(usage)
        save(output / "pilot-report.json", report)
        return report


def projection(usage):
    result = {}
    for arm in sorted({u["arm"] for u in usage["requests"]} or {0, 10}):
        rows = [u for u in usage["requests"] if u["arm"] == arm]
        totals = {key: sum(r[key] for r in rows) * 50 for key in
            ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "base_usd", "reserved_billing_usd")}
        result[str(arm)] = {"linear_pilot_times_50_including_retries": totals,
            "assumption": "Same evidence, batching, cache and retry pattern; not a hard full-run budget"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    key = api_key()
    if not key:
        parser.error("OPENAI_API_KEY missing from environment or local .env")
    with OpenAI(key) as provider:
        result = advance(args.run.resolve(), provider)
    compact = {k: v for k, v in result.items() if k not in ("usage", "projection_2000_pairs", "limitations")}
    print(json.dumps(compact, ensure_ascii=False))


if __name__ == "__main__":
    main()
