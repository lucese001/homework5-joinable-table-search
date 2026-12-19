import hashlib
import io
import json
import os
from pathlib import Path
import tarfile

import httpx
import pytest
from starlette.testclient import TestClient

from demo import web
from src.data.pipeline import sha256_file
from src.lexical import api
from src.index.identity import client_for
from src.lexical.__main__ import activate
from src.lexical.api import create_app
from src.lexical.archive import extract_archive
from src.lexical.generation import build, write_json
from src.lexical.indexes import VerifiedSession, build_indexes, encode, parquet_rows
from src.lexical.metadata_graph import build_graph
from src.lexical.sampling import sample
from src.lexical.store import Store, join_preview
from src.search.brute_force import search as brute_force


def raw_table(oid, rows):
    return {"_id": {"$oid": oid}, "id": f"urn:{oid}", "referenceContext": "City and Province",
            "maxDimensions": {"row": len(rows) - 1, "column": len(rows[0]) - 1},
            "cells": [{"Coordinates": {"row": row, "column": col}, "isHeader": row == 0,
                       "cleanedText": text} for row, values in enumerate(rows)
                      for col, text in enumerate(values)]}


@pytest.fixture
def lexical_raw(tmp_path):
    source = tmp_path / "tables.json"
    long_text = "é" * 17000
    tables = [
        raw_table("left", [["City", "Province"], ["Springfield", "IL"], ["Springfield", "MA"],
                           ["Albany", "NY"], ["Empty", None], [long_text, "IL"]]),
        raw_table("right", [["City", "Province", "Label"], ["Springfield", "MA", "one"],
                            ["Springfield", "MA", "two"], ["Springfield", "MO", "three"],
                            ["Albany", "CA", "four"], [long_text, "IL", "long"]]),
        raw_table("duplicates", [["A"], ["A"]]),
        raw_table("duplicates", [["B"], ["B"]]),
    ]
    source.write_text("\n".join(json.dumps(table) for table in tables) + "\n{invalid\n", encoding="utf-8")
    return source, long_text


def test_generation_snapshot_and_composite_join(tmp_path, lexical_raw):
    source, long_text = lexical_raw
    root = tmp_path / "generations with spaces"
    saved = build(source, root, "fixture", audit=True)
    assert saved["totals"]["input_lines"] == 5
    assert saved["totals"]["accepted_tables"] == 2
    assert saved["totals"]["rejected_tables"] == 3
    assert build(source, root, "fixture", audit=True) == saved
    path = root / "fixture"
    rejects = [json.loads(row) for row in (path / "rejections.jsonl").read_text().splitlines()]
    assert [row["line_number"] for row in rejects] == [3, 4, 5]
    assert all("duplicate_table_id" in row["issues"] for row in rejects[:2])
    store = Store(path)
    try:
        assert store.frequency("Springfield") == 2
        assert store.distinct(store.column("mentor:left:0")) == ["Albany", "Empty", "Springfield", long_text]
        assert [cell["row_index"] for cell in store.cells("left", 2, 4, [1])] == [2, 3]
        preview = join_preview(store, store.table("left"), store.table("right"), [(0, 0), (1, 1)], [2])
        assert preview["counts"] == {"zero": 3, "single": 1, "multiple": 1, "indeterminate": 0}
        assert preview["output_rows"] == 6
        limited = join_preview(store, store.table("left"), store.table("right"), [(0, 0), (1, 1)], [2],
                               scan_rows=3)
        assert limited["measurement"] == "sample" and limited["output_rows"] is None
        assert limited["counts"]["indeterminate"] == 1
        assert limited["counts"]["multiple"] == 1
    finally:
        store.close()

    write_json(root / "active.json", {"generation": "fixture"})
    with TestClient(create_app(root, client=object())) as client:
        status = client.get("/status").json()
        health = client.get("/health").json()
        assert status["service_version"] == health["service_version"] == 14
        assert status["api_version"] == health["api_version"] == 2
        assert status["capabilities"]["browse"] == status["capabilities"]["preview"] == "ready"
        assert status["capabilities"]["exact"] == "missing"
        assert status["capability_details"]["exact"]["action"]
        assert client.get("/home").json()["items"][0]["table_id"] == "left"
        assert client.get("/viewport", params={"snapshot": "fixture", "table_id": "left"}).status_code == 200
        params = {"snapshot": "fixture", "table_id": "left", "row_offset": 5, "row_limit": 1, "column_limit": 1}
        assert client.get("/viewport", params=params).json()["cells"][0]["text"] == long_text[:500] + "…"
        assert client.get("/viewport", params=params | {"full_text": "true"}).json()["cells"][0]["text"] == long_text
        assert client.get("/table", params={"snapshot": "old", "table_id": "left"}).status_code == 409
        assert client.get("/home", params={"q": "city"}).status_code == 503


