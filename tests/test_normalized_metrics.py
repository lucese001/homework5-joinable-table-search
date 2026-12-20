"""Independent examples and exhaustive checks for capped macro evaluation."""
import itertools

import numpy as np
import pytest

from src.evaluation.estimators import AuditEstimator
from src.evaluation.normalized_estimators import (
    capped_bounds, evaluate_normalized, macro_bounds, project_totals,
)


@pytest.mark.parametrize("relevant,found,k,expected", [(200, 10, 10, 1), (200, 8, 10, .8),
    (3, 3, 10, 1), (1, 1, 10, 1), (3, 2, 10, 2 / 3), (1, 0, 10, 0), (1, 1, 5, 1)])
def test_published_definition_examples(relevant, found, k, expected):
    # All top-k slots exist; positives beyond them fill out the known population.
    y = [1] * found + [0] * (k - found) + [1] * (relevant - found)
    ranks = list(range(1, k + 1)) + [0] * (relevant - found)
    e = AuditEstimator(["g"] * len(y), y, [0] * len(y))
    r = evaluate_normalized(e, ["q"] * len(y), ranks, k)
    for method in ("ppi", "ht"):
        assert r["estimates"][method]["normalized_raw"] == pytest.approx(expected)
        assert r["estimates"][method]["normalized_projected"] == pytest.approx(expected)
    assert r["normalized_ci95_simultaneous"] == pytest.approx([expected, expected])


