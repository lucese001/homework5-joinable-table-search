"""Independent integer/Fraction verification and aggregate-only export of M8 CIs."""
import argparse
import copy
import csv
from fractions import Fraction
import json
import math
from pathlib import Path
from statistics import NormalDist

from src.data.pipeline import sha256_file
from src.evaluation.metrics import write_json
from src.evaluation.normalized_metrics import load_baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'selected', 'run', 'reproduction', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    a = parser.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    _, hashes, pool, keys, groups, human, terra, luna = load_baseline(a.baseline)
    r = json.loads((a.run / 'metrics.json').read_text(encoding='utf-8'))
    previous = json.loads((a.selected / 'metrics.json').read_text(encoding='utf-8'))
    reproduced = json.loads((a.reproduction / 'metrics.json').read_text(encoding='utf-8'))
    for directory, data in ((a.run, r), (a.reproduction, reproduced), (a.selected, previous)):
        complete = json.loads((directory / 'complete.json').read_text(encoding='utf-8'))
        assert sha256_file(directory / 'metrics.json') == complete['artifacts']['metrics.json']
    first, second = copy.deepcopy(r), copy.deepcopy(reproduced)
    first.pop('created_at_utc')
    second.pop('created_at_utc')
    assert first == second
    comparisons = 0

    def close(x, y):
        nonlocal comparisons
        comparisons += 1
        assert math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-10), (x, y)

    def exact_limits(M, m, x):
        # Independent combinatorial hypergeometric tails; no scipy inversion.
        accepted = []
        denominator = math.comb(M, m)
        for K in range(x, M-m+x+1):
            probabilities = {j: Fraction(math.comb(K, j)*math.comb(M-K, m-j), denominator)
                             for j in range(max(0, m-(M-K)), min(K, m)+1)}
            if (sum(p for j, p in probabilities.items() if j >= x) >= Fraction(1, 80)
                    and sum(p for j, p in probabilities.items() if j <= x) >= Fraction(1, 80)):
                accepted.append(K)
        return min(accepted), max(accepted)

    rows = []
    for j, (rubric, predictor) in enumerate((('joinability', terra), ('semantic_relevance', luna))):
        target = r['rubrics'][rubric]
        before = previous['rubrics'][rubric]
        assert target['base_intervals'] == before['base_intervals']
        assert target['judge_errors'] == before['judge_errors']
        strata = {s['group']: s for s in before['base_intervals']}
        family = {}
        for group in ('G1', 'G2'):
            s = strata[group]
            family[group] = exact_limits(s['M'], s['m'], s['x'])
        for engine in ('lexical', 'semantic', 'hybrid'):
            item = target['engines'][engine]
            old_item = before['engines'][engine]
            assert item['ndcg_at_10'] == old_item['ndcg_at_10']
            assert item['top10_judge_errors'] == old_item['top10_judge_errors']
            p, old_p = item['precision_at_10'], old_item['precision_at_10']
            assert p['estimates'] == old_p['estimates']
            assert p['previous_all_metric_ci95_simultaneous'] == old_p['ci95_simultaneous']
            domain = {i for i, row in enumerate(pool) if 0 < (row['ranks'][engine] or 0) <= 10
                      and not (rubric == 'joinability' and row['query_id'] == 'T07')}
            assert len(domain) == p['returned'] == p['positions']
            assert all(groups[i] in family for i in domain)
            low = high = 0
            variance = Fraction(0)
            total = Fraction(sum(predictor[keys[i]] for i in domain))
            sensitivity = p['normal_ppi_sensitivity']
            for group, s in strata.items():
                audited = [i for i in range(len(keys)) if groups[i] == group and keys[i] in human]
                z = [int(i in domain)*(human[keys[i]][j]-predictor[keys[i]]) for i in audited]
                sample_variance = (sum(Fraction(v*v) for v in z)-Fraction(sum(z)**2, s['m']))/(s['m']-1)
                contribution = s['M']**2 * (1-Fraction(s['m'], s['M'])) * sample_variance/s['m']
                variance += contribution
                total += Fraction(s['M'], s['m'])*sum(z)
                diagnostic = next(c for c in sensitivity['contributions'] if c['group'] == group)
                close(diagnostic['sample_variance'], float(sample_variance))
                close(diagnostic['total_variance_contribution'], float(contribution))
                assert diagnostic['positive_residuals'] == sum(v > 0 for v in z)
                assert diagnostic['negative_residuals'] == sum(v < 0 for v in z)
                if group in family:
                    L, U = family[group]
                    inside_unobserved = sum(i in domain and keys[i] not in human for i in range(len(keys)) if groups[i] == group)
                    known = sum(human[keys[i]][j] for i in audited if i in domain)
                    low += known + max(0, L-s['x']-(s['M']-s['m']-inside_unobserved))
                    high += known + min(U-s['x'], inside_unobserved)
                    base = next(s for s in p['exact_precision_family']['base_intervals'] if s['group'] == group)
                    assert (base['L'], base['U'], base['alpha']) == (L, U, .025)
            denominator = p['positions']
            point, se = float(total/denominator), math.sqrt(float(variance))/denominator
            close(point, p['estimates']['ppi']['precision_raw'])
            close(sensitivity['standard_error'], se)
            close(sensitivity['total_variance'], float(variance))
            for end, value in enumerate((low/denominator, high/denominator)):
                close(p['ci95_simultaneous'][end], value)
            for end, sign in enumerate((-1, 1)):
                close(sensitivity['ci'][end], point+sign*NormalDist().inv_cdf(.975)*se)
            assert bool(sensitivity['warnings']) == (rubric == 'joinability' and engine == 'hybrid')
            rows.append(dict(rubric=rubric, engine=engine, queries=len(p['eligible_queries']),
                ppi_precision=point, llm_precision=p['estimates']['llm']['precision_raw'],
                exact95_low=p['ci95_simultaneous'][0], exact95_high=p['ci95_simultaneous'][1],
                previous_exact95_low=old_p['ci95_simultaneous'][0], previous_exact95_high=old_p['ci95_simultaneous'][1],
                approximate_marginal95_low=sensitivity['ci'][0], approximate_marginal95_high=sensitivity['ci'][1],
                standard_error=se, warning='; '.join(sensitivity['warnings'])))
    assert all(sha256_file(Path(path)) == digest for path, digest in r['inputs_sha256'].items())
    assert all(sha256_file(Path(path)) == digest for path, digest in r['code_sha256'].items())
    a.output.mkdir(parents=True, exist_ok=False)
    public = copy.deepcopy(r)
    public.pop('inputs_sha256')
    write_json(a.output / 'metrics.json', public)
    with (a.output / 'precision.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    verification = dict(status='passed', independent_numeric_comparisons=comparisons,
        unchanged_input_files=len(r['inputs_sha256']), baseline_input_files=len(hashes),
        reproduction='identical excluding timestamp', points_errors_ndcg='unchanged',
        exact_verification='integer combinatorial hypergeometric tails; domain count allocation',
        normal_verification='Fraction sample variance including all audited zeros; stdlib normal quantile',
        finite_sample_normal_coverage_claim=False)
    write_json(a.output / 'verification.json', verification)
    print(json.dumps(verification))


if __name__ == '__main__':
    main()
