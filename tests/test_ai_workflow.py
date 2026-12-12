"""Independent fixture expectations; runnable with unittest even in a ZIP without Git."""
from contextlib import contextmanager
import json
import math
from pathlib import Path
import tempfile
import unittest

import duckdb

from analysis.statistics.deep_analysis import report_aggregates, snapshot_aggregates, render
from experiments.ai_common import (Snapshot, article_key, checked_bundle, fingerprint, load, sha,
                                   verify_descriptions, write)
from experiments.ai_campaign import DEFAULTS, import_judgments, prepare, RUBRIC_HASH
from experiments.ai_campaign import measure, observed_search
from experiments.ai_join import join_counts, key_frequencies, measure_joins
from experiments.ai_metrics import aggregate, export_audit, query_metrics, score
from analysis.statistics.plot_ai_campaign import render as render_probes
from analysis.diagnostics.partitioned_generation import partitioned_audit, recover, verify_raw_registry
from src.lexical.generation import FILES, Options, VERSION, compact, project_raw
from src.data.preprocessing import NORMALIZATION_VERSION
from src.semantic.description_inputs import build as build_descriptions


class PostingFixture:
    def __init__(self, columns):
        self.columns = columns

    @contextmanager
    def snapshot(self, metrics):
        yield self

    def posting_pages(self, value):
        # Enumerate independently from MergeList and from snapshot frequencies.
        ids = sorted(r['column_id'] for r in self.columns if value in r['values'])
        for i in range(0, len(ids), 3):
            yield ids[i:i+3]

    def metadata(self, ids):
        return {r['column_id']: r for r in self.columns if r['column_id'] in ids}


def fixture_snapshot(root, count=24, records=None):
    """Use existing projection/compaction; construct a test manifest without inventing Git history."""
    raw = root / 'fixture.jsonl'
    tables = []
    for i in range(count):
        tables.append({'_id': {'$oid': f't{i:02}'}, 'id': f'http://dbpedia.org/resource/Article_{i}',
                       'referenceContext': f'Article {i}', 'maxDimensions': {'row': 2, 'column': 0},
                       'cells': [{'Coordinates': {'row': r, 'column': 0}, 'isHeader': r == 0,
                                  'cleanedText': value} for r, value in enumerate(['City', 'A', 'B'])]})
    raw.write_text('\n'.join(json.dumps(t) for t in (tables if records is None else records)) + '\n', encoding='utf-8')
    path, staging = root / 'fixture', root / 'staging'
    path.mkdir(); staging.mkdir()
    options = Options()
    project_raw(raw, staging, options, None, True)
    totals = compact(staging, path, options, True, lambda *_: None)
    write(path / 'manifest.json', {'version': VERSION, 'generation': path.name,
                                  'normalization': NORMALIZATION_VERSION,
                                  'input': {'scope': 'fixture'}, 'raw_sha256': sha(raw), 'totals': totals,
                                  'artifacts': {n: {'bytes': (path/n).stat().st_size, 'sha256': sha(path/n)}
                                                for n in FILES}})
    return path


