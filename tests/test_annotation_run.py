"""M6 independent 5x400 fixture, provider simulation, retries and immutable exports."""
from collections import Counter
import json
from pathlib import Path
import shutil
import re

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.pipeline import sha256_file
from src.evaluation.annotation_run import advance, digest, pack, prepare
from src.evaluation.annotation_transport import advance_parts
from src.evaluation.build_pools import write_new
from src.evaluation.human import prepare as prepare_queue
from src.evaluation.judge_batches import load, request_rows
from src.evaluation.judge_inputs import body, column_evidence
from src.lexical.generation import build
from src.lexical.store import Store
from src.semantic.openai_embeddings import OpenAI
from test_lexical_pipeline import raw_table


@pytest.fixture(scope="module")
def frozen_plan(tmp_path_factory):
    root = tmp_path_factory.mktemp("m6-fixture")
    raw = root / "raw.jsonl"
    tables = [raw_table(f"source{i}", [["Country", "Code"], ["Italy", "IT"], ["France", "FR"]]) for i in range(5)]
    tables += [raw_table("test", [[f"Name{i}" for i in range(400)], [f"Value{i}" for i in range(400)], ["Italy"]*400]),
               raw_table("dev", [[f"Dev{i}" for i in range(50)], [f"Example{i}" for i in range(50)], ["France"]*50])]
    raw.write_text("\n".join(json.dumps(t) for t in tables), encoding="utf-8")
    lexical_root = root / "data/processed/lexical"
    build(raw, lexical_root, "fixture")
    lexical = lexical_root / "fixture"
    generation = root / "m4"
    generation.mkdir()
    queries = [{"query_id": f"T{i}", "column_id": f"mentor:source{i}:0", "table_id": f"source{i}"} for i in range(5)]
    pool = [{"query_id": f"T{q}", "candidate_column_id": f"mentor:test:{i}", "table_id": "test"}
            for q in range(5) for i in range(400)]
    dev = [{"query_id": f"T{i//10}", "candidate_column_id": f"mentor:dev:{i}", "table_id": "dev"} for i in range(50)]
    for name, rows in (("queries", queries), ("pool", pool), ("development", dev)):
        pq.write_table(pa.Table.from_pylist(rows), generation / (name + ".parquet"))
    write_new(generation / "complete.json", {"status": "complete", "m4_complete": True, "generation": "fixture",
        "snapshot_sha256": sha256_file(lexical / "manifest.json"),
        "artifacts": {p.name: {"sha256": sha256_file(p)} for p in generation.iterdir()}})
    queue = root / "queue.sqlite"
    prepare_queue(root, generation, queue)
    config = load(Path("config/evaluation_pilot.json"))
    (root / "config").mkdir()
    write_new(root / "config/evaluation.json", {"judge": {"model": "gpt-6.1-terra", "final_fewshot_count": 4}})
    write_new(root / "config/evaluation_pilot.json", config)
    pilot = root / "m5"
    pilot.mkdir()
    prompt = Path("prompts/evaluation/judge_it_v1.txt").read_text(encoding="utf-8")
    (pilot / "prompt.txt").write_text(prompt, encoding="utf-8")
    store = Store(lexical)
    try:
        for attempt in (1, 2):
            settings = dict(config)
            if attempt == 2: settings.update(max_cell_characters=1024, max_complete_distinct_values=200)
            source = column_evidence(store, queries[0]["column_id"], settings)
            examples = [{"source": source, "candidate": column_evidence(store, f"mentor:dev:{i}", settings),
                         "relevant": i % 2} for i in range(4)]
            with (pilot / f"requests-{attempt}.jsonl").open("w", encoding="utf-8") as stream:
                for i,q in enumerate(queries):
                    request = {"custom_id": f"a{attempt}-shot4-{q['query_id']}", "body": body(prompt,
                        column_evidence(store, q["column_id"], settings),
                        [column_evidence(store, f"mentor:dev:{i+10}", settings)], examples)}
                    stream.write(json.dumps(request) + "\n")
    finally: store.close()
    write_new(pilot / "pilot-report.json", {"projection_2000_pairs": {"4": {
        "linear_pilot_times_50_including_retries": {"base_usd": 1.6}}}})
    write_new(pilot / "manifest.json", {"model": "gpt-6.1-terra", "config": config,
        "m4_complete_sha256": sha256_file(generation / "complete.json"),
        "artifacts": {p.name: sha256_file(p) for p in pilot.iterdir()}})
    write_new(pilot / "frozen.json", {"status": "frozen", "chosen_arm": 4,
        "manifest_sha256": sha256_file(pilot / "manifest.json"),
        "report_sha256": sha256_file(pilot / "pilot-report.json"),
        "prompt_sha256": sha256_file(pilot / "prompt.txt"),
        "final_config_sha256": sha256_file(root / "config/evaluation.json"),
        "final_examples_config_sha256": sha256_file(root / "config/evaluation_pilot.json"), "total_pilot_base_usd": .01})
    out = root / "m6"
    prepare(root, generation, pilot, queue, out)
    return out


