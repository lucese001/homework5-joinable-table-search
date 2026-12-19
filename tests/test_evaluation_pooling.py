from collections import Counter
import sqlite3

import pytest

from src.evaluation.frames import Frames
from src.evaluation.pooling import (GROUPS, allocate, build_pool, capped_allocate, development_pairs,
                                    largest_remainders, priority_ids, stratum)
from src.search.brute_force import search as brute_force
from src.search.mergelist import rank_all
from test_mergelist import MemoryBackend


def test_complete_lexical_order_matches_independent_brute_force_with_whole_table_exclusion():
    columns = [
        {"column_id": "q", "table_id": "source", "values": ["Italy", "France"]},
        {"column_id": "sibling", "table_id": "source", "values": ["Italy", "France"]},
        {"column_id": "a", "table_id": "other", "values": ["Italy"]},
        {"column_id": "b", "table_id": "other", "values": ["Italy", "France"]},
        {"column_id": "c", "table_id": "other", "values": ["France"]},
        {"column_id": "d", "table_id": "other", "values": []},
    ]
    excluded = [c["column_id"] for c in columns if c["table_id"] == "source"]
    actual = rank_all(MemoryBackend(columns, page_size=1), ["Italy", "France"], excluded_ids=excluded)
    expected = brute_force(columns, ["Italy", "France"], 500, excluded_ids=excluded)
    assert actual.rows == [(hit.column_id, hit.overlap) for hit in expected] == [("b", 2), ("a", 1), ("c", 1)]
    weighted = rank_all(MemoryBackend(columns), ["Italy", "France"], excluded_ids=excluded,
                        weights={"Italy": 1., "France": 3.})
    assert weighted.rows == [("b", 2), ("c", 1), ("a", 1)]


def test_largest_remainders_and_capped_redistribution_have_independent_expected_values():
    weights = {"engines": 75, "auxiliary": 20, "residual": 5}
    assert largest_remainders(310, weights) == {"engines": 233, "auxiliary": 62, "residual": 15}
    assert capped_allocate(10, weights, {"engines": 2, "auxiliary": 10, "residual": 10}) == {"engines": 2, "auxiliary": 7, "residual": 1}
    assert capped_allocate(8, {"x": 1, "y": 1, "z": 1}, {"x": 1, "y": 10, "z": 10}) == {"x": 1, "y": 4, "z": 3}
    with pytest.raises(ValueError, match="capacity"):
        capped_allocate(4, {"x": 1}, {"x": 3})


def fixture_frames():
    rankings = {"lexical": [f"c{i:04d}" for i in range(500)],
                "semantic": [f"c{i:04d}" for i in range(250, 750)],
                "hybrid": [f"c{i:04d}" for i in range(500, 1000)]}
    masks = {}
    for bit, ranking in enumerate(rankings.values()):
        for oid in ranking:
            masks[oid] = masks.get(oid, 0) | 1 << bit
    for i, mask in enumerate((8, 16, 24)):
        masks.update({f"a{i}{j:03d}": mask for j in range(100)})
    masks.update({f"r{i:04d}": 0 for i in range(2000)})
    priority = set(priority_ids(rankings))
    rows = sorted((oid, mask) for oid, mask in masks.items() if oid not in priority)
    counts = Counter(stratum(mask) for _, mask in rows)
    return rankings, masks, rows, counts


def test_pool_priority_disjoint_strata_exact_size_reproducibility_and_conditional_probabilities():
    rankings, masks, rows, counts = fixture_frames()
    pool, manifest = build_pool(rankings, lambda: iter(rows), counts, masks, query_id="T01")
    again, _ = build_pool(rankings, lambda: iter(rows), counts, masks, query_id="T01")
    assert pool == again
    assert len({r["candidate_column_id"] for r in pool}) == len(pool) == 400
    h0 = {r["candidate_column_id"] for r in pool if r["layer"] == "H0"}
    h1 = {r["candidate_column_id"] for r in pool if r["layer"] == "H1"}
    assert len(h0) == 90 and len(h1) == 310 and not h0 & h1
    assert h0 == set(priority_ids(rankings))
    assert manifest["allocation"]["final"] == {"engines": 233, "auxiliary": 62, "residual": 15}
    for row in pool:
        assert row["inclusion_probability"] == row["n_h"] / row["N_h"]
        assert 0 < row["inclusion_probability"] <= 1
        if row["layer"] == "H1":
            assert row["stratum"] == stratum(masks[row["candidate_column_id"]])
    development = development_pairs(rankings, h0 | h1, query_id="T01")
    assert len({r["candidate_column_id"] for r in development}) == 10
    assert not {r["candidate_column_id"] for r in development} & (h0 | h1)


