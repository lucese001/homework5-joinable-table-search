"""Finite, disjoint evaluation pools with capped allocation and streaming SRS."""

from collections import Counter
import hashlib
from random import Random

from src.evaluation.screening import ENGINES


GROUPS = {**{f"engine:{i}": "engines" for i in range(1, 8)},
          **{f"aux:{i}": "auxiliary" for i in range(1, 4)}, "residual": "residual"}
WEIGHTS = {"engines": 75, "auxiliary": 20, "residual": 5}


def stratum(mask):
    engines, auxiliary = mask & 7, (mask >> 3) & 3
    return f"engine:{engines}" if engines else f"aux:{auxiliary}" if auxiliary else "residual"


def largest_remainders(total, weights):
    if total < 0 or not weights or any(w <= 0 for w in weights.values()):
        raise ValueError("Invalid quota weights")
    denominator = sum(weights.values())
    result = {key: total * w // denominator for key, w in weights.items()}
    order = sorted(weights, key=lambda key: (-((total * weights[key]) % denominator), key))
    for key in order[:total - sum(result.values())]:
        result[key] += 1
    return result


def capped_allocate(total, weights, capacities):
    if total < 0 or any(n < 0 for n in capacities.values()) or sum(capacities.values()) < total:
        raise ValueError("Insufficient frame capacity")
    result = {key: 0 for key in capacities}
    while remaining := total - sum(result.values()):
        active = {key: weights[key] for key, cap in capacities.items() if cap > result[key]}
        proposed = largest_remainders(remaining, active)
        for key, take in proposed.items():
            result[key] += min(take, capacities[key] - result[key])
    return result


def allocate(counts, target):
    capacities = {group: sum(n for s, n in counts.items() if GROUPS[s] == group) for group in WEIGHTS}
    groups = capped_allocate(target, WEIGHTS, capacities)
    quotas = {s: 0 for s in GROUPS}
    for group, target_group in groups.items():
        frames = {s: n for s, n in counts.items() if GROUPS[s] == group and n > 0}
        if target_group:
            quotas.update(capped_allocate(target_group, {s: 1 for s in frames}, frames))
    return quotas, {"initial": largest_remainders(target, WEIGHTS), "final": groups,
                    "capacities": capacities, "redistributed": groups != largest_remainders(target, WEIGHTS)}


def rng_for(seed, query_id, label):
    digest = hashlib.sha256(f"{seed}:{query_id}:{label}".encode()).digest()
    return Random(int.from_bytes(digest, "big"))


def sample_frames(rows, quotas, *, seed, query_id, expected_counts):
    """One sorted traversal; independent Algorithm R reservoir for each stratum."""
    reservoirs = {s: [] for s in GROUPS}
    counts = Counter()
    generators = {s: rng_for(seed, query_id, s) for s in GROUPS}
    previous = None
    for oid, mask in rows:
        if previous is not None and oid <= previous:
            raise ValueError("Frame traversal must contain sorted unique column IDs")
        previous = oid
        s = stratum(mask)
        counts[s] += 1
        take = quotas[s]
        if not take:
            continue
        if len(reservoirs[s]) < take:
            reservoirs[s].append((oid, mask))
        else:
            index = generators[s].randrange(counts[s])
            if index < take:
                reservoirs[s][index] = oid, mask
    if any(counts[s] != expected_counts.get(s, 0) or len(reservoirs[s]) != quotas[s] for s in GROUPS):
        raise ValueError("Frame counts changed or sample quota was not filled")
    return [(s, oid, mask) for s in GROUPS for oid, mask in sorted(reservoirs[s])]


def priority_ids(rankings, depth=30):
    if set(rankings) != set(ENGINES):
        raise ValueError("All three explicit engine rankings are required")
    for ranking in rankings.values():
        if len(ranking) > 500 or len(set(ranking)) != len(ranking):
            raise ValueError("Invalid engine ranking IDs or depth")
    return sorted(set().union(*(set(rankings[e][:depth]) for e in ENGINES)))


def build_pool(rankings, rows_factory, counts, masks, *, query_id, seed=42, target=400):
    priority = priority_ids(rankings)
    if len(priority) > target:
        raise ValueError("Priority frame exceeds target")
    quotas, allocation = allocate(counts, target - len(priority))
    selected = [{"query_id": query_id, "candidate_column_id": oid, "layer": "H0",
                 "stratum": "priority", "N_h": len(priority), "n_h": len(priority),
                 "inclusion_probability": 1., "source_mask": masks[oid]} for oid in priority]
    for s, oid, mask in sample_frames(rows_factory(), quotas, seed=seed, query_id=query_id, expected_counts=counts):
        selected.append({"query_id": query_id, "candidate_column_id": oid, "layer": "H1",
                         "stratum": s, "N_h": counts[s], "n_h": quotas[s],
                         "inclusion_probability": quotas[s] / counts[s], "source_mask": mask})
    for row in selected:
        oid = row["candidate_column_id"]
        row["ranks"] = {engine: rankings[engine].index(oid) + 1 if oid in rankings[engine] else None for engine in ENGINES}
        row["top10"] = any(rank is not None and rank <= 10 for rank in row["ranks"].values())
    ids = {row["candidate_column_id"] for row in selected}
    if len(selected) != len(ids) or len(selected) != target or not set(priority) <= ids:
        raise ValueError("Pool is incomplete, duplicated or missing priority candidates")
    manifest = {"query_id": query_id, "pool_count": len(selected), "h0_count": len(priority),
                "h1_count": target - len(priority), "allocation": allocation,
                "strata": {s: {"N_h": counts.get(s, 0), "n_h": quotas[s],
                           "inclusion_probability": quotas[s] / counts[s] if counts.get(s) else None} for s in GROUPS}}
    return selected, manifest


def development_pairs(rankings, test_ids, *, query_id, seed=43, count=10):
    frame = sorted(set().union(*(set(v) for v in rankings.values())) - set(test_ids))
    if len(frame) < count:
        raise ValueError("Insufficient engine candidates outside the test pool for development")
    chosen = sorted(rng_for(seed, query_id, "development").sample(frame, count))
    return [{"query_id": query_id, "candidate_column_id": oid, "split": "development",
             "frame_size": len(frame), "sample_size": count,
             "inclusion_probability": count / len(frame)} for oid in chosen]
