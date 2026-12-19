"""Synthetic judgments, blind evidence, budget bounds and resumable Batch jobs."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import httpx
import pytest

from src.evaluation.amendments import correct, labels
from src.evaluation.human import Queue, Review
from src.evaluation.judge_inputs import body, column_evidence, parse_response
from src.evaluation.pilot import prepare as prepare_pilot, prepare_extension, summarize, bound
from src.evaluation.judge_batches import advance, usage_cost, load
from src.evaluation.judge_freeze import freeze
from src.semantic.openai_embeddings import OpenAI
from test_human_review import prepared


@pytest.fixture
def labeled(prepared):
    root, generation, path = prepared
    queue = Queue(path)
    for who in ("Luca", "Forest", "Dragos"):
        while True:
            task, _ = queue.next(who)
            if task is None: break
            # Candidate suffix controls independent expected labels, not task order.
            i = int(task["candidate_id"].split("candidate")[1].split(":")[0])
            queue.save(who, task["task_id"], i % 2, "fixture-evidence")
    return root, generation, path


def pilot_config(labeled):
    root, _, queue = labeled
    config = json.loads(Path("config/evaluation_pilot.json").read_text(encoding="utf-8"))
    humans, _ = labels(queue)
    config["fewshot_pairs"] = [[r["query_id"], r["candidate_id"]] for r in humans[:10]]
    (root / "config").mkdir()
    (root / "config/evaluation_pilot.json").write_text(json.dumps(config))
    (root / "config/evaluation.json").write_text(json.dumps({"judge": {"model": "gpt-6.1-terra", "reasoning": "low"}}))
    prompt_path = root / config["prompt_file"]
    prompt_path.parent.mkdir(parents=True)
    prompt_path.write_text(Path(config["prompt_file"]).read_text(encoding="utf-8"), encoding="utf-8")
    return config


def test_authorized_corrections_preserve_originals_atomic_idempotent(labeled):
    root, _, path = labeled
    changes = [("T0", "mentor:candidate1:0", 0), ("T0", "mentor:candidate3:0", 0)]
    backup = root / "original.sqlite"
    correct(path, changes, authority="explicit_user_request", backup=backup)
    correct(path, changes, authority="explicit_user_request", backup=backup)
    effective, acts = labels(path)
    assert acts == 2 and sum(r["label"] for r in effective) == 23
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT sum(label),count(*) FROM judgments").fetchone() == (25, 50)
        with pytest.raises(sqlite3.IntegrityError): db.execute("UPDATE amendments SET label=1")
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT sum(label) FROM judgments").fetchone()[0] == 25
    with pytest.raises(ValueError):
        correct(path, [("T0", "mentor:candidate5:0", 0), ("missing", "missing", 0)], authority="x", backup=backup)
    assert labels(path)[1] == 2  # Entire failed correction transaction rolled back.


def test_evidence_has_original_cells_two_neighbors_and_no_retrieval_signals(labeled):
    _, _, path = labeled
    review = Review(Queue(path))
    try:
        config = json.loads(Path("config/evaluation_pilot.json").read_text())
        e = column_evidence(review.store, "mentor:source0:0", config)
        assert [r["values"] for r in e["rows"]] == [[" Italy ", "IT"], ["France", "FR"]]
        assert e["sampling"]["rows_complete"] is True
        assert e["normalized_distinct_values"] == ["France", "Italy"]
        request = body("No explanations", e, [e], [])
        assert request["reasoning"] == {"effort": "low"} and request["store"] is False
        payload = json.loads(request["input"][1]["content"])
        assert set(payload) == {"source", "candidates", "examples"}
        assert "reason" not in request["text"]["format"]["schema"]["properties"]["judgments"]["items"]["properties"]
    finally: review.store.close()


def response(rows, **updates):
    return {"status": "completed", "model": "gpt-6.1-terra", "output": [{"type": "message",
        "content": [{"type": "output_text", "text": json.dumps({"judgments": rows})}]}],
        "usage": {"input_tokens": 100, "output_tokens": 30,
            "input_tokens_details": {"cached_tokens": 20}, "output_tokens_details": {"reasoning_tokens": 10}}, **updates}


def test_strict_output_rejects_explanation_duplicates_missing_and_invalid_labels():
    row = {"candidate_column_id": "c", "status": "judged", "relevant": 1}
    assert parse_response(response([row]), {"c"}) == [row]
    for rows in ([{**row, "reason": "not requested"}], [row, row], [], [{**row, "relevant": True}],
                 [{**row, "status": "insufficient_evidence"}], [{**row, "candidate_column_id": "other"}]):
        with pytest.raises(ValueError): parse_response(response(rows), {"c"})
    null = {**row, "status": "insufficient_evidence", "relevant": None}
    assert parse_response(response([null]), {"c"}) == [null]
    with pytest.raises(ValueError): parse_response(response([row], status="incomplete"), {"c"})


def test_usage_includes_reasoning_once_and_cache_discount():
    config = json.loads(Path("config/evaluation_pilot.json").read_text())
    counted = usage_cost(response([])["usage"], config)
    assert counted["base_usd"] == pytest.approx((80*.5+20*.025+30*2.5)/1e6)
    assert counted["reasoning_tokens"] == 10
    with pytest.raises(ValueError): usage_cost({"input_tokens": 10, "output_tokens": 2,
        "input_tokens_details": {"cached_tokens": 11}}, config)


def test_prepare_exact_split_budget_and_insufficient_labels(labeled):
    root, generation, queue = labeled
    config = pilot_config(labeled)
    out = root / "pilot"
    manifest = prepare_pilot(root, generation, queue, out)
    assert len(manifest["validation_pairs"]) == 40 and len(manifest["fewshot_pairs"]) == 10
    assert manifest["maximum_reserved_usd_including_one_retry"] < 2
    assert manifest["human_acts_used"] == 50
    assert not set(map(tuple, manifest["validation_pairs"])) & set(map(tuple, manifest["fewshot_pairs"]))
    report = summarize(out, {}, {"requests": []})
    assert report["status"] == "incomplete" and report["arms"]["0"]["unresolved"] == 40
    with pytest.raises(FileExistsError): prepare_pilot(root, generation, queue, out)
    config["budget_usd"] = "0.00001"
    (root / "config/evaluation_pilot.json").write_text(json.dumps(config))
    with pytest.raises(ValueError, match="budget"): prepare_pilot(root, generation, queue, root / "too-costly")
    assert not (root / "too-costly").exists()


def test_mock_batch_full_cycle_resume_without_duplicate_submission(labeled):
    root, generation, queue = labeled
    pilot_config(labeled)
    out = root / "pilot"
    prepare_pilot(root, generation, queue, out)
    submitted = []
    def handle(request):
        if request.url.path.startswith("/v1/models/"):
            return httpx.Response(200, json={"id": "gpt-6.1-terra"})
        if request.url.path == "/v1/files":
            return httpx.Response(200, json={"id": "file-test"})
        if request.url.path == "/v1/batches":
            submitted.append(json.loads(request.content))
            return httpx.Response(200, json={"id": "batch-test"})
        if request.url.path == "/v1/batches/batch-test":
            return httpx.Response(200, json={"id": "batch-test", "status": "completed", "output_file_id": "output-test"})
        if request.url.path == "/v1/files/output-test/content":
            text = []
            for line in (out / "submitted-1.jsonl").read_text().splitlines():
                req = json.loads(line); payload = json.loads(req["body"]["input"][1]["content"])
                rows = [{"candidate_column_id": c["column_id"], "status": "judged", "relevant": 0} for c in payload["candidates"]]
                text.append(json.dumps({"custom_id": req["custom_id"], "response": {"status_code": 200, "body": response(rows)}}))
            return httpx.Response(200, text="\n".join(text))
        raise AssertionError(str(request.url))
    with OpenAI("fake-not-a-secret", transport=httpx.MockTransport(handle)) as provider:
        report = advance(out, provider)
        assert report["status"] == "awaiting_group_choice"
        assert report["arms"]["0"]["FN"] == 20 and report["arms"]["0"]["TN"] == 20
        assert advance(out, provider) == report
    assert len(submitted) == 1 and submitted[0]["endpoint"] == "/v1/responses"
    assert len(load(out / "batch-state.json")["attempts"]) == 1
    assert not (out / "frozen.json").exists()
    with pytest.raises(ValueError): freeze(root, out, 10, "")
    # Authorized four-shot arm reuses exactly the same forty validation pairs.
    parent = out
    config_path = root / "config/evaluation_pilot.json"
    config = load(config_path)
    config["fourshot_pairs"] = config["fewshot_pairs"][:4]
    config_path.write_text(json.dumps(config))
    extension = root / "fourshot"
    manifest = prepare_extension(root, parent, extension)
    assert manifest["arms"] == [4] and len(manifest["fewshot_pairs"]) == 4
    assert manifest["validation_pairs"] == load(parent / "manifest.json")["validation_pairs"]
    assert manifest["prior_reserved_billing_usd"] == report["usage"]["billing_upper_estimate_usd"]
    out = extension  # The mock provider serves this run's submitted payload.
    with OpenAI("fake-not-a-secret", transport=httpx.MockTransport(handle)) as provider:
        four_report = advance(out, provider)
        assert four_report["status"] == "awaiting_group_choice" and set(four_report["arms"]) == {"4"}
        assert four_report["arms"]["4"]["total"] == 40
        assert set(four_report["projection_2000_pairs"]) == {"4"}
    assert len(submitted) == 2  # One original Batch and just one new four-shot Batch.
    result = freeze(root, out, 4, "explicit_test_group_choice_fourshot")
    assert result["chosen_arm"] == 4 and load(root / "config/evaluation.json")["judge"]["final_fewshot_count"] == 4
    with pytest.raises(FileExistsError): freeze(root, out, 4, "explicit_test_group_choice_fourshot")
    out = parent
    result = freeze(root, out, 10, "explicit_test_group_choice")
    assert result["chosen_arm"] == 10 and load(root / "config/evaluation.json")["judge"]["final_fewshot_count"] == 10
    with pytest.raises(FileExistsError): freeze(root, out, 10, "explicit_test_group_choice")


def test_retry_only_unresolved_preserves_binary_results_and_stops_after_two(labeled):
    root, generation, queue = labeled
    pilot_config(labeled)
    out = root / "retry-pilot"
    prepare_pilot(root, generation, queue, out)
    submissions = []
    output_contents = {}
    def handle(request):
        path = request.url.path
        if path.startswith("/v1/models/"): return httpx.Response(200, json={"id": "gpt-6.1-terra"})
        if path == "/v1/files": return httpx.Response(200, json={"id": "file-test"})
        if path == "/v1/batches":
            submissions.append(json.loads(request.content)); number = len(submissions)
            lines = []
            for line in (out / f"submitted-{number}.jsonl").read_text().splitlines():
                req = json.loads(line); payload = json.loads(req["body"]["input"][1]["content"])
                assert number == 1 or len(payload["candidates"]) == 1
                rows = [{"candidate_column_id": c["column_id"],
                    "status": "insufficient_evidence" if i == 0 else "judged",
                    "relevant": None if i == 0 else 0} for i,c in enumerate(payload["candidates"])]
                lines.append(json.dumps({"custom_id": req["custom_id"], "response": {"status_code": 200,"body": response(rows)}}))
            output_contents[number] = "\n".join(lines)
            return httpx.Response(200, json={"id": f"batch-{number}"})
        if path.startswith("/v1/batches/batch-"):
            number = int(path.rsplit("-",1)[1])
            return httpx.Response(200, json={"status": "completed", "output_file_id": f"output-{number}"})
        if path.startswith("/v1/files/output-"):
            number = int(path.split("output-")[1].split("/")[0])
            return httpx.Response(200, text=output_contents[number])
        raise AssertionError(path)
    with OpenAI("fake-not-a-secret", transport=httpx.MockTransport(handle)) as provider:
        report = advance(out, provider)
        assert report["status"] == "incomplete" and len(submissions) == 2
        assert report["arms"]["0"]["unresolved"] == 4
        assert advance(out, provider) == report and len(submissions) == 2
    with pytest.raises(ValueError): freeze(root, out, 0, "explicit_test_group_choice")