def response(root, pairs, selected, label='direct', session='primary-chat'):
    return {'campaign_id': checked_bundle(root)['campaign_id'], 'rubric_sha256': RUBRIC_HASH,
            'judge': {'session_id': session, 'model': 'fixture'},
            'judgments': [{'pair_id': p, 'evidence_hash': pairs[p]['evidence_hash'], 'label': label,
                           'semantic_compatibility': 'uncertain' if label == 'uncertain' else 'clear',
                           'requires_conversion': 'no', 'reason': 'fixture evidence',
                           'evidence_refs': ['source.header', 'candidate.examples[0]']} for p in selected]}


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='mentor-workflow-tests-')
        cls.root = Path(cls.temp.name)
        cls.path = fixture_snapshot(cls.root)
        cls.snapshot = Snapshot(cls.path)
        with duckdb.connect() as db:
            cls.columns = db.read_parquet(str(cls.path/'columns.parquet')).to_arrow_table().to_pylist()
        cls.backend = PostingFixture(cls.columns)
        cls.campaign = cls.root / 'campaign'
        prepare(cls.snapshot, cls.backend, cls.campaign,
                {'pilot_queries': 1, 'final_queries': 2, 'screening_limit': 24})

    @classmethod
    def tearDownClass(cls):
        cls.snapshot.close()
        cls.temp.cleanup()

    def test_defaults_are_approved_protocol(self):
        self.assertEqual((DEFAULTS['pilot_queries'], DEFAULTS['final_queries'],
                          DEFAULTS['minimum_candidates'], DEFAULTS['seed']), (10, 50, 20, 42))

    def test_existing_outputs_are_not_recomputed(self):
        with self.assertRaises(FileExistsError):
            prepare(self.snapshot, self.backend, self.campaign)

    def test_article_overlap_cannot_enter_final(self):
        from unittest.mock import patch
        rows = self.snapshot.source_pool(24)
        for row in rows:
            row.update(source='urn:fixture', reference_context='Same article')
        with patch.object(self.snapshot, 'source_pool', return_value=rows):
            with self.assertRaisesRegex(ValueError, 'Insufficient'):
                prepare(self.snapshot, self.backend, self.root/'overlap-groups',
                        {'pilot_queries':1,'final_queries':2,'screening_limit':24})

    def test_nineteen_candidates_are_ineligible(self):
        with tempfile.TemporaryDirectory() as directory:
            path = fixture_snapshot(Path(directory), count=20)
            with Snapshot(path) as snapshot, duckdb.connect() as db:
                columns = db.read_parquet(str(path/'columns.parquet')).to_arrow_table().to_pylist()
                with self.assertRaisesRegex(ValueError, 'Insufficient'):
                    prepare(snapshot, PostingFixture(columns), Path(directory)/'ineligible',
                            {'pilot_queries':1,'final_queries':1,'screening_limit':20})

    def test_exact_10_pilot_50_final_on_fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            path = fixture_snapshot(Path(directory), count=64)
            with Snapshot(path) as snapshot, duckdb.connect() as db:
                columns = db.read_parquet(str(path/'columns.parquet')).to_arrow_table().to_pylist()
                output = Path(directory)/'approved-campaign'
                meta = prepare(snapshot, PostingFixture(columns), output, {'screening_limit': 64})
                self.assertEqual(meta['query_counts'], {'pilot': 10, 'final': 50})
                self.assertEqual(len(load(output/'pairs.json')), 1200)
                q = load(output/'queries.json')
                self.assertEqual(len({r['table_id'] for r in q}), 60)

    def test_freeze_and_blinding(self):
        queries = load(self.campaign/'queries.json')
        self.assertEqual(len(queries), 3)
        self.assertEqual({q['candidate_count'] for q in queries}, {23})
        self.assertEqual({q['expected_postings'] for q in queries}, {48})
        self.assertTrue(all(len(q['hits']) == 20 for q in queries))
        pilot = {q['article_group'] for q in queries if q['split'] == 'pilot'}
        final = {q['article_group'] for q in queries if q['split'] == 'final'}
        self.assertFalse(pilot & final)
        packet = next((self.campaign/'packets').glob('pilot*.md')).read_text(encoding='utf-8')
        payload = json.loads(packet.split('```json\n')[1].split('\n```')[0])
        self.assertFalse({'rank', 'score', 'overlap', 'metrics'} & payload['pairs'][0].keys())
        self.assertEqual(len({q['table_id'] for q in queries}), 3)

    def test_reproducibility(self):
        other = self.root/'campaign-repeat'
        prepare(self.snapshot, self.backend, other,
                {'pilot_queries': 1, 'final_queries': 2, 'screening_limit': 24})
        self.assertEqual(load(self.campaign/'queries.json'), load(other/'queries.json'))
        self.assertEqual(checked_bundle(self.campaign)['campaign_id'], checked_bundle(other)['campaign_id'])

    def test_screening_checkpoint_resumes_without_repeating_posting_reads(self):
        first=self.root/'checkpoint-first';second=self.root/'checkpoint-second'
        checkpoint=self.root/'screening-checkpoint'
        cfg={'pilot_queries':1,'final_queries':2,'screening_limit':24}
        prepare(self.snapshot,self.backend,first,cfg,checkpoint=checkpoint)
        class NoReads:
            def snapshot(self,metrics):
                raise AssertionError('Complete checkpoint should not re-read postings')
        prepare(self.snapshot,NoReads(),second,cfg,checkpoint=checkpoint)
        self.assertEqual(load(first/'queries.json'),load(second/'queries.json'))
        self.assertEqual(checked_bundle(first)['campaign_id'],checked_bundle(second)['campaign_id'])

    def test_shortage_is_explicit(self):
        with self.assertRaisesRegex(ValueError, 'Insufficient'):
            prepare(self.snapshot, self.backend, self.root/'shortage',
                    {'pilot_queries': 10, 'final_queries': 50, 'screening_limit': 60})
        self.assertFalse((self.root/'shortage').exists())

    def test_grouping(self):
        self.assertEqual(article_key('https://dbpedia.org/resource/New_York?x=1', None, 'a'),
                         article_key('http://en.wikipedia.org/wiki/New_York#section', None, 'b'))
        self.assertEqual(article_key('urn:x', None, 'x'), 'table:x')

    def test_measurement_and_plots_use_frozen_runs(self):
        output = self.root/'timing'
        measure(self.campaign, self.snapshot, self.backend, output, repeats=2)
        data = load(output/'measurements.json')
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['completed'], 2)
        self.assertTrue(data[0]['oracle_parity'])
        figures = self.root/'timing-figures'
        render_probes(self.campaign, figures, measurement=output)
        self.assertTrue((figures/'P01_latency.svg').is_file())
        self.assertTrue((figures/'P02_pilot-001_contributions.svg').is_file())

    def test_confirmed_joins_measure_complete_rows(self):
        pid = next(iter(load(self.campaign/'pairs.json')))
        confirmations = self.root/'confirmed.json'
        write(confirmations, {'snapshot_sha256': self.snapshot.identity,
                              'pairs': [{'pair_id': pid, 'keys': [[0,0]]}]})
        output = self.root/'joins'
        found = measure_joins(self.campaign, self.snapshot, confirmations, output)
        self.assertEqual(found[0]['matched_row_fraction'], 1)
        self.assertEqual(found[0]['multiplication'], 1)
        render_probes(self.campaign, self.root/'join-figures', joins=output)

    def test_import_score_and_blind_audit(self):
        pairs = load(self.campaign/'pairs.json')
        responses = self.root/'responses'; responses.mkdir()
        write(responses/'one.json', response(self.campaign, pairs, pairs))
        initial = score(self.campaign, responses, self.root/'initial-scores')
        self.assertEqual(initial['status'], 'awaiting_audit')
        self.assertEqual(initial['metrics']['macro']['10']['precision_lower']['mean'], 1)
        audited = self.root/'audit'
        info = export_audit(self.campaign, responses, audited, 'pilot')
        self.assertEqual(info, {'pairs': 4, 'total': 20})
        assigned = load(audited/'assigned.json')
        audit_responses = self.root/'audit-responses'; audit_responses.mkdir()
        write(audit_responses/'two.json', response(self.campaign, pairs, assigned, session='second-chat'))
        result = score(self.campaign, responses, self.root/'complete-scores', audit_root=audited,
                       audit_responses=audit_responses)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(result['agreement']['exact_agreement'], 1)

    def test_missing_and_corrupted_judgments(self):
        pairs = load(self.campaign/'pairs.json')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            item = response(self.campaign, pairs, [next(iter(pairs))])
            write(path/'one.json', item)
            labels, _ = import_judgments(path, checked_bundle(self.campaign), pairs)
            self.assertEqual(len(labels), 1)
            write(path/'two.json', item)
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                import_judgments(path, checked_bundle(self.campaign), pairs)

    def test_invalid_evidence_reference(self):
        pairs = load(self.campaign/'pairs.json')
        with tempfile.TemporaryDirectory() as directory:
            item = response(self.campaign, pairs, [next(iter(pairs))])
            item['judgments'][0]['evidence_refs'] = ['candidate.examples[999]']
            write(Path(directory)/'one.json', item)
            with self.assertRaisesRegex(ValueError, 'index'):
                import_judgments(directory, checked_bundle(self.campaign), pairs)

    def test_audit_conflicts_and_adjudication_preserve_originals(self):
        pairs = load(self.campaign/'pairs.json')
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            responses = directory/'responses'; responses.mkdir()
            write(responses/'one.json', response(self.campaign, pairs, pairs))
            audit = directory/'audit'
            export_audit(self.campaign, responses, audit, 'pilot')
            assigned = load(audit/'assigned.json')
            reread = directory/'reread'; reread.mkdir()
            answer = response(self.campaign, pairs, assigned, session='second-chat')
            answer['judgments'][0]['label'] = 'conditional'
            conflict = answer['judgments'][0]['pair_id']
            write(reread/'two.json', answer)
            scored = score(self.campaign, responses, directory/'conflicts', audit_root=audit, audit_responses=reread)
            self.assertEqual(scored['status'], 'complete_with_uncertainty')
            self.assertEqual(scored['conflict_pair_ids'], [conflict])
            self.assertEqual(load(directory/'conflicts/qrels.json')[conflict], 'uncertain')
            third = directory/'third'; third.mkdir()
            write(third/'decision.json', response(self.campaign, pairs, [conflict], session='third-chat'))
            settled = score(self.campaign, responses, directory/'settled', audit_root=audit,
                            audit_responses=reread, adjudications=third)
            self.assertEqual(settled['status'], 'complete')
            self.assertTrue(load(directory/'settled/audit-original.json'))
            self.assertTrue(load(directory/'settled/adjudications-original.json'))

    def test_evidence_hash_mismatch(self):
        pairs = load(self.campaign/'pairs.json')
        with tempfile.TemporaryDirectory() as directory:
            item = response(self.campaign, pairs, [next(iter(pairs))])
            item['judgments'][0]['evidence_hash'] = 'wrong'
            write(Path(directory)/'one.json', item)
            with self.assertRaisesRegex(ValueError, 'Changed evidence'):
                import_judgments(directory, checked_bundle(self.campaign), pairs)

    def test_report_reconciles_and_rejects_bad_totals(self):
        report = {'scope': 'full', 'provenance': {'corpus_sha256': 'fixture'},
                  'totals': {'input_lines': 2, 'accepted_tables': 2, 'rejected_tables': 0,
                             'columns': 2, 'unique_column_ids': 2, 'nonempty_columns': 1,
                             'empty_columns': 1, 'distinct_memberships': 3, 'invariant_failures': 0},
                  'top_values': [{'value': 'a', 'document_frequency': 1}], 'issues': {}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'report.json'
            write(path, report)
            self.assertEqual(report_aggregates(path)['concentration_top_only'], [[1,1/3]])
            report['totals']['accepted_tables'] = 1
            path.write_text(json.dumps(report), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'reconcile'):
                report_aggregates(path)

    def test_contradictory_judgment_rejected(self):
        pairs = load(self.campaign/'pairs.json')
        with tempfile.TemporaryDirectory() as directory:
            item = response(self.campaign, pairs, [next(iter(pairs))])
            item['judgments'][0]['requires_conversion'] = 'yes'
            write(Path(directory)/'one.json', item)
            with self.assertRaisesRegex(ValueError, 'contradictory'):
                import_judgments(directory, checked_bundle(self.campaign), pairs)

    def test_missing_judgments_stay_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            result = score(self.campaign, Path(directory), self.root/'missing-scores')
            self.assertEqual(result['status'], 'awaiting_primary_judgments')
            self.assertEqual(len(result['missing_pair_ids']), 20)
            self.assertEqual(result['metrics']['macro']['10']['precision_upper']['mean'], 1)

    def test_changed_bundle_is_rejected(self):
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory)/'copy'
            shutil.copytree(self.campaign, copy)
            (copy/'queries.json').write_text('[]', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'changed'):
                checked_bundle(copy)

    def test_full_snapshot_aggregates_and_sixth_parquet(self):
        with duckdb.connect() as db:
            for name, file in zip(('r','t','c','x','f'), ('registry','catalog','columns','cells','frequencies')):
                db.read_parquet(str(self.path/f'{file}.parquet')).create_view(name)
            data = snapshot_aggregates(db, self.snapshot.manifest)
        from analysis.statistics.full_snapshot import partitioned_costs
        with duckdb.connect() as bounded:
            for name,file in zip(('r','t','c','x','f'),('registry','catalog','columns','cells','frequencies')):
                bounded.read_parquet(str(self.path/f'{file}.parquet')).create_view(name)
            partitioned_costs(bounded,self.root/'bounded-cost-check',partitions=4)
            alternative=snapshot_aggregates(bounded,self.snapshot.manifest,costs_precomputed=True)
        self.assertEqual(alternative,data)
        self.assertEqual(data['declared_positions'], 72)
        self.assertEqual({r['state']: r['n'] for r in data['physical_states']},
                         {'header': 24, 'present': 48, 'absent': 0})
        self.assertEqual(data['dimension_comparison']['mean_physical_density'], 1)
        self.assertEqual(sum(r['n'] for r in data['key_map_tenths']), 24)
        self.assertEqual(data['concentration_by_df'][-1]['memberships_seen'], 48)
        derived = self.root/'descriptions'
        build_descriptions(self.path, derived)
        verify_descriptions(self.snapshot, derived)
        output = self.root/'rendered'; output.mkdir()
        self.assertGreaterEqual(len(render(data, output)), 7)
        import subprocess
        import sys
        command = [sys.executable,'-m','analysis.statistics.deep_analysis','snapshot',str(self.path),
                   '--descriptions',str(derived),'--output',str(self.root/'snapshot-cli')]
        completed = subprocess.run(command,capture_output=True,text=True,check=True)
        self.assertIn('"charts": 8', completed.stdout)

    def test_snapshot_duplicate_coordinates_rejected(self):
        with duckdb.connect() as db:
            for name, file in zip(('r','t','c','f'), ('registry','catalog','columns','frequencies')):
                db.read_parquet(str(self.path/f'{file}.parquet')).create_view(name)
            db.read_parquet(str(self.path/'cells.parquet')).create_view('original_x')
            db.execute('CREATE VIEW x AS SELECT * FROM original_x UNION ALL SELECT * FROM original_x')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                snapshot_aggregates(db, self.snapshot.manifest)

    def test_header_denominators_null_states_and_link_resolution(self):
        cells = []
        for c in range(4):
            cells.append({'Coordinates':{'row':0,'column':c},'isHeader':True,'cleanedText':'Header'})
        cells.extend([
            {'Coordinates':{'row':1,'column':0},'isHeader':False,'cleanedText':' A ',
             'Rows':[{'Href':'Edge','Title':'Edge','LinkBlue':True}]},
            {'Coordinates':{'row':1,'column':1},'isHeader':True,'cleanedText':'Extra header'},
            {'Coordinates':{'row':2,'column':1},'isHeader':True,'cleanedText':'Extra header'},
            {'Coordinates':{'row':1,'column':2},'isHeader':False},
            {'Coordinates':{'row':2,'column':2},'isHeader':False,'cleanedText':None},
            {'Coordinates':{'row':1,'column':3},'isHeader':False,'cleanedText':' '},
        ])
        table={'_id':{'$oid':'edge'},'id':'http://dbpedia.org/resource/Edge?ref=1',
               'maxDimensions':{'row':2,'column':3},'cells':cells}
        with tempfile.TemporaryDirectory() as directory:
            path=fixture_snapshot(Path(directory),records=[table])
            with Snapshot(path) as snapshot, duckdb.connect() as db:
                for name,file in zip(('r','t','c','x','f'),('registry','catalog','columns','cells','frequencies')):
                    db.read_parquet(str(path/f'{file}.parquet')).create_view(name)
                data=snapshot_aggregates(db,snapshot.manifest)
                self.assertEqual(data['declared_positions'],12)
                self.assertEqual({r['state']:r['n'] for r in data['physical_states']},
                                 {'header':6,'present':1,'missing_field':1,'json_null':1,'blank':1,'absent':2})
                self.assertEqual(data['undefined_ratios'],{'coverage':1,'uniqueness':3})
                self.assertEqual(data['key_map_tenths'],[{'coverage_bin':5,'uniqueness_bin':9,'n':1}])
                self.assertEqual(data['provenance']['observed_links'],1)
                self.assertEqual(data['provenance']['resolved_links'],1)
            checked=partitioned_audit(path,Path(directory)/'edge-audit',partitions=4,memory_limit='64MB',threads=1)
            self.assertEqual(checked['physical_columns'],4)
            self.assertEqual(checked['failures'],0)


