import argparse
import base64
from contextlib import closing
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import struct
from uuid import uuid4

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from starlette.testclient import TestClient

from src.index.identity import client_for
from src.lexical.api import Explorer, create_app
from src.lexical.generation import build, write_json
from src.lexical.indexes import build_indexes, sqlite_lookup
from src.semantic import embedding_batches, vector_index
from src.semantic.descriptions import PROFILE_VERSION, SCHEMA, file_digest
from src.semantic.embedding_batches import initialize, run_batches, fragments
from src.semantic.embedding_inputs import Corpus, DIMENSIONS, INPUT, MODEL
from src.semantic.embeddings import build_plan, run
from src.semantic.openai_embeddings import OpenAI


def points(axis, sign=1):
    return [sign if index == axis else 0 for index in range(DIMENSIONS)]


def response(vectors):
    return {"model": MODEL, "data": [
        {"index": index, "embedding": base64.b64encode(struct.pack(f"<{DIMENSIONS}f", *vector)).decode()}
        for index, vector in reversed(list(enumerate(vectors)))
    ]}


class BatchProvider:
    def __init__(self, *, interrupt=False, expire=False, vectors=None):
        self.files = {}
        self.jobs = {}
        self.interrupt = interrupt
        self.expire = expire
        self.vectors = vectors

    def upload(self, path):
        file_id = f"file-{len(self.files)}"
        self.files[file_id] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        return file_id

    def create(self, file_id, run_id, attempt):
        batch_id = f"batch-{len(self.jobs)}"
        self.jobs[batch_id] = (file_id, run_id, attempt)
        if self.interrupt:
            self.interrupt = False
            raise httpx.ReadTimeout("simulated disconnect after acceptance")
        return batch_id

    def find_batch(self, file_id, run_id, attempt):
        return next(key for key, value in self.jobs.items() if value == (file_id, run_id, attempt))

    def batch(self, batch_id):
        expired = batch_id == "batch-0" and self.expire
        return {"status": "expired" if expired else "completed", "output_file_id": batch_id,
                "error_file_id": "expired" if expired else None}

    def output(self, file_id):
        if file_id == "expired":
            yield json.dumps({"custom_id": "r0001", "response": None, "error": {"code": "batch_expired"}})
            return
        job = self.files[self.jobs[file_id][0]]
        for request in reversed(job[:1] if file_id == "batch-0" and self.expire else job):
            vectors = [self.vectors[tuple(tokens)] if self.vectors else points(0)
                       for tokens in request["body"]["input"]]
            yield json.dumps({"custom_id": request["custom_id"], "response": {
                "status_code": 200, "body": response(vectors),
            }})


def test_archives_partial_batch_and_recovers_ambiguous_submission(tmp_path, monkeypatch):
    monkeypatch.setattr(embedding_batches, "INPUTS_PER_REQUEST", 1)
    work = tmp_path
    (work / "plan").mkdir()
    pq.write_table(pa.Table.from_pylist([
        {"id": "a", "role": "tables", "tokens": [10, 11]}, {"id": "b", "role": "columns", "tokens": [20, 21, 22]},
    ], schema=INPUT), work / "plan" / "0000.parquet")
    plan = {"run": "test-run", "chunks": [{"shard": 0, "tokens": 5, "count": 2}]}
    provider = BatchProvider(interrupt=True, expire=True)

    def execute():
        with closing(sqlite3.connect(work / "checkpoint.sqlite")) as db:
            initialize(db)
            run_batches(work, db, provider, plan, 8, 100, lambda *_: None, poll_seconds=0)

    with pytest.raises(httpx.ReadTimeout):
        execute()
    assert len(provider.jobs) == 1
    execute()
    execute()
    assert len(provider.jobs) == len(provider.files) == 2
    assert provider.files["file-1"][0]["body"]["input"] == [[20, 21, 22]]
    with closing(sqlite3.connect(work / "checkpoint.sqlite")) as db:
        initialize(db)
        archived = list(fragments(work, db, plan))
        assert [(pq.read_table(path, columns=["id"]).column("id").to_pylist(), count)
                for path, count in archived] == [(["a"], 1), (["b"], 1)]
        assert db.execute("SELECT sum(charged) FROM jobs").fetchone()[0] == 5
        with archived[0][0].open("ab") as stream:
            stream.write(b"corruption")
        with pytest.raises(ValueError, match="corrotto"):
            list(fragments(work, db, plan))


