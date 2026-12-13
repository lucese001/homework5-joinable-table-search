"""Exact overlap top-k, with shared-value IDF as the secondary ranking signal."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
import heapq
import math
import time

from src.search.contracts import Metrics, PostingBackend, PostingSession, Query, SearchHit, prepare_query

INFORMATIVE_RANKING = 'overlap-information-v2'


def ranking_policy(backend):
    return INFORMATIVE_RANKING


@dataclass
class SearchResult:
    hits: list[SearchHit]
    metrics: Metrics
    ranking: str = INFORMATIVE_RANKING


@dataclass
class SearchRanking:
    """All positive scores, without eager metadata; order is the same as top-k."""
    values: tuple[str, ...]
    rows: list[tuple[str, int]]
    metrics: Metrics
    ranking: str = INFORMATIVE_RANKING


def _weights(backend, query, frequencies):
    if frequencies is None:
        provider = getattr(backend, 'frequencies', None)
        frequencies = provider(query.values) if provider is not None else None
    if frequencies is None:
        raise ValueError('Snapshot document frequencies are required for informative ranking')
    frequencies.validate(query.values)
    if not frequencies.documents:
        if any(frequencies.values.values()):
            raise ValueError('A zero-document corpus cannot have positive df')
        return dict.fromkeys(query.values, 0.0)
    return {v: math.log(frequencies.documents/max(1, frequencies.values[v])) for v in query.values}


def _count_matches(session: PostingSession, query: Query, metrics: Metrics, weights=None):
    """Shared complete-posting counter for top-k and the full UI ranking."""
    counts = defaultdict(int)
    information = defaultdict(float)
    weighted = getattr(session, 'weighted_matching_pages', None)
    pages = (weighted(query.values, weights) if weighted is not None else
             ([(oid, weights[value]) for oid in page]
              for value in query.values for page in session.posting_pages(value)))
    for page in pages:
        phase = time.perf_counter()
        metrics.postings_read += len(page)
        for column_id, weight in page:
            if column_id not in query.excluded_ids:
                counts[column_id] += 1
                information[column_id] += weight
        metrics.counting_time_ms += (time.perf_counter()-phase)*1000
    metrics.candidate_count = len(counts)
    return counts, information


def rank_all(backend: PostingBackend, values: Iterable[str | None],
             *, excluded_ids: Iterable[str] = (), metrics: Metrics | None = None,
             frequencies=None) -> SearchRanking:
    """Exact full ranking; metadata is deferred to UI pages of an immutable index.

    Unlike search(), this entrypoint returns ID/score pairs, not SearchHit objects.
    It uses the same counting loop and heapq ordering, with k equal to all candidates.
    """
    started = time.perf_counter()
    metrics = metrics if metrics is not None else Metrics()
    try:
        query = prepare_query(values, 1, excluded_ids)
        metrics.query_cardinality = len(query.values)
        if not query.values:
            return SearchRanking(query.values, [], metrics)
        weights = _weights(backend, query, frequencies)
        with backend.snapshot(metrics) as session:
            counts, information = _count_matches(session, query, metrics, weights)
            phase = time.perf_counter()
            rows = heapq.nsmallest(len(counts), counts.items(),
                                  key=lambda item: (-item[1], -information.get(item[0], 0.0), item[0]))
            metrics.ranking_time_ms = (time.perf_counter()-phase)*1000
        return SearchRanking(query.values, rows, metrics,
                             INFORMATIVE_RANKING)
    finally:
        metrics.total_time_ms = (time.perf_counter()-started)*1000
        metrics.overhead_time_ms = metrics.total_time_ms - sum((metrics.retrieval_time_ms,
            metrics.counting_time_ms, metrics.ranking_time_ms, metrics.metadata_time_ms))


def search(backend: PostingBackend, values: Iterable[str | None], k: int,
           *, excluded_ids: Iterable[str] = (), metrics: Metrics | None = None,
           frequencies=None) -> SearchResult:
    """Never return a partial ranking; count exclusions only after reading posting IDs."""
    started = time.perf_counter()
    metrics = metrics if metrics is not None else Metrics()
    try:
        query = prepare_query(values, k, excluded_ids)
        metrics.query_cardinality = len(query.values)
        if not query.values:
            return SearchResult([], metrics)
        weights = _weights(backend, query, frequencies)
        with backend.snapshot(metrics) as session:
            counts, information = _count_matches(session, query, metrics, weights)
            phase = time.perf_counter()
            winners = heapq.nsmallest(query.k, counts.items(),
                                     key=lambda item:(-item[1], -information.get(item[0], 0.0), item[0]))
            metrics.ranking_time_ms = (time.perf_counter()-phase)*1000
            phase = time.perf_counter()
            metadata = session.metadata([column_id for column_id, _ in winners]) if winners else {}
            metrics.metadata_time_ms = (time.perf_counter()-phase)*1000
            hits = [SearchHit(column_id, metadata[column_id]["table_id"],
                    metadata[column_id].get("header"), metadata[column_id].get("source"),
                    overlap, overlap/len(query.values), information.get(column_id, 0.0))
                    for column_id, overlap in winners]
        return SearchResult(hits, metrics,
                            INFORMATIVE_RANKING)
    finally:
        metrics.total_time_ms = (time.perf_counter()-started)*1000
        metrics.overhead_time_ms = metrics.total_time_ms - sum((metrics.retrieval_time_ms,
            metrics.counting_time_ms, metrics.ranking_time_ms, metrics.metadata_time_ms))
