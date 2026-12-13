"""Bound complete-corpus frames; apply optional source eligibility before table choice."""
from pathlib import Path
from tempfile import TemporaryDirectory

from src.data.pipeline import connect_analytics


def build_pool(source, work, limit=600, seed=42, partitions=32, policy=None):
    # Lazy import: the existing analysis helper also imports Snapshot adapters.
    from analysis.statistics.full_snapshot import partitioned_costs
    from analysis.statistics.deep_analysis import rows_parameters

    source,work=Path(source).resolve(),Path(work).resolve()
    work.mkdir(parents=True,exist_ok=True)
    with connect_analytics(work/'spill','512MB',2) as db:
        db.read_parquet(str(source/'columns.parquet')).create_view('c')
        db.read_parquet(str(source/'frequencies.parquet')).create_view('f')
        if policy is not None:
            from experiments.ai_source_policy import NUMBER
            # non_null_count is the complete valid non-header cell count, including duplicates.
            db.execute('''CREATE TEMP TABLE eligible_sources AS SELECT column_id,
                non_null_count valid_record_count,
                list_count(list_filter(values, v -> regexp_full_match(v, $number)))::DOUBLE /
                nullif(list_count(values),0) numeric_distinct_fraction FROM c
                WHERE non_null_count >= $minimum AND list_count(values)>0 AND
                list_count(list_filter(values, v -> regexp_full_match(v, $number)))::DOUBLE /
                list_count(values) < $numeric_limit''', {'minimum':policy['minimum_valid_records'],
                    'number':NUMBER,'numeric_limit':policy['numeric_fraction_exclusive_limit']})
        partitioned_costs(db,work,partitions)
        if policy is not None:
            db.execute('CREATE OR REPLACE TEMP VIEW all_costs AS SELECT * FROM costs')
            db.execute('CREATE OR REPLACE TEMP VIEW selected_costs AS SELECT a.* FROM all_costs a '
                       'JOIN eligible_sources e USING(column_id)')
        cost_view = 'selected_costs' if policy is not None else 'costs'
        db.execute(f'''COPY (SELECT *,hash(table_id)%{partitions} bucket FROM {cost_view})
            TO ? (FORMAT PARQUET,PARTITION_BY(bucket),COMPRESSION ZSTD,ROW_GROUP_SIZE 8192)''',
            [str(work/'tables')])
        winners=work/'winners';winners.mkdir()
        for bucket in range(partitions):
            files=list((work/'tables'/f'bucket={bucket}').glob('*.parquet'))
            if not files:
                continue
            db.read_parquet([str(p) for p in files]).create_view('table_costs',replace=True)
            db.execute('''COPY (SELECT column_id,table_id,distinct_count,expected_postings
                FROM table_costs QUALIFY row_number() OVER(PARTITION BY table_id
                ORDER BY sha256($seed || ':' || column_id),column_id)=1)
                TO $target (FORMAT PARQUET,COMPRESSION ZSTD)''',
                {'seed':str(seed),'target':str(winners/f'{bucket}.parquet')})
        if not list(winners.glob('*.parquet')):
            return []
        db.read_parquet(str(winners/'*.parquet')).create_view('one_per_table')
        db.read_parquet(str(source/'catalog.parquet')).create_view('catalog')
        extra = ',e.valid_record_count,e.numeric_distinct_fraction' if policy is not None else ''
        eligible_join = 'JOIN eligible_sources e USING(column_id)' if policy is not None else ''
        result=rows_parameters(db,f'''WITH bands AS (
            SELECT *,CASE WHEN distinct_count<=5 THEN '1-5' WHEN distinct_count<=20
            THEN '6-20' ELSE '21+' END cardinality_band,
            CASE WHEN expected_postings<=100 THEN '1-100' WHEN expected_postings<=10000
            THEN '101-10000' ELSE '10001+' END cost_band FROM one_per_table
        ), ranked AS (
            SELECT *,row_number() OVER(PARTITION BY cardinality_band,cost_band
            ORDER BY sha256(? || ':' || column_id),column_id) turn FROM bands
        ), frame AS MATERIALIZED (
            SELECT * FROM ranked ORDER BY turn,cardinality_band,cost_band,column_id LIMIT ?
        ) SELECT r.*,t.source,t.reference_context {extra} FROM frame r JOIN catalog t USING(table_id)
          {eligible_join}
          ORDER BY turn,cardinality_band,cost_band,column_id''',[str(seed),limit])
    return result


def source_pool(source,limit,seed,policy=None):
    root=Path(__file__).resolve().parents[1]/'results/benchmarks/raw/ai-chat'
    root.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='source-frame-',dir=root) as directory:
        work=Path(directory).resolve()
        if root.resolve() not in work.parents:
            raise ValueError('Unsafe source-frame temporary path')
        return build_pool(source,work,limit,seed,policy=policy)
