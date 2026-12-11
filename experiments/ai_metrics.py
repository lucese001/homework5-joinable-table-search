"""Import chat judgments, export blind audits and score frozen lexical rankings."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import random

from experiments.ai_common import bundle, checked_bundle, fingerprint, load, sha, write
from experiments.ai_campaign import import_judgments, packets, RUBRIC_HASH


def query_metrics(labels, k):
    top = labels[:k]
    positive = sum(v == 'direct' for v in top)
    unknown = sum(v is None or v == 'uncertain' for v in top)
    def first(optimistic):
        return next((1 / (i + 1) for i, v in enumerate(top)
                     if v == 'direct' or (optimistic and v in (None, 'uncertain'))), 0.0)
    result = {'precision_lower': positive / k, 'precision_upper': (positive + unknown) / k,
              'success_lower': float(positive > 0), 'success_upper': float(positive + unknown > 0),
              'mrr_lower': first(False), 'mrr_upper': first(True),
              'judgment_coverage': sum(v is not None for v in top) / k,
              'resolved_coverage': sum(v not in (None, 'uncertain') for v in top) / k,
              'unknown': unknown, 'ndcg_pool': None, 'recall_pool': None}
    if all(v not in (None, 'uncertain') for v in labels):
        grades = [{'no_match': 0, 'conditional': 1, 'direct': 2}[v] for v in labels]
        def dcg(values):
            return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(values[:k]))
        ideal = dcg(sorted(grades, reverse=True))
        result['ndcg_pool'] = dcg(grades) / ideal if ideal else None
        denominator = labels.count('direct')
        result['recall_pool'] = positive / denominator if denominator else None
    return result


def aggregate(queries, labels, *, bootstrap=2000):
    per_query, clusters = {}, defaultdict(list)
    for query in queries:
        judgments = [labels.get(hit['pair_id']) for hit in query['hits']]
        per_query[query['query_id']] = {str(k): query_metrics(judgments, k) for k in (1, 5, 10)}
        clusters[query['article_group']].append(query['query_id'])
    summary = {}
    for k in ('1', '5', '10'):
        metrics = list(next(iter(per_query.values()))[k]) if per_query else []
        summary[k] = {}
        for metric in metrics:
            values = [q[k][metric] for q in per_query.values() if q[k][metric] is not None]
            summary[k][metric] = {'mean': sum(values) / len(values) if values else None,
                                  'n': len(values), 'na': len(queries) - len(values)}
    # Cluster bootstrap on query/article; timing repetitions never become query samples.
    rng = random.Random(42)
    groups = sorted(clusters)
    draws = defaultdict(list)
    if len(groups) >= 2:
        for _ in range(bootstrap):
            ids = [qid for group in rng.choices(groups, k=len(groups)) for qid in clusters[group]]
            for k in ('1', '5', '10'):
                for metric in ('precision_lower', 'precision_upper', 'success_lower', 'success_upper',
                               'mrr_lower', 'mrr_upper'):
                    draws[(k, metric)].append(sum(per_query[q][k][metric] for q in ids) / len(ids))
    for (k, metric), values in draws.items():
        values.sort()
        summary[k][metric]['bootstrap_95'] = [values[max(0, math.ceil(.025 * len(values)) - 1)],
                                             values[math.ceil(.975 * len(values)) - 1]]
    strata = defaultdict(list)
    for q in queries:
        strata[f'{q["cardinality_band"]}|{q["cost_band"]}'].append(q['query_id'])
    by_stratum = {s: {'query_count': len(ids), 'precision_at_10_lower':
                     sum(per_query[q]['10']['precision_lower'] for q in ids) / len(ids),
                     'precision_at_10_upper': sum(per_query[q]['10']['precision_upper'] for q in ids) / len(ids)}
                  for s, ids in sorted(strata.items())}
    return {'per_query': per_query, 'macro': summary, 'by_stratum': by_stratum,
            'bootstrap': {'seed': 42, 'replicates': bootstrap, 'unit': 'article_group',
                          'clusters': len(groups), 'interval': 'percentile nearest-rank',
                          'note': 'label uncertainty is reported separately as lower/upper bounds'}}


def audit_ids(queries, labels):
    selected = set()
    for q in queries:
        ids = [h['pair_id'] for h in q['hits']]
        selected.update(sorted(ids, key=lambda p: fingerprint([42, 'audit', p]))[:math.ceil(.2 * len(ids))])
        selected.update(pid for pid in ids if labels.get(pid) == 'uncertain')
    return selected


def export_audit(root, responses, output, split):
    meta = checked_bundle(root)
    pairs, queries = load(Path(root) / 'pairs.json'), load(Path(root) / 'queries.json')
    queries = [q for q in queries if q['split'] == split]
    labels, originals = import_judgments(responses, meta, pairs)
    required = {h['pair_id'] for q in queries for h in q['hits']}
    if required - labels.keys():
        raise ValueError('Complete primary judgments for the selected split before exporting audit')
    selected = audit_ids(queries, labels)
    with bundle(output, {'kind': 'ai-chat-audit', 'campaign_id': meta['campaign_id'], 'split': split,
                         'campaign_manifest_sha256': sha(Path(root) / 'manifest.json'),
                         'rubric_sha256': RUBRIC_HASH,
                         'primary_labels_sha256': fingerprint({p: labels[p] for p in sorted(required)})},
                inputs=[root, responses]) as stage:
        write(stage / 'assigned.json', sorted(selected))
        # Original responses are retained privately; packets contain no prior judgment.
        write(stage / 'primary-originals.json', originals)
        packets(stage, meta['campaign_id'], pairs, selected, f'audit-{split}')
    return {'pairs': len(selected), 'total': len(required)}


def agreement(primary, audit):
    common = sorted(primary.keys() & audit.keys())
    confusion = Counter((primary[p], audit[p]) for p in common)
    exact = sum(primary[p] == audit[p] for p in common) / len(common) if common else None
    a, b = Counter(primary[p] for p in common), Counter(audit[p] for p in common)
    expected = sum(a[label] * b[label] for label in a.keys() | b.keys()) / len(common) ** 2 if common else None
    kappa = (exact - expected) / (1 - expected) if expected is not None and expected < 1 else None
    return {'n': len(common), 'exact_agreement': exact, 'cohen_kappa': kappa,
            'primary_prevalence': dict(a), 'audit_prevalence': dict(b),
            'confusion': [{'primary': x, 'audit': y, 'n': n} for (x, y), n in sorted(confusion.items())]}


def score(root, responses, output, *, split='pilot', audit_root=None, audit_responses=None, adjudications=None):
    meta = checked_bundle(root)
    pairs, queries = load(Path(root) / 'pairs.json'), load(Path(root) / 'queries.json')
    queries = [q for q in queries if q['split'] == split]
    labels, originals = import_judgments(responses, meta, pairs)
    required = {h['pair_id'] for q in queries for h in q['hits']}
    effective = dict(labels)
    audit_labels, audit_originals, decisions = {}, [], []
    missing, conflicts = required - labels.keys(), set()
    expected_audit = audit_ids(queries, labels)
    if (audit_root is None) != (audit_responses is None):
        raise ValueError('Provide both audit bundle and audit responses')
    if adjudications and audit_root is None:
        raise ValueError('Adjudications require an audit')
    if audit_root:
        audit_meta = checked_bundle(audit_root)
        if (audit_meta['campaign_manifest_sha256'] != sha(Path(root) / 'manifest.json')
                or audit_meta['split'] != split or missing
                or audit_meta['primary_labels_sha256'] != fingerprint({p: labels[p] for p in sorted(required)})
                or set(load(Path(audit_root) / 'assigned.json')) != expected_audit):
            raise ValueError('Audit does not match frozen campaign and primary judgments')
        audit_labels, audit_originals = import_judgments(audit_responses, meta, pairs, expected_audit)
        primary_sessions = {r['response']['judge']['session_id'] for r in originals}
        if any(r['response']['judge']['session_id'] in primary_sessions for r in audit_originals):
            raise ValueError('Blind reread must use another chat session')
        conflicts = {p for p in audit_labels if audit_labels[p] != labels[p]}
        for p in conflicts:
            effective[p] = 'uncertain'
        if adjudications:
            decided, decisions = import_judgments(adjudications, meta, pairs, conflicts)
            effective.update(decided)
    unresolved_audit = expected_audit - audit_labels.keys()
    state = ('awaiting_primary_judgments' if missing else 'awaiting_audit' if unresolved_audit else
             'complete_with_uncertainty' if any(effective.get(p) == 'uncertain' for p in required) else 'complete')
    result = {'status': state, 'split': split, 'query_count': len(queries), 'required_pairs': len(required),
              'missing_pair_ids': sorted(missing), 'missing_audit_pair_ids': sorted(unresolved_audit),
              'conflict_pair_ids': sorted(conflicts), 'agreement': agreement(labels, audit_labels),
              'metrics': aggregate(queries, effective),
              'interpretation': '>=20 external positive-overlap candidates; recall/nDCG refer only to frozen top-20 pool'}
    inputs = [root, responses, *(p for p in (audit_root, audit_responses, adjudications) if p)]
    with bundle(output, {'kind': 'ai-chat-scores', 'campaign_id': meta['campaign_id'],
                         'campaign_manifest_sha256': sha(Path(root) / 'manifest.json'), 'split': split},
                inputs=inputs) as stage:
        write(stage / 'metrics.json', result)
        write(stage / 'qrels.json', {p: effective.get(p) for p in sorted(required)})
        write(stage / 'judgments-original.json', originals)
        write(stage / 'audit-original.json', audit_originals)
        write(stage / 'adjudications-original.json', decisions)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for name in ('audit', 'score'):
        cmd = sub.add_parser(name)
        cmd.add_argument('campaign', type=Path)
        cmd.add_argument('responses', type=Path)
        cmd.add_argument('--output', type=Path, required=True)
        cmd.add_argument('--split', choices=('pilot', 'final'), default='pilot')
        if name == 'score':
            cmd.add_argument('--audit', type=Path)
            cmd.add_argument('--audit-responses', type=Path)
            cmd.add_argument('--adjudications', type=Path)
    args = parser.parse_args()
    if args.action == 'audit':
        result = export_audit(args.campaign, args.responses, args.output, args.split)
    else:
        result = score(args.campaign, args.responses, args.output, split=args.split,
                       audit_root=args.audit, audit_responses=args.audit_responses, adjudications=args.adjudications)
    print({k: v for k, v in result.items() if k != 'metrics'})


if __name__ == '__main__':
    main()