def test_macro_gives_equal_weight_to_rare_and_abundant_queries():
    y = [1] * 200 + [1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    ranks = list(range(1, 201)) + list(range(1, 11))
    e = AuditEstimator(["g"] * len(y), y, y)
    r = evaluate_normalized(e, ["rich"] * 200 + ["rare"] * 10, ranks, 10)
    assert r["estimates"]["ppi"]["normalized_raw"] == 1
    # Same true data's ordinary micro recall would be 11/201.
    assert 11 / 201 < .06


def test_single_relevant_at_last_position_still_gets_full_capped_score():
    y = [0] * 9 + [1]
    e = AuditEstimator(["g"] * 10, y, y)
    assert evaluate_normalized(e, ["q"] * 10, list(range(1, 11)), 10)["estimates"]["ppi"]["normalized_raw"] == 1


def test_when_all_queries_have_at_least_k_positives_bounds_equal_precision_bounds():
    e = AuditEstimator(["g"] * 12, [1, 1, -1, -1, -1, -1, 1, 1, -1, -1, -1, -1], [1] * 12)
    qids, ranks = ["a"] * 6 + ["b"] * 6, [1, 0, 2, 0, 0, 0] * 2
    result = evaluate_normalized(e, qids, ranks, 2)
    top = np.array([1, 0, 1, 0, 0, 0] * 2)
    assert result["normalized_ci95_simultaneous"] == pytest.approx([v / 4 for v in e.bounds(top)])


def test_certified_empty_queries_excluded_and_reported():
    y = [1, 0, 0, 0]
    e = AuditEstimator(["g"] * 4, y, [0] * 4)
    r = evaluate_normalized(e, ["positive", "positive", "empty", "empty"], [1, 2, 1, 2], 2)
    assert r["known_empty_queries"] == 1
    assert r["estimates"]["ppi"]["normalized_raw"] == 1
    assert r["normalized_ci95_simultaneous"] == [1, 1]
    # Automatic predictor has no positives: its own metric is undefined.
    assert r["estimates"]["llm"]["normalized_raw"] is None


def test_every_query_empty_gives_undefined_not_perfect_score():
    e = AuditEstimator(["g"] * 2, [0, 0], [1, 1])
    r = evaluate_normalized(e, ["q"] * 2, [1, 2], 2)
    assert r["normalized_ci95_simultaneous"] is None
    assert r["estimates"]["ppi"]["normalized_projected"] is None
    assert r["known_empty_queries"] == 1


def test_unknown_zero_query_not_silently_discarded_from_ci():
    e = AuditEstimator(["g"] * 4, [1, -1, 0, -1], [1, 0, 0, 0])
    r = evaluate_normalized(e, ["positive", "positive", "uncertain", "uncertain"], [1, 2, 1, 2], 2)
    assert r["possibly_empty_queries"] == 1
    assert r["normalized_ci95_simultaneous"][0] <= .5


@pytest.mark.parametrize("observed", [[1, -1, 0, -1, -1, -1], [0, -1, 0, -1, -1, -1]])
def test_intervals_contain_every_compatible_truth_including_unknown_query_eligibility(observed):
    e = AuditEstimator(["g"] * 6, observed, [1, 0, 0, 1, 1, 0])
    qids, ranks = ["a"] * 3 + ["b"] * 3, [1, 2, 0, 2, 0, 1]
    r = evaluate_normalized(e, qids, ranks, 2)
    missing = np.flatnonzero(e.human < 0)
    for values in itertools.product((0, 1), repeat=len(missing)):
        truth = e.human.copy()
        truth[missing] = values
        K = sum(truth)
        if not e.strata[0]["L"] <= K <= e.strata[0]["U"]:
            continue
        scores = []
        for offset in (0, 3):
            R = sum(truth[offset:offset + 3])
            if R:
                T = sum(truth[j] for j in range(offset, offset + 3) if 0 < ranks[j] <= 2)
                scores.append(T / min(2, R))
        if scores:
            score = sum(scores) / len(scores)
            lo, hi = r["normalized_ci95_simultaneous"]
            assert lo - 1e-12 <= score <= hi + 1e-12
        else:
            assert r["possible_all_queries_empty"]


def test_negative_raw_R_preserved_and_projected_using_observed_labels():
    # Two audited false positives outweigh one audited false negative in query a.
    e2 = AuditEstimator(["g"] * 8, [1, 0, 0, -1, -1, -1, -1, -1], [0, 1, 1, 0, 0, 0, 0, 0])
    out = evaluate_normalized(e2, ["a"] * 4 + ["b"] * 4, [1, 0, 2, 0, 1, 0, 0, 0], 2)
    assert out["per_query"][0]["estimates"]["ppi"]["R_raw"] < 0
    assert out["per_query"][0]["estimates"]["ppi"]["R_projected"] == 1
    assert out["estimates"]["ppi"]["normalized_raw"] is None
    assert out["estimates"]["ppi"]["unresolved_raw_queries"] > 0
    assert 0 <= out["estimates"]["ppi"]["normalized_projected"] <= 1


def test_joint_projection_respects_top_and_outside_human_labels():
    R, T = project_totals(-20, -8, 10, 3, 4, 3, 2, 1)
    assert (R, T) == (4, 2)
    R, T = project_totals(20, 20, 10, 3, 4, 3, 2, 1)
    assert (R, T) == (7, 2)
    assert project_totals(1.25, 1, 10, 3, 1, 0, 1, 0) == (1.25, 1)


def test_normalized_macro_bounds_variable_membership():
    assert macro_bounds([[.8, .9]], [[0, .1]]) == pytest.approx([.4, .9])
    assert macro_bounds([], [[.2, .5], [.1, .9]]) == pytest.approx([.1, .9])
    assert macro_bounds([], []) is None
    assert capped_bounds([1, 1], [1, 1], 10) == [1, 1]
    assert capped_bounds([0, 0], [0, 0], 10) is None


@pytest.mark.parametrize("ranks,k", [([1, 1], 2), ([1, -1], 2), ([1, 2], 0), ([1], 2)])
def test_invalid_rank_inputs(ranks, k):
    e = AuditEstimator(["g"] * 2, [1, 0], [1, 0])
    with pytest.raises(ValueError):
        evaluate_normalized(e, ["q"] * 2, ranks, k)