def test_reservoir_rejects_duplicate_or_changed_frames_and_pool_refuses_missing_engine():
    rankings, masks, rows, counts = fixture_frames()
    with pytest.raises(ValueError, match="unique"):
        build_pool(rankings, lambda: iter([rows[0], rows[0], *rows[1:]]), counts, masks, query_id="x")
    with pytest.raises(ValueError, match="counts changed"):
        build_pool(rankings, lambda: iter(rows[:-1]), counts, masks, query_id="x")
    with pytest.raises(ValueError, match="three"):
        priority_ids({"lexical": []})


def test_every_mask_has_one_stratum_and_empty_auxiliary_capacity_redistributes():
    assert all(stratum(mask) in GROUPS for mask in range(32))
    quotas, info = allocate({"engine:1": 1000, "residual": 1000}, 310)
    assert sum(quotas.values()) == 310 and info["redistributed"]
    assert info["final"]["auxiliary"] == 0
    assert quotas["engine:1"] + quotas["residual"] == 310


def create_db(path, schema, tables):
    with sqlite3.connect(path) as db:
        db.executescript(schema)
        for table, rows in tables.items():
            if rows:
                db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in rows[0])})", rows)


def test_disk_frames_have_complete_graph_neighbors_children_and_unprofiled_residual(tmp_path):
    lookup, graph, embedding, hierarchy = [tmp_path / (name + ".sqlite") for name in ("lookup", "graph", "embedding", "hierarchy")]
    create_db(lookup, "CREATE TABLE columns(column_id TEXT,table_id TEXT,distinct_count INT);",
              {"columns": [(f"c{i}", f"t{i}", 0 if i == 13 else 1) for i in range(15)]})
    create_db(graph, """CREATE TABLE tables(table_id TEXT,article TEXT);
        CREATE TABLE links(table_id TEXT,article TEXT);
        CREATE TABLE table_headers(table_id TEXT,header TEXT);""",
        {"tables": [(f"t{i}", "Article" if i < 10 else f"A{i}") for i in range(15)],
         "links": [("t10", "Article")], "table_headers": [("t0", "City"), ("t11", "City")]})
    create_db(embedding, "CREATE TABLE tables(id TEXT,cluster TEXT);", {"tables": [("t0", "P"), ("t2", "P"), ("t12", "P")]})
    create_db(hierarchy, "CREATE TABLE parents(id TEXT,split INT); CREATE TABLE members(parent TEXT,child TEXT,table_id TEXT);",
              {"parents": [("P", 1)], "members": [("P", "A", "t0"), ("P", "A", "t2"), ("P", "B", "t12")]})
    frames = Frames(tmp_path / "work.sqlite", lookup, graph, embedding, hierarchy)
    try:
        selected = frames.prepare_auxiliary([("T01", "t0")])
        assert selected["T01"]["child"] == "A"
        assert frames.db.execute("SELECT count(*) FROM kg_tables").fetchone()[0] == 12
        rankings = {"lexical": ["c1"], "semantic": ["c2"], "hybrid": ["c12"]}
        counts, masks, available = frames.select("T01", "t0", rankings)
        rows = dict(frames.rows())
        assert available == 13 and sum(counts.values()) == 10
        assert "c0" not in rows and "c13" not in rows
        assert masks["c2"] & 16 and not masks["c12"] & 16
        assert rows["c10"] & 8 and rows["c11"] & 8
        assert rows["c14"] == 0  # No embedding required for eligibility.
    finally:
        frames.close()