class MetricTest(unittest.TestCase):
    def test_digest_candidates_are_counted_before_verification(self):
        from src.lexical.indexes import VerifiedSession
        long_value='é'*17000
        class Raw:
            def posting_pages(self,term): yield ['good','collision']
        class Store:
            def frequency(self,value): return 1
            def filter_value(self,ids,value): return ['good']
            def column(self,oid): return {'table_id':'target'}
        class Backend:
            @contextmanager
            def snapshot(self,metrics): yield VerifiedSession(Raw(),Store(),float('inf'))
        found,trace=observed_search(Backend(),[long_value],[])
        self.assertEqual(found.metrics.postings_read,1)
        self.assertEqual(trace['raw_digest_candidates'],2)
        self.assertEqual(trace['raw_posting_ids'],2)

    def test_bounds_and_mrr(self):
        found = query_metrics(['no_match', 'uncertain', 'direct', None, 'conditional'], 5)
        self.assertEqual(found['precision_lower'], .2)
        self.assertEqual(found['precision_upper'], .6)
        self.assertEqual(found['mrr_lower'], 1/3)
        self.assertEqual(found['mrr_upper'], 1/2)
        self.assertIsNone(found['ndcg_pool'])

    def test_empty_slots_and_no_positive_pool(self):
        found = query_metrics([], 10)
        self.assertEqual(found['precision_lower'], 0)
        self.assertEqual(found['precision_upper'], 0)
        self.assertIsNone(found['recall_pool'])
        self.assertIsNone(query_metrics(['no_match'] * 20, 10)['ndcg_pool'])

    def test_graded_ndcg(self):
        found = query_metrics(['conditional', 'direct', 'no_match'], 2)
        self.assertAlmostEqual(found['ndcg_pool'], (1+3/math.log2(3))/(3+1/math.log2(3)))
        self.assertEqual(found['recall_pool'], 1)

    def test_composite_keys_do_not_match_different_rows(self):
        class FakeStore:
            def table(self, _): return {'row_count': 3, 'column_count': 2}
            def sql(self, *args): return []
            def cells(self, *args):
                return [{'row_index':r,'column_index':c,'is_header':False,'text':v}
                        for r,values in enumerate([['San Pietro','MI'],['Altro','RM'],[None,'RM']])
                        for c,v in enumerate(values)]
        from collections import Counter
        right, missing = key_frequencies(FakeStore(), 'right', [0,1])
        counts = join_counts(Counter({('San Pietro','RM'):2}), 1, right)
        self.assertEqual(missing, 1)
        self.assertEqual(counts['matched_source_rows'], 0)
        self.assertEqual(counts['left_join_rows'], 3)
        duplicate = join_counts(Counter({('San Pietro','RM'):2}), 1,
                                Counter({('San Pietro','RM'):2}))
        self.assertEqual(duplicate['left_join_rows'], 5)
        self.assertEqual(duplicate['matched_source_rows'], 2)
        self.assertIsNone(join_counts(Counter(), 0, Counter())['multiplication'])

    def test_bootstrap_is_reproducible_and_clustered(self):
        queries = [{'query_id': f'q{i}', 'article_group': f'a{i}', 'cardinality_band': '1-5',
                    'cost_band': '1-100', 'hits': [{'pair_id':f'p{i}'}]} for i in range(2)]
        first = aggregate(queries, {'p0':'direct','p1':'no_match'}, bootstrap=100)
        self.assertEqual(first, aggregate(queries, {'p0':'direct','p1':'no_match'}, bootstrap=100))
        self.assertEqual(first['bootstrap']['clusters'], 2)
        self.assertIn('bootstrap_95', first['macro']['1']['precision_lower'])


