"""Plot exact-design confidence intervals from the completed-census CSV."""
import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from src.data.pipeline import sha256_file


def run(metrics, output):
    metrics, output = Path(metrics), Path(output)
    if output.exists():
        raise FileExistsError(output)
    rows = list(csv.DictReader(metrics.open(encoding="utf-8")))
    output.mkdir(parents=True, exist_ok=False)
    names = [("lexical", "Lessicale", "#112A41"), ("semantic", "Semantico", "#096E80"),
             ("hybrid", "Ibrido", "#B86122")]
    for rubric, title in (("joinability", "Joinabilità"), ("semantic_relevance", "Rilevanza semantica")):
        fig, axes = plt.subplots(2, 4, figsize=(16, 7.5), layout="constrained")
        fig.suptitle(f"{title} — metriche dopo il censimento delle top-10", fontsize=18, fontweight="bold")
        for i, k in enumerate((10, 20)):
            for col, (metric, label, maximum) in enumerate((("ndcg", "NDCG", 100),
                    ("precision", "Precision", 100), ("recall", "Recall nel pool", 25), ("f1", "F1 micro", 40))):
                ax = axes[i, col]
                for position, (engine, name, color) in enumerate(names):
                    r = next(r for r in rows if r["rubric"] == rubric and r["engine"] == engine and int(r["k"]) == k)
                    p, lo, hi = [100 * float(r[key]) for key in (metric, metric + "_low", metric + "_high")]
                    if math.isclose(lo, hi, abs_tol=1e-10):
                        ax.plot(p, position, "o", color=color, markersize=7)
                    else:
                        ax.errorbar(p, position, xerr=[[max(0, p-lo)], [max(0, hi-p)]],
                                    fmt="o", color=color, capsize=4, markersize=7, linewidth=1.8)
                    ax.annotate(f"{p:.1f}%", (p, position), xytext=(0, 11),
                                textcoords="offset points", ha="center", fontsize=10)
                ax.set_title(f"{label}@{k}", fontsize=13)
                ax.set_yticks(range(3), [name for _, name, _ in names])
                ax.set_ylim(2.6, -.65)
                ax.set_xlim(0, maximum)
                ax.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
                ax.grid(axis="x", alpha=.2)
                ax.spines[["top", "right", "left"]].set_visible(False)
        note = "Barre: IC almeno 95% simultanei entro rubrica. Nessuna barra per quantità esatte."
        if rubric == "joinability":
            note += " Precision: 19 query senza T07; altre metriche: 20."
        else:
            note += " Tutte le metriche: 20 query."
        fig.supxlabel(note, fontsize=10)
        for suffix in ("png", "svg"):
            fig.savefig(output / f"{rubric}.{suffix}", dpi=180)
        plt.close(fig)
    (output / "manifest.json").write_text(json.dumps(dict(metrics_sha256=sha256_file(metrics),
        artifacts={p.name: sha256_file(p) for p in output.iterdir() if p.suffix in ("png", "svg")}), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.metrics, args.output)
