"""Bounded, read-only V2 performance diagnosis; no raw scan or index changes."""
from __future__ import annotations

import argparse
import cProfile
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import pstats
import subprocess
import time

IMPORT_START = time.perf_counter()
import duckdb
import yaml
from src.data.pipeline import resource_snapshot, sha256_file
from src.query.query_builder import QueryColumn
from src.tables.table_catalog import TableCatalog, preview_rows
from src.query.frequencies import ParquetFrequencies
from src.query.service import execute
IMPORT_SECONDS = time.perf_counter() - IMPORT_START

ROOT = Path(__file__).resolve().parents[2]


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode()).hexdigest()


def result_digest(result) -> str:
    """Include every positive column match, not only the top ten winners."""
    checksum = hashlib.sha256()
    for match in sorted(result.column_matches, key=lambda m: (m.query_index, m.column_id)):
        checksum.update(json.dumps(asdict(match), sort_keys=True).encode())
    return digest({'tables': [asdict(t) for t in result.tables], 'all_matches': checksum.hexdigest()})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--authorize-costly', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--compare', type=Path)
    parser.add_argument('--repetitions', type=int, default=3)
    parser.add_argument('--budget-seconds', type=int, default=1200)
    args = parser.parse_args()
    if not args.authorize_costly:
        parser.error('Read-only full measurements require explicit authorization')
    if not 1 <= args.repetitions <= 3 or not 1 <= args.budget_seconds <= 3600:
        parser.error('At most 3 repetitions and 3600 seconds')
    if args.output.exists():
        raise FileExistsError('Keep previous reports; choose another output directory')
    args.output.mkdir(parents=True)
    started = time.monotonic()
    deadline = started + args.budget_seconds
    previous = json.loads(args.compare.read_text(encoding='utf-8')) if args.compare else None
    expected = {(r['case'], r['repetition']): r['digest'] for r in previous['samples']} if previous else {}
    samples, errors, profiles = [], [], []
    report = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
              'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'source_hashes': {str(p.relative_to(ROOT)): sha256_file(p) for p in
                  [*sorted((ROOT / 'src').rglob('*.py')), Path(__file__).resolve()]},
              'configuration_hashes': {str(p.relative_to(ROOT)): sha256_file(p) for p in
                  [ROOT / 'config/settings.yaml', ROOT / 'config/v2.yaml']},
              'resources_before': resource_snapshot(), 'import_seconds': IMPORT_SECONDS,
              'versions': {'duckdb': duckdb.__version__}, 'samples': samples, 'errors': errors,
              'profiles': profiles, 'repetitions': args.repetitions,
              'limits': 'First read and same-process repeats; OS/cache/concurrent load uncontrolled. '
                        'Python timings exclude browser rendering. Digests/profiling excluded from timed calls. '
                        'Pilot only, no M5 campaign; no raw reads, builds or writes to indexes.',
              'budget_seconds': args.budget_seconds}

    def save():
        (args.output / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')

    def measure(case, repetition, action, signature, metrics=None):
        if time.monotonic() >= deadline:
            raise TimeoutError('Measurement budget reached')
        before = resource_snapshot()
        begin = time.perf_counter()
        value = action()
        elapsed = (time.perf_counter() - begin) * 1000
        after = resource_snapshot()
        fingerprint = signature(value)
        row = {'case': case, 'repetition': repetition, 'wall_ms': elapsed, 'digest': fingerprint,
               'resources_before': before, 'resources_after': after}
        if metrics:
            row['metrics'] = metrics(value)
        if (case, repetition) in expected:
            row['equivalent'] = fingerprint == expected[case, repetition]
            if not row['equivalent']:
                errors.append({'case': case, 'error': 'Baseline result mismatch'})
        samples.append(row)
        print(f'{case} #{repetition}: {elapsed:.2f} ms', flush=True)
        save()
        return value

    def profile(case, action):
        profiler = cProfile.Profile()
        profiler.runcall(action)
        stats = pstats.Stats(profiler)
        top = sorted(stats.stats.items(), key=lambda item: item[1][3], reverse=True)[:20]
        profiles.append({'case': case, 'note': 'Instrumented separate call; timings not comparable to samples',
                         'functions': [{'file': str(k[0]), 'line': k[1], 'function': k[2],
                                        'calls': v[1], 'self_seconds': v[2], 'cumulative_seconds': v[3]}
                                       for k, v in top]})
        save()

    config = yaml.safe_load((ROOT / 'config/v2.yaml').read_text(encoding='utf-8'))
    settings = yaml.safe_load((ROOT / 'config/settings.yaml').read_text(encoding='utf-8'))
    report['search_settings'] = settings['elasticsearch']
    try:
        catalog = measure('catalog_open_hashes', 1,
            lambda: TableCatalog(ROOT / config['output_root'] / 'full'),
            lambda c: digest(c.manifest['artifact_sha256']))
        for case, text, offset in [('catalog_empty', '', 0), ('catalog_rare', 'Romain Maes', 0),
                                   ('catalog_common', 'City', 0), ('catalog_page2', '', 25)]:
            for repetition in range(1, args.repetitions + 1):
                measure(case, repetition, lambda t=text, o=offset: catalog.search_tables(t, offset=o, limit=10),
                        lambda p: digest(asdict(p)))
        # Scalar-only selection; never sort or load all nested column metadata.
        with duckdb.connect(config={'memory_limit': '128MB', 'threads': '1'}) as con:
            rows = con.execute('SELECT table_id, row_count, column_count FROM read_parquet(?) '
                'ORDER BY row_count * column_count, table_id',
                [str(catalog.output / 'catalog.parquet')]).fetchall()
        choices = [rows[0], rows[len(rows)//2], rows[-1]]
        report['lookup_tables'] = choices
        del rows
        for label, (table_id, _, _) in zip(('small', 'median', 'wide'), choices):
            for repetition in range(1, args.repetitions + 1):
                table = measure(f'lookup_{label}', repetition, lambda i=table_id: catalog.get_table(i), digest)
                summaries = [{'column_index': c['column_index'], 'distinct_count': len(c['cells'])}
                             for c in table['columns']]
                measure(f'viewport_{label}', repetition, lambda: preview_rows(table, summaries), digest)
        profile('catalog_common', lambda: catalog.search_tables('City', limit=10))
        profile('lookup_median', lambda: catalog.get_table(choices[1][0]))
        for repetition in range(1, args.repetitions + 1):
            provider = measure('frequency_open_hash', repetition,
                lambda: ParquetFrequencies(ROOT / config['search']['full_values'],
                    ROOT / config['search']['full_statistics'],
                    catalog.manifest['compatibility']['m2_manifest_sha256']),
                lambda p: digest(p.documents))
            measure('frequency_lookup', repetition, lambda: provider.lookup(('Turnout', 'Majority', 'Romain Maes')),
                    lambda f: digest(asdict(f)))
        cases = [('candidate_absent', (QueryColumn('manual:0', ('__v2_perf_absent_20261209__',)),), 'Standard'),
                 ('candidate_rare', (QueryColumn('manual:0', ('Romain Maes',)),), 'Standard'),
                 ('candidate_common', (QueryColumn('manual:0', ('Majority', 'Turnout')),), 'Standard'),
                 ('candidate_informative', (QueryColumn('manual:0', ('Majority', 'Turnout')),), 'Informative'),
                 ('candidate_multi_shared', (QueryColumn('manual:0', ('Majority', 'Turnout')),
                                             QueryColumn('manual:1', ('Romain Maes', 'Turnout'))), 'Standard')]
        report['queries'] = [{'case': case, 'columns': [asdict(q) for q in queries], 'mode': mode}
                             for case, queries, mode in cases]
        # Bound the posting workload before issuing any candidate search.
        terms = tuple(sorted({v for _, queries, _ in cases for q in queries for v in q.values}))
        frequencies = provider.lookup(terms)
        report['query_df'] = asdict(frequencies)
        if any(sum(frequencies.values[v] for q in queries for v in q.values) > 1_000_000
               for _, queries, _ in cases):
            raise ValueError('Workload exceeds one million logical postings per search')
        for case, queries, mode in cases:
            for repetition in range(1, args.repetitions + 1):
                measure(case, repetition, lambda q=queries, m=mode: execute(catalog, q, 'full', config,
                    settings, root=ROOT, mode=m, k=10), result_digest, lambda r: asdict(r.metrics))
        profile('candidate_common', lambda: execute(catalog, cases[2][1], 'full', config, settings, root=ROOT))
        report['status'] = 'ok' if not errors else 'mismatch'
    except Exception as exc:
        report['status'] = 'incomplete'
        errors.append({'type': type(exc).__name__, 'message': str(exc)})
        print(f'INCOMPLETE: {type(exc).__name__}: {exc}', flush=True)
    finally:
        report['elapsed_seconds'] = time.monotonic() - started
        report['resources_after'] = resource_snapshot()
        save()
    if report['status'] != 'ok':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