@pytest.fixture
def run_path(frozen_plan, tmp_path):
    return Path(shutil.copytree(frozen_plan, tmp_path / "run"))


def provider_for(run, *, retry=False, permanently_insufficient=False, cancelled_first=False):
    submitted = []
    def handle(request):
        path = request.url.path
        if path.startswith("/v1/models/"): return httpx.Response(200, json={"id": "gpt-6.1-terra"})
        if path == "/v1/files": return httpx.Response(200, json={"id": "file-test"})
        if path == "/v1/batches":
            submitted.append(json.loads(request.content))
            return httpx.Response(200, json={"id": f"batch-{len(submitted)}"})
        if path.startswith("/v1/batches/batch-"):
            num = int(path.rsplit("-",1)[1])
            return httpx.Response(200, json={"status": "cancelled" if cancelled_first and num == 1 else "completed",
                "output_file_id": f"output-{num}"})
        if path.startswith("/v1/files/output-"):
            num = int(path.split("output-")[1].split("/")[0]); output = []
            for index,req in enumerate(request_rows(run / f"submitted-{num}.jsonl")):
                if cancelled_first and num == 1 and index == 0:
                    continue  # Completed partial output excludes one unprocessed request.
                payload = json.loads(req["body"]["input"][1]["content"])
                assert len(payload["examples"]) == 4
                assert num == 1 or (len(payload["candidates"]) == 1 if retry else 1 <= len(payload["candidates"]) <= 10)
                rows = []
                for i,c in enumerate(payload["candidates"]):
                    insufficient = (num == 1 and retry and i == 0) or (num == 2 and permanently_insufficient)
                    rows.append({"candidate_column_id": c["column_id"],
                        "status": "insufficient_evidence" if insufficient else "judged",
                        "relevant": None if insufficient else int(c["column_id"].rsplit(":",1)[1]) % 2})
                response = {"id": "response-test", "status": "completed", "model": "gpt-6.1-terra",
                    "usage": {"input_tokens": 100,"output_tokens": 40},
                    "output": [{"type": "message","content": [{"type": "output_text","text": json.dumps({"judgments": rows})}]}]}
                output.append(json.dumps({"custom_id": req["custom_id"],"response": {"status_code": 200,
                    "request_id": "request-test", "body": response}}))
            return httpx.Response(200, text="\n".join(output))
        raise AssertionError(path)
    return OpenAI("fake-not-a-secret", transport=httpx.MockTransport(handle)), submitted


def test_plan_has_exact_2000_unique_pairs_blind_inputs_and_frozen_examples(run_path):
    manifest = load(run_path / "manifest.json")
    targets = load(run_path / "targets.json")
    expected = {(r["query_id"],r["candidate_column_id"]) for r in targets}
    assert len(targets) == len(expected) == 2000
    assert manifest["request_counts"] == {"1": 200, "2": 200}
    for attempt in (1,2):
        actual = []
        for row in request_rows(run_path / f"requests-{attempt}.jsonl"):
            qid = manifest["request_queries"][row["custom_id"]]
            payload = json.loads(row["body"]["input"][1]["content"])
            assert len(payload["candidates"]) == 10
            assert Counter(e["relevant"] for e in payload["examples"]) == {0:2,1:2}
            for candidate in payload["candidates"]:
                actual.append((qid,candidate["column_id"]))
                assert not {"rank","score","stratum","source_mask","relevant"} & candidate.keys()
        assert len(actual) == len(set(actual)) == 2000 and set(actual) == expected


