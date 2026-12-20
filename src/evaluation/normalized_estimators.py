"""Per-query capped recall (equivalently, normalized precision) on a fixed pool."""
import math

import numpy as np


def project_totals(R, T, population, returned, positives, negatives, top_positives, top_negatives):
    """Project R first, then T, into the region consistent with observed labels.

    Fractional totals remain fractional. No rounding, pseudo-labeling or CI clipping.
    """
    if not all(math.isfinite(v) for v in (R, T)):
        raise ValueError("Finite raw totals required")
    Rp = min(population - negatives, max(positives, R))
    outside_capacity = population - returned - (negatives - top_negatives)
    low = max(top_positives, Rp - outside_capacity)
    high = min(returned - top_negatives, Rp - (positives - top_positives))
    if low > high + 1e-10:
        raise ValueError("Inconsistent observed query/top labels")
    return float(Rp), float(min(high, max(low, T)))


def capped_bounds(T_bounds, R_bounds, k):
    """Human-event bounds conditional on a query having at least one relevant item."""
    if R_bounds[1] == 0:
        return None
    lower = T_bounds[0] / min(k, R_bounds[1])
    upper = min(1.0, T_bounds[1] / min(k, max(1.0, R_bounds[0])))
    return [float(lower), float(upper)]


def macro_bounds(known_positive, unknown_zero):
    """Conservative mean over truly positive queries, excluding truly empty ones.

    Unknown-zero queries can belong or not belong to that mean. For each
    possible count, sorted endpoints bound every subset of that size.
    """
    if not known_positive and not unknown_zero:
        return None
    n = len(known_positive)
    lows = sorted(x[0] for x in unknown_zero)
    highs = sorted((x[1] for x in unknown_zero), reverse=True)
    low_candidates, high_candidates = [], []
    for m in range(0 if n else 1, len(unknown_zero) + 1):
        low_candidates.append((sum(x[0] for x in known_positive) + sum(lows[:m])) / (n + m))
        high_candidates.append((sum(x[1] for x in known_positive) + sum(highs[:m])) / (n + m))
    return [min(low_candidates), max(high_candidates)]


