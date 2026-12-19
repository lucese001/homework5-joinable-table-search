from contextlib import contextmanager
import json
import math

from starlette.testclient import TestClient

from src.lexical.api import create_app, Explorer
from src.lexical.generation import build, write_json
from src.search.brute_force import search as brute_force
from src.semantic import vector_index
from test_lexical_pipeline import raw_table


def test_table_ranking_matches_independent_column_oracle(tmp_path, monkeypatch):
    raw = {
        "left": [["Country", "GDP", "Empty"], ["a", "a", None], ["b", None, None], ["c", None, None]],
        "other": [["Code"], ["x"], ["y"], ["z"]],
        "reuse": [["Names", "GDP"], ["a", "1"], ["b", "2"], ["c", "3"], ["x", "4"]],
        "tie": [["Names"], ["a"], ["b"], ["c"], ["x"]],
        "partial": [["Names", "GDP"], ["a", "6"], ["z", "7"]],
        "broad": [["Name" for _ in range(33)], ["q" for _ in range(33)]],
    }
    source = tmp_path / "tables.jsonl"
    source.write_text("\n".join(json.dumps(raw_table(oid, rows)) for oid, rows in raw.items()), encoding="utf-8")
    build(source, tmp_path, "fixture")
    write_json(tmp_path / "active.json", {"generation": "fixture"})

    all_columns = [{"table_id": oid, "column_id": f"mentor:{oid}:{i}", "header": name,
                    "values": [row[i] for row in rows[1:] if row[i] is not None]}
                   for oid, rows in raw.items() for i, name in enumerate(rows[0])]
    target_columns = [column for column in all_columns if column["table_id"] not in {"left", "other"}]

    class Backend:
        def __init__(self, *args, **kwargs):
            pass

        @contextmanager
        def snapshot(self, metrics):
            yield self

        def posting_pages(self, value):
            for col in all_columns:
                if value in col["values"]:
                    yield [col["column_id"]]

        def check_deadline(self):
            pass

    monkeypatch.setattr("src.lexical.api.VerifiedBackend", Backend)
    monkeypatch.setattr(Explorer, "identity", lambda *args: {})
    monkeypatch.setattr(Explorer, "assert_current", lambda *args: None)
    query = [column for column in all_columns if column["table_id"] in {"left", "other"} and column["values"]]
    expected = {}
    for column in query:
        best = {}
        for hit in brute_force(target_columns, column["values"], len(target_columns)):
            best.setdefault(hit.table_id, hit)
        for table_id, hit in best.items():
            expected.setdefault(table_id, []).append(hit)
    order = sorted(expected, key=lambda oid: (-sum(hit.coverage for hit in expected[oid]), -len(expected[oid]),
                                              -sum(hit.overlap for hit in expected[oid]), oid))

    with TestClient(create_app(tmp_path, client=object())) as client:
        response = client.post("/matches", json={"snapshot": "fixture", "limit": 2, "selections": [
            {"table_id": "left", "all": True}, {"table_id": "other", "columns": ["mentor:other:0"]},
        ]})
        assert response.status_code == 200
        result = response.json()
        assert result["total"] == 3 and result["query_columns"] == 3 and result["skipped_columns"] == 1
        assert [item["table_id"] for item in result["items"]] == order[:2] == ["reuse", "tie"]
        for item in result["items"]:
            assert item["coverage"] == sum(hit.coverage for hit in expected[item["table_id"]]) / 3
            assert {match["target"]["column_id"] for match in item["matches"]} == {f"mentor:{item['table_id']}:0"}
        assert result["items"][0]["header_hints"] == [{"column_index": 1, "header": "GDP"}]

        response = client.post("/matches", json={"snapshot": "fixture", "selections": [{"table_id": "broad", "all": True}]})
        assert response.status_code == 422 and response.json()["code"] == "selection_limit"
        response = client.post("/matches", json={"snapshot": "fixture", "selections": [{
            "table_id": "broad", "all": True, "exclude": ["mentor:broad:0"],
        }]})
        assert response.status_code == 200 and response.json()["query_columns"] == 32
        assert response.json()["total"] == 0
        response = client.post("/matches", json={"snapshot": "fixture", "selections": [{
            "table_id": "left", "columns": ["mentor:left:2"],
        }]})
        assert response.status_code == 422 and response.json()["code"] == "empty_column"
        response = client.get("/viewport", params={"snapshot": "fixture", "table_id": "left", "column_indexes": "2,0"})
        assert [column["column_index"] for column in response.json()["columns"]] == [2, 0]
        assert {cell["column_index"] for cell in response.json()["cells"]} == {0, 2}

    class SemanticClient:
        def options(self, **kwargs):
            return self

    def source_vector(client, name, cid):
        if cid == "mentor:other:0":
            return None
        return {"column_id": cid, "table_id": "left"}, cid

    def vector_hits(client, index, vector, window, *, filters):
        assert filters[0]["bool"]["must_not"] == [{"terms": {"table_id": ["left", "other"]}}]
        # Two hits from one table compete for the same source column.
        candidates = [("broad", 0), ("tie", 0), ("reuse", 0), ("reuse", 1)]
        return [{"_id": f"mentor:{oid}:{index}", "_score": .9 - rank / 10, "_source": {"table_id": oid,
                 "column_id": f"mentor:{oid}:{index}"}} for rank, (oid, index) in enumerate(candidates)]

    monkeypatch.setattr(Explorer, "semantic_state", lambda *args, **kwargs: (
        "ready", {"indexes": {"columns": {"index": "test"}}}))
    monkeypatch.setattr(vector_index, "source_vector", source_vector)
    monkeypatch.setattr(vector_index, "vector_hits", vector_hits)
    with TestClient(create_app(tmp_path, client=SemanticClient())) as client:
        body = {"snapshot": "fixture", "selections": [
            {"table_id": "left", "all": True}, {"table_id": "other", "all": True}]}
        semantic = client.post("/matches", json=body | {"mode": "semantic"}).json()
        assert [item["table_id"] for item in semantic["items"]] == ["broad", "tie", "reuse"]
        assert semantic["unprofiled_columns"][0]["column_id"] == "mentor:other:0"
        assert semantic["items"][0]["matches"][0]["semantic"]["rank"] == 1
        assert "overlap" not in semantic["items"][0]["matches"][0]
        assert {pair["target"]["column_id"] for pair in semantic["items"][-1]["matches"]} == {"mentor:reuse:0"}
        hybrid = client.post("/matches", json=body | {"mode": "hybrid"}).json()
        assert hybrid["items"][0]["table_id"] == "reuse"
        assert any("overlap" in pair and "semantic" in pair for pair in hybrid["items"][0]["matches"])
        assert all("kg" not in item for item in hybrid["items"])

        missing = body | {"selections": [{"table_id": "other", "all": True}]}
        rejected = client.post("/matches", json=missing | {"mode": "semantic"})
        assert rejected.status_code == 422 and rejected.json()["code"] == "unprofiled"
        fallback = client.post("/matches", json=missing | {"mode": "hybrid"}).json()
        assert fallback["effective_mode"] == "lexical" and fallback["fallback"]["code"] == "unprofiled"


