"""Balanced authored benchmark; exhaustive gold is frozen before lexical retrieval."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import math
from pathlib import Path
import random

from experiments.ai_common import bundle, checked_bundle, fingerprint, load, sha, write
from experiments.ai_v2_synthetic import PostingBackend
from experiments.ai_v2_metrics import query_metrics
from src.data.preprocessing import normalize_values
from src.search.brute_force import search as brute_force
from src.search.mergelist import search

CASES = ('clean_keys', 'partial_coverage', 'noise_and_duplicates',
         'common_tokens', 'numeric_collisions', 'format_variants')
SEED = 42


def definitions():
    """Identity namespaces and reversible aliases are authored facts, not AI guesses."""
    columns, queries = [], []
    for case in CASES:
        for repeat in range(4):
            world = f'{case}-{repeat}'
            rng = random.Random(f'{SEED}:{world}')
            values = [f'{world}:entity:{i:03}' for i in range(24)]
            if case == 'numeric_collisions':
                values = [f'{i:03}' for i in range(12*repeat, 12*repeat+24)]
            elif case == 'common_tokens':
                values[:8] = ['Active', 'Closed', 'Open', 'Pending', 'North', 'South', 'East', 'West']
            qid = 'query-' + world
            query = {'column_id': qid, 'table_id': 'table-' + qid, 'world': world,
                     'case': case, 'kind': 'query', 'header': 'Entity key',
                     'source': 'authored-synthetic-world', 'raw_values': values + [None, '', values[0]]}
            columns.append(query)
            queries.append({'query_id': qid, 'case': case, 'column_id': qid,
                            'table_id': query['table_id'], 'values': values})
            # 16 direct, 16 incompatible collisions, 8 compatible aliases, 8 unrelated.
            ids = list(range(48))
            rng.shuffle(ids)  # Candidate IDs carry no label or overlap ordering.
            for i, opaque_id in enumerate(ids):
                kind = 'direct' if i < 16 else 'collision' if i < 32 else 'alias' if i < 40 else 'unrelated'
                if kind in ('direct', 'collision'):
                    if case == 'clean_keys':
                        n = rng.randint(18, 24) if kind == 'direct' else rng.randint(1, 5)
                    elif case == 'partial_coverage':
                        n = rng.randint(6, 20) if kind == 'direct' else rng.randint(2, 18)
                    elif case == 'noise_and_duplicates':
                        n = rng.randint(10, 22) if kind == 'direct' else rng.randint(6, 20)
                    elif case == 'common_tokens':
                        n = rng.randint(6, 20) if kind == 'direct' else rng.randint(4, 16)
                    elif case == 'numeric_collisions':
                        n = rng.randint(10, 24) if kind == 'direct' else rng.randint(8, 24)
                    else:
                        n = rng.randint(8, 20) if kind == 'direct' else rng.randint(1, 8)
                    shared = rng.sample(values, n)
                    if case == 'common_tokens' and kind == 'collision':
                        shared = values[:n]
                    raw = shared + [f'{world}:external:{opaque_id}:{j}' for j in range(24-n)]
                    if case == 'noise_and_duplicates':
                        raw = ['  ' + v + ' ' for v in raw] + raw[:8] + [None, '', '  ']
                elif kind == 'alias':
                    # A published bijection makes compatibility true even at zero lexical overlap.
                    raw = ['alias/' + v for v in values]
                else:
                    raw = [f'unrelated/{world}/{opaque_id}/{j}' for j in range(24)]
                cid = 'candidate-' + fingerprint([world, opaque_id])[:20]
                columns.append({'column_id': cid, 'table_id': 'table-' + cid, 'world': world,
                                'case': case, 'kind': kind, 'raw_values': raw,
                                'header': 'Entity reference' if kind in ('direct', 'alias') else 'Other namespace key',
                                'source': 'authored-synthetic-world',
                                'namespace': world if kind in ('direct', 'alias') else 'other-' + cid,
                                'alias_rule': 'remove literal alias/ prefix' if kind == 'alias' else None})
    for c in columns:
        c['values'] = sorted(normalize_values(c['raw_values']))
    return columns, queries


def authored_labels(query, candidate):
    same = query['column_id'].removeprefix('query-') == candidate['world']
    return {'operational': same and candidate['kind'] == 'direct',
            'semantic': same and candidate['kind'] in ('direct', 'alias')}


def freeze(output):
    columns, queries = definitions()
    gold = {q['query_id']: {c['column_id']: authored_labels(q, c) for c in columns
                           if c['table_id'] != q['table_id']} for q in queries}
    with bundle(output, {'kind': 'rich-synthetic-gold', 'seed': SEED, 'queries': len(queries),
                         'columns': len(columns), 'annotation': 'authored namespaces and explicit bijections',
                         'gold_before_search': True, 'design': 'overlapping-score-ranges-r02', 'cases': list(CASES),
                         'population': 'controlled scenarios; not an estimate of real-corpus prevalence'}) as stage:
        write(stage/'columns.json', columns)
        write(stage/'queries.json', queries)
        write(stage/'gold.json', gold)
    return {'queries': len(queries), 'columns': len(columns), 'gold_pairs': sum(map(len, gold.values()))}


def exhaustive_metrics(labels, relevant_total, k):
    result = query_metrics(['relevant' if x else 'not_relevant' for x in labels[:10]], k)
    dcg = sum(2 * bool(x) / math.log2(i+2) for i, x in enumerate(labels[:k]))
    ideal = sum(2 / math.log2(i+2) for i in range(min(k, relevant_total)))
    result['ndcg'] = dcg / ideal if ideal else 0.0
    result['recall_synthetic_only'] = sum(labels[:k])/relevant_total if relevant_total else None
    return result


def summarize(rows):
    return {objective: {str(k): {metric: sum(r[objective][str(k)][metric] for r in rows)/len(rows)
                                for metric in ('precision', 'success', 'mrr', 'ndcg', 'recall_synthetic_only')}
                        for k in (1, 5, 10)} for objective in ('operational', 'semantic')}


def run(gold_root, output):
    checked_bundle(gold_root)
    gold_root = Path(gold_root)
    columns, queries, gold = (load(gold_root/name) for name in ('columns.json', 'queries.json', 'gold.json'))
    backend, rows = PostingBackend(columns), []
    for q in queries:
        excluded = [c['column_id'] for c in columns if c['table_id'] == q['table_id']]
        result = search(backend, q['values'], 10, excluded_ids=excluded)
        oracle = brute_force(columns, q['values'], 10, excluded_ids=excluded)
        # Python's compensated sum and the engine's incremental addition can swap
        # mathematically tied IDF totals. Check exact overlap and tolerant scores;
        # retain actual engine IDs and expose order disagreement, never rewrite it.
        for observed, expected in zip(result.hits, oracle, strict=True):
            if observed.overlap != expected.overlap or not math.isclose(
                    observed.information, expected.information, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError('Posting ranking scores disagree with independent intersections')
        if result.metrics.candidate_count < 20 or len(result.hits) != 10:
            raise ValueError('Each main-benchmark query needs >=20 external positive-overlap candidates and ten hits')
        row = {'query_id': q['query_id'], 'case': q['case'], 'candidate_count': result.metrics.candidate_count,
               'ranking': [asdict(h) for h in result.hits], 'oracle_scores_verified': True,
               'oracle_exact_id_order': [h.column_id for h in result.hits] == [h.column_id for h in oracle]}
        for objective in ('operational', 'semantic'):
            relevant = sum(v[objective] for v in gold[q['query_id']].values())
            if relevant < 10:
                raise ValueError('Insufficient authored positives for depth-ten evaluation')
            row[objective + '_relevant_total'] = relevant
            row[objective] = {str(k): exhaustive_metrics(
                [gold[q['query_id']][h.column_id][objective] for h in result.hits], relevant, k) for k in (1, 5, 10)}
        rows.append(row)
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['case']].append(row)
    summary = {'queries': len(rows), 'columns': len(columns), 'k': [1, 5, 10], 'ranking': result.ranking,
               'candidate_count_min': min(r['candidate_count'] for r in rows),
               'oracle_float_tie_order_disagreements': sum(not r['oracle_exact_id_order'] for r in rows),
               'oracle_score_tolerance': {'relative': 1e-12, 'absolute': 1e-12},
               'macro': summarize(rows), 'by_case': {case: summarize(items) for case, items in grouped.items()},
               'ndcg_ideal': 'all exhaustively authored external pairs, fixed across methods',
               'limits': 'Authored scenario mix; no inference about real-corpus accuracy. Recall exists only in this finite synthetic universe.'}
    with bundle(output, {'kind': 'rich-synthetic-report', 'gold_manifest_sha256': sha(gold_root/'manifest.json'),
                         'gold_sha256_before_search': sha(gold_root/'gold.json')}, inputs=[gold_root]) as stage:
        write(stage/'metrics.json', summary)
        write(stage/'per-query.json', rows)
        lines = ['# Benchmark sintetico controllato', '',
                 f'{len(queries)} query, {len(columns)} colonne, sei scenari con quattro repliche.',
                 'Gold esaustiva congelata prima della ricerca; 16 positivi diretti e 8 alias per query.',
                 'Gli alias hanno una conversione biunivoca dichiarata. Le collisioni appartengono a namespace incompatibili.',
                 'Ogni query ha almeno 20 candidati esterni con overlap positivo; nessun top-10 incompleto.', '',
                 '| Scenario | P@10 operativo | P@10 semantico | nDCG@10 operativo |', '|---|---:|---:|---:|']
        for case, metrics in summary['by_case'].items():
            lines.append(f"| {case} | {metrics['operational']['10']['precision']:.3f} | {metrics['semantic']['10']['precision']:.3f} | {metrics['operational']['10']['ndcg']:.3f} |")
        lines += ['', 'P@10 uguali tra obiettivi sono possibili: gli alias senza overlap non sono recuperabili dal motore esatto.',
                  'La recall sintetica espone questo limite senza inventare una recall del corpus reale.',
                  'I quattro casi avversi storici restano in experiments.ai_v2_synthetic come diagnostica separata.']
        (stage/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('freeze', 'run'))
    p.add_argument('--gold', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.action == 'run' and a.gold is None:
        p.error('--gold required for run')
    result = freeze(a.output) if a.action == 'freeze' else run(a.gold, a.output)
    print({k: v for k, v in result.items() if k not in ('by_case', 'macro')})


if __name__ == '__main__':
    main()
