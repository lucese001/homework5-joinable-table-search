"""Independent census/oracle and exhaustive finite-population checks for M8."""
import itertools
import math

import numpy as np
import pytest
from scipy.stats import hypergeom

from src.evaluation.estimators import AuditEstimator, evaluate, hypergeom_ci, ideal_dcg
from src.evaluation.semantic_results import parse_receipt


def test_hypergeom_reference_example():
    assert [hypergeom_ci(M, m, x, .0125) for M, m, x in
            [(260, 125, 110), (140, 100, 10), (740, 100, 80), (6860, 125, 0)]] == [
                (212, 240), (10, 21), (511, 653), (0, 270)]


def test_exact_coverage_all_small_populations():
    for M in range(1, 15):
        for m in range(1, M + 1):
            intervals = [hypergeom_ci(M, m, x, .05) for x in range(m + 1)]
            for K in range(M + 1):
                coverage = sum(hypergeom.pmf(x, M, K, m) for x, (l, u) in enumerate(intervals) if l <= K <= u)
                assert coverage >= .95 - 1e-12


@pytest.mark.parametrize("M,m,x,expected", [(0, 0, 0, (0, 0)), (8, 8, 3, (3, 3)),
    (8, 0, 0, (0, 8)), (8, 3, 0, None), (8, 3, 3, None)])
def test_empty_census_and_extremes(M, m, x, expected):
    low, high = hypergeom_ci(M, m, x, .05)
    assert x <= low <= high <= M - m + x
    if expected is not None:
        assert (low, high) == expected


def test_weighted_bounds_match_all_compatible_completions():
    est = AuditEstimator(["a"] * 5 + ["b"] * 3, [1, 0, -1, -1, -1, 0, -1, -1], [1] * 8)
    weights = np.array([3, 2, 0, .3, 5, 0, 2, .8])
    possible = []
    for values in itertools.product((0, 1), repeat=5):
        y = est.human.copy()
        y[y < 0] = values
        if all(s["L"] <= sum(y[est.groups == s["group"]]) <= s["U"] for s in est.strata):
            possible.append(weights @ y)
    assert est.bounds(weights) == pytest.approx([min(possible), max(possible)])


def test_census_matches_independent_metrics_oracle():
    # Query b has a missing second rank. Its two positives are outside rank 1.
    y = [1, 0, 1, 0, 1, 1]
    est = AuditEstimator(["a"] * 3 + ["b"] * 3, y, [0, 1, 0, 1, 0, 0])
    result = evaluate(est, ["a"] * 3 + ["b"] * 3, [2, 1, 0, 1, 0, 0], 2)
    discount = 1 / math.log2(3)
    expected = dict(precision=1 / 4, pooled_recall=1 / 4, f1=2 / 8,
                    ndcg=(discount / (1 + discount)) / 2)
    for method in ("ppi", "ht"):
        for metric, value in expected.items():
            assert result["estimates"][method][metric] == pytest.approx(value)
            assert result["ci95_simultaneous"][metric] == pytest.approx([value, value])
    assert result["returned"] == 3


@pytest.mark.parametrize("vote", [0, 1])
def test_all_zero_or_one_census(vote):
    e = AuditEstimator(["a"] * 4, [vote] * 4, [1 - vote] * 4)
    r = evaluate(e, ["q"] * 4, [1, 2, 3, 4], 2)
    assert r["estimates"]["ppi"]["precision"] == vote
    assert r["estimates"]["ppi"]["ndcg"] == vote
    assert r["ci95_simultaneous"]["ndcg"] == [vote, vote]
    assert r["ci95_simultaneous"]["pooled_recall"] == ([.5, .5] if vote else None)


def test_ppi_total_equals_ht_only_when_predictor_constant_within_group():
    e = AuditEstimator(["a"] * 4 + ["b"] * 4, [1, 0, -1, -1, 0, 1, -1, -1], [1] * 4 + [0] * 4)
    assert e.estimate(np.ones(8)) == e.estimate(np.ones(8), "ht")
    weights = [0, 1, 1, 1, 1, 0, 0, 0]
    assert e.estimate(weights) == 1  # 3 predicted - 2 for one audited false positive
    assert e.estimate(weights, "ht") == 0
    assert AuditEstimator(["a"] * 4, [1, 0, -1, -1], [1, 0, 1, 1]).estimate([1] * 4) == 3