def test_complete_binary_export_resume_and_tamper_detection(run_path):
    provider, submitted = provider_for(run_path)
    with provider:
        report = advance(run_path, provider)
        assert report["status"] == "complete" and report["judged_pairs"] == 2000
        assert sum(q["positive"] for q in report["queries"].values()) == 1000
        assert sum(q["negative"] for q in report["queries"].values()) == 1000
        rows = pq.read_table(run_path / "judgments_llm.parquet").to_pylist()
        assert len(rows) == 2000 and len({(r["query_id"],r["candidate_column_id"]) for r in rows}) == 2000
        assert all(r["request_id"] == "request-test" and r["source_evidence_sha256"] and r["candidate_evidence_sha256"] for r in rows)
        assert advance(run_path, provider) == report and len(submitted) == 1
        with (run_path / "raw-output-1.jsonl").open("a") as stream: stream.write("tampered")
        with pytest.raises(ValueError,match="raw evidence"): advance(run_path, provider)


def test_retry_maps_many_requests_to_same_query_and_only_unresolved_candidates(run_path):
    provider, submitted = provider_for(run_path, retry=True)
    with provider:
        report = advance(run_path, provider)
        assert report["status"] == "complete" and len(submitted) == 2
        retry = request_rows(run_path / "submitted-2.jsonl")
        assert sum(len(json.loads(r["body"]["input"][1]["content"])["candidates"]) for r in retry) == 200
        rows = pq.read_table(run_path / "judgments_llm.parquet").to_pylist()
        assert Counter(r["attempt"] for r in rows) == {1:1800,2:200}


def test_permanent_insufficiency_stops_without_negative_imputation(run_path):
    provider, submitted = provider_for(run_path,retry=True,permanently_insufficient=True)
    with provider:
        report = advance(run_path,provider)
        assert report["status"] == "incomplete" and report["unresolved_pairs"] == 200
        assert not (run_path / "complete.json").exists()
        assert not (run_path / "judgments_llm.parquet").exists()
        assert advance(run_path,provider) == report and len(submitted) == 2


def test_changed_plan_blocks_network_before_submission(run_path):
    with (run_path / "requests-1.jsonl").open("a") as stream: stream.write("tampered")
    def reject(request): raise AssertionError("Network must not be used")
    with OpenAI("fake",transport=httpx.MockTransport(reject)) as provider:
        with pytest.raises(ValueError,match="artifact changed"): advance(run_path,provider)


def test_cancelled_batch_preserves_1990_results_and_retries_only_ten_missing_pairs(run_path):
    provider, submitted = provider_for(run_path, cancelled_first=True)
    with provider:
        report = advance(run_path, provider)
        assert report['status'] == 'complete' and report['judged_pairs'] == 2000 and len(submitted) == 2
        retry = request_rows(run_path/'submitted-2.jsonl')
        assert len(retry) == 1 and len(json.loads(retry[0]['body']['input'][1]['content'])['candidates']) == 10
        rows = pq.read_table(run_path/'judgments_llm.parquet').to_pylist()
        assert Counter(r['attempt'] for r in rows) == {1:1990, 2:10}


def test_packing_preserves_ten_limit_and_short_context_bound():
    config = load(Path("config/evaluation_pilot.json"))
    candidates = [{"column_id":str(i),"text":"x"*100000} for i in range(5)]
    bodies = list(pack("prompt",{"column_id":"source"},candidates,[],config,1))
    sizes = [len(json.loads(b["input"][1]["content"])["candidates"]) for b in bodies]
    assert sizes == [2,2,1]
    assert digest({"b":2,"a":1})[0] == digest({"a":1,"b":2})[0]


