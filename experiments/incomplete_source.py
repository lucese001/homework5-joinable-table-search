"""Incomplete source-value ablation with nested masks and fixed full-column gold."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import random
import time

import pyarrow as pa
import pyarrow.parquet as pq

from experiments.ai_common import Snapshot, bundle, checked_bundle, fingerprint, load, sha, write
from experiments.lexical_ablation import GAINS, import_decisions, pooled_metrics, retain
from src.index.identity import client_for
from src.lexical.indexes import load_indexes, verify_role

SEEDS = (42, 43, 44, 45, 46)
CONDITIONS = ('100%', '75%', '50%')
METRICS = ('precision', 'success', 'mrr', 'ndcg')


def sample_values(values, fraction, seed, query_id):
    values = sorted(set(values))
    if not values or fraction not in (.5, .75):
        raise ValueError('Nonempty distinct values and a supported fraction required')
    order = sorted(values, key=lambda v: fingerprint([seed, query_id, v]))
    return sorted(order[:max(1, math.floor(fraction*len(values)))])


def make_runs(sources):
    runs = []
    for q in sources:
        for condition, seed in [('100%', None), *[(c, seed) for seed in SEEDS for c in ('75%', '50%')]]:
            values = q['values'] if seed is None else sample_values(
                q['values'], .75 if condition == '75%' else .5, seed, q['query_id'])
            runs.append({k: q[k] for k in ('query_id', 'column_id', 'table_id', 'article_group')} |
                        {'run_id': fingerprint([q['query_id'], condition, seed])[:24],
                         'condition': condition, 'seed': seed, 'values': values,
                         'original_distinct': len(q['values']), 'retained_distinct': len(values),
                         'actual_retained_fraction': len(values)/len(q['values'])})
    return runs


def stream_rankings(path, runs, frequencies):
    inverse = defaultdict(list)
    for i, run in enumerate(runs):
        for value in run['values']:
            inverse[value].append(i)
    terms, observed = set(inverse), Counter()
    if set(frequencies.values) != terms or any(df <= 0 for df in frequencies.values.values()):
        raise ValueError('All query terms need positive frequencies from the fixed full snapshot')
    weights = {v: math.log(frequencies.documents/frequencies.values[v]) for v in terms}
    tops, counts = [[] for _ in runs], [0 for _ in runs]
    columns = nonempty = 0
    projection = {'table_id': pa.string(), 'column_id': pa.string(), 'values': pa.list_(pa.string())}
    schema = pq.read_schema(path)
    if any(not schema.field(k).type.equals(t) for k, t in projection.items()):
        raise ValueError('Incompatible Parquet projection')
    started = time.monotonic()
    with pq.ParquetFile(path) as file:
        for batch in file.iter_batches(batch_size=1024, columns=list(projection)):
            for col in batch.to_pylist():
                columns += 1
                nonempty += bool(col['values'])
                shared = terms.intersection(col['values'])
                observed.update(shared)
                matches = defaultdict(list)
                for v in shared:
                    for i in inverse[v]:
                        matches[i].append(v)
                for i, values in matches.items():
                    if col['table_id'] == runs[i]['table_id']:
                        continue
                    information = 0.0
                    for v in sorted(values):
                        information += weights[v]
                    hit = {'column_id': col['column_id'], 'table_id': col['table_id'],
                           'overlap': len(values), 'information': information}
                    counts[i] += 1
                    retain(tops[i], hit, 'overlap_information')
            if columns % 262144 == 0:
                print(f'Scanned {columns:,} columns / {len(runs)} runs in {time.monotonic()-started:.1f}s', flush=True)
    if dict(observed) != frequencies.values or nonempty != frequencies.documents:
        raise ValueError('Full-snapshot df or column population did not reconcile')
    return tops, counts, {'columns_scanned': columns, 'nonempty_columns': nonempty,
                          'query_terms': len(terms), 'all_df_reconciled': True,
                          'streaming_seconds': time.monotonic()-started,
                          'timing_note': 'One combined diagnostic scan, not per-condition latency.'}


def prepare(parent_pool, parent_scores, snapshot_root, output, url):
    parent_pool, parent_scores = Path(parent_pool), Path(parent_scores)
    pm, sm = checked_bundle(parent_pool), checked_bundle(parent_scores)
    if sm['pool_manifest_sha256'] != sha(parent_pool/'manifest.json'):
        raise ValueError('Parent scores belong to a different pool')
    original, known_pairs, known_labels = load(parent_pool/'queries.json'), load(parent_pool/'pairs.json'), load(parent_scores/'qrels.json')
    known = {(p['query_id'], p['candidate']['column_id']): pid for pid, p in known_pairs.items()}
    sources, pairs = [], {}
    with Snapshot(snapshot_root) as snapshot:
        if snapshot.identity != pm['snapshot_sha256']:
            raise ValueError('Snapshot and parent campaign differ')
        client = client_for(url)
        identities = load_indexes(snapshot.path, snapshot.manifest)
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        source_evidence = {}
        for q in original:
            sources.append({**q, 'values': sorted(snapshot.store.distinct(snapshot.store.column(q['column_id'])))})
            source_evidence[q['query_id']] = known_pairs[q['rankings']['overlap_information'][0]['pair_id']]['source']
        runs = make_runs(sources)
        freq = snapshot.store.query_frequencies(tuple(sorted({v for q in sources for v in q['values']})))
        tops, counts, scan = stream_rankings(snapshot.path/'columns.parquet', runs, freq)
        source_lookup, evidence_cache = {q['query_id']: q for q in sources}, {}
        for run, hits, count in zip(runs, tops, counts, strict=True):
            run.update(hits=hits, candidate_count=count,
                       expected_logical_postings=sum(freq.values[v] for v in run['values']))
            if run['condition'] == '100%':
                old = source_lookup[run['query_id']]
                projection = lambda rows: [(h['column_id'], h['overlap'], h['information']) for h in rows]
                if projection(hits) != projection(old['rankings']['overlap_information']) or count != old['candidate_count']:
                    raise ValueError('Full-source baseline no longer matches the frozen ranking')
            for hit in hits:
                if hit['table_id'] == run['table_id']:
                    raise ValueError('Same-table exclusion failed')
                pid = fingerprint([run['query_id'], hit['column_id']])[:32]
                hit['pair_id'] = pid
                if pid in pairs:
                    continue
                old_pid = known.get((run['query_id'], hit['column_id']))
                if old_pid:
                    candidate = known_pairs[old_pid]['candidate']
                else:
                    if hit['column_id'] not in evidence_cache:
                        evidence_cache[hit['column_id']] = snapshot.evidence(hit['column_id'])
                    candidate = evidence_cache[hit['column_id']]
                evidence = {'source': source_evidence[run['query_id']], 'candidate': candidate}
                pairs[pid] = {**evidence, 'evidence_hash': fingerprint(evidence),
                              'query_id': run['query_id'], 'inherited_pair_id': old_pid,
                              'inherited_label': known_labels[old_pid] if old_pid else None}
        snapshot.guard()
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        with bundle(output, {'kind': 'incomplete-source-pool', 'snapshot_sha256': snapshot.identity,
                             'parent_pool_sha256': sha(parent_pool/'manifest.json'),
                             'parent_scores_sha256': sha(parent_scores/'manifest.json'),
                             'implementation_sha256': sha(Path(__file__)), 'index_identities': identities,
                             'seeds': list(SEEDS), 'conditions': list(CONDITIONS), 'scan': scan,
                             'sampling': 'distinct whole values; nested hash masks per query/seed; floor(fraction*n), minimum one',
                             'same_table_excluded': True, 'same_page_excluded': False,
                             'frequencies': 'fixed original full snapshot, never recomputed on the sampled query',
                             'gold': 'original complete source-column meaning; only retrieval input is incomplete',
                             'ndcg_ideal': 'fixed union of baseline and all incomplete-source top-tens per source'},
                    inputs=[parent_pool, parent_scores, snapshot.path]) as stage:
            write(stage/'runs.json', runs)
            write(stage/'pairs.json', pairs)
            missing = {pid: {k: p[k] for k in ('source', 'candidate', 'evidence_hash')}
                       for pid, p in sorted(pairs.items(), key=lambda item: fingerprint([42, item[0]]))
                       if p['inherited_label'] is None}
            write(stage/'unjudged-packets.json', missing)
    return {'sources': len(sources), 'runs': len(runs), 'pooled_pairs': len(pairs),
            'inherited_labels': len(pairs)-len(missing), 'new_judgments_required': len(missing), 'scan': scan}


def query_average(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['query_id'], row['condition']].append(row)
    output = []
    for (qid, condition), items in grouped.items():
        result = {'query_id': qid, 'article_group': items[0]['article_group'], 'condition': condition,
                  'replicates': len(items), 'metrics': {}}
        for k in ('1', '5', '10'):
            result['metrics'][k] = {}
            for metric in METRICS:
                values = [r['metrics'][k][metric] for r in items]
                result['metrics'][k][metric] = None if None in values else sum(values)/len(values)
        for name in ('actual_retained_fraction', 'candidate_count', 'expected_logical_postings', 'returned', 'new_top10_members'):
            result[name] = sum(r[name] for r in items)/len(items)
        output.append(result)
    return output


def score(root, annotations, output):
    root = Path(root)
    checked_bundle(root)
    pairs, runs = load(root/'pairs.json'), load(root/'runs.json')
    labels = {pid: p['inherited_label'] for pid, p in pairs.items()}
    decisions = load(annotations) if annotations else {}
    for pid, item in decisions.items():
        if pid not in pairs or item['evidence_hash'] != pairs[pid]['evidence_hash'] or labels[pid] is not None:
            raise ValueError('Unknown, changed or previously judged pair')
        if item['label'] not in GAINS or not item.get('reason'):
            raise ValueError('Invalid primary judgment')
        labels[pid] = item['label']
    pool_by_query = defaultdict(list)
    for pid, pair in pairs.items():
        pool_by_query[pair['query_id']].append(labels[pid])
    baseline_ids = {r['query_id']: {h['column_id'] for h in r['hits']} for r in runs if r['condition'] == '100%'}
    rows = []
    for run in runs:
        ordered = [labels[h['pair_id']] for h in run['hits']]
        metrics = {}
        for k in (1, 5, 10):
            metrics[str(k)] = pooled_metrics(ordered, pool_by_query[run['query_id']], k)
            metrics[str(k)]['success'] = None if None in ordered[:k] else float('relevant' in ordered[:k])
        rows.append({**{k: run[k] for k in ('run_id', 'query_id', 'article_group', 'condition', 'seed',
                                           'actual_retained_fraction', 'candidate_count', 'expected_logical_postings')},
                     'returned': len(run['hits']), 'metrics': metrics,
                     'new_top10_members': len({h['column_id'] for h in run['hits']}-baseline_ids[run['query_id']])})
    per_query = query_average(rows)
    summary = {}
    for condition in CONDITIONS:
        items = [r for r in per_query if r['condition'] == condition]
        summary[condition] = {'queries': len(items), 'metrics': {},
                              **{k: sum(r[k] for r in items)/len(items) for k in
                                 ('actual_retained_fraction', 'candidate_count', 'expected_logical_postings', 'returned', 'new_top10_members')}}
        for k in ('1', '5', '10'):
            summary[condition]['metrics'][k] = {}
            for metric in METRICS:
                values = [r['metrics'][k][metric] for r in items if r['metrics'][k][metric] is not None]
                summary[condition]['metrics'][k][metric] = {'mean': sum(values)/len(values) if values else None,
                                                           'n': len(values), 'na': len(items)-len(values)}
    deltas = {}
    if all(v is not None for v in labels.values()):
        baseline = {r['query_id']: r for r in per_query if r['condition'] == '100%'}
        for condition in CONDITIONS[1:]:
            items = [r for r in per_query if r['condition'] == condition]
            groups = defaultdict(list)
            for row in items:
                groups[row['article_group']].append(row)
            deltas[condition] = {}
            for metric in ('precision', 'mrr', 'ndcg'):
                difference = lambda r: r['metrics']['10'][metric]-baseline[r['query_id']]['metrics']['10'][metric]
                rng, draws = random.Random(42), []
                for _ in range(2000):
                    sample = [r for g in rng.choices(sorted(groups), k=len(groups)) for r in groups[g]]
                    draws.append(sum(map(difference, sample))/len(sample))
                draws.sort()
                deltas[condition][metric] = {'mean_difference': sum(map(difference, items))/len(items),
                                            'paired_cluster_bootstrap_95': [draws[49], draws[1949]],
                                            'replicates_averaged_within_query': 5, 'clusters': len(groups),
                                            'bootstrap_seed': 42, 'bootstrap_replicates': 2000}
    result = {'status': 'complete_primary_provisional_audit' if all(v is not None for v in labels.values()) else 'awaiting_judgments',
              'query_count': len(baseline_ids), 'retrieval_runs': len(runs), 'seeds': list(SEEDS),
              'pooled_pairs': len(pairs), 'new_primary_judgments': len(decisions),
              'missing_labels': sum(v is None for v in labels.values()), 'label_counts': dict(Counter(labels.values())),
              'conditions': summary, 'paired_deltas_at_10': deltas,
              'ndcg_ideal': 'same expanded judged union pool for all conditions and replicates',
              'limits': 'Exploratory selected sources; primary AI labels, no independent audit. Query masks are nested; five replicas are averaged per source, not 175 independent sources. No corpus recall or condition latency.'}
    with bundle(output, {'kind': 'incomplete-source-report', 'pool_manifest_sha256': sha(root/'manifest.json'),
                         'annotations_sha256': sha(annotations) if annotations else None,
                         'implementation_sha256': sha(Path(__file__))}, inputs=[root]) as stage:
        write(stage/'metrics.json', result)
        write(stage/'per-query.json', per_query)
        write(stage/'per-run.json', rows)
        write(stage/'qrels.json', labels)
        if annotations:
            write(stage/'annotations-original.json', decisions)
        lines = ['# Colonna sorgente incompleta', '', '35 sorgenti, baseline completa e cinque maschere per livello (seed 42–46).',
                 'Campionamento dei distinti: floor(quota × n), almeno un valore. Maschere 50% incluse nelle maschere 75% dello stesso seed.',
                 'Indice, frequenze, esclusioni e significato della gold restano quelli dello snapshot originale.', '',
                 '| Valori nominali | Quota effettiva media | P@1 | P@5 | P@10 | MRR@10 | nDCG@10 pool comune |',
                 '|---|---:|---:|---:|---:|---:|---:|']
        for condition in CONDITIONS:
            item = summary[condition]
            values = [item['metrics'][str(k)][m]['mean'] for k, m in
                      ((1, 'precision'), (5, 'precision'), (10, 'precision'), (10, 'mrr'), (10, 'ndcg'))]
            lines.append(f"| {condition} | {item['actual_retained_fraction']:.2%} | " +
                         ' | '.join('N/A' if v is None else f'{v:.4f}' for v in values)+' |')
        lines += ['', f"Pool: {len(pairs)} coppie; {len(decisions)} nuove letture; {result['missing_labels']} giudizi mancanti.",
                  'Le medie sono prima calcolate sulle cinque maschere della stessa sorgente, poi sulle 35 sorgenti.',
                  'Top-10 corti e assenti restano nel denominatore; giudizi mancanti sono N/A, non negativi.',
                  'Le posting attese sono conteggi logici da df, non latenze misurate.', '', result['limits']]
        (stage/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return {k: v for k, v in result.items() if k not in ('conditions', 'paired_deltas_at_10')}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    a = sub.add_parser('prepare')
    a.add_argument('--parent-pool', type=Path, required=True)
    a.add_argument('--parent-scores', type=Path, required=True)
    a.add_argument('--snapshot', type=Path, required=True)
    a.add_argument('--url', default='http://127.0.0.1:9220')
    a.add_argument('--output', type=Path, required=True)
    s = sub.add_parser('score')
    s.add_argument('--pool', type=Path, required=True)
    s.add_argument('--annotations', type=Path)
    s.add_argument('--output', type=Path, required=True)
    i = sub.add_parser('import-decisions')
    i.add_argument('--pool', type=Path, required=True)
    i.add_argument('--decisions', type=Path, required=True)
    i.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.action == 'prepare':
        print(prepare(args.parent_pool, args.parent_scores, args.snapshot, args.output, args.url))
    elif args.action == 'import-decisions':
        print(import_decisions(args.pool, args.decisions, args.output))
    else:
        print(score(args.pool, args.annotations, args.output))
