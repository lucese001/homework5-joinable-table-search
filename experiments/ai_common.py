"""Read-only snapshot adapters and immutable experiment bundles; no service mutations."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import duckdb

from src.data.preprocessing import normalize_value
from src.data.pipeline import resource_snapshot
from src.lexical.generation import read_manifest
from src.lexical.store import Store

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024**2):
            result.update(chunk)
    return result.hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def load(path):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f'Duplicate JSON key: {key}')
            value[key] = item
        return value
    def reject_constant(value):
        raise ValueError(f'Non-finite JSON number: {value}')
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique,
                      parse_constant=reject_constant)


def environment():
    git = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=False)
    return {'created_at_utc': datetime.now(timezone.utc).isoformat(),
            'python': platform.python_version(), 'platform': platform.platform(),
            'resources': resource_snapshot(),
            'git_revision': git.stdout.strip() if git.returncode == 0 else None,
            'code_sha256': {str(p.relative_to(ROOT)): sha(p) for p in
                            sorted((ROOT / 'experiments').glob('ai_*.py'))}}


def safe_output(output, inputs=()):
    output = Path(output).resolve()
    protected = [ROOT / 'data', ROOT / 'results/figures/overview', *(Path(p).resolve() for p in inputs)]
    if any(output == p or p in output.parents or output in p.parents for p in protected):
        raise ValueError('Choose an output separate from data, overview and inputs')
    if output.exists():
        raise FileExistsError('Preserve previous runs; choose a new output directory')
    return output


@contextmanager
def bundle(output, metadata, *, inputs=()):
    """Publish only completed bundles; an interrupted staging directory stays separate."""
    output = safe_output(output, inputs)
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = output.with_name(f'.{output.name}.{uuid4().hex}')
    stage.mkdir()
    yield stage
    files = {str(p.relative_to(stage)).replace('\\', '/'): sha(p)
             for p in sorted(stage.rglob('*')) if p.is_file()}
    write(stage / 'manifest.json', metadata | {'environment': environment(), 'files': files})
    stage.rename(output)


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def checked_bundle(root):
    root = Path(root).resolve()
    manifest = load(root / 'manifest.json')
    for name, expected in manifest['files'].items():
        path = (root / name).resolve()
        if root not in path.parents or sha(path) != expected:
            raise ValueError(f'Frozen bundle changed or unsafe path: {name}')
    return manifest


def article_key(source, context, table_id):
    """Version 1 grouping: known resource URI, then context, then table ID."""
    url = urlsplit(source or '')
    if url.netloc.lower() in {'dbpedia.org', 'en.wikipedia.org'}:
        prefix = '/resource/' if url.netloc.lower() == 'dbpedia.org' else '/wiki/'
        if url.path.startswith(prefix):
            return 'article:' + unquote(url.path[len(prefix):]).replace('_', ' ').strip().casefold()
    if isinstance(context, str) and context.strip():
        return 'context:' + ' '.join(context.split()).casefold()
    return 'table:' + table_id


class Snapshot:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.manifest = read_manifest(self.path, hashes=True)
        self.identity = sha(self.path / 'manifest.json')
        self.stamps = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in
                       [self.path / 'manifest.json', *(self.path / n for n in self.manifest['artifacts'])]}
        self.store = Store(self.path)

    def guard(self):
        if any((p.stat().st_size, p.stat().st_mtime_ns) != stamp for p, stamp in self.stamps.items()):
            raise ValueError('Snapshot changed during experiment')

    def close(self):
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self.guard()
        finally:
            self.close()

    def excluded(self, table_id):
        return [r['column_id'] for r in self.store.sql(
            'SELECT column_id FROM columns WHERE table_id=? ORDER BY column_id', (table_id,))]

    def evidence(self, column_id, seed=42):
        column = self.store.column(column_id)
        table = self.store.table(column['table_id'])
        cells = self.store.cells(table['table_id'], 0, table['row_count'], [column['column_index']])
        valid = [(c['row_index'], c['text']) for c in cells
                 if not c['is_header'] and normalize_value(c['text']) is not None]
        selected = sorted(valid, key=lambda x: (fingerprint([seed, column_id, x[0]]), x[0]))[:12]
        frequencies = Counter(normalize_value(text) for _, text in valid)
        return {'column_id': column_id, 'table_id': table['table_id'], 'header': column['header'],
                'source': table['source'], 'context': table['reference_context'],
                'row_count': table['row_count'], 'valid_data_cells': len(valid),
                'distinct_count': len(frequencies),
                'examples': [{'row_index': row, 'text': text[:512], 'original_characters': len(text),
                              'truncated': len(text) > 512} for row, text in selected],
                'example_selection': 'SHA256(seed,column_id,row_index); independent of candidate overlap',
                'observed_forms': dict(Counter('numeric' if re.fullmatch(r'[+-]?\d+(?:[.,]\d+)?', value)
                                              else 'text' for value in frequencies)),
                'observed_forms_population': 'normalized distinct strings',
                'measurement': 'complete column; examples sampled; no inferred semantic type'}

    def source_pool(self, limit=600, seed=42):
        """Bound the screening workload; one source/table, balanced across 9 strata."""
        if type(limit) is not int or limit < 1:
            raise ValueError('Screening limit must be positive')
        with duckdb.connect(config={'memory_limit': '512MB', 'threads': '2'}) as db:
            for name in ('columns', 'catalog', 'frequencies'):
                db.read_parquet(str(self.path / f'{name}.parquet')).create_view(name)
            result = db.execute('''WITH costs AS (
                SELECT c.column_id,c.table_id,c.distinct_count,sum(f.df)::BIGINT expected_postings
                FROM columns c,unnest(c.values) q(value) JOIN frequencies f USING(value) GROUP BY ALL
            ), one_per_table AS (
                SELECT * FROM costs QUALIFY row_number() OVER(PARTITION BY table_id
                ORDER BY sha256(? || ':' || column_id),column_id)=1
            ), bands AS (
                SELECT *, CASE WHEN distinct_count<=5 THEN '1-5' WHEN distinct_count<=20
                THEN '6-20' ELSE '21+' END cardinality_band,
                CASE WHEN expected_postings<=100 THEN '1-100' WHEN expected_postings<=10000
                THEN '101-10000' ELSE '10001+' END cost_band FROM one_per_table
            ), ranked AS (
                SELECT *,row_number() OVER(PARTITION BY cardinality_band,cost_band
                ORDER BY sha256(? || ':' || column_id),column_id) turn FROM bands
            ) SELECT r.*,t.source,t.reference_context FROM ranked r JOIN catalog t USING(table_id)
              ORDER BY turn,cardinality_band,cost_band,column_id LIMIT ?''', [str(seed), str(seed), limit])
            names = [c[0] for c in result.description]
            return [dict(zip(names, row)) for row in result.fetchall()]


def verify_descriptions(snapshot, directory):
    directory = Path(directory)
    meta = load(directory / 'manifest.json')
    path = directory / 'description_inputs.parquet'
    if (meta['snapshot'] != snapshot.identity or meta['source_generation'] != snapshot.manifest['generation']
            or meta['parquet_sha256'] != sha(path)
            or any(meta['source_artifacts'].get(n) != snapshot.manifest['artifacts'][n]['sha256']
                   for n in ('catalog.parquet', 'columns.parquet', 'cells.parquet'))):
        raise ValueError('Sixth Parquet belongs to a different snapshot')
    with duckdb.connect() as db:
        db.read_parquet(str(path)).create_view('descriptions')
        n, distinct = db.execute('SELECT count(*),count(DISTINCT table_id) FROM descriptions').fetchone()
        db.read_parquet(str(snapshot.path / 'catalog.parquet')).create_view('catalog')
        mismatch = db.execute('''SELECT count(*) FROM descriptions FULL JOIN catalog USING(table_id)
            WHERE descriptions.table_id IS NULL OR catalog.table_id IS NULL''').fetchone()[0]
    if n != distinct or n != snapshot.manifest['totals']['accepted_tables'] or mismatch:
        raise ValueError('Sixth Parquet table IDs/counts differ from catalog')
    return meta
