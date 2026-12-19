import json

import numpy as np
import pytest

from analysis.clustering_full_study import exceeded, output_bytes
from analysis.clustering_study import run
from src.clustering.study import heldout_split, preflight
from src.data.pipeline import sha256_file
from src.evaluation.inventory import load
from test_evaluation_verification import full_fixture
from test_evaluation_inventory import inventory_fixture


@pytest.mark.parametrize("ram,disk,expected", [
    (10, 3, []), (9, 3, ["insufficient_available_ram"]),
    (10, 2, ["insufficient_available_disk"]),
    (9, 2, ["insufficient_available_ram", "insufficient_available_disk"]),
])
def test_preflight_observes_both_frozen_resource_gates(tmp_path, ram, disk, expected):
    result = preflight({}, minimum_ram=10, minimum_disk=3, path=tmp_path, available_ram=ram, available_disk=disk)
    assert result["reasons"] == expected
    assert result["status"] == ("blocked" if expected else "ready")


def test_full_heldout_caps_are_fixed_disjoint_and_exhaustive():
    training, evaluation = heldout_split(541945, .25, 42, 2048)
    assert len(evaluation) == 2048
    assert len(training) == 539897
    assert len(np.intersect1d(training, evaluation)) == 0
    assert np.array_equal(np.sort(np.r_[training, evaluation]), np.arange(541945))
    assert np.array_equal(evaluation, heldout_split(541945, .25, 42, 2048)[1])
    assert len(heldout_split(50000, .25, 42, 1024)[1]) == 1024
    assert len(heldout_split(100, .25, 42, 1024)[1]) == 25


def test_monitor_limits_and_output_measurement(tmp_path):
    limits = {"max_rss_bytes": 8, "max_seconds": 2, "max_output_bytes": 3}
    assert exceeded(8, 2, 3, limits) == []
    assert exceeded(9, 3, 4, limits) == ["worker_tree_rss_limit", "time_limit", "output_limit"]
    assert output_bytes(tmp_path / "absent") == 0
    (tmp_path / "one").write_bytes(b"abc")
    assert output_bytes(tmp_path) == 3


def full_plan(tmp_path, generation):
    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    plan = load(root / "config/clustering_study_full.json")
    plan["generation"] = generation
    target = tmp_path / "plan.json"
    target.write_text(json.dumps(plan))
    return target


def test_failed_preflight_creates_no_generation_and_reads_no_dataset(tmp_path, monkeypatch):
    config = full_plan(tmp_path, "fixture")
    output = tmp_path / "data/processed/clusters/fixture/experiments/full-test"
    monkeypatch.setattr("analysis.clustering_study.preflight", lambda *a, **k: {"status": "blocked"})
    with pytest.raises(RuntimeError, match="preflight blocked"):
        run(tmp_path, config, output, full=True)
    assert not output.exists()


def test_full_driver_on_synthetic_generation_preserves_inputs(full_fixture, monkeypatch):
    root = full_fixture
    config = full_plan(root, "fixture")
    lexical = root / "data/processed/lexical/fixture"
    semantic = root / "data/processed/semantic/fixture"
    clusters = root / "data/processed/clusters/fixture"
    active = load(clusters / "active.json")
    manifest = load(lexical / "manifest.json")
    # The shared M1 fixture has no accepted_tables column in its catalog; its total is still 2.
    m1 = {"m1_complete": True, "snapshot_sha256": sha256_file(lexical / "manifest.json"),
        "metadata_inventory": {"checks": [{"name": "clusters.embedding.publication", "actual": sha256_file(semantic / "embeddings.json")}]},
        "offline": {"artifacts": {key: {"sha256": sha256_file(path)} for key, path in [
            ("embedding", clusters / "full" / f"embedding-{active['views']['embedding']['build']}.sqlite"),
            ("graph", lexical / "metadata-kg.sqlite"), ("lexical.lookup.sqlite", lexical / "lookup.sqlite"),
            ("archive.plan", semantic / "embeddings/plan/manifest.json"),
            ("archive.checkpoint", semantic / "embeddings/checkpoint.sqlite")]}}}
    results = root / "results/validation"
    results.mkdir(parents=True)
    (results / "evaluation-m1b-20261219.json").write_text(json.dumps(m1))
    # Synthetic root carries source fingerprints and git provenance without writing source inputs.
    (root / "src/clustering").mkdir(parents=True)
    (root / "src/clustering/study.py").write_text("synthetic source")
    original_run = __import__("subprocess").run
    def provenance(*args, **kwargs):
        kwargs.pop("cwd", None)
        return original_run(*args, **kwargs)
    monkeypatch.setattr("analysis.clustering_study.subprocess.run", provenance)
    monkeypatch.setattr("analysis.clustering_study.preflight", lambda *a, **k: {"status": "ready"})
    fragment = semantic / "embeddings/fragments/0000-00/vectors.parquet"
    monkeypatch.setattr("analysis.clustering_study.fragments", lambda *a: iter([(fragment, 2)]))
    monkeypatch.setattr("analysis.clustering_study.kg_edges", lambda *a: ({}, [], np.array([], dtype=int),
        np.array([], dtype=int), np.array([], dtype=float), np.array([], dtype=int), {}))
    before = {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in (root / "data").rglob("*") if p.is_file()}
    output = clusters / "experiments/full-test"
    report = run(root, config, output, full=True)
    assert report["scope"] == "full" and report["m2_complete"] is True
    assert report["status"] == "full_study_complete"
    assert report["population"]["catalog_tables"] == 2
    assert report["population"]["embedded_tables"] == 1
    assert "sample" not in report
    assert report["embedding_parents"]["selected_k"] is None
    assert report["embedding_children"][0]["selected_k"] == 1
    assert (output / "full-vectors.npz").exists()
    assert before == {p: (p.stat().st_mtime_ns, sha256_file(p)) for p in before}
    assert not (output / "RUN_INVALID.json").exists()
