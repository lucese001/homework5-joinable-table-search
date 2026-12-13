"""Uniform random full-source queries on the verified real snapshot."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import random

import pyarrow as pa
import pyarrow.parquet as pq

from experiments.ai_common import Snapshot, article_key, bundle, checked_bundle, fingerprint, load, sha, write
from experiments.incomplete_source import stream_rankings
from experiments.lexical_ablation import GAINS, import_decisions, pooled_metrics
from src.index.identity import client_for
from src.lexical.indexes import load_indexes, verify_role


def sample_columns(path, population, size=10, seed=42):
    """Draw positions without replacement before inspecting their contents."""
    positions = random.Random(seed).sample(range(population), size)
    wanted, selected, nonempty = set(positions), {}, 0
    schema = pq.read_schema(path)
    required = {'table_id': pa.string(), 'column_id': pa.string(), 'values': pa.list_(pa.string())}
    if any(not schema.field(k).type.equals(t) for k, t in required.items()):
        raise ValueError('Incompatible column projection schema')
    with pq.ParquetFile(path) as file:
        for batch in file.iter_batches(batch_size=1024, columns=list(required)):
            for col in batch.to_pylist():
                if not col['values']:
                    continue
                if nonempty in wanted:
                    selected[nonempty] = col
                nonempty += 1
    if nonempty != population or len(selected) != size:
        raise ValueError('Sampling population differs from the verified manifest')
    return [dict(selected[p], sampled_nonempty_position=p) for p in positions], positions


def prepare(snapshot_root, output, url, size=10, seed=42):
    with Snapshot(snapshot_root) as snapshot:
        client = client_for(url)
        identities = load_indexes(snapshot.path, snapshot.manifest)
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        population = snapshot.manifest['totals']['nonempty_columns']
        selected, positions = sample_columns(snapshot.path/'columns.parquet', population, size, seed)
        print(f'Sampled {size} of {population:,} nonempty columns, seed {seed}', flush=True)
        queries, source_evidence = [], {}
        for i, col in enumerate(selected, 1):
            qid = f'random-{i:02d}'
            evidence = snapshot.evidence(col['column_id'])
            source_evidence[qid] = evidence
            queries.append({**col, 'query_id': qid,
                            'article_group': article_key(evidence['source'], evidence['context'], col['table_id'])})
        freq = snapshot.store.query_frequencies(tuple(sorted({v for q in queries for v in q['values']})))
        tops, counts, scan = stream_rankings(snapshot.path/'columns.parquet', queries, freq)
        pairs, evidence_cache = {}, {}
        for q, hits, count in zip(queries, tops, counts, strict=True):
            q.update(hits=hits, candidate_count=count,
                     expected_logical_postings=sum(freq.values[v] for v in q['values']))
            for hit in hits:
                if hit['table_id'] == q['table_id']:
                    raise ValueError('Source-table exclusion failed')
                cid = hit['column_id']
                if cid not in evidence_cache:
                    evidence_cache[cid] = snapshot.evidence(cid)
                evidence = {'source': source_evidence[q['query_id']], 'candidate': evidence_cache[cid]}
                pid = fingerprint([q['query_id'], cid])[:32]
                hit['pair_id'] = pid
                pairs[pid] = {**evidence, 'query_id': q['query_id'],
                              'evidence_hash': fingerprint(evidence), 'inherited_label': None}
        snapshot.guard()
        for role, identity in identities.items():
            verify_role(client, snapshot.manifest, role, identity)
        with bundle(output, {'kind': 'uniform-random-real-query-pool', 'snapshot_sha256': snapshot.identity,
                             'implementation_sha256': sha(Path(__file__)), 'index_identities': identities,
                             'seed': seed, 'sample_size': size, 'population': population,
                             'positions_zero_based': positions,
                             'sampling': 'Python Random(seed).sample of nonempty-column positions in frozen Parquet order, without replacement; no type, cardinality or candidate-count filters; complete source values',
                             'same_table_excluded': True, 'same_page_excluded': False,
                             'ranking': 'overlap descending, shared-distinct sum(log(N/df)) descending, ID ascending',
                             'scan': scan, 'ndcg_ideal': 'within each retrieved top-10 only; not corpus ideal or comparable to other campaign pools'},
                    inputs=[snapshot.path]) as stage:
            write(stage/'queries.json', queries)
            write(stage/'sources.json', source_evidence)
            write(stage/'pairs.json', pairs)
            write(stage/'unjudged-packets.json', {
                pid: {k: p[k] for k in ('source', 'candidate', 'evidence_hash')}
                for pid, p in sorted(pairs.items(), key=lambda item: fingerprint([seed, item[0]]))})
    return {'queries': size, 'population': population, 'pooled_pairs': len(pairs), 'scan': scan}


def score(root, annotations, output):
    root = Path(root)
    manifest = checked_bundle(root)
    queries, pairs, sources = load(root/'queries.json'), load(root/'pairs.json'), load(root/'sources.json')
    decisions = load(annotations)
    if set(decisions) != set(pairs):
        raise ValueError('Exactly one primary judgment per retrieved pair is required')
    labels = {}
    for pid, item in decisions.items():
        if item['evidence_hash'] != pairs[pid]['evidence_hash'] or item['label'] not in GAINS or not item.get('reason'):
            raise ValueError('Invalid or changed judgment evidence')
        labels[pid] = item['label']
    rows = []
    for q in queries:
        ordered = [labels[h['pair_id']] for h in q['hits']]
        row = {k: q[k] for k in ('query_id', 'column_id', 'table_id', 'article_group', 'candidate_count', 'sampled_nonempty_position')}
        row.update(header=sources[q['query_id']]['header'], context=sources[q['query_id']]['context'],
                   distinct_values=len(q['values']), returned=len(ordered), label_counts=dict(Counter(ordered)), metrics={})
        for k in (1, 5, 10):
            row['metrics'][str(k)] = pooled_metrics(ordered, ordered, k)
            row['metrics'][str(k)]['success'] = float('relevant' in ordered[:k])
        rows.append(row)
    macro = {str(k): {metric: sum(r['metrics'][str(k)][metric] for r in rows)/len(rows)
                     for metric in ('precision', 'success', 'mrr', 'ndcg')} for k in (1, 5, 10)}
    result = {'status': 'complete_primary_provisional_audit', 'queries': len(rows),
              'population': manifest['population'], 'seed': manifest['seed'],
              'judged_pairs': len(labels), 'missing_labels': 0, 'labels': dict(Counter(labels.values())),
              'macro': macro, 'short_result_lists': sum(r['returned'] < 10 for r in rows),
              'ndcg_ideal': manifest['ndcg_ideal'],
              'limits': 'Ten uniform nonempty columns, small exploratory sample. Primary same-conversation AI judgments, no independent audit. Conditional semantic compatibility, not executable joins. No corpus recall or query latency.'}
    with bundle(output, {'kind': 'uniform-random-real-query-scores', 'pool_manifest_sha256': sha(root/'manifest.json'),
                         'annotations_sha256': sha(annotations), 'implementation_sha256': sha(Path(__file__))}, inputs=[root]) as stage:
        write(stage/'metrics.json', result)
        write(stage/'per-query.json', rows)
        write(stage/'qrels.json', labels)
        write(stage/'annotations-original.json', decisions)
        text = ['# Dieci colonne query casuali', '',
                f"Campione senza rimpiazzo: {len(rows)} delle {manifest['population']:,} colonne non vuote, seed {manifest['seed']}.",
                'Query complete, nessun filtro semantico, numerico, di cardinalita o di numero candidati. Intera tabella sorgente esclusa.', '',
                '| Query | Colonna | Contesto | Distinti | Candidati | R / N / U | P@10 |',
                '|---|---|---|---:|---:|---|---:|']
        clean = lambda v: str(v or '(senza header)').replace('|', ' / ').replace('\n', ' ')
        for r in rows:
            c = r['label_counts']
            text.append(f"| {r['query_id']} | {clean(r['header'])} | {clean(r['context'])} | {r['distinct_values']} | {r['candidate_count']} | {c.get('relevant',0)} / {c.get('not_relevant',0)} / {c.get('undetermined',0)} | {r['metrics']['10']['precision']:.2%} |")
        text += ['', '## Metriche macro', '', '| k | P@k | Success@k | MRR@k | nDCG@k interno alla top-10 |', '|---:|---:|---:|---:|---:|']
        for k, m in macro.items():
            text.append(f"| {k} | {m['precision']:.4f} | {m['success']:.4f} | {m['mrr']:.4f} | {m['ndcg']:.4f} |")
        text += ['', 'R = rilevante, N = non rilevante, U = non determinabile. U vale zero per precisione/MRR, uno per nDCG (R=2, N=0).',
                 'IDCG riordina soltanto i candidati restituiti: misura ordine locale e non copertura del corpus. Non confrontare direttamente con nDCG di pool diversi.',
                 'Query senza risultati o con top-10 corta restano nel denominatore; IDCG nullo produce nDCG zero.', '', result['limits'], '', '## Candidati e giudizi']
        for q in queries:
            s = sources[q['query_id']]
            text += ['', f"### {q['query_id']}: {clean(s['header'])} — {clean(s['context'])}", '',
                     f"ID: `{q['column_id']}`. Fonte: {s['source']}",
                     'Esempi sorgente: '+ '; '.join(clean(e['text']) for e in s['examples'][:6]), '',
                     '| Rango | Colonna candidata | Contesto | Overlap | Informazione | Giudizio | Motivazione |',
                     '|---:|---|---|---:|---:|---|---|']
            for i, h in enumerate(q['hits'], 1):
                p = pairs[h['pair_id']]; c = p['candidate']; d = decisions[h['pair_id']]
                text.append(f"| {i} | {clean(c['header'])} | {clean(c['context'])} | {h['overlap']} | {h['information']:.4f} | {d['label']} | {clean(d['reason'])} |")
        (stage/'report.md').write_text('\n'.join(text)+'\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    p = commands.add_parser('prepare')
    p.add_argument('--snapshot', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--size', type=int, default=10)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--url', default='http://127.0.0.1:9220')
    p = commands.add_parser('import-decisions')
    p.add_argument('--pool', type=Path, required=True)
    p.add_argument('--decisions', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p = commands.add_parser('score')
    p.add_argument('--pool', type=Path, required=True)
    p.add_argument('--annotations', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'prepare':
        print(prepare(args.snapshot, args.output, args.url, args.size, args.seed))
    elif args.action == 'import-decisions':
        print(import_decisions(args.pool, args.decisions, args.output))
    else:
        print(score(args.pool, args.annotations, args.output))
