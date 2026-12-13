"""Rebuild real source queries from data cells only; keep judge-visible headers."""
from __future__ import annotations

import argparse
from pathlib import Path

from experiments.ai_common import Snapshot, bundle, checked_bundle, fingerprint, load, sha, write
from experiments.lexical_ablation import pooled_metrics, scan_rankings
from src.data.preprocessing import normalize_value
from src.index.identity import client_for
from src.lexical.indexes import load_indexes, verify_role


def data_values(cells):
    """Only data cells may contribute; an equal string in a data cell stays valid."""
    return sorted({v for c in cells if not c['is_header']
                   if (v := normalize_value(c['text'])) is not None})


def metrics_for(hits, labels, pool_labels):
    result = {}
    ordered = [labels[h['pair_id']] for h in hits]
    for k in (1, 5, 10):
        result[str(k)] = pooled_metrics(ordered, pool_labels, k)
        result[str(k)]['success'] = float('relevant' in ordered[:k])
    return result


def macro(rows, key):
    return {str(k): {metric: sum(row[key][str(k)][metric] for row in rows)/len(rows)
                    for metric in ('precision', 'success', 'mrr', 'ndcg')}
            for k in (1, 5, 10)}


def run(pool, scores, snapshot_root, output, url):
    pool, scores = Path(pool), Path(scores)
    parent = checked_bundle(pool)
    checked_bundle(scores)
    pairs, old_queries, labels = load(pool/'pairs.json'), load(pool/'queries.json'), load(scores/'qrels.json')
    if set(labels) != set(pairs) or any(v is None for v in labels.values()):
        raise ValueError('A complete fixed judged pool is required')
    queries, query_audit = [], []
    with Snapshot(snapshot_root) as snapshot:
        if snapshot.identity != parent['snapshot_sha256']:
            raise ValueError('The experiment must use the original verified snapshot')
        client = client_for(url)
        identities = load_indexes(snapshot.path, snapshot.manifest)
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        for q in old_queries:
            column = snapshot.store.column(q['column_id'])
            table = snapshot.store.table(q['table_id'])
            cells = snapshot.store.cells(q['table_id'], 0, table['row_count'], [column['column_index']])
            values = data_values(cells)
            before = sorted(snapshot.store.distinct(column))
            header_values = {v for c in cells if c['is_header']
                             if (v := normalize_value(c['text'])) is not None}
            queries.append({**q, 'values': values})
            query_audit.append({'query_id': q['query_id'], 'column_id': q['column_id'],
                                'source_header_visible_to_judge': column['header'],
                                'header_cells_excluded': sum(c['is_header'] for c in cells),
                                'header_texts': sorted(header_values),
                                'original_distinct': len(before), 'data_only_distinct': len(values),
                                'query_values_changed': values != before,
                                'removed_values': sorted(set(before)-set(values)),
                                'data_values_also_used_in_header_cells': sorted(set(values) & header_values),
                                'source_values_sha256': fingerprint(values)})
        # Source-only ablation: candidate data, df, metadata and judge evidence stay fixed.
        all_terms = tuple(sorted({v for q in queries for v in q['values']}))
        frequencies = snapshot.store.query_frequencies(all_terms)
        tops, counts, scan = scan_rankings(snapshot.path/'columns.parquet', queries, frequencies)
        rows = []
        for q, observed, count in zip(queries, tops, counts, strict=True):
            baseline = q['rankings']['overlap_information']
            lookup = {p['candidate']['column_id']: pid for pid, p in pairs.items()
                      if p['query_id'] == q['query_id']}
            hits = observed['overlap_information']
            for h in hits:
                if h['table_id'] == q['table_id']:
                    raise ValueError('Source-table exclusion failed')
                if h['column_id'] not in lookup:
                    raise ValueError('A newly retrieved pair needs a separate primary judgment')
                h['pair_id'] = lookup[h['column_id']]
            pool_labels = [labels[pid] for pid, p in pairs.items() if p['query_id'] == q['query_id']]
            same = ([(h['column_id'], h['overlap'], h['information']) for h in hits] ==
                    [(h['column_id'], h['overlap'], h['information']) for h in baseline])
            rows.append({'query_id': q['query_id'], 'same_ids_overlap_and_idf': same,
                         'candidate_count': count, 'candidate_count_same': count == q['candidate_count'],
                         'baseline': metrics_for(baseline, labels, pool_labels),
                         'header_zero': metrics_for(hits, labels, pool_labels), 'hits': hits})
        snapshot.guard()
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        baseline, ablated = macro(rows, 'baseline'), macro(rows, 'header_zero')
        delta = {k: {name: ablated[k][name]-value for name, value in metrics.items()}
                 for k, metrics in baseline.items()}
        base_pairs = [pairs[h['pair_id']] for q in old_queries for h in q['rankings']['overlap_information']]
        summary = {'experiment': 'source-header-contribution-zero', 'queries': len(rows),
                   'headers_visible_to_judge': True, 'new_judgments': 0,
                   'judgment_policy': 'fixed original qrels; no source or candidate evidence redacted',
                   'header_definition': 'cells marked is_header; header/header metadata similarity has no ranking feature',
                   'matching_rule': 'whole distinct data values; trim case-sensitive; header cells never contribute',
                   'source_queries_changed': sum(q['query_values_changed'] for q in query_audit),
                   'source_header_cells_excluded': sum(q['header_cells_excluded'] for q in query_audit),
                   'identical_rankings': sum(q['same_ids_overlap_and_idf'] for q in rows),
                   'identical_candidate_counts': sum(q['candidate_count_same'] for q in rows),
                   'baseline_pairs_with_same_nonempty_header_label': sum(
                       bool(p['source']['header']) and p['source']['header'] == p['candidate']['header'] for p in base_pairs),
                   'header_metadata_score_contribution': 0,
                   'baseline': baseline, 'header_zero': ablated, 'delta': delta,
                   'ndcg_ideal': 'same previously judged union pool; linear gains 2/1/0, unchanged',
                   'scan': scan,
                   'limits': '35 selected exploratory real queries; original AI judgments provisional; no corpus recall. Header classification errors in the raw are not inferred or repaired.'}
        with bundle(output, {'kind': 'source-header-overlap-ablation', 'snapshot_sha256': snapshot.identity,
                             'parent_pool_sha256': sha(pool/'manifest.json'),
                             'parent_scores_sha256': sha(scores/'manifest.json'),
                             'fixed_qrels_sha256': sha(scores/'qrels.json'),
                             'index_identities': identities, 'production_changes': False},
                    inputs=[pool, scores, snapshot.path]) as stage:
            write(stage/'metrics.json', summary)
            write(stage/'per-query.json', rows)
            write(stage/'source-header-audit.json', query_audit)
            lines = ['# Header visibili, contributo all’overlap pari a zero', '',
                     '35 query reali, stesso snapshot e pool giudicato. Tutte le colonne della tabella sorgente sono escluse.',
                     'I nomi delle colonne rimangono nelle evidenze del giudice. Nessun nuovo giudizio AI.', '',
                     '| Misura | Baseline | Header a zero | Delta |', '|---|---:|---:|---:|']
            for k, name, label in [(1, 'precision', 'P@1'), (5, 'precision', 'P@5'), (10, 'precision', 'P@10'),
                                   (10, 'success', 'Success@10'), (10, 'mrr', 'MRR@10'), (10, 'ndcg', 'nDCG@10 pool comune')]:
                lines.append(f'| {label} | {baseline[str(k)][name]:.6f} | {ablated[str(k)][name]:.6f} | {delta[str(k)][name]:+.6f} |')
            lines += ['', f"Header esclusi dalle query: {summary['source_header_cells_excluded']} celle.",
                      f"Query con valori cambiati: {summary['source_queries_changed']}/35.",
                      f"Ranking e punteggi identici: {summary['identical_rankings']}/35.",
                      '', 'La pipeline corrente esclude già gli header marcati prima di costruire i distinti.',
                      'Il ranking non usa la somiglianza tra nomi di colonna: l’azzeramento esplicito è quindi un controllo della pipeline, non una nuova feature.',
                      'Un testo presente anche in una vera cella dati resta un valore dati valido; non viene eliminato solo perché appare in un header.',
                      '', summary['limits']]
            (stage/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return {k: v for k, v in summary.items() if k not in ('baseline', 'header_zero', 'delta')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pool', type=Path, required=True)
    parser.add_argument('--scores', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--url', default='http://127.0.0.1:9220')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(run(args.pool, args.scores, args.snapshot, args.output, args.url))
