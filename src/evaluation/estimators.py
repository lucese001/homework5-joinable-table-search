"""Finite-population difference estimators and simultaneous design-based bounds.

Bounds depend only on the probability audit and its human labels, never on
the predictor or the location of a point estimate within an interval.
"""
import math

import numpy as np
from scipy.stats import hypergeom


def hypergeom_ci(M, m, x, alpha):
    if not (all(type(v) is int for v in (M, m, x)) and 0 <= x <= m <= M and 0 < alpha < 1):
        raise ValueError("Invalid hypergeometric inputs")
    if m == M:
        return x, x
    if m == 0:
        return 0, M
    K = np.arange(x, M - m + x + 1)
    accepted = K[(hypergeom.sf(x - 1, M, K, m) >= alpha / 2)
                 & (hypergeom.cdf(x, M, K, m) >= alpha / 2)]
    if not len(accepted):
        raise ArithmeticError("Empty confidence set")
    return int(accepted[0]), int(accepted[-1])


class AuditEstimator:
    """Aligned population arrays; -1 marks an unaudited human label."""

    def __init__(self, groups, human, prediction, alpha=0.05):
        self.groups = np.asarray(groups)
        self.human = np.asarray(human)
        self.prediction = np.asarray(prediction)
        if (self.groups.ndim != 1 or self.human.shape != self.groups.shape
                or self.prediction.shape != self.groups.shape or not len(self.groups)
                or not np.isin(self.human, [-1, 0, 1]).all()
                or not np.isin(self.prediction, [0, 1]).all() or not 0 < alpha < 1):
            raise ValueError("Aligned binary population and human audit required")
        self.observed = self.human >= 0
        self.strata = []
        names = sorted(set(groups))
        uncertain = sum(0 < np.sum((self.groups == g) & self.observed) < np.sum(self.groups == g)
                        for g in names)
        self.rho = np.zeros(len(groups))
        for g in names:
            mask = self.groups == g
            obs = mask & self.observed
            M, m, x = int(mask.sum()), int(obs.sum()), int(self.human[obs].sum())
            if not m:
                raise ValueError("Every nonempty stratum needs a probability audit")
            L, U = hypergeom_ci(M, m, x, alpha / max(1, uncertain))
            self.rho[mask] = m / M
            self.strata.append(dict(group=g, M=M, m=m, x=x, L=L, U=U,
                                    rho=m / M, alpha=alpha / max(1, uncertain) if m < M else 0))

    def weights(self, weights):
        w = np.asarray(weights, dtype=float)
        if w.shape != self.groups.shape or not np.isfinite(w).all() or (w < 0).any():
            raise ValueError("Finite nonnegative aligned weights required")
        return w

    def estimate(self, weights, method="ppi"):
        w = self.weights(weights)
        obs = self.observed
        if method == "llm":
            return float(w @ self.prediction)
        if method == "ht":
            return float(np.sum(w[obs] * self.human[obs] / self.rho[obs]))
        if method != "ppi":
            raise ValueError("Unknown estimator")
        return float(w @ self.prediction + np.sum(w[obs] *
                     (self.human[obs] - self.prediction[obs]) / self.rho[obs]))

    def bounds(self, weights):
        w = self.weights(weights)
        low = high = 0.0
        for s in self.strata:
            mask = self.groups == s["group"]
            obs = mask & self.observed
            unobs = np.sort(w[mask & ~self.observed])
            ell, u = max(0, s["L"] - s["x"]), min(len(unobs), s["U"] - s["x"])
            known = float(w[obs] @ self.human[obs])
            low += known + float(unobs[:ell].sum())
            high += known + (float(unobs[-u:].sum()) if u else 0)
        return [low, high]


def ideal_dcg(r, k):
    """Linear interpolation at fractional totals, clipped to the physical domain."""
    r = min(k, max(0.0, r))
    t = int(math.floor(r))
    return sum(1 / math.log2(j + 1) for j in range(1, t + 1)) + (
        (r - t) / math.log2(t + 2) if t < k else 0)


def ratio_bounds(numerator, denominator):
    ln, un = numerator
    ld, ud = denominator
    if ud == 0:
        return None
    return [ln / ud, min(1.0, un / ld) if ld > 0 else (1.0 if un > 0 else 0.0)]


