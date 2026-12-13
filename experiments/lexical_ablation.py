"""Read-only lexical ablations on one verified snapshot; no production ranking changes."""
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
from experiments.ai_v2_metrics import GAINS
from src.index.identity import client_for
from src.lexical.indexes import load_indexes, verify_role
from src.data.preprocessing import normalize_value

METHODS = ('overlap_information', 'overlap_only', 'information_only')


def ordering(hit, method):
    if method == 'overlap_information':
        return -hit['overlap'], -hit['information'], hit['column_id']
    if method == 'overlap_only':
        return -hit['overlap'], hit['column_id']
    if method == 'information_only':
        return -hit['information'], hit['column_id']
    raise ValueError('Unknown experimental method')


def retain(top, hit, method):
    if len(top) < 10 or ordering(hit, method) < ordering(top[-1], method):
        top.append(hit)
        top.sort(key=lambda h: ordering(h, method))
        del top[10:]


def scan_rankings(path, queries, frequencies):
    """One streaming scan; exact whole values, full df reconciliation, bounded top-k memory."""
    inverted = defaultdict(list)
    for i, q in enumerate(queries):
        for value in q['values']:
            inverted[value].append(i)
    terms, observed_df = set(inverted), Counter()
    tops = [{method: [] for method in METHODS} for _ in queries]
    counts = [0 for _ in queries]
    columns, nonempty = 0, 0
    schema = pq.read_schema(path)
    required = {'table_id': pa.string(), 'column_id': pa.string(), 'values': pa.list_(pa.string())}
    if any(not schema.field(name).type.equals(kind) for name, kind in required.items()):
        raise ValueError('Incompatible column projection schema')
    weights = {v: math.log(frequencies.documents/frequencies.values[v]) for v in terms}
    started = time.monotonic()
    with pq.ParquetFile(path) as file:
        for batch in file.iter_batches(batch_size=1024, columns=list(required)):
            for c in batch.to_pylist():
                columns += 1
                nonempty += bool(c['values'])
                shared = terms.intersection(c['values'])
                if not shared:
                    continue
                observed_df.update(shared)
                matches = defaultdict(list)
                for v in shared:
                    for i in inverted[v]:
                        matches[i].append(v)
                for i, values in matches.items():
                    if c['table_id'] == queries[i]['table_id']:
                        continue
                    information = 0.0
                    for value in sorted(values):
                        information += weights[value]
                    hit = {'column_id': c['column_id'], 'table_id': c['table_id'],
                           'overlap': len(values), 'information': information}
                    counts[i] += 1
                    for method in METHODS:
                        retain(tops[i][method], hit, method)
            if columns % 131072 == 0:
                print(f'Scanned {columns:,} columns in {time.monotonic()-started:.1f}s', flush=True)
    if dict(observed_df) != frequencies.values or nonempty != frequencies.documents:
        raise ValueError('Full-snapshot frequencies or nonempty-column population do not reconcile')
    return tops, counts, {'columns_scanned': columns, 'nonempty_columns': nonempty,
                          'query_terms': len(terms), 'all_query_df_reconciled': True,
                          'seconds': time.monotonic()-started}


