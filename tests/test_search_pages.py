from contextlib import contextmanager
import json
import time

import pytest
from starlette.testclient import TestClient

from src.lexical.api import create_app, Explorer, Snapshot
from src.lexical.generation import build, write_json
from src.semantic import vector_index
from test_lexical_pipeline import raw_table


@pytest.fixture
def catalog(tmp_path):
    values = {"source": ["hit", "rare"], "vector-only": ["other"]}
    values.update({f"t{i:02}": ["hit", "rare"] if i == 63 else ["hit"] for i in range(64)})
    source = tmp_path / "tables.jsonl"
    source.write_text("\n".join(json.dumps(raw_table(oid, [["Key"], *[[value] for value in cells]]))
                                for oid, cells in values.items()), encoding="utf-8")
    build(source, tmp_path, "fixture")
    write_json(tmp_path / "active.json", {"generation": "fixture"})
    return tmp_path, values


def wait_page(client, key, page=1):
    for _ in range(200):
        response = client.get("/search-results", params={"id": key, "snapshot": "fixture", "page": page})
        if response.status_code != 200 or response.json()["state"] == "ready":
            response.raise_for_status()
            return response.json()
        time.sleep(0.01)
    pytest.fail("Search ranking never became available")


def start(client, kind, **fields):
    response = client.post("/search-results", json={"snapshot": "fixture", "kind": kind, **fields})
    assert response.status_code == 202
    return response.json()["id"]


def test_complete_exact_and_hybrid_join_rankings(catalog, monkeypatch):
    root, values = catalog
    reads = []
    cid = "mentor:source:0"

    class Postings:
        def __init__(self, *args, **kwargs):
            pass

        @contextmanager
        def snapshot(self, metrics):
            yield self

        def posting_pages(self, value):
            reads.append(value)
            for oid, cells in values.items():
                if value in cells:
                    yield [f"mentor:{oid}:0"]

        def check_deadline(self):
            pass

    monkeypatch.setattr("src.lexical.api.VerifiedBackend", Postings)
    monkeypatch.setattr(Explorer, "identity", lambda *args: {})
    monkeypatch.setattr(Explorer, "assert_current", lambda *args: None)
    monkeypatch.setattr(Explorer, "semantic_table_ranking", lambda *args: (
        [("vector-only", .01, {0: ({"_id": "mentor:vector-only:0", "_score": .9}, 1)})], []))
    expected = ["t63", *[f"t{i:02}" for i in range(63)]]

    with TestClient(create_app(root, client=object())) as client:
        key = start(client, "exact", column_id=cid, k=1)
        first = wait_page(client, key)
        assert (first["total"], first["pages"], first["page_size"], first["tie_breaker"]) == (64, 6, 12, "idf")
        items = [item["table_id"] for i in range(1, 7) for item in wait_page(client, key, i)["items"]]
        assert items == expected
        assert reads == ["hit", "rare"]
        assert client.get("/search-results", params={"snapshot": "fixture", "id": key, "page": 7}).status_code == 422
        assert client.get("/search-results", params={"snapshot": "fixture", "id": "unknown"}).status_code == 410
        assert client.get("/search-results", params={"snapshot": "other", "id": key}).status_code == 409

        selection = [{"table_id": "source", "all": True}]
        key = start(client, "matches", selections=selection)
        assert [item["table_id"] for i in range(1, 7) for item in wait_page(client, key, i)["items"]] == expected

        key = start(client, "matches", selections=selection, mode="hybrid")
        result = wait_page(client, key)
        assert result["total"] == 65 and result["items"][0]["rank"] == 1
        items = [item for i in range(1, 7) for item in wait_page(client, key, i)["items"]]
        assert {item["table_id"] for item in items} == {*expected, "vector-only"}
        assert [item["rank"] for item in items] == list(range(1, 66))
        assert next(item for item in items if item["table_id"] == "vector-only")["matches"][0]["semantic"]["rank"] == 1


def test_header_uses_all_bm25_matches_and_reranks_one_prefix(catalog, monkeypatch):
    root, _ = catalog
    candidates = [f"t{i:02}" for i in range(64)]
    kg_inputs = []
    closed = []

    class Elastic:
        def options(self, **kwargs):
            return self

        def open_point_in_time(self, **kwargs):
            return {"id": "pit"}

        def close_point_in_time(self, *, id):
            closed.append(id)
            return {"succeeded": True}

        def search(self, **kwargs):
            offset = kwargs.get("search_after", [0])[0]
            hits = [{"_id": oid, "_score": 64 - index, "sort": [index + 1]}
                    for index, oid in enumerate(candidates[offset:offset + 17], offset)]
            return {"hits": {"hits": hits, "total": {"relation": "eq", "value": len(candidates)}}, "pit_id": "next"}

    @contextmanager
    def graph(snapshot):
        yield None

    def rerank(_, hits):
        kg_inputs.append([oid for oid, _ in hits])
        return [(oid, {"lexical_rank": i}) for i, (oid, _) in reversed(list(enumerate(hits, 1)))]

    monkeypatch.setattr(Explorer, "identity", lambda *args: {"index": "catalog"})
    monkeypatch.setattr(Explorer, "assert_current", lambda *args: None)
    monkeypatch.setattr(Snapshot, "graph", graph)
    monkeypatch.setattr("src.lexical.api.rerank", rerank)
    monkeypatch.setattr(Explorer, "text_candidates", lambda *args: ([
        {"_id": oid, "_score": .9, "_source": {"table_id": oid}} for oid in ("t63", "vector-only")], {}))

    with TestClient(create_app(root, client=Elastic())) as client:
        key = start(client, "text", q="catalog", mode="catalog")
        assert wait_page(client, key)["total"] == 64
        items = [item for i in range(1, 7) for item in wait_page(client, key, i)["items"]]
        assert [item["table_id"] for item in items] == candidates[:50][::-1] + candidates[50:]
        assert "kg" in items[49] and "kg" not in items[50]
        key = start(client, "text", q="catalog", mode="hybrid")
        items = [item for i in range(1, 7) for item in wait_page(client, key, i)["items"]]
        assert len(items) == len({item["table_id"] for item in items}) == 65
        by_id = {item["table_id"]: item for item in items}
        assert by_id["t63"]["signals"]["lexical"]["rank"] == 64
        assert by_id["t63"]["signals"]["vector"]["rank"] == 1
        assert "lexical" not in by_id["vector-only"]["signals"]
        assert kg_inputs == [candidates[:50], candidates[:50]]
        assert closed == ["next", "next"]

        key = start(client, "text", q="catalog", mode="semantic")
        assert wait_page(client, key)["total"] == 2
        assert len(closed) == 2

        monkeypatch.setattr(Explorer, "semantic_state", lambda *args: ("ready", {"indexes": {"tables": {"index": "tables"}},
                                                                                 "coverage": {}}))
        monkeypatch.setattr(vector_index, "source_vector", lambda *args: ({"table_id": "source"}, [1]))
        monkeypatch.setattr(vector_index, "retrieve", lambda *args, **kwargs: [
            {"document": {"table_id": oid}, "score": .1} for oid in [*candidates[:13], candidates[0]]])
        key = start(client, "similar", table_id="source")
        assert wait_page(client, key)["total"] == 13
        assert len(wait_page(client, key, 2)["items"]) == 1
