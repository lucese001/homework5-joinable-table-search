from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from analysis.statistics.full_snapshot import coordinate_audit, overview_aggregates, partitioned_costs, transport_metrics


def test_current_snapshot_distributions_have_independent_expected_counts():
    with duckdb.connect() as db:
        db.execute("CREATE TABLE t(table_id VARCHAR,row_count BIGINT,column_count BIGINT)")
        db.execute("INSERT INTO t VALUES ('a',3,2),('b',2,1)")
        db.execute('''CREATE TABLE c(table_id VARCHAR,header_count BIGINT,null_count BIGINT,
            non_null_count BIGINT,distinct_count BIGINT)''')
        db.execute("INSERT INTO c VALUES ('a',1,0,2,2),('a',1,2,0,0),('b',0,0,2,1)")
        db.execute("CREATE TABLE f(value VARCHAR,df BIGINT)")
        db.execute("INSERT INTO f VALUES ('x',2),('y',1)")
        db.execute("CREATE TABLE r(issues VARCHAR[])")
        db.execute("INSERT INTO r VALUES (['no_headers']),([])")
        data,issues=overview_aggregates(db,{})
    assert data['distributions']['rows_per_table']['mean']==2.5
    assert data['distributions']['null_fraction']['median']==.25
    assert data['distributions']['uniqueness']['n']==2
    assert data['distributions']['uniqueness']['median']==.75
    assert data['top_values']==[{'value':'x','document_frequency':2},{'value':'y','document_frequency':1}]
    assert issues=={'no_headers':1}
    for metric,bins in data['histograms'].items():
        assert sum(b['count'] for b in bins)==data['distributions'][metric]['n']


def test_partitioned_coordinate_audit_rejects_duplicate_rows(tmp_path):
    source=tmp_path/'source';source.mkdir()
    pq.write_table(pa.Table.from_pylist([
        {'table_id':'a','column_index':0,'row_index':0},
        {'table_id':'a','column_index':0,'row_index':0}]),source/'cells.parquet')
    with pytest.raises(ValueError,match='Duplicate cell coordinates'):
        coordinate_audit(source,tmp_path/'scratch',partitions=2)


def test_partitioned_costs_match_manual_full_membership_sums(tmp_path):
    with duckdb.connect() as db:
        db.execute('CREATE TABLE c(column_id VARCHAR,table_id VARCHAR,distinct_count BIGINT,values VARCHAR[])')
        db.execute("INSERT INTO c VALUES ('a:0','a',2,['x','y']),('a:1','a',1,['x']),('b:0','b',0,[])")
        db.execute('CREATE TABLE f(value VARCHAR,df BIGINT)')
        db.execute("INSERT INTO f VALUES ('x',2),('y',1)")
        result=partitioned_costs(db,tmp_path/'scratch',partitions=4)
        assert db.execute('SELECT column_id,expected_postings FROM costs ORDER BY column_id').fetchall()==[('a:0',3),('a:1',2)]
    assert result['memberships']==3 and result['vocabulary']==2
    assert result['sum_expected_postings']==5


def test_value_diagnostics_report_actual_reads_without_unpopulated_query_fields():
    from src.search.contracts import Metrics
    result=transport_metrics(Metrics(),[{'observed':10},{'observed':3}])
    assert result['observed_postings']==13 and result['values_tested']==2
    assert 'postings_read' not in result and 'candidate_count' not in result