def prepare(campaign, snapshot_root, output, url):
    campaign = Path(campaign)
    meta = checked_bundle(campaign/'evaluation')
    checked_bundle(campaign/'scores')
    queries, old_pairs, old_labels = (load(campaign/name) for name in
                                     ('evaluation/queries.json', 'evaluation/pairs.json', 'scores/qrels.json'))
    with Snapshot(snapshot_root) as snapshot:
        if snapshot.identity != meta['snapshot_sha256']:
            raise ValueError('Campaign and snapshot differ')
        identities = load_indexes(snapshot.path, snapshot.manifest)
        client = client_for(url)
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        all_terms = tuple(sorted({v for q in queries for v in q['values']}))
        frequencies = snapshot.store.query_frequencies(all_terms)
        tops, counts, scan = scan_rankings(snapshot.path/'columns.parquet', queries, frequencies)
        known = {(q['query_id'], h['column_id']): (h['pair_id'], old_labels[h['pair_id']])
                 for q in queries for h in q['hits']}
        pool, rows, evidence_cache = {}, [], {}
        for q, methods, count in zip(queries, tops, counts, strict=True):
            frozen = [h['column_id'] for h in q['hits']]
            current = [h['column_id'] for h in methods['overlap_information']]
            if frozen != current or count != q['candidate_count']:
                raise ValueError(f'Frozen ranking/candidate count changed for {q["query_id"]}')
            source = old_pairs[q['hits'][0]['pair_id']]['source']
            row = {k: q[k] for k in ('query_id', 'column_id', 'table_id', 'article_group')}
            row.update(candidate_count=count, rankings=methods)
            for method, hits in methods.items():
                for hit in hits:
                    if hit['table_id'] == q['table_id']:
                        raise ValueError('Same-table candidate escaped exclusion')
                    pid = fingerprint([q['query_id'], hit['column_id']])[:32]
                    hit['pair_id'] = pid
                    if pid in pool:
                        continue
                    old = known.get((q['query_id'], hit['column_id']))
                    if old:
                        candidate = old_pairs[old[0]]['candidate']
                    else:
                        if hit['column_id'] not in evidence_cache:
                            evidence_cache[hit['column_id']] = snapshot.evidence(hit['column_id'])
                        candidate = evidence_cache[hit['column_id']]
                    evidence = {'source': source, 'candidate': candidate}
                    pool[pid] = evidence | {'evidence_hash': fingerprint(evidence),
                                            'query_id': q['query_id'],
                                            'inherited_label': old[1] if old else None,
                                            'inherited_pair_id': old[0] if old else None}
            rows.append(row)
        snapshot.guard()
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        with bundle(output, {'kind': 'lexical-ablation-pool', 'snapshot_sha256': snapshot.identity,
                             'index_identities': identities, 'parent_evaluation_sha256': sha(campaign/'evaluation/manifest.json'),
                             'methods': list(METHODS), 'same_table_excluded': True, 'same_page_excluded': False,
                             'ranking_source': 'independent streaming scan, baseline IDs and counts match all frozen queries',
                             'judgment_policy': 'inherit unchanged semantic judgments; missing are N/A, never negative',
                             'ndcg_ideal': 'fixed union of all three top-tens for each query', 'scan': scan},
                    inputs=[campaign, snapshot.path]) as stage:
            write(stage/'queries.json', rows)
            write(stage/'pairs.json', pool)
            missing = {pid: {k: p[k] for k in ('source', 'candidate', 'evidence_hash')}
                       for pid, p in sorted(pool.items(), key=lambda item: fingerprint([42, item[0]]))
                       if p['inherited_label'] is None}
            write(stage/'unjudged-packets.json', missing)
    return {'queries': len(rows), 'pooled_pairs': len(pool), 'new_judgments_required': len(missing), 'scan': scan}


def pooled_metrics(labels, pool_labels, k):
    if any(x is None for x in labels[:k]) or any(x is None for x in pool_labels):
        return {'precision': None, 'mrr': None, 'ndcg': None}
    gains = [GAINS[x] for x in labels[:k]]
    dcg = sum(g/math.log2(i+2) for i, g in enumerate(gains))
    ideal = sum(g/math.log2(i+2) for i, g in enumerate(sorted((GAINS[x] for x in pool_labels), reverse=True)[:k]))
    return {'precision': labels[:k].count('relevant')/k,
            'mrr': next((1/(i+1) for i, x in enumerate(labels[:k]) if x == 'relevant'), 0.0),
            'ndcg': dcg/ideal if ideal else 0.0}


def import_decisions(root, decisions, output):
    checked_bundle(root)
    packet = Path(root)/'unjudged-packets.json'
    original, pairs = load(decisions), load(packet)
    if original['packet_sha256'] != sha(packet):
        raise ValueError('Decisions refer to a different randomized evidence packet')
    indexes = [row[0] for row in original['decisions']]
    if sorted(indexes) != list(range(len(pairs))):
        raise ValueError('Exactly one explicit decision per new pair required')
    ids, annotations = list(pairs), {}
    for i, label, reason in original['decisions']:
        if label not in GAINS or not reason.strip():
            raise ValueError('Invalid primary decision')
        pid = ids[i]
        annotations[pid] = {'label': label, 'reason': reason, 'evidence_hash': pairs[pid]['evidence_hash'],
                            'evidence_refs': ['source.header', 'source.context', 'source.examples',
                                              'candidate.header', 'candidate.context', 'candidate.examples'],
                            'judge': original['judge'], 'decisions_sha256': sha(decisions)}
    write(Path(output), annotations)
    return {'imported': len(annotations), 'labels': dict(Counter(x['label'] for x in annotations.values()))}


def join_statistics(source, target, source_rows):
    matched = sum(n for v, n in source.items() if target[v])
    inner = sum(n*target[v] for v, n in source.items())
    left = inner + source_rows - matched
    return {'source_data_rows': source_rows, 'source_valid_key_rows': sum(source.values()),
            'matched_source_rows': matched, 'matched_source_fraction': matched/source_rows if source_rows else None,
            'source_rows_with_multiple_matches': sum(n for v, n in source.items() if target[v] > 1),
            'left_join_rows': left, 'left_join_expansion': left/source_rows if source_rows else None,
            'target_key_unique': all(n == 1 for n in target.values()),
            'shared_distinct': len(source.keys() & target.keys())}


