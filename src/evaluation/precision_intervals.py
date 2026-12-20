"""M8 separate exact confidence families and marginal normal PPI sensitivity."""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
from scipy.stats import norm

from src.data.pipeline import sha256_file
from src.evaluation.estimators import AuditEstimator, hypergeom_ci
from src.evaluation.final_metrics import precision_at_k
from src.evaluation.import_human import require
from src.evaluation.metrics import write_json
from src.evaluation.normalized_metrics import load_baseline


def family_bounds(estimator, weights, family, alpha=.05):
    """Bonferroni only over predeclared groups supporting this metric family."""
    w = estimator.weights(weights)
    family = set(family)
    names = {s['group'] for s in estimator.strata}
    if not family or not family <= names or not 0 < alpha < 1:
        raise ValueError('Invalid confidence family')
    if np.any(w[~np.isin(estimator.groups, list(family))]):
        raise ValueError('Nonzero weights outside confidence family')
    uncertain = sum(s['group'] in family and s['m'] < s['M'] for s in estimator.strata)
    intervals, low, high = [], 0., 0.
    for s in estimator.strata:
        if s['group'] not in family:
            continue
        a = alpha / max(1, uncertain)
        L, U = hypergeom_ci(s['M'], s['m'], s['x'], a)
        intervals.append(dict(s, L=L, U=U, alpha=a if s['m'] < s['M'] else 0))
        mask = estimator.groups == s['group']
        obs = mask & estimator.observed
        unobs = np.sort(w[mask & ~estimator.observed])
        ell, u = max(0, L-s['x']), min(len(unobs), U-s['x'])
        known = float(w[obs] @ estimator.human[obs])
        low += known + float(unobs[:ell].sum())
        high += known + (float(unobs[-u:].sum()) if u else 0.)
    return dict(total_bounds=[low, high], base_intervals=intervals,
                alpha=alpha, family=sorted(family), method='exact_hypergeometric_bonferroni')


def normal_ppi_interval(estimator, weights, denominator, alpha=.05):
    """Design variance with FPC; normal coverage is asymptotic and marginal."""
    w = estimator.weights(weights)
    if not np.isin(w, [0, 1]).all() or not np.isfinite(denominator) or denominator <= 0 or not 0 < alpha < 1:
        raise ValueError('Indicator domain and positive denominator required')
    variance, contributions, warnings = 0., [], []
    for s in estimator.strata:
        mask = estimator.groups == s['group']
        obs = mask & estimator.observed
        z = w[obs] * (estimator.human[obs] - estimator.prediction[obs])
        active = bool(np.any(w[mask]))
        census = s['m'] == s['M']
        if active and not census and s['m'] < 2:
            raise ValueError('At least two audit observations per active noncensus stratum required')
        sample_variance = float(np.var(z, ddof=1)) if s['m'] >= 2 else None
        contribution = 0. if census or not active else s['M']**2 * (1-s['m']/s['M']) * sample_variance / s['m']
        if active and not census and sample_variance == 0:
            warnings.append(f"{s['group']}: zero observed residual variance in an active noncensus stratum; normal interval may under-cover")
        variance += contribution
        contributions.append(dict(group=s['group'], M=s['M'], m=s['m'],
            population_domain=int(w[mask].sum()), audited_domain=int(w[obs].sum()),
            negative_residuals=int((z < 0).sum()), positive_residuals=int((z > 0).sum()),
            sample_variance=sample_variance, fpc=1-s['m']/s['M'], total_variance_contribution=contribution,
            structural_zero=not active, census=census))
    point = estimator.estimate(w, 'ppi') / denominator
    se = float(np.sqrt(variance) / denominator)
    width = float(norm.ppf(1-alpha/2)) * se
    return dict(point=point, standard_error=se, total_variance=variance,
        ci=[point-width, point+width], confidence=1-alpha,
        method='approximate_marginal_normal_ppi_with_finite_population_correction',
        simultaneous=False, finite_sample_guarantee=False, clipped=False,
        contributions=contributions, warnings=warnings,
        caveat='Sparse residuals can invalidate normal coverage even when estimated variance is positive; no minimum count certifies the approximation')


