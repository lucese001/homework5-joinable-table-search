"""Semantic relevance metrics. Corpus recall is deliberately not defined."""
from __future__ import annotations

from collections import defaultdict
import math
import random

LABELS = {'relevant', 'not_relevant', 'undetermined'}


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
    def first(optimistic):
        return next((1 / (i + 1) for i, v in enumerate(top)
                     if v == 'relevant' or (optimistic and v == 'undetermined')), 0.0)
    return {'precision_lower': relevant / k if complete else None,
            'precision_upper': (relevant + unknown) / k if complete else None,
            'success_lower': float(relevant > 0) if complete else None,
            'success_upper': float(relevant + unknown > 0) if complete else None,
            'mrr_lower': first(False) if complete else None,
            'mrr_upper': first(True) if complete else None,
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
    names = ('precision_lower', 'precision_upper', 'success_lower', 'success_upper',
             'mrr_lower', 'mrr_upper', 'annotation_completeness', 'undetermined_rate')
    def summarize(ids):
        output = {}
        for k in ('1', '5', '10'):
            output[k] = {}
            for name in names:
                # Only MRR@10 is a published ranking measure.
                if name.startswith('mrr_') and k != '10':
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
    return {'per_query': per_query, 'macro': summary,
            'by_stratum': {s: {'query_count': len(ids), 'macro': summarize(ids)} for s, ids in sorted(strata.items())},
            'bootstrap': {'seed': 42, 'replicates': bootstrap, 'unit': 'article_group',
                          'clusters': len(keys), 'method': 'percentile nearest-rank',
                          'note': 'Sampling intervals are separate from semantic uncertainty bounds.'}}