def test_data_viewport_compacts_only_full_header_rows(tmp_path):
    source = tmp_path / "tables.jsonl"
    mixed = raw_table("mixed", [["Place", "Population"], ["Name", "People"], ["Name", "10"],
                               [None, None], ["Section", "Total"], ["Group", "20"], ["Rome", "30"]])
    for cell in mixed["cells"]:
        row, column = (cell["Coordinates"][axis] for axis in ("row", "column"))
        cell["isHeader"] = row in (0, 1, 4) or (row == 5 and column == 0)
    mixed["cells"] = [cell for cell in mixed["cells"] if cell["Coordinates"]["row"] != 3]
    plain = raw_table("plain", [["Rome"], ["Milan"]])
    plain["cells"][0]["isHeader"] = False
    header_only = raw_table("header-only", [["Place", "Population"]])
    source.write_text("\n".join(map(json.dumps, (mixed, plain, header_only))), encoding="utf-8")
    root = tmp_path / "generations"
    build(source, root, "fixture")
    write_json(root / "active.json", {"generation": "fixture"})
    with TestClient(create_app(root, client=object())) as client:
        params = {"snapshot": "fixture", "table_id": "mixed", "column_indexes": "1,0"}
        raw = client.get("/viewport", params=params | {"row_limit": 2}).json()
        assert [cell["row_index"] for cell in raw["cells"]] == [0, 0, 1, 1]
        assert all(cell["is_header"] for cell in raw["cells"])

        page = client.get("/viewport", params=params | {"data_rows": "true", "row_limit": 2}).json()
        assert page["table"]["row_count"] == 7 and page["table"]["data_row_count"] == 4
        assert [column["column_index"] for column in page["columns"]] == [1, 0]
        assert (page["row_offset"], page["row_stop"], page["row_indexes"]) == (0, 2, [2, 3])
        assert [(cell["row_index"], cell["text"], cell["is_header"]) for cell in page["cells"]] == [
            (2, "Name", False), (2, "10", False)]

        params |= {"data_rows": "true", "row_offset": 1, "row_limit": 3, "column_indexes": "0"}
        page = client.get("/viewport", params=params).json()
        assert (page["row_offset"], page["row_stop"], page["row_indexes"]) == (1, 4, [3, 5, 6])
        assert [(cell["row_index"], cell["text"], cell["is_header"]) for cell in page["cells"]] == [
            (5, "Group", True), (6, "Rome", False)]
        past_end = client.get("/viewport", params=params | {"row_offset": 6}).json()
        assert (past_end["row_offset"], past_end["row_stop"], past_end["row_indexes"], past_end["cells"]) == (4, 4, [], [])

        params |= {"row_offset": 0}
        plain_page = client.get("/viewport", params=params | {"table_id": "plain"}).json()
        assert plain_page["row_indexes"] == [0, 1]
        assert plain_page["cells"][0]["text"] == "Rome"
        empty_page = client.get("/viewport", params=params | {"table_id": "header-only"}).json()
        assert empty_page["row_indexes"] == [] and empty_page["table"]["data_row_count"] == 0
        assert empty_page["columns"][0]["header"] == "Place"


