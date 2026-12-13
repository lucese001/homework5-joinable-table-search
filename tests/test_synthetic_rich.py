"""Independent properties of the authored world and depth-ten evaluation."""
from collections import Counter

import pytest

from experiments.synthetic_rich import authored_labels, definitions, exhaustive_metrics, freeze, run


def test_exhaustive_ideal_penalizes_unretrieved_positives():
    result = exhaustive_metrics([True, False], relevant_total=12, k=10)
    assert result['precision'] == .1
    assert result['ndcg'] < .3
    assert result['recall_synthetic_only'] == 1/12


def test_namespace_collisions_and_aliases_have_independent_truth():
    columns, queries = definitions()
    q = queries[0]
    own = [c for c in columns if c['world'] == q['column_id'].removeprefix('query-')]
    labels = [authored_labels(q, c) for c in own if c['kind'] != 'query']
    assert sum(x['operational'] for x in labels) == 16
    assert sum(x['semantic'] for x in labels) == 24
    assert Counter(c['case'] for c in queries) == {case: 4 for case in {c['case'] for c in queries}}
    aliases = [c for c in own if c['kind'] == 'alias']
    assert all(not set(q['values']) & set(c['values']) for c in aliases)
    assert all({v.removeprefix('alias/') for v in c['values']} == set(q['values']) for c in aliases)


def test_frozen_world_has_complete_top_tens_and_cannot_be_overwritten(tmp_path):
    gold, report = tmp_path/'gold', tmp_path/'report'
    assert freeze(gold) == {'queries': 24, 'columns': 1176, 'gold_pairs': 28200}
    result = run(gold, report)
    assert result['candidate_count_min'] >= 20
    assert result['by_case']['clean_keys']['operational']['10']['precision'] == 1
    assert result['by_case']['numeric_collisions']['operational']['10']['precision'] < 1
    with pytest.raises(FileExistsError):
        freeze(gold)