def test_batch_budget_stops_before_upload(tmp_path):
    plan = {"run": "test-run", "chunks": [{"shard": 0, "tokens": 10, "count": 1}]}
    provider = BatchProvider()
    with closing(sqlite3.connect(":memory:")) as db:
        initialize(db)
        with pytest.raises(RuntimeError, match="Budget insufficiente"):
            run_batches(tmp_path, db, provider, plan, 9, 100, lambda *_: None, poll_seconds=0)
    assert not provider.files


def test_openai_request_uses_same_model_and_reorders_vectors():
    def mock(request):
        assert request.url.path == "/v1/embeddings"
        assert json.loads(request.content) == {"input": "paraphrase", "model": MODEL,
                                               "dimensions": DIMENSIONS, "encoding_format": "base64"}
        return httpx.Response(200, json=response([points(1)]))

    with OpenAI("fixture", transport=httpx.MockTransport(mock)) as provider:
        assert list(provider.embed("paraphrase")) == points(1)


def test_rrf_breaks_ties_by_id_and_exposes_independent_evidence():
    def hit(oid, score):
        return {"_id": oid, "_source": {"id": oid}, "_score": score}

    ranked = vector_index.rrf([hit("b", 7), hit("a", 3)], [hit("a", .875), hit("b", .75), hit("c", .625)])
    assert [item["document"]["id"] for item in ranked] == ["a", "b", "c"]
    assert ranked[0]["vector"]["cosine"] == .75 and ranked[0]["lexical"]["rank"] == 2
    assert "lexical" not in ranked[2]


def prepare_fixture(root, name):
    build(Path("data/synthetic/join_demo.jsonl"), root, name)
    write_json(root / "active.json", {"generation": name})
    snapshot = root / name
    public = vector_index.directory(root, name)
    public.mkdir(parents=True)
    source, target, skipped = "join-demo-source", "join-demo-target", "join-demo-reference"
    records = []
    with closing(sqlite_lookup(snapshot / "lookup.sqlite")) as db:
        for oid in (source, target):
            columns = [{"column_id": column["column_id"], "label": column["header"], "type": "name"}
                       for column in db.execute("SELECT * FROM columns WHERE table_id = ? ORDER BY column_index", (oid,))]
            records.append({"table_id": oid, "description": "Municipal facts " + oid, "columns": columns,
                            "origin": "ollama", "input_sha256": "a" * 64})
    profiles = public / "profiles.parquet"
    pq.write_table(pa.Table.from_pylist(records, schema=SCHEMA), profiles)
    report = {"identity": {"snapshot": file_digest(snapshot / "manifest.json"), "profile_version": PROFILE_VERSION},
              "scope": "fixture", "status": "complete", "valid": 2, "candidates": 3, "corpus_tables": 3,
              "skipped": 1, "skipped_tables": {skipped: {"reason": "fixture"}}, "missing_ids": [],
              "profiles_sha256": file_digest(profiles)}
    write_json(public / "report.json", report)
    corpus = Corpus(snapshot, profiles, public / "report.json")
    work = public / "embeddings"
    plan_dir = work / "plan"
    plan_dir.mkdir(parents=True)
    plan = build_plan(corpus, plan_dir)
    write_json(plan_dir / "manifest.json", plan)
    rows = pq.read_table(plan_dir / "0000.parquet").to_pylist()
    vectors = {tuple(row["tokens"]): points(0) if row["role"] == "tables"
               or row["id"] in {"mentor:join-demo-source:0", "mentor:join-demo-target:2"} else points(1)
               for row in rows}
    with closing(sqlite3.connect(work / "checkpoint.sqlite")) as db:
        initialize(db)
        run_batches(work, db, BatchProvider(vectors=vectors), plan, 50_000, 50_000, lambda *_: None, poll_seconds=0)
    return work, plan


def test_fixture_plan_preserves_table_and_column_refs(tmp_path):
    work, plan = prepare_fixture(tmp_path / "lexical", "semantic-fixture")
    assert plan["counts"] == {"tables": 2, "columns": 5}
    assert plan["coverage"]["skipped_tables"] == 1
    rows = pq.read_table(work / "plan" / "0000.parquet").to_pylist()
    column = next(row for row in rows if row["id"] == "mentor:join-demo-target:2")
    assert (column["header"], column["column_index"], column["table_id"]) == ("Service", 2, "join-demo-target")
    assert column["profile_sha256"] and column["input_sha256"] and column["origin"] == "ollama"


