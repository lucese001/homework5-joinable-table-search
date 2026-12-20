"""Strict offline consolidation of the existing Luna Responses receipts."""
import json

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.semantic_prepare import verify


def parse_receipt(row, expected, model):
    response = row["response"]
    if response.get("error"):
        return None
    if response.get("status") != "completed" or response.get("model") != model:
        raise ValueError("Incomplete response or changed model")
    text = "".join(c["text"] for item in response["output"] if item.get("type") == "message"
                   for c in item.get("content", []) if c.get("type") == "output_text")
    payload = json.loads(text)
    if set(payload) != {"judgments"}:
        raise ValueError("Unexpected response fields")
    result = {}
    for vote in payload["judgments"]:
        if (set(vote) != {"id", "status", "semantic_label"} or vote["id"] not in expected
                or vote["id"] in result or vote["status"] != "judged"
                or type(vote["semantic_label"]) is not int or vote["semantic_label"] not in (0, 1)):
            raise ValueError("Missing, duplicate, nonbinary or unresolved semantic judgment")
        result[vote["id"]] = vote["semantic_label"]
    if set(result) != set(expected):
        raise ValueError("Response candidate coverage mismatch")
    return result


def collect(run):
    verify(run)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    targets = pq.read_table(run / "pool_for_luna.parquet").to_pylist()
    requests = {}
    for t in targets:
        requests.setdefault(t["request_id"], {})[t["pair_id"]] = t
    successes, errors, hashes, usage = {}, [], {}, {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
    for path in sorted((run / "responses").glob("*.jsonl")):
        hashes[str(path.resolve())] = sha256_file(path)
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rid = row["custom_id"]
            if rid not in requests:
                raise ValueError("Unknown semantic request")
            result = parse_receipt(row, requests[rid], manifest["model"])
            if result is None:
                errors.append(rid)
                continue
            if rid in successes:
                raise ValueError("Multiple successful responses for one request")
            successes[rid] = (result, row["response"]["id"], str(path.resolve()))
            u = row["response"]["usage"]
            usage["input_tokens"] += u["input_tokens"]
            usage["output_tokens"] += u["output_tokens"]
            usage["cached_tokens"] += u.get("input_tokens_details", {}).get("cached_tokens", 0)
    if set(successes) != set(requests):
        raise ValueError("Incomplete Luna census")
    rows = []
    for t in targets:
        votes, response_id, path = successes[t["request_id"]]
        rows.append({**t, "semantic_label": votes[t["pair_id"]], "response_id": response_id,
                     "response_file": path, "status": "judged"})
    hashes[str((run / "manifest.json").resolve())] = sha256_file(run / "manifest.json")
    hashes.update({str((run / name).resolve()): digest for name, digest in manifest["artifacts"].items()})
    hashes.update(manifest["immutable_sources"])
    return rows, dict(pairs=len(rows), successful_requests=len(successes),
                      failed_receipts=len(errors), recovered_requests=sorted(set(errors)),
                      usage=usage, inputs_sha256=hashes,
                      cost_status="Usage recorded; Responses pricing differs from the original Batch estimate")
