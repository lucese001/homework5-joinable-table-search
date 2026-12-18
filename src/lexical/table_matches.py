"""Table-level ranking from complete, independently counted MergeList overlaps."""

from collections import defaultdict
from heapq import nsmallest
from math import fsum, lcm

from src.search.contracts import Metrics, prepare_query
from src.search.mergelist import count_matches
from src.semantic.vector_index import reciprocal_rank


def column_table(column_id):
    prefix, _, suffix = column_id.rpartition(":")
    if not prefix.startswith("mentor:") or not suffix.isascii() or not suffix.isdecimal():
        raise RuntimeError("Invalid column identity in exact index")
    return prefix.removeprefix("mentor:")


def rank_tables(backend, queries, source_ids, limit):
    prepared = [prepare_query(values, 1) for values in queries]
    denominator = lcm(*(len(query.values) for query in prepared))
    totals = defaultdict(lambda: [0, 0, 0, {}])
    with backend.snapshot(Metrics()) as session:
        for index, query in enumerate(prepared):
            best = {}
            for column_id, overlap in count_matches(session, query, Metrics()).items():
                table_id = column_table(column_id)
                if table_id in source_ids:
                    continue
                previous = best.get(table_id)
                if previous is None or (-overlap, column_id) < (-previous[1], previous[0]):
                    best[table_id] = (column_id, overlap)
            weight = denominator // len(query.values)
            for table_id, (column_id, overlap) in best.items():
                score = totals[table_id]
                score[0] += overlap * weight
                score[1] += 1
                score[2] += overlap
                score[3][index] = (column_id, overlap)
            session.check_deadline()
        def rank_key(oid):
            return (*(-value for value in totals[oid][:3]), oid)

        winners = sorted(totals, key=rank_key) if limit is None else nsmallest(limit, totals, key=rank_key)
        session.check_deadline()
    return len(totals), [(oid, totals[oid][0] / (denominator * len(prepared)), totals[oid][3])
                         for oid in winners]


def rank_semantic_tables(columns, query_count):
    """Reduce each source column's ranked hits to the best candidate per table."""
    tables = defaultdict(dict)
    for source, hits in columns.items():
        for rank, hit in enumerate(hits, 1):
            oid = hit["_source"]["table_id"]
            tables[oid].setdefault(source, (hit, rank))
    scores = {oid: fsum(reciprocal_rank(rank) for _, rank in pairs.values()) / query_count
              for oid, pairs in tables.items()}
    return [(oid, scores[oid], tables[oid]) for oid in sorted(tables, key=lambda oid: (-scores[oid], oid))]


def fuse_tables(lexical, semantic):
    ranks = defaultdict(dict)
    for name, branch in (("lexical", lexical), ("vector", semantic)):
        for rank, (oid, score, _) in enumerate(branch, 1):
            ranks[oid][name] = {"rank": rank, "score": score}
    scores = {oid: fsum(reciprocal_rank(signal["rank"]) for signal in signals.values())
              for oid, signals in ranks.items()}
    return [(oid, ranks[oid] | {"score": scores[oid]})
            for oid in sorted(ranks, key=lambda oid: (-scores[oid], oid))]
