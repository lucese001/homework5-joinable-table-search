import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from analysis.clustering_study import bipartite_graph, digest_ids, graph_sweep, read_vectors, split
from src.clustering.algorithms import unit
from src.clustering.study import Budget, choose, sizes, stability, sweep
from src.data.pipeline import sha256_file
from src.semantic.embedding_inputs import VECTOR


def budget():
    return Budget({"max_seconds": 60, "max_rss_bytes": 2 * 2**30})


def test_sizes_include_empty_groups_isolates_and_known_gini():
    summary = sizes([0, 0, 1, 1, -1], groups=3)
    assert summary["sizes"] == [0, 2, 2]
    assert summary["empty_groups"] == 1
    assert summary["coverage"] == .8
    assert summary["gini"] == pytest.approx(1 / 3)
    assert summary["max_over_mean"] == 1.5


def test_ari_uses_all_three_pairs_and_is_label_invariant():
    pairs, minimum = stability({42: np.array([0, 0, 1, 1]), 43: np.array([1, 1, 0, 0]),
                                44: np.array([0, 1, 0, 1])}, np.arange(4))
    assert len(pairs) == 3
    assert pairs[0]["ari"] == 1
    assert minimum == -.5


def test_selection_filters_rejections_and_breaks_ties_before_smaller_k():
    rows = [dict(k=2, accepted=False, silhouette_mean=1., ari_min=1.),
            dict(k=4, accepted=True, silhouette_mean=.4, ari_min=.8),
            dict(k=8, accepted=True, silhouette_mean=.4, ari_min=.9),
            dict(k=6, accepted=True, silhouette_mean=.4, ari_min=.9)]
    assert choose(rows)["k"] == 6
    assert choose(rows[:1]) is None


def synthetic():
    rng = np.random.default_rng(4)
    matrix = unit(np.repeat(np.eye(2), 80, axis=0) + rng.normal(0, .01, (160, 2)))
    training = np.r_[np.arange(60), np.arange(80, 140)]
    evaluation = np.r_[np.arange(60, 80), np.arange(140, 160)]
    constraints = {"minimum_size_absolute": 25, "minimum_size_denominator": 100,
                   "minimum_ari": .7, "minimum_coverage": 1., "minimum_silhouette": .08}
    return matrix, training, evaluation, constraints


def test_separated_fixture_selects_two_groups_on_fixed_heldout_data():
    matrix, training, evaluation, constraints = synthetic()
    results, labels = sweep(matrix, training, evaluation, [2, 8], [42, 43, 44], constraints,
                           {"n_init": 3, "batch_size": 64, "max_iter": 30}, budget())
    assert choose(results)["k"] == 2
    assert results[0]["ari_min"] == 1
    assert all(s["sizes"]["sizes"] == [80, 80] for s in results[0]["seeds"])
    assert results[0]["silhouette_mean"] > .99
    assert len(results[0]["ari_pairs"]) == 3
    assert results[1]["reasons"] == ["insufficient_training_evaluation_or_size"]
    assert set(labels[2]) == {42, 43, 44}


@pytest.mark.parametrize("problem", ["overlap", "only_two_seeds", "zero_vector"])
def test_invalid_experimental_setup_fails(problem):
    matrix, training, evaluation, constraints = synthetic()
    seeds = [42, 43, 44]
    if problem == "overlap":
        evaluation[0] = training[0]
    elif problem == "only_two_seeds":
        seeds.pop()
    else:
        matrix[0] = 0
    with pytest.raises(ValueError):
        sweep(matrix, training, evaluation, [2], seeds, constraints, {}, budget())


def test_frozen_split_is_reproducible_disjoint_and_exhaustive():
    train, evaluation = split(100, .25, 42)
    alternate_train, alternate_evaluation = split(100, .25, 42)
    assert len(evaluation) == 25
    assert not set(train) & set(evaluation)
    assert set(train) | set(evaluation) == set(range(100))
    assert np.array_equal(train, alternate_train)
    assert np.array_equal(evaluation, alternate_evaluation)
    assert digest_ids(["a", "b"]) != digest_ids(["b", "a"])


def test_graph_fixture_drops_dangling_anchors_and_keeps_isolate_in_denominator():
    graph, weights, active, info = bipartite_graph(5, np.array([0, 1, 2, 3, 4]),
                                                 np.array([0, 0, 1, 1, 2]), np.ones(5))
    assert graph.vcount() == 6 and graph.ecount() == 4
    assert info["isolated_tables"] == 1
    plan = {"seeds": [42, 43, 44], "kg_resolution": [1.], "leiden_iterations": 4,
            "kg_constraints": {"minimum_ari": .7, "minimum_size_absolute": 2, "minimum_connected_coverage": 1.}}
    rows, assignments, best = graph_sweep(graph, weights, active, 5, np.arange(5), plan, budget())
    assert best["resolution"] == 1.
    assert rows[0]["ari_min"] == 1.
    assert rows[0]["modularity_mean_at_1"] == pytest.approx(.5)
    assert all(s["sizes"]["sizes"] == [2, 2] and s["sizes"]["coverage"] == .8 for s in rows[0]["seeds"])
    assert assignments[1.][42][4] == -1


def test_graph_without_edges_rejects_all_resolutions_explicitly():
    graph, weights, active, _ = bipartite_graph(2, np.array([], dtype=int), np.array([], dtype=int), np.array([]))
    rows, assignments, best = graph_sweep(graph, weights, active, 2, np.arange(2), {"kg_resolution": [.5, 1.]}, budget())
    assert best is None and not assignments
    assert len(rows) == 2 and all(r["reasons"] == ["no_connected_edges"] for r in rows)


def test_resource_limit_stops_work():
    limiter = Budget({"max_seconds": 60, "max_rss_bytes": 1})
    with pytest.raises(RuntimeError, match="RSS budget"):
        limiter.check()


def test_archive_reader_selects_only_table_vectors_and_does_not_replace_missing_ids(tmp_path, monkeypatch):
    (tmp_path / "plan").mkdir()
    public = {"run": "test", "identity": {"dimensions": 256}, "counts": {"tables": 1, "columns": 1}, "coverage": {}}
    (tmp_path / "plan/manifest.json").write_text(json.dumps(public))
    import sqlite3
    sqlite3.connect(tmp_path / "checkpoint.sqlite").close()
    fragment = tmp_path / "vectors.parquet"
    schema = VECTOR.with_metadata({"run": "test"})
    rows = [{"role": "tables", "id": "t1", "table_id": "t1", "vector": [1.] * 256},
            {"role": "columns", "id": "c1", "table_id": "t1", "column_id": "c1", "vector": [2.] * 256}]
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), fragment)
    (tmp_path / "outcome.json").write_text(json.dumps({"sha256": sha256_file(fragment)}))
    monkeypatch.setattr("analysis.clustering_study.fragments", lambda *args: iter([(fragment, 2)]))
    before = {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in tmp_path.rglob("*") if p.is_file()}
    ids, matrix, hashes = read_vectors(tmp_path, public, ["t1", "missing"], budget())
    assert ids == ["t1"] and matrix.shape == (1, 256)
    assert np.linalg.norm(matrix[0]) == pytest.approx(1)
    assert len(hashes) == 1
    assert before == {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in before}
