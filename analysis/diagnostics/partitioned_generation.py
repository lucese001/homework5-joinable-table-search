"""Recover a completed raw projection with an exact bounded cell audit.

Uses the existing compactor without changing production code. Publishes a new
generation only after complete per-table partitions pass the original equality.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import shutil
import subprocess
import time

import duckdb
import pyarrow.parquet as pq

from src.data.column_extractor import ID_VERSION
from src.data.pipeline import code_fingerprint, connect_analytics, resource_snapshot, sha256_file
from src.data.preprocessing import NORMALIZATION_VERSION, normalize_value
from src.lexical.generation import FILES, Options, VERSION, compact, generation_path, write_json


def verify_raw_registry(raw, registry, expected):
    """Verify every original byte/line/offset, without reparsing/projecting JSON."""
    before = raw.stat()
    digest, number, offset = hashlib.sha256(), 0, 0
    with raw.open('rb') as stream, pq.ParquetFile(registry) as source:
        for batch in source.iter_batches(batch_size=8192, columns=['line_number','byte_offset','source_line_sha256']):
            for record in batch.to_pylist():
                line = stream.readline(64 * 1024**2 + 1)
                number += 1
                if (not line or len(line) > 64 * 1024**2 or record['line_number'] != number
                        or record['byte_offset'] != offset
                        or record['source_line_sha256'] != hashlib.sha256(line).hexdigest()):
                    raise ValueError(f'Staged registry differs from raw at line {number}')
                digest.update(line)
                offset += len(line)
                if number % 100000 == 0:
                    print(f'Raw provenance: {number:,} lines verified', flush=True)
        if stream.read(1):
            raise ValueError('Raw contains lines absent from the staged registry')
    after = raw.stat()
    if ((before.st_size,before.st_mtime_ns) != (after.st_size,after.st_mtime_ns)
            or offset != before.st_size or digest.hexdigest() != expected):
        raise ValueError('Raw changed or has unexpected SHA-256')
    return {'lines':number,'bytes':offset,'sha256':digest.hexdigest(),'all_line_digests_checked':True}


def partitioned_audit(output, work, *, partitions=32, memory_limit='512MB', threads=2):
    if type(partitions) is not int or partitions < 1:
        raise ValueError('Positive partition count required')
    output, work = Path(output).resolve(), Path(work).resolve()
    if output == work or output in work.parents or work in output.parents:
        raise ValueError('Audit scratch must be separate from the generation')
    work.mkdir(parents=True,exist_ok=False)
    started = time.perf_counter()
    with connect_analytics(work/'spill',memory_limit,threads) as db:
        db.read_parquet(str(output/'cells.parquet')).create_view('cells')
        db.read_parquet(str(output/'columns.parquet')).create_view('cols')
        expected_cells = db.execute('SELECT count(*) FROM cells WHERE NOT is_header').fetchone()[0]
        expected_columns = db.execute('SELECT count(*) FROM cols').fetchone()[0]
        # Whole table IDs choose the bucket; hash collisions only combine tables.
        print('Audit: partitioning observed data cells',flush=True)
        db.execute(f'''COPY (SELECT table_id,column_index,text,
            (hash(table_id)%{partitions})::INTEGER audit_bucket FROM cells WHERE NOT is_header)
            TO ? (FORMAT PARQUET,PARTITION_BY(audit_bucket),COMPRESSION ZSTD,ROW_GROUP_SIZE 8192)''',
                   [str(work/'cells')])
        print('Audit: partitioning complete column sets',flush=True)
        db.execute(f'''COPY (SELECT table_id,column_index,column_id,values,
            (hash(table_id)%{partitions})::INTEGER audit_bucket FROM cols)
            TO ? (FORMAT PARQUET,PARTITION_BY(audit_bucket),COMPRESSION ZSTD,ROW_GROUP_SIZE 8192)''',
                   [str(work/'columns')])
    observed_cells = sum(pq.ParquetFile(p).metadata.num_rows for p in (work/'cells').rglob('*.parquet'))
    observed_columns = sum(pq.ParquetFile(p).metadata.num_rows for p in (work/'columns').rglob('*.parquet'))
    if (observed_cells,observed_columns) != (expected_cells,expected_columns):
        raise ValueError('Partition copies lost cells/columns')
    outcomes = []
    for bucket in range(partitions):
        with connect_analytics(work/'spill',memory_limit,threads) as db:
            files = sorted((work/'cells'/f'audit_bucket={bucket}').glob('*.parquet'))
            if files:
                db.read_parquet([str(p) for p in files]).create_view('part_cells')
            else:
                db.execute('CREATE VIEW part_cells AS SELECT NULL::VARCHAR AS table_id,NULL::BIGINT AS column_index,NULL::VARCHAR AS text WHERE FALSE')
            files = sorted((work/'columns'/f'audit_bucket={bucket}').glob('*.parquet'))
            if files:
                db.read_parquet([str(p) for p in files]).create_view('part_cols')
            else:
                db.execute('CREATE VIEW part_cols AS SELECT NULL::VARCHAR AS table_id,NULL::BIGINT AS column_index,NULL::VARCHAR AS column_id,[]::VARCHAR[] AS "values" WHERE FALSE')
            db.create_function('normalize_cell',normalize_value,['VARCHAR'],'VARCHAR',null_handling='special')
            failures = db.execute('''WITH normalized AS MATERIALIZED (
                SELECT table_id,column_index,normalize_cell(text) AS value FROM part_cells
            ), observed AS (
                SELECT table_id,column_index,list_sort(list_distinct(list(value))) AS "values"
                FROM normalized WHERE value IS NOT NULL GROUP BY table_id,column_index
            ) SELECT count(*) FROM part_cols c FULL JOIN observed o USING(table_id,column_index)
              WHERE c.column_id IS NULL OR c.values<>coalesce(o.values,[]::VARCHAR[])''').fetchone()[0]
            if failures:
                raise ValueError(f'Cell/column audit failed in bucket {bucket}: {failures}')
            outcomes.append({'bucket':bucket,'failures':failures})
            print(f'Audit: {bucket+1}/{partitions} complete table partitions passed',flush=True)
    report={'method':'complete-table-hash-partitions-v1','partitions':partitions,
            'duckdb':duckdb.__version__,'memory_limit':memory_limit,'threads':threads,
            'observed_data_cells':observed_cells,'physical_columns':observed_columns,
            'failures':0,'buckets':outcomes,'seconds':time.perf_counter()-started,
            'note':'Exact original equality on every column; no sampling or posting truncation'}
    write_json(work/'audit.json',report)
    return report


def recover(raw, failed, root, name, expected, *, options=Options(), partitions=32, reserve_bytes=8*1024**3, scope='full'):
    if scope not in {'fixture','full'}:
        raise ValueError('Recovery requires full raw line provenance or an explicit fixture')
    raw,failed,root=Path(raw).resolve(),Path(failed).resolve(),Path(root).resolve()
    output=generation_path(root,name)
    if (output.exists() or output == failed or failed in output.parents or output in failed.parents
            or (failed/'manifest.json').exists()):
        raise ValueError('Use a new sibling generation; never replace a published or failed run')
    if shutil.disk_usage(root).free < reserve_bytes:
        raise OSError('Insufficient free disk reserve')
    staging=failed/'_staging'
    sources=[staging/f'{n}.parquet' for n in ('registry','catalog','columns','cells')]
    stamps={p:(p.stat().st_size,p.stat().st_mtime_ns) for p in sources}
    before=resource_snapshot();started=time.perf_counter()
    provenance=verify_raw_registry(raw,staging/'registry.parquet',expected)
    source_hashes={p.name:sha256_file(p) for p in sources}
    output.mkdir()
    print('Recovery: existing compactor, global audit replaced by complete partitions',flush=True)
    totals=compact(staging,output,options,False,lambda detail:print(f'Compaction: {detail}',flush=True))
    if totals['input_lines'] != provenance['lines']:
        raise ValueError('Raw and recovered registry counts differ')
    work=root/'_analysis-audit'/name
    audit=partitioned_audit(output,work,partitions=partitions,
                            memory_limit=options.memory_limit,threads=options.threads)
    if any((p.stat().st_size,p.stat().st_mtime_ns)!=stamp for p,stamp in stamps.items()):
        raise ValueError('Original staging changed during recovery')
    manifest={'version':VERSION,'normalization':NORMALIZATION_VERSION,'id_version':ID_VERSION,
              'created_at_utc':datetime.now(timezone.utc).isoformat(),
              'git_revision':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
              'generation':name,'raw_sha256':expected,'raw_bytes':provenance['bytes'],
              'input':{'scope':scope,'selection':None,'options':asdict(options),'audit_requested':True,
                       'audit_strategy':audit['method'],'code':code_fingerprint() | {
                           'generation':sha256_file(Path(__file__).parents[2]/'src/lexical/generation.py'),
                           'projection':sha256_file(Path(__file__).parents[2]/'src/tables/full_table_schema.py'),
                           'recovery_driver':sha256_file(Path(__file__))}},
              'totals':totals,'resources_before':before,'resources':resource_snapshot(),
              'ingestion_seconds':None,'elapsed_seconds':time.perf_counter()-started,
              'elapsed_scope':'recovery, compaction and exact audit; original raw projection time unavailable',
              'recovery':{'source_failed_generation':str(failed),'source_projection_sha256':source_hashes,
                          'raw_provenance':provenance,'audit':audit},
              'artifacts':{n:{'bytes':(output/n).stat().st_size,'sha256':sha256_file(output/n)} for n in FILES}}
    write_json(output/'manifest.json',manifest)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw',type=Path);parser.add_argument('failed',type=Path)
    parser.add_argument('--root',type=Path,default=Path('data/processed/lexical'))
    parser.add_argument('--generation',required=True);parser.add_argument('--sha256',required=True)
    parser.add_argument('--partitions',type=int,default=32)
    args=parser.parse_args()
    result=recover(args.raw,args.failed,args.root,args.generation,args.sha256,partitions=args.partitions)
    print({'generation':result['generation'],'totals':result['totals']},flush=True)


if __name__=='__main__':
    main()
