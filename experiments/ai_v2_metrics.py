"""Semantic relevance metrics. Corpus recall is deliberately not defined."""
from __future__ import annotations

from collections import defaultdict
import math
import random

LABELS = {'relevant', 'not_relevant', 'undetermined'}
POLICY = 'strict-binary-graded-ndcg-v1'
GAINS = {'not_relevant': 0, 'undetermined': 1, 'relevant': 2}
DEFINITION = {
    'id': POLICY, 'ndcg_gains': GAINS,
    'binary_gains': {'not_relevant': 0, 'undetermined': 0, 'relevant': 1},
    'precision': 'relevant / k; undetermined, not_relevant and absent slots count zero',
    'success': '1 iff at least one relevant within k',
    'mrr': 'standard strict reciprocal rank of first relevant, zero if none',
    'ndcg': 'linear gain / log2(rank+1); ideal sorts the same judged top-10, not the corpus',
    'zero_idcg': 0, 'missing_annotations': 'N/A, not zero',
}


def query_metrics(labels, k):
    if type(k) is not int or k < 1 or len(labels) > 10:
        raise ValueError('Positive k and at most ten judgments required')
    if any(v is not None and v not in LABELS for v in labels):
        raise ValueError('v2 labels required; legacy labels cannot be converted')
    top = labels[:k]
    missing = sum(v is None for v in top)
    unknown = top.count('undetermined')
    relevant = top.count('relevant')
    # Missing annotations are data errors, not uncertain semantic decisions.
    complete = missing == 0
    rr = next((1 / (i + 1) for i, v in enumerate(top) if v == 'relevant'), 0.0)
    gains = [GAINS.get(v, 0) for v in labels]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains[:k]))
    ideal = sum(g / math.log2(i + 2) for i, g in enumerate(sorted(gains, reverse=True)[:k]))
    return {'precision': relevant / k if complete else None,
            'success': float(relevant > 0) if complete else None,
            'mrr': rr if complete else None,
            'ndcg': (dcg / ideal if ideal else 0.0) if None not in labels else None,
            'relevant': relevant, 'undetermined': unknown, 'missing': missing,
            'returned': len(top), 'absent_result_slots': max(0, k - len(top)),
            'annotation_completeness': (len(top) - missing) / len(top) if top else None,
            'undetermined_rate': unknown / (len(top) - missing) if len(top) > missing else None}


def aggregate(queries, labels, *, bootstrap=2000):
    per_query, groups, strata = {}, defaultdict(list), defaultdict(list)
    for q in queries:
        per_query[q['query_id']] = {str(k): query_metrics(
            [labels.get(h['pair_id']) for h in q['hits']], k) for k in (1, 5, 10)}
        groups[q['article_group']].append(q['query_id'])
        strata[f'{q["cardinality_band"]}|{q["cost_band"]}'].append(q['query_id'])
    names = ('precision', 'success', 'mrr', 'ndcg',
             'annotation_completeness', 'undetermined_rate')
    def summarize(ids):
        output = {}
        for k in ('1', '5', '10'):
            output[k] = {}
            for name in names:
                # Ranking measures are published at depth ten only.
                if name in ('mrr', 'ndcg') and k != '10':
                    continue
                values = [per_query[i][k][name] for i in ids if per_query[i][k][name] is not None]
                output[k][name] = {'mean': sum(values) / len(values) if values else None,
                                   'n': len(values), 'na': len(ids) - len(values)}
        return output
    summary = summarize(list(per_query))
    rng, keys = random.Random(42), sorted(groups)
    draws = defaultdict(list)
    if len(keys) >= 2:
        for _ in range(bootstrap):
            ids = [qid for g in rng.choices(keys, k=len(keys)) for qid in groups[g]]
            for k, metrics in summarize(ids).items():
                for name, result in metrics.items():
                    if result['mean'] is not None and result['na'] == 0:
                        draws[k, name].append(result['mean'])
        for (k, name), values in draws.items():
            # Do not publish a seemingly complete interval over partial annotations.
            if summary[k][name]['na'] or len(values) != bootstrap:
                continue
            values.sort()
            summary[k][name]['bootstrap_95'] = [values[max(0, math.ceil(.025 * len(values)) - 1)],
                                                values[math.ceil(.975 * len(values)) - 1]]
    return {'metric_policy': DEFINITION, 'per_query': per_query, 'macro': summary,
            'by_stratum': {s: {'query_count': len(ids), 'macro': summarize(ids)} for s, ids in sorted(strata.items())},
            'bootstrap': {'seed': 42, 'replicates': bootstrap, 'unit': 'article_group',
                          'clusters': len(keys), 'method': 'percentile nearest-rank',
                          'note': 'Sampling intervals; strict labels and fixed ordinal gains, no label bounds.'}}
