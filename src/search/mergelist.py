"""Explicit MergeList: complete postings, Python counters, exact heap top-k."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
import heapq
import time

from src.search.contracts import Metrics, PostingBackend, PostingSession, Query, SearchHit, prepare_query


@dataclass
class SearchResult:
    hits: list[SearchHit]
    metrics: Metrics
    information: dict[str, float] | None = None


@dataclass
class SearchRanking:
    """All positive scores, without eager metadata; order is the same as top-k."""
    values: tuple[str, ...]
    rows: list[tuple[str, int]]
    metrics: Metrics
    information: dict[str, float] | None = None


def count_matches(session: PostingSession, query: Query, metrics: Metrics) -> dict[str, int]:
    """Count positive exact overlaps within an already verified posting session."""
    """Shared complete-posting counter for top-k and the full UI ranking."""
    counts = defaultdict(int)
    batch = getattr(session, "matching_pages", None)
    pages = (batch(query.values) if batch is not None else
             (page for value in query.values for page in session.posting_pages(value)))
    for page in pages:
        phase = time.perf_counter()
        metrics.postings_read += len(page)
        for column_id in page:
            if column_id not in query.excluded_ids:
                counts[column_id] += 1
        metrics.counting_time_ms += (time.perf_counter()-phase)*1000
    metrics.candidate_count = len(counts)
    return counts


def count_informative_matches(session, query, metrics, weights):
    counts = defaultdict(int)
    information = defaultdict(float)
    attributed = getattr(session, "attributed_pages", None)
    pages = attributed(query.values) if attributed else (
        [(oid, value) for oid in page] for value in query.values for page in session.posting_pages(value))
    for page in pages:
        started = time.perf_counter()
        metrics.postings_read += len(page)
        for oid, value in page:
            if oid not in query.excluded_ids:
                counts[oid] += 1
                information[oid] += weights[value]
        metrics.counting_time_ms += (time.perf_counter() - started) * 1000
    metrics.candidate_count = len(counts)
    return counts, information


def rank_all(backend: PostingBackend, values: Iterable[str | None],
             *, excluded_ids: Iterable[str] = (), metrics: Metrics | None = None,
             weights: dict[str, float] | None = None) -> SearchRanking:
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
        with backend.snapshot(metrics) as session:
            information = None
            if weights is None:
                counts = count_matches(session, query, metrics)
            else:
                counts, information = count_informative_matches(session, query, metrics, weights)
            phase = time.perf_counter()
            rows = sorted(counts.items(), key=lambda item: (
                -item[1], -information[item[0]] if information is not None else 0, item[0]))
            if hasattr(session, "check_deadline"):
                session.check_deadline()
            metrics.ranking_time_ms = (time.perf_counter()-phase)*1000
        return SearchRanking(query.values, rows, metrics, information)
    finally:
        metrics.total_time_ms = (time.perf_counter()-started)*1000
        metrics.overhead_time_ms = metrics.total_time_ms - sum((metrics.retrieval_time_ms,
            metrics.counting_time_ms, metrics.ranking_time_ms, metrics.metadata_time_ms))


def search(backend: PostingBackend, values: Iterable[str | None], k: int,
           *, excluded_ids: Iterable[str] = (), metrics: Metrics | None = None,
           weights: dict[str, float] | None = None) -> SearchResult:
    """Never return a partial ranking; count exclusions only after reading posting IDs."""
    started = time.perf_counter()
    metrics = metrics if metrics is not None else Metrics()
    try:
        query = prepare_query(values, k, excluded_ids)
        metrics.query_cardinality = len(query.values)
        if not query.values:
            return SearchResult([], metrics)
        with backend.snapshot(metrics) as session:
            information = None
            if weights is None:
                counts = count_matches(session, query, metrics)
            else:
                counts, information = count_informative_matches(session, query, metrics, weights)
            phase = time.perf_counter()
            winners = heapq.nsmallest(query.k, counts.items(), key=lambda item: (
                -item[1], -information[item[0]] if information is not None else 0, item[0]))
            metrics.ranking_time_ms = (time.perf_counter()-phase)*1000
            phase = time.perf_counter()
            metadata = session.metadata([column_id for column_id, _ in winners]) if winners else {}
            metrics.metadata_time_ms = (time.perf_counter()-phase)*1000
            hits = [SearchHit(column_id, metadata[column_id]["table_id"],
                    metadata[column_id].get("header"), metadata[column_id].get("source"),
                    overlap, overlap/len(query.values)) for column_id, overlap in winners]
        return SearchResult(hits, metrics, {oid: information[oid] for oid, _ in winners}
                            if information is not None else None)
    finally:
        metrics.total_time_ms = (time.perf_counter()-started)*1000
        metrics.overhead_time_ms = metrics.total_time_ms - sum((metrics.retrieval_time_ms,
            metrics.counting_time_ms, metrics.ranking_time_ms, metrics.metadata_time_ms))