def test_raw_out_of_range_preserved_and_projected_separately():
    e = AuditEstimator(["a"] * 4, [0, -1, -1, -1], [1] * 4)
    r = evaluate(e, ["q"] * 4, [1, 0, 0, 0], 1)
    assert r["estimates"]["ppi"]["T_raw"] == -3
    assert r["estimates"]["ppi"]["precision"] == -3
    assert r["estimates"]["ppi"]["projected"]["precision"] == 0
    assert r["estimates"]["ppi"]["unstable_queries"] == 1


def test_domain_points_unbiased_by_enumerating_possible_audits():
    truth = np.array([1, 0, 1, 0])
    prediction = [0, 1, 1, 0]
    w = [0, .5, 2, 1]
    points = []
    for indices in itertools.combinations(range(4), 2):
        y = np.full(4, -1)
        y[list(indices)] = truth[list(indices)]
        points.append(AuditEstimator(["a"] * 4, y, prediction).estimate(w))
    assert np.mean(points) == pytest.approx(np.dot(w, truth))


def test_all_metric_bounds_contain_every_compatible_truth():
    groups = ["a"] * 3 + ["b"] * 3
    observed = [1, -1, -1, 0, -1, -1]
    e = AuditEstimator(groups, observed, [1, 0, 1, 1, 0, 0])
    qids, ranks = ["q"] * 3 + ["r"] * 3, [1, 2, 0, 0, 1, 0]
    ci = evaluate(e, qids, ranks, 2)["ci95_simultaneous"]
    for unseen in itertools.product((0, 1), repeat=4):
        y = np.array(observed)
        y[y < 0] = unseen
        if not all(s["L"] <= sum(y[e.groups == s["group"]]) <= s["U"] for s in e.strata):
            continue
        total, top = sum(y), y[0] + y[1] + y[4]
        n = 0
        for start in (0, 3):
            relevant = sum(y[start:start + 3])
            gains = sum(y[j] / math.log2(ranks[j] + 1) for j in range(start, start + 3) if 0 < ranks[j] <= 2)
            ideal = sum(1 / math.log2(j + 1) for j in range(1, min(2, relevant) + 1))
            n += gains / ideal if ideal else 0
        truth = dict(precision=top / 4, pooled_recall=top / total, f1=2 * top / (4 + total), ndcg=n / 2)
        for metric, value in truth.items():
            assert ci[metric][0] - 1e-12 <= value <= ci[metric][1] + 1e-12


def test_perfect_predictor_points_do_not_collapse_design_intervals():
    e = AuditEstimator(["a"] * 4, [1, 0, -1, -1], [1, 0, 1, 0])
    assert e.estimate([1] * 4) == 2
    low, high = e.bounds([1] * 4)
    assert low < high


@pytest.mark.parametrize("args", [(4, 5, 0, .05), (4, 1, 2, .05), (True, 1, 1, .05), (4, 1, 0, 0)])
def test_bad_hypergeom_inputs(args):
    with pytest.raises(ValueError):
        hypergeom_ci(*args)


def test_bad_audit_and_weights_and_ranks():
    with pytest.raises(ValueError):
        AuditEstimator(["a"], [-1], [0])
    e = AuditEstimator(["a"] * 2, [1, -1], [1, 0])
    for w in ([-1, 0], [1], [float("nan"), 0]):
        with pytest.raises(ValueError):
            e.bounds(w)
    with pytest.raises(ValueError):
        evaluate(e, ["q", "q"], [1, 1], 1)
    assert ideal_dcg(.5, 2) == .5


def receipt(votes):
    import json
    return dict(response=dict(status="completed", model="test", error=None,
        output=[dict(type="message", content=[dict(type="output_text", text=json.dumps(dict(judgments=votes)))])]))


@pytest.mark.parametrize("votes", [[], [dict(id="a", status="judged", semantic_label=True)],
    [dict(id="a", status="insufficient_evidence", semantic_label=None)],
    [dict(id="wrong", status="judged", semantic_label=1)],
    [dict(id="a", status="judged", semantic_label=1)] * 2])
def test_semantic_missing_nonbinary_duplicate_unresolved_rejected(votes):
    with pytest.raises(ValueError):
        parse_receipt(receipt(votes), {"a"}, "test")


def test_semantic_receipt_and_transport_error():
    assert parse_receipt(receipt([dict(id="a", status="judged", semantic_label=0)]), {"a"}, "test") == {"a": 0}
    assert parse_receipt({"response": {"error": {"code": "transport_exhausted"}}}, {"a"}, "test") is None
