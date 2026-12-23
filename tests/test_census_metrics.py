"""Head-census contracts: exact numerators, unchanged tail, uncertain ideals."""
import math

import numpy as np
import pytest

from src.evaluation.estimators import AuditEstimator, evaluate
from src.evaluation.precision_intervals import normal_ppi_interval


def test_head_census_keeps_original_tail_probabilities_and_exact_ndcg():
    groups = ["G1"] * 2 + ["G2"] * 2 + ["G3"] * 4 + ["G4"] * 4
    y = [1, 1, 1, 0, 1, -1, -1, -1, 0, -1, -1, -1]
    est = AuditEstimator(groups, y, [1, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0])
    assert est.rho.tolist() == [1] * 4 + [.25] * 8
    assert [s["alpha"] for s in est.strata] == [0, 0, .025, .025]
    x = evaluate(est, ["q"] * 12, [1, 2] + [0] * 10, 2)
    assert x["ci95_simultaneous"]["precision"] == [1, 1]
    assert x["ci95_simultaneous"]["ndcg"] == [1, 1]
    assert x["estimates"]["ppi"]["pooled_recall"] == pytest.approx(2 / 7)
    assert x["ci95_simultaneous"]["pooled_recall"][0] < x["ci95_simultaneous"]["pooled_recall"][1]


def test_fully_human_topk_can_still_have_uncertain_ndcg_denominator():
    est = AuditEstimator(["head"] * 2 + ["tail"] * 4,
                         [1, 0, 0, -1, -1, -1], [1, 1, 0, 0, 0, 0])
    x = evaluate(est, ["q"] * 6, [1, 2, 3, 4, 0, 0], 2)
    assert x["ci95_simultaneous"]["precision"] == [.5, .5]
    assert x["ci95_simultaneous"]["ndcg"] == pytest.approx([1 / (1 + 1 / math.log2(3)), 1])
    assert x["ci95_simultaneous"]["f1"][0] < x["ci95_simultaneous"]["f1"][1]


def test_full_census_matches_independent_metrics_for_every_estimator():
    est = AuditEstimator(["all"] * 4, [1, 0, 1, 1], [0, 1, 0, 0])
    x = evaluate(est, ["q"] * 4, [1, 2, 3, 4], 2)
    expected = dict(precision=.5, pooled_recall=1 / 3, f1=2 / 5,
                    ndcg=1 / (1 + 1 / math.log2(3)))
    for metric, truth in expected.items():
        assert x["ci95_simultaneous"][metric] == pytest.approx([truth, truth])
        for method in ("ppi", "ht"):
            assert x["estimates"][method][metric] == pytest.approx(truth)


def test_normal_zero_residual_variance_does_not_certify_an_unaudited_tail():
    est = AuditEstimator(["head"] * 2 + ["tail"] * 4,
                         [1, 0, 0, 0, -1, -1], [1, 0, 0, 0, 0, 0])
    normal = normal_ppi_interval(est, np.ones(6), 6)
    assert normal["standard_error"] == 0 and normal["warnings"]
    assert not normal["finite_sample_guarantee"]
    assert est.bounds(np.ones(6))[0] < est.bounds(np.ones(6))[1]
