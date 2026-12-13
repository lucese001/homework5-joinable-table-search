"""Headers stay observable metadata but never become query terms."""
from experiments.header_overlap_ablation import data_values, metrics_for


def test_header_cells_cannot_inflate_overlap_and_real_data_is_preserved():
    cells = [{'text': ' Name ', 'is_header': True},
             {'text': ' Rome ', 'is_header': True},
             {'text': 'Rome', 'is_header': False},
             {'text': ' Paris ', 'is_header': False},
             {'text': 'Paris', 'is_header': False},
             {'text': None, 'is_header': False}]
    assert data_values(cells) == ['Paris', 'Rome']
    assert cells[0]['text'] == ' Name '  # Metadata/evidence is not redacted.


def test_all_header_source_has_no_data_terms():
    assert data_values([{'text': 'City', 'is_header': True}]) == []


def test_fixed_gold_metrics_do_not_depend_on_header_labels():
    hits = [{'pair_id': 'a', 'header': 'City'}, {'pair_id': 'b', 'header': 'City'}]
    qrels = {'a': 'relevant', 'b': 'not_relevant'}
    before = metrics_for(hits, qrels, ['relevant', 'relevant', 'not_relevant'])
    for h in hits:
        h['header'] = 'Different label'
    assert metrics_for(hits, qrels, ['relevant', 'relevant', 'not_relevant']) == before
    assert before['10']['precision'] == .1
