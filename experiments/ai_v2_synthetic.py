"""Small exhaustive semantic gold set, frozen before the unchanged lexical search."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from pathlib import Path

from experiments.ai_common import bundle, checked_bundle, fingerprint, load, sha, write
from experiments.ai_v2_metrics import query_metrics
from src.data.preprocessing import normalize_values
from src.search.mergelist import search
from src.search.brute_force import search as brute_force


def definitions():
    # Explicit domains are authored facts of this artificial world, not inferred labels.
    specifications = [
        ('q-people', 'Person ID', 'person-id', ['01', '02', '03', '01', None]),
        ('q-cities', 'City name', 'city', ['Rome', 'Paris', 'Lima']),
        ('q-temperature', 'Air temperature °C', 'air-temperature', ['20', '21', '22']),
        ('q-workflow', 'Workflow state', 'workflow-state', ['ACTIVE', 'CLOSED', 'HOLD']),
        ('c01', 'Product local ID', 'product-id', ['01', '02', '03']),
        ('c02', 'Person reference prefixed U', 'person-id', ['U01', 'U02', 'U03']),
        ('c03', 'Customer person ID', 'person-id', ['01', '02', '03']),
        ('c04', 'Brand name', 'brand', ['Rome', 'Paris', 'Lima']),
        ('c05', 'City code', 'city', ['ROM', 'PAR', 'LIM']),
        ('c06', 'Municipality name', 'city', ['Rome', 'Paris', 'Lima']),
        ('c07', 'Air temperature K', 'air-temperature', ['293.15', '294.15', '295.15']),
        ('c08', 'Person age years', 'age', ['20', '21', '22']),
        ('c09', 'Air temperature Celsius', 'air-temperature', ['20', '21', '22']),
        ('c10', 'Unrelated opaque local tokens', 'opaque-token', ['01', '20', 'Rome']),
        ('c11', 'Empty observation', 'empty', [None, '', '  ']),
        ('c12', 'Bank account state', 'bank-account-state', ['ACTIVE', 'CLOSED', 'HOLD']),
    ]
    return [{'column_id': cid, 'table_id': 'table-'+cid, 'header': header, 'domain': domain,
             'source': 'synthetic-authored-world', 'raw_values': values,
             'values': sorted(normalize_values(values))} for cid, header, domain, values in specifications]


# Independent manual expectations: lexical order is intentionally bad semantically.
EXPECTED = {'q-people': [('c01', 3), ('c03', 3), ('c10', 1)],
            'q-cities': [('c04', 3), ('c06', 3), ('c10', 1)],
            'q-temperature': [('c08', 3), ('c09', 3), ('c10', 1)],
            'q-workflow': [('c12', 3)]}
POSITIVES = {'q-people': {'c02', 'c03'}, 'q-cities': {'c05', 'c06'},
             'q-temperature': {'c07', 'c09'}, 'q-workflow': set()}


class PostingBackend:
    def __init__(self, columns):
        self.columns = columns

    @contextmanager
    def snapshot(self, metrics):
        yield self

    def posting_pages(self, value):
        ids = sorted(c['column_id'] for c in self.columns if value in c['values'])
        for i in range(0, len(ids), 2):
            yield ids[i:i+2]

    def metadata(self, ids):
        return {c['column_id']: c for c in self.columns if c['column_id'] in ids}

    def frequencies(self, terms):
        from src.search.frequencies import Frequencies
        return Frequencies(sum(bool(c['values']) for c in self.columns),
                           {v: sum(v in c['values'] for c in self.columns) for v in terms})


def freeze(output):
    columns = definitions()
    gold = []
    for q in columns[:4]:
        for c in columns:
            if c['column_id'] == q['column_id']:
                continue
            yes = c['column_id'] in POSITIVES[q['column_id']]
            gold.append({'query_id': q['column_id'], 'candidate_id': c['column_id'],
                         'label': 'relevant' if yes else 'not_relevant',
                         'reason': (f"Authored compatible domain {q['domain']}; conversion may be required."
                                    if yes else f"Authored distinct roles/domains: {q['domain']} vs {c['domain']}.")})
    with bundle(output, {'kind': 'synthetic-semantic-gold', 'scope': 'fixture',
                         'columns': 16, 'queries': 4, 'external_pairs': 60,
                         'gold_author': 'assistant; authored artificial-world specification',
                         'annotation_order': 'gold published before lexical execution'}) as stage:
        write(stage/'tables.json', columns)
        write(stage/'gold.json', gold)
        write(stage/'expected-ranking.json', EXPECTED)
        write(stage/'expected-metrics.json', {'p1_macro': 0, 'p5_macro': .15, 'p10_macro': .075,
                                             'success10_macro': .75, 'mrr10_macro': .375,
                                             'recall10_macro_defined': .5, 'recall10_defined_queries': 3})
    return {'gold_pairs': len(gold), 'gold_sha256': sha(Path(output)/'gold.json')}


def run(gold_root, output):
    checked_bundle(gold_root)
    columns = load(Path(gold_root)/'tables.json')
    gold = {(g['query_id'], g['candidate_id']): g['label'] for g in load(Path(gold_root)/'gold.json')}
    expected = load(Path(gold_root)/'expected-ranking.json')
    expected_metrics = load(Path(gold_root)/'expected-metrics.json')
    backend = PostingBackend(columns)
    results = []
    for q in columns[:4]:
        hits = search(backend, q['raw_values'], 10, excluded_ids=[q['column_id']]).hits
        observed = [[h.column_id, h.overlap] for h in hits]
        oracle = brute_force(columns, q['raw_values'], 10, excluded_ids=[q['column_id']])
        if observed != expected[q['column_id']] or observed != [[h.column_id, h.overlap] for h in oracle]:
            raise ValueError('Synthetic exact ranking differs from manual expectations or Brute Force')
        labels = [gold[q['column_id'], h.column_id] for h in hits]
        denominator = sum(label == 'relevant' for (qid, _), label in gold.items() if qid == q['column_id'])
        metrics = {str(k): query_metrics(labels, k) for k in (1, 5, 10)}
        recalls = {str(k): labels[:k].count('relevant')/denominator if denominator else None for k in (1, 5, 10)}
        results.append({'query_id': q['column_id'], 'ranking': observed, 'labels': labels,
                        'metrics': metrics, 'relevant_total_all_15_external_columns': denominator,
                        'recall_synthetic_only': recalls, 'exact_overlap_and_order_verified': True})
    def mean(k, name):
        return sum(r['metrics'][str(k)][name] for r in results)/4
    recalls = [r['recall_synthetic_only']['10'] for r in results if r['recall_synthetic_only']['10'] is not None]
    actual = {'p1_macro': mean(1, 'precision'), 'p5_macro': mean(5, 'precision'),
              'p10_macro': mean(10, 'precision'), 'success10_macro': mean(10, 'success'),
              'mrr10_macro': mean(10, 'mrr'), 'recall10_macro_defined': sum(recalls)/len(recalls),
              'recall10_defined_queries': len(recalls)}
    if any(abs(actual[k]-v) > 1e-12 for k, v in expected_metrics.items()):
        raise ValueError('Synthetic metrics differ from independent authored numeric expectations')
    with bundle(output, {'kind': 'synthetic-semantic-report', 'scope': 'fixture',
                         'gold_manifest_sha256': sha(Path(gold_root)/'manifest.json'),
                         'gold_sha256_before_search': sha(Path(gold_root)/'gold.json')}, inputs=[gold_root]) as stage:
        write(stage/'metrics.json', {'per_query': results, 'macro': actual, 'manual_expected': expected_metrics,
                                    'note': 'Recall is exhaustive here only. Empty result slots count zero; zero-positive recall is N/A.'})
        (stage/'report.md').write_text(
            '# Mini test sintetico\n\n16 tabelle, quattro query, 60 coppie annotate prima della ricerca.\n\n'
            '| Misura macro | Valore |\n|---|---:|\n' +
            '\n'.join(f'| {k} | {v:.6g} |' for k, v in actual.items()) +
            '\n\nOverlap e ordine coincidono con attesi manuali e Brute Force. Tutti i primi risultati sono '
            'semanticamente non rilevanti: il primo rilevante compare secondo in tre query. '
            'Tre candidati rilevanti hanno overlap zero e non vengono recuperati. '
            'La quarta query non ha rilevanti: recall N/A. La recall usa tutte le 15 colonne esterne, '
            'non soltanto i risultati restituiti. La soglia corpus >=20 non è applicata alla fixture.\n', encoding='utf-8')
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('freeze', 'run'))
    parser.add_argument('--gold', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'run' and args.gold is None:
        parser.error('--gold required for run')
    print(freeze(args.output) if args.action == 'freeze' else run(args.gold, args.output))


if __name__ == '__main__':
    main()
