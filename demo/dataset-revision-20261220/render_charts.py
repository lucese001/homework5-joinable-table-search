"""Render chart geometry; labels and narrative remain native Slides text."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parent
facts = json.loads((root / 'facts.json').read_text(encoding='utf-8'))
colors = ['#096E80', '#91BCCD', '#E97132', '#112A41']
for name, key in [('rows', 'rowBins'), ('columns', 'columnBins'), ('articles', 'articleBins')]:
    fig, ax = plt.subplots(figsize=(4, 4), dpi=250)
    fig.patch.set_alpha(0)
    ax.pie(facts[key], colors=colors, startangle=90, counterclock=False,
           wedgeprops={'edgecolor': 'white', 'linewidth': 0.45})
    ax.set_aspect('equal')
    ax.set_position([0.01, 0.01, 0.98, 0.98])
    fig.savefig(root / f'pie-{name}.png', transparent=True, dpi=250)
    fig.savefig(root / f'pie-{name}.svg', transparent=True)
    plt.close(fig)
