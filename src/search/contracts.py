"""Backend-independent M3 contracts; exact normalized sets and disjoint timings."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from typing import ContextManager, Protocol

from src.data.preprocessing import normalize_values


@dataclass(frozen=True)
class Query:
    values: tuple[str, ...]
    k: int
    excluded_ids: frozenset[str]


def prepare_query(values: Iterable[str | None], k: int, excluded_ids: Iterable[str] = ()) -> Query:
    """Use exactly M2 normalization; positive integer k, positive matches only."""
    if type(k) is not int or k <= 0:
        raise ValueError("k must be a positive integer")
    excluded = frozenset(excluded_ids)
    if not all(isinstance(value, str) for value in excluded):
        raise TypeError("Excluded column IDs must be strings")
    return Query(tuple(sorted(normalize_values(values))), k, excluded)


@dataclass(frozen=True)
class SearchHit:
    column_id: str
    table_id: str
    header: str | None
    source: str | None
    overlap: int
    coverage: float
    information: float = 0.0


@dataclass
class Metrics:
    query_cardinality: int = 0
    postings_read: int = 0
    candidate_count: int = 0
    http_requests: int = 0
    posting_requests: int = 0
    posting_pages: int = 0
    metadata_requests: int = 0
    pit_requests: int = 0
    retries: int = 0
    retrieval_time_ms: float = 0
    counting_time_ms: float = 0
    ranking_time_ms: float = 0
    metadata_time_ms: float = 0
    total_time_ms: float = 0
    overhead_time_ms: float = 0

    def to_dict(self) -> dict:
        return asdict(self)


class PostingSession(Protocol):
    """One coherent snapshot for all values and final winner metadata.

    Pages contain unique column IDs for one value. A backend must fail on partial
    results rather than return a top-k computed from an incomplete snapshot.
    """
    def posting_pages(self, value: str) -> Iterator[list[str]]: ...
    def all_matching_columns(self, value: str) -> Iterator[str]: ...
    def metadata(self, column_ids: list[str]) -> dict[str, dict]: ...


class PostingBackend(Protocol):
    def snapshot(self, metrics: Metrics) -> ContextManager[PostingSession]: ...
