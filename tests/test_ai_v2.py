"""Independent numerical expectations and immutable protocol-v2 workflow checks."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.ai_common import bundle, checked_bundle, fingerprint, load, sha, write
from experiments import ai_v2 as v2
from experiments.ai_v2_metrics import aggregate, query_metrics
from experiments.ai_v2_synthetic import freeze, run


def campaign(root, pilots=5):
    queries, pairs = [], {}
    for i in range(pilots+1):
        split = 'pilot' if i < pilots else 'final'
        hits = []
        for j in range(20):
            pid = f'p-{i}-{j:02}'
            examples = [{'text':'Rome','row_index':0,'truncated':False}]
            content = {'source': {'header': 'City', 'examples': examples, 'column_id':f'q{i}',
                                  'table_id':f't{i}','valid_data_cells':1},
                       'candidate': {'header': 'Municipality', 'examples': examples, 'column_id':pid,
                                     'table_id':'t-'+pid,'valid_data_cells':1}}
            pairs[pid] = content | {'evidence_hash': fingerprint(content)}
            hits.append({'column_id': pid, 'table_id': 't-'+pid, 'pair_id': pid, 'overlap': 1})
        queries.append({'query_id': f'{split}-{i:03}', 'split': split, 'column_id': f'q{i}',
                        'table_id': f't{i}', 'article_group': f'a{i}', 'cardinality_band': '1-5',
                        'cost_band': '1-100', 'candidate_count': 20, 'expected_postings': 21,
                        'values': ['Rome'], 'excluded_ids': [f'q{i}'], 'hits': hits})
    with bundle(root, {'kind': 'ai-chat-campaign', 'campaign_id': 'original-v1',
                       'snapshot_sha256': 'snapshot', 'generation': 'fixture', 'index_identity': {},
                       'config': {}, 'population': 'fixture'}) as stage:
        write(stage/'queries.json', queries); write(stage/'pairs.json', pairs)


class MetricsTest(unittest.TestCase):
    def test_uncertainty_bounds_are_not_missing_annotations(self):
        result = query_metrics(['not_relevant', 'undetermined', 'relevant', 'not_relevant', 'undetermined'], 5)
        self.assertEqual((result['precision_lower'], result['precision_upper']), (.2, .6))
        self.assertEqual((result['mrr_lower'], result['mrr_upper']), (1/3, 1/2))
        self.assertEqual(result['undetermined_rate'], .4)
        self.assertEqual(result['annotation_completeness'], 1)
        result = query_metrics(['relevant', None], 5)
        self.assertIsNone(result['precision_lower'])
        self.assertEqual(result['missing'], 1)
        self.assertEqual(result['undetermined'], 0)
        self.assertEqual(result['annotation_completeness'], .5)

    def test_zero_positives_empty_lists_and_absent_slots(self):
        self.assertEqual(query_metrics(['not_relevant']*10, 10)['mrr_upper'], 0)
        self.assertEqual(query_metrics([], 10)['precision_upper'], 0)
        self.assertIsNone(query_metrics([], 10)['annotation_completeness'])
        self.assertEqual(query_metrics(['relevant'], 10)['precision_lower'], .1)
        self.assertEqual(query_metrics(['undetermined'], 1)['success_upper'], 1)
        self.assertEqual(query_metrics(['undetermined'], 1)['success_lower'], 0)

    def test_legacy_and_invalid_k_rejected(self):
        for label in ('direct', 'conditional', 'no_match', 'uncertain'):
            with self.assertRaises(ValueError): query_metrics([label], 1)
        for k in (0, -1, True):
            with self.assertRaises(ValueError): query_metrics([], k)

    def test_cluster_bootstrap_reproduces_without_forbidden_measures(self):
        queries = [{'query_id': str(i), 'article_group': str(i), 'cardinality_band': '1-5',
                    'cost_band': '1-100', 'hits': [{'pair_id': str(i)}]} for i in range(3)]
        labels = {'0': 'relevant', '1': 'not_relevant', '2': 'undetermined'}
        a = aggregate(queries, labels)
        self.assertEqual(a, aggregate(queries, labels))
        self.assertEqual(a['bootstrap']['replicates'], 2000)
        self.assertEqual(a['macro']['1']['precision_lower']['mean'], 1/3)
        self.assertEqual(a['macro']['1']['precision_upper']['mean'], 2/3)
        self.assertIn('bootstrap_95', a['macro']['10']['mrr_lower'])
        import json
        for term in ('recall', 'ndcg', 'f1'):
            self.assertNotIn(term, json.dumps(a).lower())


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.campaign = self.root/'v1'; campaign(self.campaign)
        self.v1_hash = sha(self.campaign/'manifest.json')
        self.ev = self.root/'v2'; v2.prepare(self.campaign, self.ev)
        self.meta, self.queries, self.pairs = v2.evaluation(self.ev)
        self.responses = self.root/'responses'; self.responses.mkdir()
        self.pilot = {h['pair_id'] for q in self.queries if q['split'] == 'pilot' for h in q['hits']}

    def tearDown(self): self.temp.cleanup()

    def values(self, ids=None, session='first'):
        return v2.response(self.meta, [{'pair_id': p, 'evidence_hash': self.pairs[p]['evidence_hash'],
                'label': 'relevant', 'reason': 'Same city role in both headers.',
                'evidence_refs': ['source.header', 'candidate.examples[0]']} for p in sorted(ids or self.pilot)], session)

    def test_original_and_pair_ids_preserved_top_ten_only(self):
        self.assertEqual(sha(self.campaign/'manifest.json'), self.v1_hash)
        checked_bundle(self.campaign)
        self.assertEqual(len(self.pairs), 60)
        self.assertEqual(len(self.meta['mini_query_ids']), 5)
        self.assertTrue(all(len(q['hits']) == 10 for q in self.queries))
        original = load(self.campaign/'pairs.json')
        self.assertTrue(all(original[p] == content for p, content in self.pairs.items()))
        self.assertEqual(self.meta['campaign_manifest_sha256'], self.v1_hash)
        with self.assertRaises(ValueError): v2.evaluation(self.campaign)

    def test_packets_blind_and_archives_valid(self):
        import json, zipfile
        count = 0
        for path in (self.ev/'packets').glob('mini-*.md'):
            payload = json.loads(path.read_text(encoding='utf-8').split('```json\n')[1].split('\n```')[0])
            for pair in payload['pairs']:
                self.assertEqual(set(pair), {'pair_id', 'source', 'candidate', 'evidence_hash'})
                count += 1
        self.assertEqual(count, 50)
        with zipfile.ZipFile(self.ev/'mini-packets.zip') as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()), 5)

    def test_partial_missing_is_provisional_and_never_undetermined(self):
        write(self.responses/'one.json', self.values([sorted(self.pilot)[0]]))
        result = v2.score(self.ev, self.responses, self.root/'scores')
        self.assertEqual(result['status'], 'awaiting_primary_judgments')
        self.assertEqual(result['received_pairs'], 1)
        self.assertEqual(len(result['missing_pair_ids']), 49)
        self.assertNotIn('undetermined', result['label_counts'])
        with self.assertRaises(ValueError):
            v2.export_audit(self.ev, self.responses, self.root/'audit', 'pilot')

    def test_wrong_protocol_hash_id_label_and_reference_rejected(self):
        original = self.values([sorted(self.pilot)[0]])
        mutations = [lambda x: x.update(protocol='v1'),
                     lambda x: x.update(evaluation_id='other'),
                     lambda x: x.update(rubric_sha256='other'),
                     lambda x: x['judgments'][0].update(label='conditional'),
                     lambda x: x['judgments'][0].update(pair_id='unknown'),
                     lambda x: x['judgments'][0].update(evidence_hash='other'),
                     lambda x: x['judgments'][0].update(evidence_refs=['source.missing']),
                     lambda x: x['judgments'][0].update(evidence_refs=['candidate.examples[999]']),
                     lambda x: x['judgments'][0].update(reason=''),
                     lambda x: x['judgments'][0].update(semantic_compatibility='clear')]
        for i, mutate in enumerate(mutations):
            path = self.root/f'bad{i}'; path.mkdir()
            value = copy.deepcopy(original); mutate(value); write(path/'one.json', value)
            with self.assertRaises(ValueError, msg=str(i)):
                v2.import_judgments(path, self.meta, self.pairs)

    def test_duplicate_judgments_rejected(self):
        write(self.responses/'one.json', self.values())
        write(self.responses/'two.json', self.values())
        with self.assertRaises(ValueError): v2.import_judgments(self.responses, self.meta, self.pairs)

    def test_blind_audit_conflicts_preserve_originals(self):
        primary = self.values(); primary['judgments'][0]['label'] = 'undetermined'
        write(self.responses/'one.json', primary)
        audit = self.root/'audit'
        v2.export_audit(self.ev, self.responses, audit, 'pilot')
        assigned = set(load(audit/'assigned.json'))
        self.assertGreaterEqual(len(assigned), 10)
        self.assertIn(primary['judgments'][0]['pair_id'], assigned)
        reread = self.root/'second'; reread.mkdir()
        secondary = self.values(assigned, session='second')
        secondary['judgments'][-1]['label'] = 'not_relevant'
        write(reread/'one.json', secondary)
        result = v2.score(self.ev, self.responses, self.root/'scored', audit_root=audit, audit_responses=reread)
        self.assertEqual(result['status'], 'complete_with_uncertainty')
        self.assertEqual(result['agreement']['n'], len(assigned))
        self.assertTrue(load(self.root/'scored'/'judgments-original.json'))
        self.assertTrue(load(self.root/'scored'/'audit-original.json'))
        conflict = result['conflict_pair_ids'][0]
        decisions = self.root/'decisions'; decisions.mkdir()
        write(decisions/'one.json', self.values([conflict], session='adjudicator'))
        v2.score(self.ev, self.responses, self.root/'settled', audit_root=audit,
                 audit_responses=reread, adjudications=decisions)

    def test_same_chat_cannot_claim_blind_reread(self):
        write(self.responses/'one.json', self.values())
        audit = self.root/'audit'; v2.export_audit(self.ev, self.responses, audit, 'pilot')
        reread = self.root/'second'; reread.mkdir()
        write(reread/'one.json', self.values(load(audit/'assigned.json')))
        with self.assertRaises(ValueError):
            v2.score(self.ev, self.responses, self.root/'bad-score', audit_root=audit, audit_responses=reread)

    def test_v1_importer_rejects_v2(self):
        from experiments.ai_campaign import import_judgments
        write(self.responses/'one.json', self.values())
        with self.assertRaises(ValueError):
            import_judgments(self.responses, checked_bundle(self.campaign), load(self.campaign/'pairs.json'))

    def test_measure_requests_ten_and_never_calls_brute_force(self):
        from types import SimpleNamespace
        from src.search.contracts import Metrics
        q = next(q for q in self.queries if q['split'] == 'final')
        snapshot = SimpleNamespace(identity='snapshot', path=self.root/'snapshot', guard=lambda: None)
        metrics = Metrics(postings_read=21, candidate_count=20)
        hits = [SimpleNamespace(column_id=h['column_id'], overlap=h['overlap']) for h in q['hits']]
        with patch('experiments.ai_campaign.oracle', side_effect=AssertionError('No full corpus oracle')):
            with patch('experiments.ai_v2.observed_search', return_value=(SimpleNamespace(hits=hits, metrics=metrics), {})) as observed:
                result = v2.measure(self.ev, snapshot, None, self.root/'measurement', 'final')
                self.assertEqual(result['successful_runs'], 20)
                self.assertEqual(observed.call_count, 21)
                self.assertTrue(all(call.kwargs['k'] == 10 for call in observed.call_args_list))

    def test_handoff_never_exports_original_judgments_or_rankings(self):
        import zipfile
        from experiments.ai_v2_report import handoff
        # Include a pilot outside the five-query mini so the remaining archive is nonempty.
        source=self.root/'six-pilot-source';campaign(source,pilots=6)
        ev=self.root/'six-pilot';v2.prepare(source,ev)
        meta,queries,pairs=v2.evaluation(ev)
        ids={h['pair_id'] for q in queries if q['query_id'] in meta['mini_query_ids'] for h in q['hits']}
        write(self.responses/'one.json',v2.response(meta,[
            {'pair_id':p,'evidence_hash':pairs[p]['evidence_hash'],'label':'relevant',
             'reason':'Same city role.','evidence_refs':['source.header']} for p in sorted(ids)],'first'))
        audit=self.root/'audit';v2.export_audit(ev,self.responses,audit,'mini')
        output=self.root/'handoff';handoff(ev,audit,output)
        checked_bundle(output)
        self.assertFalse((output/'primary-originals.json').exists())
        self.assertFalse((output/'queries.json').exists())
        with zipfile.ZipFile(output/'audit-mini-packets.zip') as archive:
            self.assertTrue(all(name.startswith('audit-mini-') and name.endswith('.md') for name in archive.namelist()))
            self.assertIsNone(archive.testzip())

    def test_efficacy_report_cannot_claim_completion_without_external_labels(self):
        from experiments.ai_v2_report import effectiveness
        write(self.responses/'one.json',self.values())
        pilot=self.root/'pilot-score';v2.score(self.ev,self.responses,pilot)
        empty=self.root/'empty';empty.mkdir()
        final=self.root/'final-score';v2.score(self.ev,empty,final,split='final')
        output=self.root/'efficacy'
        self.assertEqual(effectiveness(self.ev,pilot,final,output)['status'],'provisional')
        self.assertEqual(checked_bundle(output)['status'],'provisional')
        self.assertIn('PROVVISORIA',(output/'README.md').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            effectiveness(self.ev,final,pilot,self.root/'swapped')


class SyntheticTest(unittest.TestCase):
    def test_exhaustive_gold_precedes_search_and_matches_manual_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            freeze(root/'gold')
            gold = load(root/'gold'/'gold.json')
            self.assertEqual(len(gold), 60)
            self.assertEqual(sum(g['label'] == 'relevant' for g in gold), 6)
            self.assertEqual(len(load(root/'gold'/'tables.json')), 16)
            original_hash = sha(root/'gold'/'manifest.json')
            result = run(root/'gold', root/'report')
            self.assertEqual(result['p1_macro'], 0)
            self.assertAlmostEqual(result['p10_macro'], .075)
            self.assertEqual(result['mrr10_macro'], .375)
            self.assertEqual(result['recall10_macro_defined'], .5)
            self.assertEqual(sha(root/'gold'/'manifest.json'), original_hash)
            with self.assertRaises(FileExistsError): freeze(root/'gold')


if __name__ == '__main__': unittest.main()
