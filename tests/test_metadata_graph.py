import json
from math import log2

import pytest
from starlette.testclient import TestClient

from src.lexical.api import Explorer, create_app
from src.lexical.generation import build, read_manifest, write_json
from src.lexical.metadata_graph import FILE, build_graph, identity, open_graph, rerank
from test_lexical_pipeline import raw_table


@pytest.fixture
def graph_snapshot(tmp_path):
    a = raw_table("anchor", [["Name", "Name", "Generic"], ["x", "y", "z"]])
    a["id"] = "http://dbpedia.org/resource/Main_Article?ref=1"
    a["cells"][-1]["Rows"] = [
        {"Href": "Target%20Article", "Title": "Target"},
        {"Href": "/wiki/Target_Article"},
        {"Href": "Unknown_Article"},
        {"Href": "https://example.com/wiki/Target_Article"},
    ]
    same = raw_table("same", [["Generic"], ["z"]])
    same["id"] = "https://dbpedia.org/resource/Main_Article?ref=2"
    target = raw_table("target", [["ＮＡＭＥ", "Generic"], ["x", "z"]])
    target["id"] = "http://dbpedia.org/resource/Target_Article?ref=1"
    isolated = raw_table("isolated", [["Other"], ["z"]])
    tables = [a, same, target, isolated]
    for i in range(49):
        extra = raw_table(f"extra{i:02}", [["Generic"], ["z"]])
        extra["id"] = "http://dbpedia.org/resource/Main_Article?ref=3"
        tables.append(extra)
    source = tmp_path / "tables.json"
    source.write_text("".join(json.dumps(table) + "\n" for table in tables), encoding="utf-8")
    root = tmp_path / "snapshots"
    build(source, root, "fixture")
    write_json(root / "active.json", {"generation": "fixture"})
    return root, source


def test_observed_graph_and_deterministic_reranking(graph_snapshot):
    root, _ = graph_snapshot
    path = root / "fixture"
    expected = identity(path, read_manifest(path))
    candidates = [("anchor", 10), ("isolated", 9.5), ("same", 9), ("target", 8.6)]

    def inspect():
        with open_graph(path, expected) as db:
            assert db.execute("SELECT degree FROM headers WHERE header='generic'").fetchone() == (52,)
            assert db.execute("SELECT degree FROM headers WHERE header='name'").fetchone() == (2,)
            return rerank(db, candidates), list(db.iterdump())

    report = build_graph(path)
    assert report["counts"]["links"] == 4
    assert report["counts"]["unresolved_links"] == 2
    ranked, dump = inspect()
    build_graph(path)
    assert inspect() == (ranked, dump)
    assert [table for table, _ in ranked] == ["anchor", "target", "isolated", "same"]
    by_id = dict(ranked)
    assert by_id["target"]["lexical_rank"] == 4
    assert by_id["target"]["bonus"] == 0.15
    assert by_id["isolated"]["bonus"] == 0
    assert by_id["same"]["bonus"] == pytest.approx(0.15 * 0.5 / log2(51))
    for table in ("anchor", "target"):
        evidence = {edge["type"]: edge for edge in by_id[table]["relations"]}
        assert len(evidence) == (3 if table == "anchor" else 2)
        linked, header = evidence["article_link"], evidence["shared_header"]
        assert linked["type"] == "article_link"
        assert (linked["link_from"], linked["row"], linked["column"]) == ("anchor", 1, 2)
        assert (header["type"], header["node"]) == ("shared_header", "name")
    with open_graph(path, expected) as db:
        assert [table for table, _ in rerank(db, [("isolated", 0), ("anchor", 0)])] == ["isolated", "anchor"]


def test_home_graph_opt_out_and_fallback(graph_snapshot, monkeypatch):
    root, source = graph_snapshot
    path = root / "fixture"

    class CatalogSearch:
        def search(self, *, size, **kwargs):
            self.size = size
            self.query = kwargs["query"]
            hits = [("anchor", 10), ("isolated", 9.5), ("same", 9), ("target", 8.6)]
            return {"timed_out": False, "_shards": {"total": 1, "successful": 1, "failed": 0},
                    "hits": {"total": {"value": len(hits), "relation": "eq"},
                             "hits": [{"_id": oid, "_score": score} for oid, score in hits[:size]]}}

    backend = CatalogSearch()
    monkeypatch.setattr(Explorer, "identity", lambda *args: {"index": "test"})
    monkeypatch.setattr(Explorer, "assert_current", lambda *args: None)
    with TestClient(create_app(root, client=backend)) as client:
        def home(**params):
            response = client.get("/home", params={"q": "name", "limit": 2, **params})
            assert response.status_code == 200
            answer = response.json()
            return answer["kg"], [row["table_id"] for row in answer["items"]]

        assert home() == ("missing", ["anchor", "isolated"])
        build_graph(path)
        assert client.get("/status").json()["capabilities"]["kg"] == "ready"
        graph = client.get("/graph", params={"snapshot": "fixture", "table_id": "anchor", "headers": "true"}).json()
        assert graph["article"] == {"id": "Main_Article", "degree": 51}
        assert graph["links"] == [{"id": "Target_Article", "degree": 1, "count": 2}]
        assert graph["headers"] == [{"id": "name", "degree": 2, "label": "Name"}]
        assert graph["more_peers"] and len(graph["peers"]) == 8
        article = client.get("/graph/article", params={"snapshot": "fixture", "article": "Target_Article"}).json()
        assert [table["table_id"] for table in article["items"]] == ["target"]
        assert home() == ("ready", ["anchor", "target"])
        lexical = client.get("/home", params={"q": "name", "limit": 4}).json()
        moved = next(item for item in lexical["items"] if item["table_id"] == "target")
        assert moved["kg"]["lexical_rank"] == 4 and moved["kg"]["reranked_rank"] == 2
        monkeypatch.setattr(Explorer, "text_candidates", lambda *_: ([
            {"_id": "isolated", "_source": {"table_id": "isolated"}, "_score": 0.9},
            {"_id": "target", "_source": {"table_id": "target"}, "_score": 0.8},
        ], {}))
        hybrid = client.get("/home", params={"q": "name", "mode": "hybrid", "limit": 4}).json()
        by_id = {item["table_id"]: item for item in hybrid["items"]}
        assert by_id["target"]["signals"]["lexical"]["rank"] == 2
        assert by_id["target"]["signals"]["vector"]["rank"] == 2
        assert "vector" not in by_id["anchor"]["signals"]
        home()
        assert backend.size == 50
        assert home(kg="false") == ("disabled", ["anchor", "isolated"])
        assert backend.size == 2
        stats = client.get("/home", params={"q": "Target Article", "stats": "true", "kg": "false"}).json()
        assert stats["total"] == 4 and stats["elapsed_ms"] >= 0
        assert backend.query["bool"]["should"][1]["match_phrase"]["context"]["query"] == "Target_Article"
        build(source, root, "other")
        (root / "other" / FILE).write_bytes((path / FILE).read_bytes())
        write_json(root / "active.json", {"generation": "other"})
        assert client.get("/graph", params={"snapshot": "fixture", "table_id": "anchor"}).status_code == 409
        assert home() == ("incompatible", ["anchor", "isolated"])
        (root / "other" / FILE).write_bytes(b"corrupt")
        assert home() == ("unavailable", ["anchor", "isolated"])
