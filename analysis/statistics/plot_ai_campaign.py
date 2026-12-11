"""Plot measured probe cost and confirmed joins, never run retrieval or infer keys."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from experiments.ai_common import bundle, checked_bundle, load, sha


def render(campaign, output, measurement=None, joins=None):
    meta = checked_bundle(campaign)
    queries = load(Path(campaign) / 'queries.json')
    if not measurement and not joins:
        raise ValueError('Provide measured retrieval or confirmed joins')
    artifacts = {}
    for name, path in (('measurement', measurement), ('joins', joins)):
        if path:
            saved = checked_bundle(path)
            if (saved['campaign_id'] != meta['campaign_id']
                    or saved['campaign_manifest_sha256'] != sha(Path(campaign) / 'manifest.json')):
                raise ValueError('Measured results belong to a different campaign')
            artifacts[name] = sha(Path(path) / 'manifest.json')
    with bundle(output, {'kind': 'ai-chat-figures', 'campaign_id': meta['campaign_id'],
                         'campaign_manifest_sha256': sha(Path(campaign) / 'manifest.json'),
                         'measured_inputs': artifacts}, inputs=[campaign, *(p for p in (measurement, joins) if p)]) as stage:
        def save(fig, name, note):
            fig.text(.02,.015, note + '\nSnapshot: ' + meta['generation'], fontsize=8)
            fig.tight_layout(rect=(0,.13,1,1))
            for ext in ('svg', 'png'):
                fig.savefig(stage / f'{name}.{ext}', dpi=150)
            plt.close(fig)
        if measurement:
            measured = load(Path(measurement) / 'measurements.json')
            by_query = {q['query_id']: q for q in queries}
            fig, ax = plt.subplots(figsize=(11,6))
            for band, color in zip(('1-5','6-20','21+'), ('#277b9e','#bc7140','#54865b')):
                points = [(r['postings_read'],r['elapsed_ms']) for q in measured
                          if by_query[q['query_id']]['cardinality_band']==band for r in q['repetitions']]
                if points:
                    ax.scatter([p[0] for p in points],[p[1] for p in points],label=band,color=color,alpha=.5)
            ax.set(xscale='log',xlabel='Appartenenze lette (scala log)',ylabel='Latenza backend (ms)',
                   title='Una query breve può costare più di una lunga?')
            if ax.collections:
                ax.legend(title='Distinti query')
            save(fig,'P01_latency','Unità: ripetizione completata; cache non controllata; errori nel report separato.')
            for measured_query in measured:
                query = by_query[measured_query['query_id']]
                contributions = query['posting_contributions']
                top = contributions[:10]
                tail = sum(r['df'] for r in contributions[10:])
                if sum(r['df'] for r in contributions) != query['expected_postings']:
                    raise ValueError('Posting contributions do not reconcile')
                labels = [r['value'].replace('\n',' ↵ ')[:50] for r in top] + (['Altri valori'] if tail else [])
                counts = [r['df'] for r in top] + ([tail] if tail else [])
                fig, ax = plt.subplots(figsize=(12,6))
                ax.barh(labels[::-1],counts[::-1],color='#277b9e')
                ax.set(xlabel='Appartenenze attese',title=f"Quali valori pesano sul probe {query['query_id']}?")
                save(fig,f"P02_{query['query_id']}_contributions",
                     f"Unità: valore della query. Etichette abbreviate; coda aggregata. Totale W={query['expected_postings']}; include la sorgente.")
        if joins:
            data = load(Path(joins) / 'joins.json')
            fig, ax = plt.subplots(figsize=(11,6))
            for components in sorted({len(r['keys']) for r in data}):
                points = [r for r in data if len(r['keys'])==components and r['distinct_coverage'] is not None
                          and r['multiplication'] is not None]
                ax.scatter([r['distinct_coverage'] for r in points],[r['multiplication'] for r in points],
                           label=f'{components} componenti')
            ax.set(xlabel='Quota di chiavi distinte abbinate',ylabel='Righe left join / righe sorgente',
                   title='La copertura distingue i join che moltiplicano le righe?')
            if ax.collections:
                ax.legend()
            save(fig,'P03_join','Unità: coppia con chiavi confermate; conteggi completi; rapporti N/A esclusi e conservati negli aggregati.')
            grouped = {}
            for row in data:
                grouped.setdefault(row['pair_id'], {})[len(row['keys'])] = row
            comparable = [(pid, g) for pid,g in grouped.items() if 1 in g and any(n>1 for n in g)]
            if comparable:
                fig,ax=plt.subplots(figsize=(12,6))
                labels=[]; single=[]; composite=[]
                for pid,g in comparable:
                    n=min(k for k in g if k>1)
                    if g[1]['multiplication'] is not None and g[n]['multiplication'] is not None:
                        labels.append(pid[:10]); single.append(g[1]['multiplication']);composite.append(g[n]['multiplication'])
                ax.bar([i-.2 for i in range(len(labels))],single,width=.4,label='Singola')
                ax.bar([i+.2 for i in range(len(labels))],composite,width=.4,label='Composta')
                ax.set_xticks(range(len(labels)),labels,rotation=45)
                ax.set(ylabel='Fattore di moltiplicazione',title='Che cosa cambia confermando una chiave composta?')
                ax.legend()
                save(fig,'P04_composite','Stesse coppie di tabelle e popolazioni complete; componenti applicate alla stessa coppia di righe.')
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign',type=Path)
    parser.add_argument('--measurement',type=Path)
    parser.add_argument('--joins',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(render(args.campaign,args.output,args.measurement,args.joins))


if __name__=='__main__':
    main()
