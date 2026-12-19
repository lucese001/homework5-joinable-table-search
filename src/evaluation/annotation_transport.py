"""M6 queue-capacity recovery: unchanged requests in small, bounded concurrent jobs."""
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from src.data.pipeline import sha256_file
from src.evaluation.judge_batches import collect, load, lock, next_requests, request_rows, save, submit


def immutable_text(path, text):
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ValueError("Transport artifact changed: " + path.name)
    else:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)


def capacity_rejection(batch):
    codes = {e.get("code") for e in (batch.get("errors") or {}).get("data", [])}
    return (batch["status"] == "failed" and "token_limit_exceeded" in codes
        and not batch.get("output_file_id") and not (batch.get("request_counts") or {}).get("completed", 0))


def advance_parts(output, provider):
    from src.evaluation.annotation_run import finalize, report_for, verify_inputs
    with lock(output):
        manifest = load(output / "manifest.json")
        verify_inputs(output, manifest)
        folder = output / "transport"
        folder.mkdir(exist_ok=True)
        state_path = folder / "batch-state.json"
        if state_path.exists():
            state = load(state_path)
        else:
            old_path = output / "batch-state.json"
            old = load(old_path) if old_path.exists() else {"attempts": []}
            for attempt in old["attempts"]:
                batch = load(output / f"batch-{attempt['number']}.json")
                if not capacity_rejection(batch):
                    raise ValueError("Automatic transport recovery requires zero processed requests")
            state = {"run_id": "m6-parts-" + str(uuid.uuid4()), "attempts": [], "phase": 1,
                "todo": [r["custom_id"] for r in request_rows(output / "requests-1.jsonl")],
                "max_requests_per_job": 25, "max_concurrent_jobs": 2,
                "original_capacity_rejections": len(old["attempts"])}
            save(state_path, state)
        if (output / "complete.json").exists():
            complete = load(output / "complete.json")
            for name, value in complete["transport_raw_sha256"].items():
                if sha256_file(output / name) != value:
                    raise ValueError("Completed transport evidence changed")
            for name, key in (("judgments_llm.parquet", "judgments_sha256"), ("judgments_llm.jsonl", "judgments_jsonl_sha256")):
                if sha256_file(output / name) != complete[key]:
                    raise ValueError("Completed judgments changed")
            return complete
        # Fetch existing remote jobs before opening more queue capacity.
        for job in state["attempts"]:
            if job.get("collected") or job.get("capacity_rejected"):
                continue
            submit(provider, folder, state, job)
            batch = provider.batch(job["batch_id"])
            save(folder / job["batch_path"], batch)
            job["status"] = batch["status"]
            if capacity_rejection(batch):
                job["capacity_rejected"] = True
                state["todo"] = job["custom_ids"] + state["todo"]
                state["max_requests_per_job"] = max(1, min(state["max_requests_per_job"], len(job["custom_ids"]) // 2))
                save(state_path, state)
                continue
            if batch["status"] not in ("completed", "failed", "expired", "cancelled"):
                save(state_path, state)
                continue
            lines = list(provider.output(batch["output_file_id"])) if batch.get("output_file_id") else []
            path = folder / job["output_path"]
            immutable_text(path, "\n".join(lines) + ("\n" if lines else ""))
            if batch.get("error_file_id"):
                immutable_text(folder / job["error_path"], "\n".join(provider.output(batch["error_file_id"])))
            job.update(collected=True, output_sha256=sha256_file(path))
            save(state_path, state)
        predictions, usage, records = collect(folder, state, manifest, include_records=True)
        summary = report_for(output, manifest, predictions, usage)
        active = [j for j in state["attempts"] if not j.get("collected") and not j.get("capacity_rejected")]
        if not active and not state["todo"]:
            if summary["status"] == "complete" or state["phase"] == 2:
                verify_inputs(output, manifest)
                result = finalize(output, manifest, predictions, usage, records, state, write_complete=False)
                result.update(transport="segmented", semantic_attempts=state["phase"],
                    processed_batches=sum(bool(j.get("collected")) for j in state["attempts"]),
                    capacity_rejected_batches=state["original_capacity_rejections"] + sum(bool(j.get("capacity_rejected")) for j in state["attempts"]),
                    retry_batches=sum(j.get("collected", False) and j["number"] == 2 for j in state["attempts"]),
                    transport_recovery_code_sha256=sha256_file(Path(__file__)),
                    transport_raw_sha256={str(p.relative_to(output)): sha256_file(p) for p in folder.iterdir() if p.is_file()})
                for name in ("batch-state.json", "batch-1.json", "batch-2.json", "raw-output-1.jsonl", "raw-output-2.jsonl"):
                    path = output / name
                    if path.exists(): result["transport_raw_sha256"][name] = sha256_file(path)
                save(output / "report.json", result)
                if result["status"] == "complete":
                    save(output / "complete.json", result)
                return result
            rows = next_requests(output, manifest, predictions, 2)
            immutable_text(folder / "retry-plan.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            state.update(phase=2, todo=[r["custom_id"] for r in rows])
            save(state_path, state)
        plan = output / "requests-1.jsonl" if state["phase"] == 1 else folder / "retry-plan.jsonl"
        requests = {r["custom_id"]: r for r in request_rows(plan)}
        while state["todo"] and len(active) < state["max_concurrent_jobs"]:
            ids = state["todo"][:state["max_requests_per_job"]]
            number = len(state["attempts"]) + 1
            path = folder / f"input-{number:04d}.jsonl"
            immutable_text(path, "".join(json.dumps(requests[cid], ensure_ascii=False) + "\n" for cid in ids))
            job = {"number": state["phase"], "job_number": number, "custom_ids": ids,
                "input_path": path.name, "input_sha256": sha256_file(path),
                "output_path": f"output-{number:04d}.jsonl", "error_path": f"errors-{number:04d}.jsonl",
                "batch_path": f"batch-{number:04d}.json", "created_at_utc": datetime.now(timezone.utc).isoformat()}
            state["todo"] = state["todo"][len(ids):]
            state["attempts"].append(job)
            save(state_path, state)
            submit(provider, folder, state, job)
            active.append(job)
        return {"stage": "M6", "status": "in_progress", "judged_pairs": len(predictions),
            "target_pairs": manifest["target_pairs"], "semantic_attempt": state["phase"], "active_jobs": len(active),
            "pending_requests": len(state["todo"]), "requests_per_job": state["max_requests_per_job"],
            "base_usd_so_far": usage["base_usd"], "capacity_rejections": state["original_capacity_rejections"] +
                sum(bool(j.get("capacity_rejected")) for j in state["attempts"])}