def test_exact_idf_uses_complete_overlap_and_breaks_ties_before_k(tmp_path, monkeypatch):
    columns = {
        "query": ["common", "rare", "both", "rare"],
        "high": ["common", "rare", "both"],
        "a_common": ["common", "both"],
        "b_rare": ["rare", "both", "rare"],
        "c_rare": ["rare", "both"],
        "d": ["common"], "e": ["common"], "f": ["common"],
    }
    source = tmp_path / "tables.jsonl"
    source.write_text("\n".join(json.dumps(raw_table(oid, [["Key"], *[[value] for value in values]]))
                                for oid, values in columns.items()), encoding="utf-8")
    build(source, tmp_path, "fixture")
    write_json(tmp_path / "active.json", {"generation": "fixture"})

    class Backend:
        def __init__(self, *args, **kwargs):
            pass

        @contextmanager
        def snapshot(self, metrics):
            yield self

        def posting_pages(self, value):
            for oid, values in columns.items():
                if value in values:
                    yield [f"mentor:{oid}:0"]

        def metadata(self, ids):
            return {cid: {"table_id": cid.split(":")[1]} for cid in ids}

    monkeypatch.setattr("src.lexical.api.VerifiedBackend", Backend)
    monkeypatch.setattr(Explorer, "identity", lambda *args: {})
    monkeypatch.setattr(Explorer, "assert_current", lambda *args: None)
    actual_df = {term: sum(term in values for values in columns.values()) for term in set(columns["query"])}
    shared = {oid: set(columns["query"]) & set(values) for oid, values in columns.items() if oid != "query"}
    expected = sorted(shared, key=lambda oid: (-len(shared[oid]), -math.fsum(
        math.log(len(columns) / actual_df[term]) for term in shared[oid]), oid))
    with TestClient(create_app(tmp_path, client=object())) as client:
        body = {"snapshot": "fixture", "column_id": "mentor:query:0", "k": 2}
        result = client.post("/exact", json=body).json()
        assert result["tie_breaker"] == "idf"
        assert [item["table_id"] for item in result["items"]] == expected[:2] == ["high", "b_rare"]
        assert result["query_distinct"] == 3 and result["metrics"]["postings_read"] == sum(actual_df.values())
        complete = client.post("/exact", json=body | {"k": len(columns)}).json()
        assert [item["table_id"] for item in complete["items"]] == expected

        frequencies = tmp_path / "fixture" / "frequencies.parquet"
        frequencies.write_bytes(b"corrupt")
        for _ in range(2):
            fallback = client.post("/exact", json=body).json()
            assert fallback["tie_breaker"] == "column_id"
            assert [item["table_id"] for item in fallback["items"]] == ["high", "a_common"]
            frequencies.unlink(missing_ok=True)