def evaluate_normalized(estimator, query_ids, ranks, k):
    qids, ranks = np.asarray(query_ids), np.asarray(ranks, dtype=float)
    if (qids.shape != estimator.groups.shape or ranks.shape != qids.shape
            or type(k) is not int or k < 1 or not np.isfinite(ranks).all()
            or (ranks < 0).any() or (ranks != np.floor(ranks)).any()):
        raise ValueError("Aligned integer ranks and positive k required")
    top = (ranks > 0) & (ranks <= k)
    per_query, known_intervals, uncertain_intervals = [], [], []
    for q in sorted(set(query_ids)):
        mask = qids == q
        present = ranks[mask & (ranks > 0)]
        if len(present) != len(set(present)):
            raise ValueError("Duplicate ranks within query")
        selected = mask & top
        Rb, Tb = estimator.bounds(mask.astype(float)), estimator.bounds(selected.astype(float))
        interval = capped_bounds(Tb, Rb, k)
        positive = int(np.sum(estimator.human[mask] == 1))
        negative = int(np.sum(estimator.human[mask] == 0))
        top_positive = int(np.sum(estimator.human[selected] == 1))
        top_negative = int(np.sum(estimator.human[selected] == 0))
        status = "known_positive" if Rb[0] >= 1 else ("known_empty" if Rb[1] == 0 else "possibly_empty")
        if status == "known_positive":
            known_intervals.append(interval)
        elif status == "possibly_empty":
            uncertain_intervals.append(interval)
        item = dict(query_id=str(q), population=int(mask.sum()), returned=int(selected.sum()),
                    observed_positives=positive, observed_negatives=negative,
                    observed_top_positives=top_positive, observed_top_negatives=top_negative,
                    R_ci=Rb, T_ci=Tb, eligibility=status, normalized_ci95=interval, estimates={})
        for method in ("llm", "ppi", "ht"):
            R, T = estimator.estimate(mask.astype(float), method), estimator.estimate(selected.astype(float), method)
            # An automatic census is evaluated against its own labels, without human projection.
            Rp, Tp = (R, T) if method == "llm" else project_totals(
                R, T, int(mask.sum()), int(selected.sum()), positive, negative, top_positive, top_negative)
            saturated = method != "llm" and Rb[0] >= k
            denominator = k if saturated else min(k, R)
            raw = T / denominator if denominator > 0 else None
            projected = Tp / min(k, Rp) if Rp > 0 else None
            item["estimates"][method] = dict(R_raw=R, T_raw=T, R_projected=Rp, T_projected=Tp,
                denominator_raw=denominator, normalized_raw=raw, normalized_projected=projected,
                totals_projected=(not math.isclose(R, Rp, abs_tol=1e-10) or not math.isclose(T, Tp, abs_tol=1e-10)),
                unstable=(method != "llm" and (R < positive or R > int(mask.sum()) - negative
                    or T < top_positive or T > int(selected.sum()) - top_negative
                    or raw is None and status != "known_empty" or raw is not None and not 0 <= raw <= 1)))
        per_query.append(item)
    estimates = {}
    for method in ("llm", "ppi", "ht"):
        # LLM eligibility belongs to its own complete binary census; human methods
        # exclude certified-empty queries. Unresolved raw ratios never disappear silently.
        eligible = [q for q in per_query if (q["estimates"][method]["R_raw"] > 0 if method == "llm"
                                            else q["eligibility"] != "known_empty")]
        raw = [q["estimates"][method]["normalized_raw"] for q in eligible]
        projected = [q["estimates"][method]["normalized_projected"] for q in eligible]
        available = [v for v in projected if v is not None]
        unresolved_positive = any(q["eligibility"] == "known_positive" and
                                  q["estimates"][method]["normalized_projected"] is None for q in eligible)
        estimates[method] = dict(normalized_raw=sum(raw) / len(raw) if raw and all(v is not None for v in raw) else None,
            normalized_projected=sum(available) / len(available) if available and not unresolved_positive else None,
            raw_eligible_queries=len(eligible), projected_eligible_queries=len(available),
            unresolved_raw_queries=sum(v is None for v in raw),
            projected_queries=sum(q["estimates"][method]["totals_projected"] for q in per_query),
            unstable_queries=sum(q["estimates"][method]["unstable"] for q in per_query))
    interval = macro_bounds(known_intervals, uncertain_intervals)
    if interval is not None:
        # Capped macro recall is at least ordinary macro precision. Keep the
        # cross-query information in the original global top-k bounds.
        interval[0] = max(interval[0], estimator.bounds(top.astype(float))[0] / (len(per_query) * k))
        if len(known_intervals) == len(per_query):
            saturated = {q["query_id"] for q in per_query if q["R_ci"][0] >= k}
            saturated_top = top & np.isin(qids, list(saturated))
            sb = estimator.bounds(saturated_top.astype(float))
            rest = [q["normalized_ci95"] for q in per_query if q["query_id"] not in saturated]
            interval[0] = max(interval[0], (sb[0] / k + sum(b[0] for b in rest)) / len(per_query))
            interval[1] = min(interval[1], (sb[1] / k + sum(b[1] for b in rest)) / len(per_query))
    return dict(k=k, queries=len(per_query),
        known_positive_queries=sum(q["eligibility"] == "known_positive" for q in per_query),
        known_empty_queries=sum(q["eligibility"] == "known_empty" for q in per_query),
        possibly_empty_queries=sum(q["eligibility"] == "possibly_empty" for q in per_query),
        normalized_ci95_simultaneous=interval,
        possible_all_queries_empty=not bool(known_intervals), estimates=estimates, per_query=per_query)
