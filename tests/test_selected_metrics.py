"""Independent checks of the chosen precision scope and judge-error estimators."""
import itertools

import numpy as np
import pytest

from src.evaluation.estimators import AuditEstimator
from src.evaluation.final_metrics import judge_errors, precision_at_k


def test_exclude_entire_query_only_from_precision_and_keep_fixed_cutoff():
    e = AuditEstimator(["g"] * 6, [1, 0, 1, 0, 0, 0], [0, 1, 0, 1, 1, 1])
    result, weights = precision_at_k(e, ["keep"] * 3 + ["drop"] * 3, [1, 2, 0, 1, 2, 0], excluded=["drop"])
    assert result["positions"] == 10
    assert result["returned"] == 2
    assert result["estimates"]["ppi"]["precision_raw"] == .1
    assert result["ci95_simultaneous"] == [.1, .1]
    assert list(weights) == [1, 1, 0, 0, 0, 0]
    assert len(e.human) == 6  # Underlying audit frame unchanged.


def test_queries_with_no_results_still_have_ten_positions():
    e = AuditEstimator(["g"] * 4, [1, 0, 1, 0], [1, 0, 1, 0])
    r, _ = precision_at_k(e, ["a", "a", "b", "b"], [1, 2, 0, 0])
    assert r["positions"] == 20
    assert r["estimates"]["ppi"]["precision_raw"] == .05


def test_direct_false_positive_ht_matches_ppi_residual_for_nonconstant_predictor():
    e = AuditEstimator(["g"] * 4, [1, 0, -1, -1], [1, 1, 1, 0])
    r = judge_errors(e)
    assert r["observed"] == dict(TP=1, FP=1, FN=0, TN=0)
    assert r["ht_false_positives"] == 2
    assert r["complement_of_ht_true_positives"] == 1
    assert r["ppi_positive_from_errors"] == e.estimate([1] * 4) == 1


def test_census_judge_errors_equal_independent_confusion_matrix():
    e = AuditEstimator(["g"] * 4, [1, 0, 1, 0], [1, 1, 0, 0])
    r = judge_errors(e)
    assert r["observed"] == dict(TP=1, FP=1, FN=1, TN=1)
    assert r["ht_error_rate"] == .5
    assert r["error_rate_ci95"] == [.5, .5]
    assert r["accuracy_ci95"] == [.5, .5]


def test_domain_errors_use_original_sampling_probabilities():
    e = AuditEstimator(["g"] * 4, [1, 0, -1, -1], [1, 1, 0, 0])
    r = judge_errors(e, [0, 1, 1, 0])
    assert r["population"] == 2
    assert r["audited"] == 1
    assert r["ht_false_positives"] == 2
    assert r["ht_error_rate"] == 1


def test_excluded_precision_and_error_intervals_contain_every_compatible_truth():
    e = AuditEstimator(["g"] * 6, [1, 0, -1, -1, -1, -1], [1, 1, 0, 0, 1, 0])
    r, domain = precision_at_k(e, ["a"] * 3 + ["b"] * 3, [1, 2, 0, 1, 0, 2], 2, excluded=["b"])
    errors = judge_errors(e, domain)
    for unseen in itertools.product((0, 1), repeat=4):
        y = np.array([1, 0, *unseen])
        if not e.strata[0]["L"] <= sum(y) <= e.strata[0]["U"]:
            continue
        precision = sum(y * domain) / 2
        assert r["ci95_simultaneous"][0] <= precision <= r["ci95_simultaneous"][1]
        error = sum((y != e.prediction) * domain) / sum(domain)
        assert errors["error_rate_ci95"][0] <= error <= errors["error_rate_ci95"][1]


@pytest.mark.parametrize("excluded", [["unknown"], ["a", "b"]])
def test_invalid_exclusions_rejected(excluded):
    e = AuditEstimator(["g"] * 2, [1, 0], [1, 0])
    with pytest.raises(ValueError):
        precision_at_k(e, ["a", "b"], [1, 1], excluded=excluded)


@pytest.mark.parametrize("domain", [[0, 0], [.5, 1], [-1, 1]])
def test_invalid_error_domain_rejected(domain):
    e = AuditEstimator(["g"] * 2, [1, 0], [1, 0])
    with pytest.raises(ValueError):
        judge_errors(e, domain)