def diagnose(root, snapshot_root, output):
    meta = checked_bundle(root)
    pairs, queries = load(Path(root)/'pairs.json'), load(Path(root)/'queries.json')
    cache, rows = {}, []
    with Snapshot(snapshot_root) as snapshot:
        if snapshot.identity != meta['snapshot_sha256']:
            raise ValueError('Operational diagnostics require the same snapshot')
        def counts(cid):
            if cid not in cache:
                col = snapshot.store.column(cid)
                table = snapshot.store.table(col['table_id'])
                cells = snapshot.store.cells(col['table_id'], 0, table['row_count'], [col['column_index']])
                values = Counter(v for c in cells if not c['is_header']
                                 if (v := normalize_value(c['text'])) is not None)
                headers = snapshot.store.sql('SELECT row_index FROM header_rows WHERE table_id=?', (col['table_id'],))
                cache[cid] = values, table['row_count']-len(headers)
            return cache[cid]
        for q in queries:
            sf, n = counts(q['column_id'])
            for hit in q['rankings']['overlap_information']:
                pair = pairs[hit['pair_id']]
                tf, _ = counts(hit['column_id'])
                metrics = join_statistics(sf, tf, n)
                if metrics['shared_distinct'] != hit['overlap']:
                    raise ValueError('Cell-level intersections differ from frozen distinct overlap')
                rows.append({'query_id': q['query_id'], 'pair_id': hit['pair_id'],
                             'source_column_id': q['column_id'], 'candidate_column_id': hit['column_id'],
                             'semantic_label_inherited': pair['inherited_label'],
                             'same_table': pair['source']['table_id'] == pair['candidate']['table_id'],
                             'same_page': pair['source']['context'] == pair['candidate']['context'], **metrics})
        snapshot.guard()
    expansion = sorted(r['left_join_expansion'] for r in rows)
    coverage = sorted(r['matched_source_fraction'] for r in rows)
    summary = {'pairs': len(rows), 'same_table_pairs': sum(r['same_table'] for r in rows),
               'same_page_distinct_table_pairs': sum(r['same_page'] for r in rows),
               'pairs_with_row_multiplication': sum(r['left_join_expansion'] > 1 for r in rows),
               'semantic_relevant_with_row_multiplication': sum(r['left_join_expansion'] > 1 and
                                                              r['semantic_label_inherited'] == 'relevant' for r in rows),
               'pairs_with_nonunique_target_key': sum(not r['target_key_unique'] for r in rows),
               'left_join_expansion': {'median': expansion[len(expansion)//2-1] / 2 + expansion[len(expansion)//2] / 2,
                                       'p95': expansion[math.ceil(.95*len(expansion))-1], 'max': max(expansion)},
               'source_row_coverage': {'mean': sum(coverage)/len(coverage),
                                       'median': coverage[len(coverage)//2-1] / 2 + coverage[len(coverage)//2] / 2},
               'measurement': 'complete original column cells; header rows excluded; trim case-sensitive equality',
               'limits': 'Mechanical execution properties, not semantic ground truth; 350 selected baseline pairs only.'}
    with bundle(output, {'kind': 'operational-join-diagnostics', 'snapshot_sha256': meta['snapshot_sha256'],
                         'pool_manifest_sha256': sha(Path(root)/'manifest.json')}, inputs=[root, snapshot_root]) as stage:
        write(stage/'summary.json', summary)
        write(stage/'per-pair.json', rows)
    return summary


def score(root, annotations, output):
    checked_bundle(root)
    root = Path(root)
    pairs, queries = load(root/'pairs.json'), load(root/'queries.json')
    extra = load(annotations) if annotations else {}
    labels = {pid: p['inherited_label'] for pid, p in pairs.items()}
    for pid, item in extra.items():
        if pid not in pairs or item['evidence_hash'] != pairs[pid]['evidence_hash']:
            raise ValueError('Judgment evidence differs from frozen pool')
        if labels[pid] is not None or item['label'] not in GAINS or not item.get('reason'):
            raise ValueError('Cannot overwrite inherited labels or import invalid decisions')
        labels[pid] = item['label']
    rows = []
    for q in queries:
        pool_labels = [labels[pid] for pid, p in pairs.items() if p['query_id'] == q['query_id']]
        metrics = {m: {str(k): pooled_metrics([labels[h['pair_id']] for h in hits], pool_labels, k)
                       for k in (1, 5, 10)} for m, hits in q['rankings'].items()}
        rows.append({'query_id': q['query_id'], 'article_group': q['article_group'], 'metrics': metrics,
                     'pool_pairs': len(pool_labels), 'unjudged': pool_labels.count(None),
                     'changed_top10': {m: len({h['column_id'] for h in q['rankings'][m]} -
                                            {h['column_id'] for h in q['rankings']['overlap_information']}) for m in METHODS},
                     'changed_positions': {m: sum(a['column_id'] != b['column_id'] for a, b in zip(
                         q['rankings'][m], q['rankings']['overlap_information'], strict=True)) for m in METHODS}})
    summary = {m: {str(k): {metric: {'mean': sum(values)/len(values) if values else None,
                                     'n': len(values), 'na': len(rows)-len(values)}
                            for metric in ('precision', 'mrr', 'ndcg')
                            for values in [[r['metrics'][m][str(k)][metric] for r in rows
                                            if r['metrics'][m][str(k)][metric] is not None]]}
                    for k in (1, 5, 10)} for m in METHODS}
    deltas = {}
    if all(v is not None for v in labels.values()):
        groups = defaultdict(list)
        for row in rows:
            groups[row['article_group']].append(row)
        for method in METHODS[1:]:
            deltas[method] = {}
            for metric in ('precision', 'mrr', 'ndcg'):
                rng, draws = random.Random(42), []
                values = [r['metrics'][method]['10'][metric]-r['metrics']['overlap_information']['10'][metric] for r in rows]
                for _ in range(2000):
                    sampled = [r for g in rng.choices(sorted(groups), k=len(groups)) for r in groups[g]]
                    draws.append(sum(r['metrics'][method]['10'][metric]-r['metrics']['overlap_information']['10'][metric]
                                     for r in sampled)/len(sampled))
                draws.sort()
                deltas[method][metric] = {'mean_difference': sum(values)/len(values),
                                          'paired_cluster_bootstrap_95': [draws[49], draws[1949]],
                                          'clusters': len(groups), 'replicates': 2000, 'seed': 42}
    result = {'status': 'complete_primary_provisional_audit' if all(v is not None for v in labels.values()) else 'awaiting_judgments',
              'query_count': len(rows), 'pool_pairs': len(pairs), 'new_annotations': len(extra),
              'missing_labels': sum(v is None for v in labels.values()), 'label_counts': dict(Counter(labels.values())),
              'macro': summary, 'per_query': rows, 'paired_deltas_at_10': deltas,
              'ndcg_ideal': 'same union pool for all methods',
              'limits': 'Exploratory selected text queries; inherited and new primary AI labels, no independent audit. No corpus recall or F1.'}
    with bundle(output, {'kind': 'lexical-ablation-report', 'pool_manifest_sha256': sha(root/'manifest.json'),
                         'annotations_sha256': sha(annotations) if annotations else None}, inputs=[root]) as stage:
        write(stage/'metrics.json', result)
        write(stage/'qrels.json', labels)
        if annotations:
            write(stage/'annotations-original.json', extra)
        lines = ['# Ablation lessicali', '', 'Stesse 35 query e snapshot. Escluse tutte le colonne della tabella sorgente.',
                 'IDCG comune: unione giudicata dei tre top-10. Nessuna recall del corpus reale.', '',
                 '| Metodo | P@1 | P@10 | MRR@10 | nDCG@10 pool comune |', '|---|---:|---:|---:|---:|']
        for m in METHODS:
            vals = [summary[m][str(k)][metric]['mean'] for k, metric in
                    ((1, 'precision'), (10, 'precision'), (10, 'mrr'), (10, 'ndcg'))]
            lines.append('| ' + m + ' | ' + ' | '.join('N/A' if v is None else f'{v:.4f}' for v in vals) + ' |')
        lines += ['', result['limits'], 'Le ablation sono varianti sperimentali, non fallback del motore di produzione.']
        (stage/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return {k: v for k, v in result.items() if k not in ('macro', 'per_query')}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    a = sub.add_parser('prepare')
    a.add_argument('--campaign', type=Path, required=True)
    a.add_argument('--snapshot', type=Path, required=True)
    a.add_argument('--url', default='http://127.0.0.1:9220')
    a.add_argument('--output', type=Path, required=True)
    s = sub.add_parser('score')
    s.add_argument('--pool', type=Path, required=True)
    s.add_argument('--annotations', type=Path)
    s.add_argument('--output', type=Path, required=True)
    d = sub.add_parser('import-decisions')
    d.add_argument('--pool', type=Path, required=True)
    d.add_argument('--decisions', type=Path, required=True)
    d.add_argument('--output', type=Path, required=True)
    j = sub.add_parser('diagnose')
    j.add_argument('--pool', type=Path, required=True)
    j.add_argument('--snapshot', type=Path, required=True)
    j.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.action == 'prepare':
        result = prepare(args.campaign, args.snapshot, args.output, args.url)
    elif args.action == 'import-decisions':
        result = import_decisions(args.pool, args.decisions, args.output)
    elif args.action == 'diagnose':
        result = diagnose(args.pool, args.snapshot, args.output)
    else:
        result = score(args.pool, args.annotations, args.output)
    print(result)


if __name__ == '__main__':
    main()