def test_text_search_modes_and_fallback(tmp_path, monkeypatch):
    name = "text-discovery-fixture"
    build(Path("data/synthetic/join_demo.jsonl"), tmp_path, name)
    write_json(tmp_path / "active.json", {"generation": name})
    source, target, reference = "join-demo-source", "join-demo-target", "join-demo-reference"
    coverage = {"profiled_tables": 2, "catalog_tables": 3}
    publication = {"indexes": {"tables": {"index": "tables"}}, "coverage": coverage}
    availability = "ready"
    queries = []
    windows = []

    def catalog_hits(self, snapshot, query, size, *, article_boost, count):
        assert query in ("population survey", "provider offline") and article_boost
        windows.append(size)
        hits = [{"_id": oid, "_score": score, "highlight": {"title": [oid]}}
                for oid, score in [(reference, 5), (source, 4)]]
        return {"hits": {"hits": hits[:size], "total": {"relation": "eq", "value": len(hits)}}}

    def vector_hits(client, index, vector, window):
        assert index == publication["indexes"]["tables"] and vector == tuple(points(0))
        windows.append(window)
        return [
            {"_id": oid, "_score": score, "_source": {"table_id": oid, "description": "Profilo"}}
            for oid, score in [(target, .9), (source, .8)]
        ]

    def embed(request):
        query = json.loads(request.content)["input"]
        queries.append(query)
        if query == "provider offline":
            return httpx.Response(503, json={"error": {"code": "unavailable"}})
        return httpx.Response(200, json=response([points(0)]))

    monkeypatch.setattr(Explorer, "catalog_hits", catalog_hits)
    monkeypatch.setattr(Explorer, "assert_current", lambda *_: None)
    monkeypatch.setattr(Explorer, "semantic_state", lambda *_args, **_kwargs: (availability, publication))
    monkeypatch.setattr(vector_index, "vector_hits", vector_hits)
    monkeypatch.setattr("src.lexical.api.OpenAI", lambda key, **options:
                        OpenAI(key, transport=httpx.MockTransport(embed), **options))
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    with TestClient(create_app(tmp_path, client=object())) as api:
        params = {"q": " population survey ", "snapshot": name, "stats": "true", "kg": "false"}
        lexical = api.get("/home", params=params).json()
        assert [item["table_id"] for item in lexical["items"]] == [reference, source]
        assert lexical["total"] == 2 and not queries

        semantic = api.get("/home", params=params | {"mode": "semantic"}).json()
        assert [item["table_id"] for item in semantic["items"]] == [target, source]
        assert semantic["coverage"] == coverage
        assert all(set(item["signals"]) == {"score", "vector"} for item in semantic["items"])

        hybrid = api.get("/home", params=params | {"mode": "hybrid"}).json()
        assert [item["table_id"] for item in hybrid["items"]] == [source, reference, target]
        assert hybrid["items"][0]["profile"]["description"] == "Profilo"
        assert hybrid["items"][0]["signals"]["lexical"]["rank"] == 2
        assert hybrid["items"][0]["signals"]["vector"]["rank"] == 2
        assert hybrid["items"][1]["evidence"]["title"] == [reference]
        limited = api.get("/home", params=params | {"mode": "hybrid", "limit": 1}).json()
        assert [item["table_id"] for item in limited["items"]] == [source]
        assert limited["ranked_window"] == 3 and windows[-2:] == [50, 50]
        assert queries == ["population survey"] * 3

        failed = api.get("/home", params=params | {"mode": "semantic", "q": "provider offline"})
        assert failed.status_code == 503 and failed.json()["code"] == "unavailable"
        fallback = api.get("/home", params=params | {"mode": "hybrid", "q": "provider offline"}).json()
        assert fallback["effective_mode"] == "catalog" and fallback["items"] == lexical["items"]
        stale = api.get("/home", params=params | {"mode": "semantic", "snapshot": "other"})
        assert stale.status_code == 409 and queries == ["population survey"] * 3 + ["provider offline"] * 2

        monkeypatch.setenv("OPENAI_API_KEY", "")
        unavailable = api.get("/home", params=params | {"mode": "semantic"})
        assert unavailable.status_code == 503 and "OPENAI_API_KEY" in unavailable.json()["message"]
        fallback = api.get("/home", params=params | {"mode": "hybrid"}).json()
        assert fallback["effective_mode"] == "catalog" and fallback["fallback"]["code"] == "unavailable"
        assert fallback["items"] == lexical["items"]

        availability = "incompatible"
        incompatible = api.get("/home", params=params | {"mode": "semantic"})
        assert incompatible.status_code == 503 and incompatible.json()["code"] == "incompatible"


