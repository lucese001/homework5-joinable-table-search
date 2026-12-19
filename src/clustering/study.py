"""Offline development study: fixed held-out IDs, three seeds, no activation."""

from contextlib import contextmanager
from datetime import datetime, timezone
from itertools import combinations
from math import ceil
import threading
from time import perf_counter

import numpy as np
import psutil
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.metrics.pairwise import cosine_distances

from src.clustering.algorithms import unit


def preflight(resources, *, minimum_ram, minimum_disk, path, available_ram=None, available_disk=None):
    available_ram = psutil.virtual_memory().available if available_ram is None else available_ram
    available_disk = psutil.disk_usage(str(path)).free if available_disk is None else available_disk
    reasons = []
    if available_ram < minimum_ram:
        reasons.append("insufficient_available_ram")
    if available_disk < minimum_disk:
        reasons.append("insufficient_available_disk")
    return {"created_at_utc": datetime.now(timezone.utc).isoformat(), "status": "blocked" if reasons else "ready",
            "available_ram_bytes": available_ram, "required_available_ram_bytes": minimum_ram,
            "available_disk_bytes": available_disk, "required_available_disk_bytes": minimum_disk,
            "resources": resources, "reasons": reasons}


def heldout_split(n, fraction, seed, cap):
    """Fixed IDs before each grid, with bounded quadratic scoring memory."""
    if n < 1 or not 0 < fraction < 1 or cap < 1:
        raise ValueError("Invalid held-out split")
    permutation = np.random.default_rng(seed).permutation(n)
    count = min(cap, max(1, int(n * fraction)))
    return permutation[count:], permutation[:count]


class Budget:
    def __init__(self, resources):
        self.resources = resources
        self.started = perf_counter()
        self.process = psutil.Process()
        self.peak = 0

    def check(self):
        self.peak = max(self.peak, self.process.memory_info().rss)
        if self.peak > self.resources["max_rss_bytes"]:
            raise RuntimeError("RSS budget exceeded")
        if perf_counter() - self.started > self.resources["max_seconds"]:
            raise RuntimeError("Time budget exceeded")

    @contextmanager
    def measure(self):
        started = perf_counter()
        stop = threading.Event()
        measurement = {"peak_rss_bytes": self.process.memory_info().rss}
        def watch():
            while not stop.wait(.05):
                measurement["peak_rss_bytes"] = max(measurement["peak_rss_bytes"], self.process.memory_info().rss)
        worker = threading.Thread(target=watch, daemon=True)
        worker.start()
        try:
            yield measurement
        finally:
            stop.set()
            worker.join()
            measurement["peak_rss_bytes"] = max(measurement["peak_rss_bytes"], self.process.memory_info().rss)
            measurement["seconds"] = perf_counter() - started
            self.peak = max(self.peak, measurement["peak_rss_bytes"])
        self.check()


def sizes(labels, groups=None, population=None):
    labels = np.asarray(labels, dtype=int)
    assigned = labels[labels >= 0]
    _, counts = np.unique(assigned, return_counts=True)
    groups = len(counts) if groups is None else groups
    counts = np.sort(np.pad(counts, (0, groups - len(counts))))
    population = len(labels) if population is None else population
    total = int(counts.sum())
    quantiles = np.percentile(counts, [0, 10, 50, 90, 100]).tolist() if len(counts) else [0.] * 5
    gini = (float(np.dot(2 * np.arange(1, groups + 1) - groups - 1, counts) / (groups * total))
            if groups and total else 0.)
    return {"groups": groups, "sizes": counts.tolist(), "minimum": quantiles[0], "p10": quantiles[1],
            "median": quantiles[2], "p90": quantiles[3], "maximum": quantiles[4],
            "small_groups": int((counts < 25).sum()), "small_fraction": float((counts < 25).mean()) if groups else 0.,
            "empty_groups": int((counts == 0).sum()), "assigned": total, "population": population,
            "coverage": total / population if population else 0.,
            "max_over_mean": float(counts.max() * groups / total) if total else 0., "gini": gini}