class PartitionedAuditTest(unittest.TestCase):
    def test_exact_audit_and_recovery_publish_standard_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            fixture=fixture_snapshot(root,count=3)
            raw=root/'fixture.jsonl'
            failed=root/'failed';failed.mkdir();(failed/'_staging').mkdir()
            options=Options(memory_limit='64MB',threads=1)
            project_raw(raw,failed/'_staging',options,None,True)
            recovered=recover(raw,failed,root,'recovered',sha(raw),options=options,
                              partitions=4,reserve_bytes=0,scope='fixture')
            self.assertEqual(recovered['recovery']['audit']['failures'],0)
            self.assertEqual(recovered['recovery']['audit']['physical_columns'],3)
            self.assertEqual(recovered['recovery']['audit']['observed_data_cells'],6)
            with Snapshot(root/'recovered') as snapshot:
                self.assertEqual(snapshot.manifest['totals']['accepted_tables'],3)
                self.assertEqual(snapshot.store.distinct(snapshot.store.column('mentor:t00:0')),['A','B'])
            self.assertTrue((failed/'_staging/cells.parquet').exists())
            self.assertFalse((failed/'manifest.json').exists())

    def test_partitioned_audit_rejects_mismatched_values(self):
        import shutil
        import pyarrow as pa
        import pyarrow.parquet as pq
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);fixture=fixture_snapshot(root,count=3)
            corrupt=root/'corrupt';shutil.copytree(fixture,corrupt)
            table=pq.read_table(corrupt/'columns.parquet');data=table.to_pylist()
            data[0]['values']=['bad']
            pq.write_table(pa.Table.from_pylist(data,schema=table.schema),corrupt/'columns.parquet')
            with self.assertRaisesRegex(ValueError,'audit failed'):
                partitioned_audit(corrupt,root/'audit',partitions=4,memory_limit='64MB',threads=1)

    def test_raw_registry_digest_detects_changed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);fixture_snapshot(root,count=2)
            raw=root/'fixture.jsonl'
            found=verify_raw_registry(raw,root/'staging/registry.parquet',sha(raw))
            self.assertEqual(found['lines'],2)
            changed=root/'changed.jsonl';changed.write_bytes(raw.read_bytes().replace(b'City',b'Town',1))
            with self.assertRaisesRegex(ValueError,'differs from raw'):
                verify_raw_registry(changed,root/'staging/registry.parquet',sha(changed))


if __name__ == '__main__':
    unittest.main()