@pytest.mark.integration
def test_rebuild_semantic_indexes_and_search_with_zero_overlap(tmp_path, monkeypatch):
    url = os.environ.get("MENTOR_SEMANTIC_TEST_URL")
    if not url:
        pytest.skip("set MENTOR_SEMANTIC_TEST_URL to a disposable Elasticsearch 8.19 instance")
    root = tmp_path / "lexical"
    name = "semantic-" + uuid4().hex[:8]
    work, plan = prepare_fixture(root, name)
    settings = argparse.Namespace(index_only=True, dry_run=False, lexical_root=root, generation=name,
                                  work_dir=work, profiles_dir=None, elastic_url=url, budget_usd=Decimal("8.5"),
                                  queue_tokens=50_000, elastic_storage_dir=None)
    seen = []

    class QueryEmbedder:
        def __init__(self, key, *, timeout):
            assert key == "fixture"

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def embed(self, query):
            assert query == "survey"
            return points(0)

    with client_for(url) as es:
        try:
            seen.extend(f"mentor-lexical-{name}-{role}" for role in ("exact", "catalog"))
            build_indexes(es, root / name)
            monkeypatch.setenv("OPENAI_API_KEY", "")
            run(settings)
            public = vector_index.directory(root, name)
            saved = vector_index.load_publication(public, name, plan["identity"]["snapshot_sha256"])
            seen.extend(index["index"] for index in saved["indexes"].values())
            with TestClient(create_app(root, url=url)) as api:
                status = api.get("/status").json()
                assert status["capabilities"]["semantic"] == "ready"
                assert status["capabilities"]["semantic_text"] == "unavailable"
                assert status["capabilities"]["hybrid"] == "unavailable"
                assert status["embeddings"]["counts"] == plan["counts"]
                query = {"snapshot": name, "column_id": "mentor:join-demo-source:0"}
                joins = api.get("/semantic/join", params=query)
                assert joins.status_code == 200, joins.text
                assert all(item["table_id"] == "join-demo-target" for item in joins.json()["items"])
                candidate = next(item for item in joins.json()["items"] if item["column"]["column_index"] == 2)
                assert candidate["signals"]["vector"]["cosine"] == pytest.approx(1, abs=.002)
                evidence = api.get("/matches/evidence", params={
                    "snapshot": name, "source_column_id": query["column_id"], "target_column_id": candidate["column"]["column_id"],
                    "counts": "true",
                }).json()
                assert evidence["overlap"] == 0
                preview = api.post("/preview", json={"snapshot": name, "source_id": "join-demo-source",
                                   "target_id": candidate["table_id"], "pairs": [[0, 2]], "attributes": [1]}).json()
                assert preview["measurement"] == "complete"
                assert preview["counts"]["zero"] == preview["source_rows_considered"]
                similar = api.get("/semantic/similar", params={"snapshot": name, "table_id": "join-demo-source"})
                assert [item["table_id"] for item in similar.json()["items"]] == ["join-demo-target"]
                assert api.get("/semantic/similar", params=query | {"snapshot": "other"}).status_code == 409
                monkeypatch.setenv("OPENAI_API_KEY", "fixture")
                monkeypatch.setattr("src.lexical.api.OpenAI", QueryEmbedder)
                text = {"snapshot": name, "q": "survey", "kg": "false"}
                lexical = api.get("/home", params=text | {"mode": "catalog"}).json()
                assert [item["table_id"] for item in lexical["items"]] == ["join-demo-reference"]
                semantic = api.get("/home", params=text | {"mode": "semantic"}).json()
                assert [item["table_id"] for item in semantic["items"]] == ["join-demo-source", "join-demo-target"]
                hybrid = api.get("/home", params=text | {"mode": "hybrid"}).json()
                assert [item["table_id"] for item in hybrid["items"]] == [
                    "join-demo-reference", "join-demo-source", "join-demo-target"]
            run(settings)
            rebuilt = vector_index.load_publication(public, name, plan["identity"]["snapshot_sha256"])
            seen.extend(index["index"] for index in rebuilt["indexes"].values())
            assert rebuilt["indexes"] != saved["indexes"]
        finally:
            if seen:
                es.indices.delete(index=",".join(seen), ignore_unavailable=True)