def evaluate(estimator, query_ids, ranks, k):
    """One engine/k; raw and explicitly projected points, human design CIs."""
    query_ids, ranks = np.asarray(query_ids), np.asarray(ranks)
    if (query_ids.shape != estimator.groups.shape or ranks.shape != query_ids.shape
            or k < 1 or not np.isfinite(ranks).all() or (ranks < 0).any()
            or (ranks != np.floor(ranks)).any()):
        raise ValueError("Invalid query/rank arrays")
    queries = sorted(set(query_ids))
    for q in queries:
        present = ranks[(query_ids == q) & (ranks > 0)]
        if len(present) != len(set(present)):
            raise ValueError("Duplicate ranks within query")
    top = ((ranks > 0) & (ranks <= k)).astype(float)
    dcg = np.zeros(len(ranks))
    selected = top > 0
    dcg[selected] = 1 / np.log2(ranks[selected] + 1)
    denom = len(queries) * k
    rb, tb = estimator.bounds(np.ones(len(ranks))), estimator.bounds(top)
    ci = dict(precision=[v / denom for v in tb], pooled_recall=ratio_bounds(tb, rb),
              f1=[2 * tb[0] / (denom + rb[1]), min(1.0, 2 * tb[1] / (denom + rb[0]))])
    points = {}
    per_query = []
    for q in queries:
        mask = query_ids == q
        rq_bounds, dcg_bounds = estimator.bounds(mask.astype(float)), estimator.bounds(dcg * mask)
        ib = [ideal_dcg(v, k) for v in rq_bounds]
        nb = ratio_bounds(dcg_bounds, ib) if ib[0] > 0 else (
            [0.0, 1.0 if dcg_bounds[1] > 0 else 0.0] if ib[1] > 0 else [0.0, 0.0])
        item = dict(query_id=str(q), R_ci=rq_bounds, DCG_ci=dcg_bounds, ndcg_ci=nb, estimates={})
        positives = int(np.sum(estimator.human[mask] == 1))
        negatives = int(np.sum(estimator.human[mask] == 0))
        for method in ("llm", "ppi", "ht"):
            r = estimator.estimate(mask.astype(float), method)
            d = estimator.estimate(dcg * mask, method)
            # LLM-only does not use audited positives to alter its census metric.
            rp = min(int(mask.sum()) - negatives, max(positives, r)) if method != "llm" else r
            ideal = ideal_dcg(k if method != "llm" and
                              (positives >= k or rq_bounds[0] >= k) else r, k)
            projected_ideal = ideal_dcg(rp, k)
            raw = d / ideal if ideal > 0 else (0.0 if d == 0 and r == 0 else None)
            projected = min(projected_ideal, max(0.0, d)) / projected_ideal if projected_ideal else 0.0
            item["estimates"][method] = dict(R_raw=r, DCG_raw=d, ndcg_raw=raw,
                ndcg_projected=projected, unstable=(r < positives or r > int(mask.sum()) - negatives
                    or ideal == 0 and rq_bounds[1] > 0 or raw is None or raw < 0 or raw > 1)
                    if method != "llm" else False)
        per_query.append(item)
    ci["ndcg"] = [sum(q["ndcg_ci"][j] for q in per_query) / len(queries) for j in (0, 1)]
    for method in ("llm", "ppi", "ht"):
        r, t = estimator.estimate(np.ones(len(ranks)), method), estimator.estimate(top, method)
        rp = min(len(ranks), max(0.0, r))
        tp = min(denom, rp, max(0.0, t))
        ndcg_values = [q["estimates"][method]["ndcg_raw"] for q in per_query]
        points[method] = dict(R_raw=r, T_raw=t,
            precision=t / denom, pooled_recall=t / r if r > 0 else None,
            f1=2 * t / (denom + r) if denom + r > 0 else None,
            ndcg=sum(ndcg_values) / len(queries) if all(v is not None for v in ndcg_values) else None,
            projected=dict(precision=tp / denom, pooled_recall=tp / rp if rp else None,
                f1=2 * tp / (denom + rp),
                ndcg=sum(q["estimates"][method]["ndcg_projected"] for q in per_query) / len(queries)),
            unstable_queries=sum(q["estimates"][method]["unstable"] for q in per_query))
    return dict(k=k, queries=len(queries), returned=int(top.sum()), positions=denom,
                R_ci=rb, T_ci=tb, ci95_simultaneous=ci, estimates=points, per_query=per_query)