def run(baseline, selected, output):
    if output.exists():
        raise FileExistsError(output)
    old, hashes, pool, keys, groups, human, terra, luna = load_baseline(baseline)
    selected_file = selected / 'metrics.json'
    previous = json.loads(selected_file.read_text(encoding='utf-8'))
    complete_file = selected / 'complete.json'
    complete = json.loads(complete_file.read_text(encoding='utf-8'))
    require(complete['status'] == previous['status'] == 'complete', 'Incomplete selected baseline')
    require(sha256_file(selected_file) == complete['artifacts']['metrics.json'], 'Selected metrics changed')
    require(previous['snapshot_sha256'] == old['snapshot_sha256'], 'Snapshot mismatch')
    require(previous['inputs_sha256'] == hashes, 'Selected input set mismatch')
    hashes.update({str(p): sha256_file(p) for p in (selected_file, complete_file)})
    result = copy.deepcopy(previous)
    result.update(stage='M8-precision-confidence-families', created_at_utc=datetime.now(timezone.utc).isoformat())
    result['conventions'].update(
        intervals='Separate exact 95% families per metric and rubric: Precision G1/G2, NDCG original G1-G4. Previous all-metric intervals retained.',
        coverage='At least 95% simultaneous across the three engines within each exact metric/rubric family. No joint 95% claim across metrics or rubrics; error intervals retain the historical four-group family.',
        sensitivity='Precision only: approximate marginal normal 95% PPI intervals with stratified residual variance and FPC; no exact or table-wide coverage guarantee.',
        method_change='User-approved post-result confidence-family split and sensitivity analysis; points, query exclusions, audit and probabilities unchanged')
    qids = [p['query_id'] for p in pool]
    for j, (rubric, predictor) in enumerate((('joinability', terra), ('semantic_relevance', luna))):
        e = AuditEstimator(groups, [human[k][j] if k in human else -1 for k in keys], [predictor[k] for k in keys])
        require(e.strata == previous['rubrics'][rubric]['base_intervals'], 'Strata changed')
        for engine in ('lexical', 'semantic', 'hybrid'):
            p, w = precision_at_k(e, qids, [row['ranks'][engine] or 0 for row in pool],
                                excluded=('T07',) if rubric == 'joinability' else ())
            target = result['rubrics'][rubric]['engines'][engine]['precision_at_10']
            require(p == target, 'Precision baseline changed')
            exact = family_bounds(e, w, ('G1', 'G2'))
            exact['ci95_simultaneous'] = [v / p['positions'] for v in exact['total_bounds']]
            target['previous_all_metric_ci95_simultaneous'] = target.pop('ci95_simultaneous')
            target['previous_all_metric_relevant_total_ci95'] = target.pop('relevant_total_ci95')
            target['ci95_simultaneous'] = exact['ci95_simultaneous']
            target['relevant_total_ci95'] = exact['total_bounds']
            target['exact_precision_family'] = exact
            target['normal_ppi_sensitivity'] = normal_ppi_interval(e, w, p['positions'])
    result['inputs_sha256'] = hashes
    result['code_sha256'] = {str(Path(p)): sha256_file(Path(p)) for p in (
        'src/evaluation/precision_intervals.py', 'src/evaluation/final_metrics.py', 'src/evaluation/normalized_metrics.py')}
    require(all(sha256_file(Path(p)) == h for p, h in hashes.items()), 'Input changed during calculation')
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'metrics.json', result)
    write_json(output / 'complete.json', dict(status='complete', stage=result['stage'],
               artifacts={'metrics.json': sha256_file(output / 'metrics.json')}))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'selected', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    run(a.baseline, a.selected, a.output)
    print(json.dumps(dict(status='complete', output=str(a.output))))


if __name__ == '__main__':
    main()