def test_web_proxy_searches_and_local_preview_contract(tmp_path, monkeypatch):
    source = Path("data/synthetic/join_demo.jsonl")
    build(source, tmp_path, "join-demo")
    write_json(tmp_path / "active.json", {"generation": "join-demo"})
    backend = create_app(tmp_path, client=object())
    http_client = httpx.AsyncClient
    monkeypatch.setattr(web.httpx, "AsyncClient", lambda **kwargs:
                        http_client(transport=httpx.ASGITransport(app=backend), **kwargs))
    plan = {"snapshot": "join-demo", "source_id": "join-demo-source", "target_id": "join-demo-target",
            "pairs": [[0, 0]], "attributes": [2]}
    with TestClient(web.app()) as client:
        assert client.get("/stato").status_code == 200
        assert client.get("/cluster").status_code == 200
        version = client.get("/health").json()["explorer_version"]
        prefix = f"/assets/v{version}"
        assert f'{prefix}/app.js' in client.get("/").text
        assert client.get(f"{prefix}/semantic.js").status_code == 200
        asset = client.get(f"{prefix}/app.js")
        cached = client.get(f"{prefix}/app.js", headers={"If-None-Match": asset.headers["etag"]})
        assert cached.status_code == 304 and cached.headers["cache-control"] == "no-cache"
        sample = client.get("/api/clusters", params={"snapshot": "join-demo", "view": "kg"})
        assert sample.status_code == 503 and sample.json()["code"] == "missing"
        columns = client.post("/api/exact", json={"snapshot": "join-demo", "column_id": "mentor:join-demo-source:0"})
        assert columns.status_code == 503 and columns.json()["code"] == "missing"
        tables = client.post("/api/matches", json={"snapshot": "join-demo", "selections": [
            {"table_id": "join-demo-source", "columns": ["mentor:join-demo-source:0"]},
        ]})
        assert tables.status_code == 503 and tables.json()["code"] == "missing"
        preview = client.post("/api/preview", json=plan)
        assert preview.status_code == 200 and preview.json()["measurement"] == "complete"

    with TestClient(backend) as client:
        single = client.post("/preview", json=plan).json()
        assert single["counts"] == {"zero": 1, "single": 2, "multiple": 2, "indeterminate": 0}
        assert single["output_rows"] == 9

        compound = plan | {"pairs": [[0, 0], [1, 1]]}
        changed = client.post("/preview", json=compound).json()
        assert changed["counts"] == {"zero": 3, "single": 1, "multiple": 1, "indeterminate": 0}
        assert changed["output_rows"] == 6 and changed["source_rows_considered"] == 5
        assert [row["source_row"] for row in changed["examples"]["zero"]] == [1, 3, 4]
        assert [column["header"] for column in changed["schema"]] == ["City", "Province", "Service"]
        invalid = client.post("/preview", json=plan | {"pairs": [[0, 0], [0, 1]]})
        assert invalid.status_code == 422 and invalid.json()["code"] == "invalid_request"

        def switch_during_preview(*args, **kwargs):
            output = join_preview(*args, **kwargs)
            write_json(tmp_path / "active.json", {"generation": "replacement"})
            return output

        monkeypatch.setattr(api, "join_preview", switch_during_preview)
        stale = client.post("/preview", json=compound)
        assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"


def test_digest_collision_and_incomplete_postings(tmp_path, lexical_raw):
    source, value = lexical_raw
    build(source, tmp_path, "digest")
    assert encode("sha256:example") == ("v1:sha256:example", False)
    term, digest = encode(value)
    assert digest and term.startswith("sha256:")

    class Postings:
        candidates = ["mentor:left:0", "mentor:left:1", "mentor:right:0"]

        def posting_pages(self, encoded):
            assert encoded == term
            yield self.candidates

    backend = Postings()
    store = Store(tmp_path / "digest")
    try:
        verify = VerifiedSession(backend, store, float("inf"))
        assert list(verify.posting_pages(value)) == [["mentor:left:0", "mentor:right:0"]]
        backend.candidates.pop()
        with pytest.raises(RuntimeError, match="frequency"):
            list(verify.posting_pages(value))
    finally:
        store.close()


def test_archive_ambiguity_preserves_raw(tmp_path):
    raw = b"{}\n"
    archive = tmp_path / "mentor.tar.gz"
    destination = tmp_path / "tables.json"
    for names in (["tables.json", "./tables.json"], ["tables.json"]):
        with tarfile.open(archive, "w:gz") as stream:
            for name in names:
                member = tarfile.TarInfo(name)
                member.size = len(raw)
                stream.addfile(member, io.BytesIO(raw))
        args = (archive, destination, sha256_file(archive), hashlib.sha256(raw).hexdigest())
        if len(names) == 2:
            with pytest.raises(ValueError, match="Ambiguous"):
                extract_archive(*args)
            assert not destination.exists()
        else:
            assert extract_archive(*args).read_bytes() == raw
            assert extract_archive(*args) == destination


def test_sample_provenance(tmp_path, lexical_raw):
    fixture, _ = lexical_raw
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    source = raw_dir / "tables.json"
    source.write_bytes(fixture.read_bytes())
    first = sample(source, tmp_path / "sample1", seed=42, size=2)
    assert sample(source, tmp_path / "sample2", seed=42, size=2) == first
    picked = sample(source, tmp_path / "target", targets=[
        {"line_number": 2, "table_id": "right", "reason": "positive join"},
    ])
    root = tmp_path / "build"
    build(tmp_path / "target" / "sample.jsonl", root, "target", scope="sample",
          expected_sha256=picked["sample_sha256"], selection=picked)
    [table] = parquet_rows(root / "target" / "catalog.parquet")
    assert (table["line_number"], table["byte_offset"]) == (2, picked["source_byte_offsets"][0])