def stability(labels_by_seed, evaluation):
    pairs = [{"seeds": [left, right], "ari": float(adjusted_rand_score(
        labels_by_seed[left][evaluation], labels_by_seed[right][evaluation]))}
        for left, right in combinations(sorted(labels_by_seed), 2)]
    return pairs, min((pair["ari"] for pair in pairs), default=None)


def choose(candidates, quality="silhouette_mean"):
    eligible = [row for row in candidates if row["accepted"] and row.get(quality) is not None]
    return max(eligible, key=lambda row: (row[quality], row["ari_min"], -row["k"])) if eligible else None


def sweep(matrix, training, evaluation, ks, seeds, constraints, estimator_options, budget):
    matrix = unit(matrix)
    training = np.asarray(training, dtype=int)
    evaluation = np.asarray(evaluation, dtype=int)
    if len(set(seeds)) < 3 or len(seeds) != len(set(seeds)):
        raise ValueError("At least three distinct seeds required")
    if (len(set(training) & set(evaluation)) or len(training) + len(evaluation) != len(matrix)
            or set(training) | set(evaluation) != set(range(len(matrix)))):
        raise ValueError("Training/evaluation must be a disjoint exhaustive partition")
    minimum_size = max(constraints["minimum_size_absolute"], ceil(len(matrix) / constraints["minimum_size_denominator"]))
    distances = cosine_distances(matrix[evaluation]) if len(evaluation) else np.empty((0, 0))
    if len(evaluation):
        np.fill_diagonal(distances, 0.)
    results, assignments = [], {}
    for k in ks:
        row = {"k": k, "minimum_size_required": minimum_size, "seeds": [], "accepted": False, "reasons": []}
        if k < 2 or k > len(training) or k * minimum_size > len(matrix) or k >= len(evaluation):
            row["reasons"] = ["insufficient_training_evaluation_or_size"]
            results.append(row)
            continue
        print(f"k={k}, tables={len(matrix)}", flush=True)
        labels_by_seed = {}
        with budget.measure() as resources:
            for seed in seeds:
                with budget.measure() as seed_resources:
                    model = MiniBatchKMeans(n_clusters=k, random_state=seed, **estimator_options).fit(matrix[training])
                    if np.any(np.linalg.norm(model.cluster_centers_, axis=1) == 0):
                        row["reasons"].append("zero_centroid")
                        break
                    centers = unit(model.cluster_centers_)
                    labels = (matrix @ centers.T).argmax(axis=1)
                    labels_by_seed[seed] = labels
                    summary = sizes(labels, k)
                    evaluated = labels[evaluation]
                    represented = len(np.unique(evaluated))
                    score = float(silhouette_score(distances, evaluated, metric="precomputed")) if 1 < represented < len(evaluation) else None
                    row["seeds"].append({"seed": seed, "sizes": summary, "silhouette": score,
                                         "evaluation_groups": represented, "resources": seed_resources})
        row["resources"] = resources
        if len(labels_by_seed) == len(seeds):
            row["ari_pairs"], row["ari_min"] = stability(labels_by_seed, evaluation)
            scores = [seed["silhouette"] for seed in row["seeds"]]
            row["silhouette_mean"] = float(np.mean(scores)) if None not in scores else None
            if any(seed["sizes"]["minimum"] < minimum_size for seed in row["seeds"]):
                row["reasons"].append("minimum_size")
            if any(seed["sizes"]["coverage"] < constraints["minimum_coverage"] for seed in row["seeds"]):
                row["reasons"].append("coverage")
            if any(seed["evaluation_groups"] != k for seed in row["seeds"]):
                row["reasons"].append("missing_evaluation_groups")
            if row["silhouette_mean"] is None or row["silhouette_mean"] <= 0 or row["silhouette_mean"] < constraints["minimum_silhouette"]:
                row["reasons"].append("silhouette")
            if row["ari_min"] < constraints["minimum_ari"]:
                row["reasons"].append("stability")
            assignments[k] = labels_by_seed
            row["accepted"] = not row["reasons"]
        results.append(row)
    return results, assignments
