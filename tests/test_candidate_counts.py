import pytest

from src.evaluation.candidate_counts import exact_count_query, measure, validate_hits


def hit(oid, *, table="other", distinct=1):
    return {"_id": oid, "_score": 1., "_source": {
        "column_id": oid, "table_id": table, "distinct_count": distinct}}


def test_exact_predicate_counts_unique_columns_and_excludes_the_whole_source_table():
    query = exact_count_query(["France", "Italy", "France"], "source")["bool"]
    terms = set(query["filter"][0]["terms"]["values"])
    excluded = query["must_not"][0]["term"]["table_id"]
    fixture = [("source", ["v1:France"]), ("source", ["v1:Italy"]),
               ("a", ["v1:France", "v1:Italy"]), ("b", ["v1:Italy"]),
               ("c", []), ("d", ["v1:italy"])]
    assert sum(table != excluded and bool(terms.intersection(values)) for table, values in fixture) == 2
    assert terms == {"v1:France", "v1:Italy"}


@pytest.mark.parametrize("values", [[], ["x" * 32767]])
def test_counts_do_not_silently_accept_empty_or_digest_terms(values):
    with pytest.raises(ValueError):
        exact_count_query(values, "source")


@pytest.mark.parametrize("rows", [
    [hit("x"), hit("x")], [hit("x", table="source")], [hit("x", distinct=0)],
    [{"_id": "x", "_source": {"column_id": "y", "table_id": "other", "distinct_count": 1}}],
])
def test_retrieval_rejects_duplicate_empty_misidentified_or_source_candidates(rows):
    with pytest.raises(ValueError):
        validate_hits(rows, "source")


class Client:
    def __init__(self, total=401, text=(), vector=(), text_total=0, timed_out=False):
        self.total, self.text, self.vector = total, list(text), list(vector)
        self.text_total, self.timed_out = text_total, timed_out
        self.requests = []

    def count(self, **kwargs):
        self.requests.append(kwargs)
        return {"count": self.total, "_shards": {"total": 1, "successful": 1, "failed": 0}}

    def search(self, **kwargs):
        self.requests.append(kwargs)
        return {"timed_out": self.timed_out, "hits": {
            "total": {"value": self.text_total, "relation": "eq"},
            "hits": self.vector if "knn" in kwargs else self.text}}


def source(monkeypatch):
    monkeypatch.setattr("src.evaluation.candidate_counts.vector_index.source_vector",
        lambda *args: ({"column_id": "q", "table_id": "source", "header": "Country", "label": "Country"}, [1., 0.]))
    return {"column_id": "q", "table_id": "source", "distinct_count": 1}


def test_one_engine_above_400_does_not_assert_union_430(monkeypatch):
    client = Client()
    result = measure(client, {"index": "exact"}, {"index": "vectors"}, source(monkeypatch), ["Italy"])
    assert result["lexical_total_complete"] == 401
    assert result["minimum_400_met"] and not result["union_430_proven"]
    assert result["semantic_total_complete"] is None and result["hybrid_total_complete"] is None


def test_real_window_lengths_and_fusion_union_are_recorded_without_inventing_totals(monkeypatch):
    client = Client(total=2, text=[hit(f"t{i}") for i in range(500)],
                    vector=[hit(f"v{i}") for i in range(500)], text_total=25000)
    result = measure(client, {"index": "exact"}, {"index": "vectors"}, source(monkeypatch), ["Italy"])
    assert result["semantic_returned"] == result["hybrid_returned"] == 500
    assert result["known_union_lower_bound"] == 750
    assert result["union_430_proven"] and result["minimum_400_met"]
    assert result["hybrid_text_total_complete"] == 25000
    text_request, knn_request = client.requests[1:]
    assert text_request["track_total_hits"] is True
    assert text_request["query"]["bool"]["filter"] == knn_request["knn"]["filter"]
    assert knn_request["knn"]["k"] == 500 and knn_request["knn"]["num_candidates"] == 2500


def test_partial_results_fail_instead_of_becoming_zero(monkeypatch):
    with pytest.raises(RuntimeError, match="Partial"):
        measure(Client(timed_out=True), {"index": "exact"}, {"index": "vectors"}, source(monkeypatch), ["Italy"])
