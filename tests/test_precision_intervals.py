"""Finite-population fixtures independent of the M8 real judgments."""
import itertools

import numpy as np
import pytest

from src.evaluation.estimators import AuditEstimator, hypergeom_ci
from src.evaluation.precision_intervals import family_bounds, normal_ppi_interval


def test_family_allocation_ignores_structural_zero_strata_but_preserves_audit():
    e = AuditEstimator(['G1']*5 + ['G2']*5 + ['G3']*5,
                       [1, 0, -1, -1, -1]*3, [0]*15)
    before = [dict(s) for s in e.strata]
    r = family_bounds(e, [1]*10+[0]*5, ['G1', 'G2'])
    assert [s['alpha'] for s in r['base_intervals']] == [.025, .025]
    assert e.strata == before
    assert all((s['L'], s['U']) == hypergeom_ci(5, 2, 1, .025) for s in r['base_intervals'])


def test_family_rejects_nonzero_weights_outside_scope():
    e = AuditEstimator(['a', 'b'], [1, 0], [1, 0])
    with pytest.raises(ValueError, match='outside'):
        family_bounds(e, [1, 1], ['a'])


def test_exact_bounds_contain_all_compatible_truths_for_three_domains():
    e = AuditEstimator(['a']*6+['b']*6, [1, 0, -1, -1, -1, -1]*2, [0]*12)
    domains = [np.array([1]*6+[0]*6), np.array([0]*6+[1]*6), np.array([1, 0]*6)]
    results = [family_bounds(e, w, ['a', 'b']) for w in domains]
    for unseen in itertools.product((0, 1), repeat=8):
        y = np.array([1, 0, *unseen[:4], 1, 0, *unseen[4:]])
        if not all(s['L'] <= sum(y[e.groups == s['group']]) <= s['U'] for s in results[0]['base_intervals']):
            continue
        for w, result in zip(domains, results):
            assert result['total_bounds'][0] <= y @ w <= result['total_bounds'][1]


def test_normal_variance_includes_audited_zeros_outside_domain():
    e = AuditEstimator(['a']*6, [0, 1, 0, -1, -1, -1], [1, 0, 1, 1, 0, 1])
    r = normal_ppi_interval(e, [1, 1, 0, 1, 1, 0], 10)
    # ALL three audit observations: residuals -1, +1, 0; sample variance 1.
    assert r['contributions'][0]['sample_variance'] == 1
    assert r['total_variance'] == 6**2 * .5 / 3 == 6
    assert r['standard_error'] == pytest.approx(np.sqrt(6)/10)
    assert r['point'] == e.estimate([1, 1, 0, 1, 1, 0])/10
    assert not r['simultaneous'] and not r['finite_sample_guarantee']


def test_variance_estimator_unbiased_over_every_srs_audit():
    y = np.array([0, 1, 0, 1, 1, 0])
    f = np.array([1, 0, 0, 1, 0, 1])
    w = np.array([1, 1, 0, 1, 1, 0])
    points, variances = [], []
    for audit in itertools.combinations(range(6), 3):
        human = np.full(6, -1)
        human[list(audit)] = y[list(audit)]
        r = normal_ppi_interval(AuditEstimator(['a']*6, human, f), w, 1)
        points.append(r['point'])
        variances.append(r['total_variance'])
    assert np.mean(points) == pytest.approx(y @ w)
    assert np.mean(variances) == pytest.approx(np.var(points, ddof=0))


def test_sparse_error_counterexample_has_only_half_coverage():
    # One false negative in a population of six. Half of all size-three audits
    # miss it, report zero SE and a degenerate interval excluding the truth.
    y = np.array([1, 0, 0, 0, 0, 0])
    covered = warnings = 0
    for audit in itertools.combinations(range(6), 3):
        human = np.full(6, -1)
        human[list(audit)] = y[list(audit)]
        r = normal_ppi_interval(AuditEstimator(['a']*6, human, [0]*6), [1]*6, 6)
        covered += r['ci'][0] <= 1/6 <= r['ci'][1]
        warnings += bool(r['warnings'])
    assert covered == warnings == 10  # out of 20 possible audits, not 95%!


def test_census_and_structural_zeros_do_not_trigger_sparse_warning():
    e = AuditEstimator(['a']*2+['b']*4, [1, 0, 0, 0, -1, -1], [0]*6)
    r = normal_ppi_interval(e, [1, 1, 0, 0, 0, 0], 2)
    assert r['ci'] == [.5, .5]
    assert r['warnings'] == []
    assert r['contributions'][1]['structural_zero']


def test_active_non_census_single_audit_rejected():
    e = AuditEstimator(['a']*3, [1, -1, -1], [0]*3)
    with pytest.raises(ValueError, match='two audit'):
        normal_ppi_interval(e, [1]*3, 3)


@pytest.mark.parametrize('denominator', [0, -1, float('nan')])
def test_invalid_denominator_rejected(denominator):
    e = AuditEstimator(['a']*2, [1, 0], [0]*2)
    with pytest.raises(ValueError):
        normal_ppi_interval(e, [1]*2, denominator)


def test_normal_interval_is_not_silently_clipped():
    e = AuditEstimator(['a']*4, [1, 0, -1, -1], [0]*4)
    r = normal_ppi_interval(e, [1]*4, 4)
    assert r['ci'][0] < 0 and r['ci'][1] > 1
    assert not r['clipped']
