"""Screen already filtered column rankings without accessing external adapters."""

from collections.abc import Mapping, Sequence


ENGINES = ("lexical", "semantic", "hybrid")


def screen_query(sources: Mapping[str, Sequence[str]]) -> dict:
    """Require explicit engine rankings and 430 distinct candidate column IDs.

    Callers must supply ordered, complete-for-the-declared-depth retrievals from
    one snapshot, with empty columns and the entire source table excluded.
    Empty/short rankings are valid; missing keys are not empty rankings.
    Auxiliary sources may include KG, clusters, subclusters and the residual. No relevance
    labels are accepted. Counts reflect observed lists, not unseen corpus size.
    """
    if any(not isinstance(oid, str) or not oid.strip()
           for rows in sources.values() for oid in rows):
        raise ValueError("Candidate column IDs must be non-empty strings")
    counts = {name: len(set(rows)) for name, rows in sources.items()}
    union = set().union(*(set(rows) for rows in sources.values()))
    reasons = [f"missing_engine_ranking:{engine}"
               for engine in ENGINES if engine not in sources]
    reasons.extend(f"engine_depth_exceeded:{engine}" for engine in ENGINES
                   if len(sources.get(engine, ())) > 500)
    # A ranking with duplicate IDs is invalid even if its unique count is high.
    reasons.extend(f"duplicate_ranking_ids:{engine}" for engine in ENGINES
                   if len(sources.get(engine, ())) != counts.get(engine, 0))
    if len(union) < 430:
        reasons.append("insufficient_distinct_candidates")
    priority = set().union(*(set(sources.get(engine, ())[:30]) for engine in ENGINES))
    return {
        "eligible": not reasons,
        "reasons": reasons,
        "raw_counts": {name: len(rows) for name, rows in sources.items()},
        "distinct_counts": counts,
        "distinct_available": len(union),
        "deficit": max(0, 430 - len(union)),
        "h0_ids": sorted(priority),
        "expansion_available_ids": sorted(union - priority),
        "pool_target": 400,
    }
