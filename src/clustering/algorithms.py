"""Fit community and semantic partitions and derive display coordinates."""

from collections import Counter, defaultdict
from math import log2
from random import Random
import re

import numpy as np


SEED = 42
STOP = set("a an and are as at by for from in is of on or table the to with this that these data list name "
           "year date number total title type column columns all information value use notes note ref references "
           "source sources link links details description".split())


def unit(values):
    matrix = np.asarray(values, dtype=np.float32)
    if matrix.ndim != 2 or not np.isfinite(matrix).all():
        raise ValueError("Vettori del campione non validi.")
    lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
    if (lengths == 0).any() or not np.isfinite(lengths).all():
        raise ValueError("Il campione contiene vettori a norma nulla o non finita.")
    return matrix / lengths


def positions(values):
    """Project onto two principal axes, with stable orientation and common scale."""
    matrix = np.asarray(values, dtype=np.float64)
    if len(matrix) < 2:
        return [(0., 0.)] * len(matrix)
    centered = matrix - matrix.mean(axis=0)
    _, _, directions = np.linalg.svd(centered, full_matrices=False)
    axes = directions[:2].copy()
    for axis in axes:
        if axis[np.argmax(np.abs(axis))] < 0:
            axis *= -1
    return scaled(centered @ axes.T)


def scaled(points):
    coords = np.asarray(points, dtype=np.float64)
    if not len(coords):
        return []
    coords = coords - (coords.max(axis=0) + coords.min(axis=0)) / 2
    extent = np.max(np.abs(coords))
    if extent > 1e-10:
        coords /= extent
    else:
        coords.fill(0)
    return [tuple(round(float(value), 6) for value in point) for point in coords]


def semantic_partition(vectors):
    from sklearn.cluster import MiniBatchKMeans
    from sklearn.metrics import silhouette_score

    n = len(vectors)
    if n < 3 or not (vectors != vectors[0]).any():
        return np.zeros(n, dtype=int), np.ones(n), [(0., 0.)], {}
    candidates = [k for k in (16, 24, 32) if k <= n // 2] or [2]
    sample = np.sort(np.random.default_rng(SEED).choice(n, min(n, 1024), replace=False))
    # Keep model selection reproducible and score only the fixed evaluation IDs.
    scores = {}
    best = None
    for k in candidates:
        model = MiniBatchKMeans(n_clusters=k, batch_size=512, n_init=5, random_state=SEED)
        model.fit(vectors)
        centers = model.cluster_centers_
        centers = centers[np.linalg.norm(centers, axis=1) > 0]
        if not len(centers):
            continue
        centers = unit(centers)
        labels = np.empty(n, dtype=np.intp)
        strengths = np.empty(n, dtype=np.float32)
        for start in range(0, n, 8192):
            batch = slice(start, start + 8192)
            similarities = vectors[batch] @ centers.T
            labels[batch] = similarities.argmax(axis=1)
            strengths[batch] = similarities.max(axis=1)
        used, labels = np.unique(labels, return_inverse=True)
        evaluated = labels[sample]
        score = (float(silhouette_score(vectors[sample], evaluated, metric="cosine"))
                 if 1 < len(set(evaluated)) < len(sample) else -1.)
        scores[str(k)] = round(score, 6)
        if best is None or score > best[0]:
            best = score, labels, strengths, centers[used]
    if best is None:
        return np.zeros(n, dtype=int), np.zeros(n), [(0., 0.)], scores
    _, labels, strengths, centers = best
    return labels, strengths, positions(centers), scores


def communities(table_ids, relations):
    import igraph as ig

    # Drop dangling anchors in this sample. A repeated link within a table
    # remains one observation and cannot give that table a community by itself.
    incidence = defaultdict(set)
    for table, anchor, _, _ in relations:
        incidence[anchor].add(table)
    retained = [edge for edge in relations if len(incidence[edge[1]]) > 1]
    connected = {table for table, _, _, _ in retained}
    if not connected:
        return {}, Counter(), {}, Counter(), {}
    tables = sorted(connected)
    anchors = sorted({anchor for _, anchor, _, _ in retained})
    indices = {vertex: index for index, vertex in enumerate(tables + anchors)}
    pairs = Counter()
    for table, anchor, _, weight in retained:
        pairs[indices[table], indices[anchor]] += weight
    graph = ig.Graph(n=len(indices), edges=list(pairs), directed=False)
    ig.set_random_number_generator(Random(SEED))
    try:
        labels = graph.community_leiden(objective_function="modularity", weights=list(pairs.values()),
                                        resolution=1., n_iterations=4).membership
    finally:
        ig.set_random_number_generator(None)
    membership = {table: labels[indices[table]] for table in table_ids if table in connected}
    valid = set(membership.values())
    strengths, bridges = Counter(), Counter()
    evidence, terms = defaultdict(Counter), defaultdict(set)
    for table, anchor, kind, weight in retained:
        group = membership[table]
        peer = labels[indices[anchor]]
        evidence[group][kind] += 1
        if group == peer:
            strengths[table] += weight
            terms[table].update(phrases(anchor[1]))
        elif peer in valid:
            bridges[tuple(sorted((group, peer)))] += 1
    return membership, strengths, evidence, bridges, terms


def weight(kind, degree=1):
    return {"link": 1., "source": .5, "header": .25 / log2(degree + 1)}[kind]


def words(text):
    return {token for token in re.findall(r"[^\W\d_]{3,}", text.casefold()) if token not in STOP}


def phrases(text):
    phrases = (" ".join(part.split()) for part in text.replace("_", " ").casefold().split("|"))
    return {phrase for phrase in phrases if words(phrase)}


def keywords(groups, terms):
    """Rank by within-cluster support and corpus specificity."""
    corpus = Counter(term for values in terms.values() for term in values)
    result = {}
    for group, items in groups.items():
        counts = Counter(term for item in items for term in terms.get(item, ()))
        result[group] = sorted(counts, key=lambda term: (
            -counts[term] * log2(1 + counts[term] * len(terms) / (len(items) * corpus[term])),
            -counts[term], term))[:6]
    return result
