"""Read-only result counts for proposed columns on previously verified indexes.

Exact counts are complete positive-overlap counts, with the whole source table
excluded. kNN and RRF counts describe a declared retrieval window, never a full
count of relevant or semantically matching columns.
"""

from src.index.postings import require_complete
from src.lexical.indexes import encode
from src.semantic import vector_index


def exact_count_query(values, source_table):
    terms = [encode(value) for value in values]
    if not terms or any(hashed for _, hashed in terms):
        raise ValueError("Direct-term count requires nonempty, non-digest query values")
    return {"bool": {
        "filter": [{"terms": {"values": sorted({term for term, _ in terms})}}],
        "must_not": [{"term": {"table_id": source_table}}],
    }}


def validate_hits(sequence, source_table):
    ids = set()
    for hit in sequence:
        doc = hit["_source"]
        if (hit["_id"] in ids or doc["column_id"] != hit["_id"]
                or not doc["table_id"] or doc["table_id"] == source_table or doc["distinct_count"] <= 0):
            raise ValueError("Duplicate, empty or source-table candidate in retrieval")
        ids.add(hit["_id"])


def measure(client, exact_index, semantic_index, column, values, *, window=500):
    if not 401 <= window <= 500:
        raise ValueError("Screening window must be 401..500")
    oid, table = column["column_id"], column["table_id"]
    if len(set(values)) != column["distinct_count"]:
        raise ValueError("Column cardinality disagrees with Parquet")
    response = client.count(index=exact_index["index"], query=exact_count_query(values, table))
    require_complete(response)
    exact_total = response["count"]
    found = vector_index.source_vector(client, semantic_index["index"], oid)
    if found is None:
        raise ValueError("No existing source embedding")
    source, vector = found
    if source["table_id"] != table or source["column_id"] != oid:
        raise ValueError("Source embedding identity mismatch")
    text = " ".join(dict.fromkeys(source[key] for key in ("header", "label") if source.get(key)))[:500]
    filters = [{"bool": {"must_not": [{"term": {"table_id": table}}]}},
               {"range": {"distinct_count": {"gt": 0}}}]
    options = vector_index.search_options(semantic_index, window) | {
        "source": ["id", "column_id", "table_id", "distinct_count"]}
    text_response = client.search(**(options | {"track_total_hits": True}), query={"bool": {
        "must": [{"multi_match": {"query": text, "fields": vector_index.COLUMN_FIELDS}}], "filter": filters}})
    text_hits = vector_index.hits(text_response)
    total = text_response["hits"]["total"]
    if total["relation"] != "eq":
        raise ValueError("Incomplete text component count")
    vector_response = client.search(**options, knn={"field": "vector", "query_vector": vector,
        "k": window, "num_candidates": 5 * window, "filter": filters})
    semantic = vector_index.hits(vector_response)
    validate_hits(text_hits, table)
    validate_hits(semantic, table)
    hybrid = vector_index.rrf(text_hits, semantic)[:window]
    semantic_ids = [hit["_id"] for hit in semantic]
    hybrid_ids = [hit["document"]["column_id"] for hit in hybrid]
    text_ids = [hit["_id"] for hit in text_hits]
    known_union = set(semantic_ids) | set(hybrid_ids)
    return {
        "column_id": oid, "table_id": table, "query_distinct": len(values), "query_text": text,
        "lexical_total_complete": exact_total,
        "hybrid_text_total_complete": total["value"],
        "semantic_returned": len(semantic_ids), "hybrid_returned": len(hybrid_ids),
        "semantic_total_complete": None, "hybrid_total_complete": None,
        "window": window, "knn_num_candidates": 5 * window, "rrf_constant": 60,
        "minimum_400_met": max(exact_total, len(semantic_ids), len(hybrid_ids)) > 400,
        "known_union_lower_bound": len(known_union), "union_430_proven": len(known_union) >= 430,
        "semantic_ids": semantic_ids, "hybrid_ids": hybrid_ids, "hybrid_text_ids": text_ids,
        "semantic_scores": [vector_index.cosine(hit["_score"]) for hit in semantic],
        "hybrid_scores": [item["score"] for item in hybrid],
        "semantic_score_first": semantic[0]["_score"] if semantic else None,
        "semantic_score_last": semantic[-1]["_score"] if semantic else None,
    }
