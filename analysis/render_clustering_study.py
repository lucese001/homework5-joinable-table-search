"""Render aggregate M2a diagnostics without reading corpus, embeddings or services."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def render(report, output):
    output.mkdir(parents=True, exist_ok=False)
    parents = report["embedding_parents"]["candidates"]
    kg = report["kg"]["candidates"]
    children = report["embedding_children"]
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "white", "savefig.facecolor": "white"})
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
    ks = [r["k"] for r in parents]
    silhouette = [r["silhouette_mean"] for r in parents]
    axes[0, 0].plot(ks, silhouette, "o-", color="#1c6e8c")
    axes[0, 0].set(title="Embedding: held-out cosine silhouette", xlabel="Parent k", ylabel="Mean across 3 seeds")
    axes[0, 1].plot(ks, [r["ari_min"] for r in parents], "o-", color="#a3482c")
    axes[0, 1].axhline(.7, color="#333333", linestyle="--", label="Required minimum 0.70")
    axes[0, 1].set(title="Embedding: no admissible parent k", xlabel="Parent k", ylabel="Minimum pairwise ARI", ylim=(0, 1))
    axes[0, 1].legend(frameon=False)
    axes[1, 0].plot([r["resolution"] for r in kg], [r["modularity_mean_at_1"] for r in kg], "o-", color="#1c6e8c")
    axes[1, 0].set(title="KG: common modularity objective at resolution 1", xlabel="Optimized Leiden resolution", ylabel="Mean across 3 seeds")
    selected = [r["selected_k"] for r in children]
    axes[1, 1].bar(np.arange(1, len(children) + 1), selected, color=["#1c6e8c" if k > 1 else "#aaaaaa" for k in selected])
    axes[1, 1].set(title="Children of existing parents: diagnostic only", xlabel="Existing parent (roadmap report order)", ylabel="Selected children; 1 = no split", yticks=[1, 2, 3, 4], ylim=(0, 4.5))
    for ax in axes.flat:
        ax.grid(axis="y", alpha=.2)
    fig.suptitle("M2a — fixed sample; full corpus not evaluated", fontsize=14)
    fig.savefig(output / "overview.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), constrained_layout=True)
    axes[0].boxplot([r["seeds"][0]["sizes"]["sizes"] for r in parents], tick_labels=[str(k) for k in ks], whis=(0, 100))
    axes[0].axhline(25, linestyle="--", color="#a3482c", label="Minimum size 25")
    axes[0].set(yscale="log", xlabel="Parent k", ylabel="Tables per group (log scale)", title="Embedding group sizes, seed 42")
    axes[0].legend(frameon=False)
    axes[1].boxplot([r["seeds"][0]["sizes"]["sizes"] for r in kg], tick_labels=[str(r["resolution"]) for r in kg], whis=(0, 100))
    axes[1].set(yscale="log", xlabel="Leiden resolution", ylabel="Tables per community (log scale)", title="KG community sizes, seed 42")
    for ax in axes:
        ax.grid(axis="y", alpha=.2)
    fig.suptitle("M2a — distributions include all observed table groups", fontsize=13)
    fig.savefig(output / "sizes.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(json.loads(args.report.read_text(encoding="utf-8")), args.output)