@pytest.mark.integration
def test_elasticsearch_lexical_pipeline(tmp_path, lexical_raw, monkeypatch):
    url = os.environ.get("MENTOR_LEXICAL_TEST_URL")
    if not url:
        pytest.skip("Set MENTOR_LEXICAL_TEST_URL to an isolated Elasticsearch 8.19 instance")
    from uuid import uuid4

    source, _ = lexical_raw
    first = f"fixture-{uuid4().hex[:12]}"
    second = f"fixture-{uuid4().hex[:12]}"
    with client_for(url) as elastic:
        build(source, tmp_path, first)
        build_indexes(elastic, tmp_path / first, page_size=1)
        activate(tmp_path, first, elastic)
        with TestClient(create_app(tmp_path, client=elastic, page_size=1)) as app:
            assert app.get("/status").json()["capabilities"]["exact"] == "ready"
            search = app.get("/home", params={"q": "City"}).json()
            assert [item["table_id"] for item in search["items"]] == ["left", "right"]
            assert search["items"][0]["evidence"]["headers"]
            assert search["kg"] == "missing"
            build_graph(tmp_path / first)
            graph_search = app.get("/home", params={"q": "City"}).json()
            assert graph_search["kg"] == "ready"
            assert [item["table_id"] for item in graph_search["items"]] == ["left", "right"]
            assert {edge["type"] for edge in graph_search["items"][0]["kg"]["relations"]} == {"shared_header"}
            lexical_search = app.get("/home", params={"q": "City", "kg": "false"}).json()
            assert lexical_search["items"] == search["items"]
            answer = app.post("/exact", json={"snapshot": first, "column_id": "mentor:left:0"}).json()
            assert answer["query_distinct"] == 4
            assert answer["query"][0]["columns"][0]["column_id"] == "mentor:left:0"
            assert answer["items"][0]["table"]["table_id"] == "right"
            assert answer["total"] == 1
            expected = brute_force(parquet_rows(tmp_path / first / "columns.parquet"),
                                   ["Albany", "Empty", "Springfield", lexical_raw[1]], 10,
                                   excluded_ids=["mentor:left:0"])
            assert [(hit["column_id"], hit["overlap"]) for hit in answer["items"]] == [
                (hit.column_id, hit.overlap) for hit in expected
            ] == [("mentor:right:0", 3)]
            grouped = app.post("/matches", json={"snapshot": first, "selections": [{"table_id": "left", "all": True}]})
            assert grouped.status_code == 200
            grouped_result = grouped.json()
            assert grouped_result["total"] == 1 and grouped_result["query_columns"] == 2
            assert grouped_result["items"][0]["table_id"] == "right"
            assert [(match["overlap"], match["query_distinct"]) for match in grouped_result["items"][0]["matches"]] == [(3, 4), (2, 3)]
            with TestClient(create_app(tmp_path, client=elastic, page_size=2, batch_size=3)) as batched:
                faster = batched.post("/exact", json={"snapshot": first, "column_id": "mentor:left:0"})
                assert faster.status_code == 200
                assert faster.json()["items"] == answer["items"]
            build(source, tmp_path, second)
            with pytest.raises(FileNotFoundError):
                activate(tmp_path, second, elastic)
            assert app.get("/status").json()["snapshot"] == first
            build_indexes(elastic, tmp_path / second, page_size=2)

            def interrupted(*args, **kwargs):
                raise TimeoutError("interrupted fixture")

            query = {"snapshot": first, "column_id": "mentor:left:0"}
            with monkeypatch.context() as patch:
                patch.setattr(api, "search", interrupted)
                failed = app.post("/exact", json=query)
                assert failed.status_code == 503 and failed.json()["code"] == "interrupted"

            def switch_during_search(*args, **kwargs):
                from src.search.mergelist import search
                result = search(*args, **kwargs)
                activate(tmp_path, second, elastic)
                return result

            with monkeypatch.context() as patch:
                patch.setattr(api, "search", switch_during_search)
                stale = app.post("/exact", json=query)
                assert stale.status_code == 409 and stale.json()["code"] == "stale_snapshot"
            activate(tmp_path, second, elastic)
            assert app.get("/table", params={"snapshot": first, "table_id": "left"}).status_code == 409
            activate(tmp_path, first, elastic)
            assert app.get("/status").json()["snapshot"] == first