def test_extension_sends_only_6000_new_pairs_and_rejects_changed_base(run_path, frozen_plan, tmp_path):
    root = frozen_plan.parent
    provider, _ = provider_for(run_path)
    with provider:
        assert advance(run_path,provider)["status"] == "complete"
    generation = tmp_path/"twenty"
    generation.mkdir()
    old = root/"m4"
    queries = pq.read_table(old/"queries.parquet").to_pylist()
    pool = pq.read_table(old/"pool.parquet").to_pylist()
    # Additional synthetic query identities share a small original-cell fixture.
    for i in range(5,20):
        queries.append({**queries[0],"query_id":f"T{i}"})
        pool.extend({**r,"query_id":f"T{i}"} for r in pool[:400])
    for name,rows in (("queries",queries),("pool",pool),("development",pq.read_table(old/"development.parquet").to_pylist())):
        pq.write_table(pa.Table.from_pylist(rows),generation/(name+".parquet"))
    write_new(generation/"complete.json", {"status":"complete","m4_complete":True,
        "snapshot_sha256":load(old/"complete.json")["snapshot_sha256"],
        "reused_base_complete_sha256":sha256_file(old/"complete.json"),
        "artifacts":{p.name:{"sha256":sha256_file(p)} for p in generation.iterdir()}})
    output = tmp_path/"extension"
    report=prepare(root,generation,root/"m5",root/"queue.sqlite",output,base_run=run_path)
    assert report["target_pairs"]==6000 and report["query_count"]==15
    targets=load(output/"targets.json")
    assert len(targets)==6000 and not {r["query_id"] for r in targets}&{f"T{i}" for i in range(5)}
    provider,submitted=provider_for(output)
    with provider:
        result=advance(output,provider)
        assert result["status"]=="complete" and result["judged_pairs"]==6000 and len(submitted)==1
    with (run_path/"judgments_llm.parquet").open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(ValueError,match="Base predictions"):
        prepare(root,generation,root/"m5",root/"queue.sqlite",tmp_path/"bad-extension",base_run=run_path)


def test_segmented_capacity_recovery_preserves_requests_and_semantic_attempts(run_path):
    folder = run_path / "transport"
    paid = []
    def handle(request):
        path = request.url.path
        if path == "/v1/files":
            name = re.search(rb'filename="(input-\d+\.jsonl)"',request.content).group(1).decode()
            return httpx.Response(200,json={"id":name.removesuffix('.jsonl')})
        if path == "/v1/batches":
            file = json.loads(request.content)['input_file_id']
            return httpx.Response(200,json={"id":file.replace('input-','batch-')})
        if path.startswith('/v1/batches/batch-'):
            n = int(path.rsplit('-',1)[1])
            if n == 1:
                return httpx.Response(200,json={"status":"failed","request_counts":{"completed":0},
                    "errors":{"data":[{"code":"token_limit_exceeded"}]}})
            return httpx.Response(200,json={"status":"completed","output_file_id":f"output-{n:04d}"})
        if path.startswith('/v1/files/output-'):
            n = int(path.split('output-')[1].split('/')[0]); lines=[]
            for req in request_rows(folder / f'input-{n:04d}.jsonl'):
                payload=json.loads(req['body']['input'][1]['content']); paid.append(req['custom_id'])
                rows=[{"candidate_column_id":c['column_id'],"status":"judged",
                    "relevant":int(c['column_id'].rsplit(':',1)[1])%2} for c in payload['candidates']]
                lines.append(json.dumps({"custom_id":req['custom_id'],"response":{"status_code":200,"body":{
                    "status":"completed","model":"gpt-6.1-terra","usage":{"input_tokens":100,"output_tokens":40},
                    "output":[{"type":"message","content":[{"type":"output_text","text":json.dumps({"judgments":rows})}]}]}}}))
            return httpx.Response(200,text='\n'.join(lines))
        raise AssertionError(path)
    with OpenAI('fake',transport=httpx.MockTransport(handle)) as provider:
        for _ in range(30):
            result=advance_parts(run_path,provider)
            if result['status']=='complete':break
        assert result['status']=='complete' and result['judged_pairs']==2000
        assert result['capacity_rejected_batches']==1 and result['semantic_attempts']==1 and result['retry_batches']==0
        assert len(paid)==len(set(paid))==200
        assert set(pq.read_table(run_path/'judgments_llm.parquet')['attempt'].to_pylist())=={1}
        assert advance(run_path,provider)==result
