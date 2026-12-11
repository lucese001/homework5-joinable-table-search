"""Additional figures only: historical reports or one verified lexical snapshot.

Never builds data/indexes, activates a generation, runs searches or edits overview.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import platform
import subprocess
from urllib.parse import unquote, urlsplit

import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024**2):
            result.update(chunk)
    return result.hexdigest()


def report_aggregates(path):
    """Use explicit full-report totals; no invented tail or new raw validation."""
    report = json.loads(path.read_text(encoding='utf-8'))
    t = report['totals']
    if report['scope'] != 'full' or t['invariant_failures']:
        raise ValueError('Expected a reconciled historical full report')
    if (t['input_lines'] != t['accepted_tables'] + t['rejected_tables']
            or t['columns'] != t['empty_columns'] + t['nonempty_columns']
            or t['columns'] != t['unique_column_ids']):
        raise ValueError('Historical report totals do not reconcile')
    top = report['top_values']
    frequencies = [row['document_frequency'] for row in top]
    if (len({row['value'] for row in top}) != len(top)
            or frequencies != sorted(frequencies, reverse=True)
            or any(v <= 0 or v > t['nonempty_columns'] for v in frequencies)
            or sum(frequencies) > t['distinct_memberships']):
        raise ValueError('Invalid top-value frequencies')
    running, concentration = 0, []
    for rank, frequency in enumerate(frequencies, 1):
        running += frequency
        concentration.append([rank, running / t['distinct_memberships']])
    return {'scope': 'historical-full-report', 'raw_sha256': report['provenance']['corpus_sha256'],
            'totals': t, 'issues_nonexclusive': report['issues'],
            'concentration_top_only': concentration,
            'concentration_denominator': t['distinct_memberships'],
            'limits': ['Historical report only; underlying Parquet and index not revalidated.',
                       'Concentration covers only reported top values, not the vocabulary tail.']}


def link_article(href):
    if not isinstance(href, str) or not href.strip() or href.startswith('#'):
        return None
    href = href.strip()
    if href.startswith('//'):
        href = 'https:' + href
    url = urlsplit(href)
    if url.scheme or url.netloc:
        if url.netloc.lower() not in {'en.wikipedia.org', 'dbpedia.org'}:
            return None
        prefix = '/wiki/' if url.netloc.lower() == 'en.wikipedia.org' else '/resource/'
        if not url.path.startswith(prefix):
            return None
        title = url.path[len(prefix):]
    else:
        title = url.path.removeprefix('/wiki/')
    return unquote(title).replace('_', ' ').strip().casefold() or None


def rows(db, sql):
    cursor = db.execute(sql)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def snapshot_aggregates(db, manifest, *, seed=42, per_stratum=2, coordinates_verified=False,
                        costs_precomputed=False):
    """Aggregate bounded outputs in DuckDB; caller supplies r/t/c/x/f views."""
    totals = rows(db, '''SELECT count(*) input_lines, count(*) FILTER(WHERE accepted) accepted_tables,
        count(*) FILTER(WHERE NOT accepted) rejected_tables FROM r''')[0]
    totals.update(rows(db, '''SELECT count(*) AS "columns", count(DISTINCT column_id) unique_column_ids,
        count(*) FILTER(WHERE non_null_count>0) nonempty_columns,
        count(*) FILTER(WHERE non_null_count=0) empty_columns,
        coalesce(sum(distinct_count),0)::BIGINT distinct_memberships FROM c''')[0])
    saved = manifest['totals']
    for key in ('input_lines', 'accepted_tables', 'rejected_tables', 'columns', 'distinct_memberships'):
        if totals[key] != saved[key]:
            raise ValueError(f'Snapshot count mismatch: {key}')
    if totals['unique_column_ids'] != totals['columns']:
        raise ValueError('Duplicate column IDs')
    vocab, memberships = db.execute('SELECT count(*), coalesce(sum(df),0) FROM f').fetchone()
    if memberships != totals['distinct_memberships']:
        raise ValueError('Frequencies and column memberships disagree')
    totals['vocabulary'] = vocab
    table_count, slots = db.execute('SELECT count(*), coalesce(sum(row_count*column_count),0) FROM t').fetchone()
    if table_count != totals['accepted_tables']:
        raise ValueError('Accepted table count mismatch')
    # Distinct coordinates, never the number of repeated records, define density.
    if coordinates_verified:
        observed = unique_positions = db.execute('SELECT count(*) FROM x').fetchone()[0]
    else:
        observed, unique_positions = db.execute('''SELECT count(*),
            count(DISTINCT (table_id,column_index,row_index)) FROM x''').fetchone()
    if observed != unique_positions or observed > slots:
        raise ValueError('Duplicate/out-of-grid cell coordinates')
    bad = db.execute('''SELECT count(*) FROM x LEFT JOIN t USING(table_id)
        WHERE t.table_id IS NULL OR row_index<0 OR row_index>=row_count
        OR column_index<0 OR column_index>=column_count''').fetchone()[0]
    if bad:
        raise ValueError('Cells outside declared grid')
    if db.execute('''SELECT count(*) FROM c WHERE distinct_count>non_null_count
        OR non_null_count+null_count+header_count<>row_count
        OR missing_cell_count+missing_text_count+json_null_count+blank_count<>null_count''').fetchone()[0]:
        raise ValueError('Column denominators do not reconcile')
    db.execute('''CREATE TEMP TABLE eligible AS SELECT *,
        non_null_count::DOUBLE/nullif(row_count-header_count,0) coverage,
        distinct_count::DOUBLE/nullif(non_null_count,0) uniqueness FROM c''')
    shape = rows(db, '''SELECT floor(log2(row_count))::INTEGER row_bin,
        floor(log2(column_count))::INTEGER column_bin, count(*) n
        FROM t GROUP BY ALL ORDER BY row_bin,column_bin''')
    stats = rows(db, '''SELECT 'rows' metric, avg(row_count) mean, quantile_cont(row_count,.5) median,
        quantile_cont(row_count,.9) p90, quantile_cont(row_count,.95) p95,
        quantile_cont(row_count,.99) p99, max(row_count) maximum FROM t
        UNION ALL SELECT 'columns',avg(column_count),quantile_cont(column_count,.5),
        quantile_cont(column_count,.9),quantile_cont(column_count,.95),quantile_cont(column_count,.99),
        max(column_count) FROM t''')
    dimensions = rows(db, '''WITH observed AS (SELECT table_id,count(*) occupied,
        max(row_index)+1 rows_observed,max(column_index)+1 columns_observed FROM x GROUP BY table_id)
        SELECT count(*) FILTER(WHERE coalesce(rows_observed,0)<>row_count) row_extent_differs,
        count(*) FILTER(WHERE coalesce(columns_observed,0)<>column_count) column_extent_differs,
        avg(coalesce(occupied,0)::DOUBLE/nullif(row_count*column_count,0)) mean_physical_density,
        count(*) FILTER(WHERE row_count*column_count=0) undefined_density
        FROM t LEFT JOIN observed USING(table_id)''')[0]
    density = rows(db, '''WITH counts AS (SELECT table_id,count(*) occupied FROM x GROUP BY table_id)
        SELECT least(9,floor(coalesce(occupied,0)::DOUBLE/(row_count*column_count)*10))::INTEGER density_bin,
        count(*) n FROM t LEFT JOIN counts USING(table_id) WHERE row_count*column_count>0
        GROUP BY density_bin ORDER BY density_bin''')
    rejections = rows(db, '''SELECT reason,count(*) n FROM
        (SELECT unnest(issues) reason FROM r WHERE NOT accepted) GROUP BY reason ORDER BY reason''')
    rejection_reasons = {r['reason']: r['n'] for r in rejections}
    states = rows(db, '''SELECT CASE WHEN is_header THEN 'header' ELSE text_status END state,
        count(*) n FROM x GROUP BY state ORDER BY state''')
    if any(row['state'] not in {'header','present','missing_field','json_null','blank'} for row in states):
        raise ValueError('Unknown cell state')
    states.append({'state': 'absent', 'n': slots - observed})
    if sum(row['n'] for row in states) != slots:
        raise ValueError('Physical states do not partition declared positions')
    key_map = rows(db, '''SELECT least(9,floor(coverage*10))::INTEGER coverage_bin,
        least(9,floor(uniqueness*10))::INTEGER uniqueness_bin,count(*) n
        FROM eligible WHERE coverage IS NOT NULL AND uniqueness IS NOT NULL
        GROUP BY ALL ORDER BY coverage_bin,uniqueness_bin''')
    categories = rows(db, '''SELECT CASE WHEN non_null_count=0 THEN 'empty'
        WHEN distinct_count=1 THEN 'constant' WHEN uniqueness>=.95 THEN 'near_unique'
        WHEN uniqueness<=.2 THEN 'repetitive' ELSE 'other' END category,count(*) n
        FROM eligible GROUP BY category ORDER BY category''')
    undefined = rows(db, '''SELECT count(*) FILTER(WHERE coverage IS NULL) coverage,
        count(*) FILTER(WHERE uniqueness IS NULL) uniqueness FROM eligible''')[0]
    # Group equal df instead of materializing millions of vocabulary ranks in Python.
    concentration = rows(db, '''WITH groups AS (SELECT df,count(*) n FROM f GROUP BY df)
        SELECT df,sum(n) OVER(ORDER BY df DESC)::BIGINT values_seen,
        sum(n*df) OVER(ORDER BY df DESC)::BIGINT memberships_seen
        FROM groups ORDER BY df DESC''')
    db.create_function('link_article', link_article, ['VARCHAR'], 'VARCHAR', null_handling='special')
    db.execute('''CREATE TEMP TABLE provenance AS SELECT *,
        CASE WHEN regexp_matches(source,'^https?://dbpedia[.]org/resource/[^?]+')
        THEN link_article(source) ELSE NULL END article FROM t''')
    provenance = rows(db, '''SELECT count(*) AS "tables",
        count(*) FILTER(WHERE nullif(trim(source),'') IS NOT NULL) with_source,
        count(*) FILTER(WHERE nullif(trim(reference_context),'') IS NOT NULL) with_context,
        count(article) with_parsed_article FROM provenance''')[0]
    article_groups = rows(db, '''WITH groups AS (SELECT article,count(*) size FROM provenance
        WHERE article IS NOT NULL GROUP BY article)
        SELECT floor(log2(size))::INTEGER size_bin,count(*) n FROM groups GROUP BY size_bin ORDER BY size_bin''')
    provenance.update(rows(db, '''WITH links AS (
        SELECT table_id, unnest(cell_metadata.rows) link FROM x
    ), targets AS (SELECT DISTINCT article FROM provenance WHERE article IS NOT NULL)
    SELECT count(*) observed_links, count(DISTINCT table_id) tables_with_links,
        count(*) FILTER(WHERE link_article(link.href) IS NOT NULL) recognized_links,
        count(*) FILTER(WHERE targets.article IS NOT NULL) resolved_links,
        count(*) FILTER(WHERE link.link_blue=false) red_links
    FROM links LEFT JOIN targets ON link_article(link.href)=targets.article''')[0])
    # Suggestions are NOT eligible campaign queries: candidate counts require complete search reads.
    if not costs_precomputed:
        db.execute('''CREATE TEMP TABLE costs AS SELECT c.column_id,c.table_id,c.distinct_count,
            coalesce(sum(f.df),0)::BIGINT expected_postings FROM c,
            unnest(c.values) AS q(value) LEFT JOIN f USING(value) GROUP BY ALL''')
    if db.execute('SELECT coalesce(sum(expected_postings),0) FROM costs').fetchone()[0] != db.execute(
            'SELECT coalesce(sum(df*df),0) FROM f').fetchone()[0]:
        raise ValueError('Expected posting costs do not reconcile')
    query = '''WITH bands AS (SELECT *, CASE WHEN distinct_count<=5 THEN '1-5'
        WHEN distinct_count<=20 THEN '6-20' ELSE '21+' END cardinality_band,
        CASE WHEN expected_postings<=100 THEN '1-100' WHEN expected_postings<=10000
        THEN '101-10000' ELSE '10001+' END cost_band FROM costs WHERE distinct_count>0),
        ranked AS (SELECT *, count(*) OVER(PARTITION BY cardinality_band,cost_band) stratum_population,
        row_number() OVER(PARTITION BY cardinality_band,cost_band ORDER BY
        sha256(? || ':' || column_id),column_id) selection_rank FROM bands)
        SELECT * FROM ranked WHERE selection_rank<=? ORDER BY cardinality_band,cost_band,selection_rank'''
    if costs_precomputed:
        # Bounded top-N per stratum avoids a full-corpus window sort.
        probes=[]
        for cardinality,predicate in (('1-5','distinct_count BETWEEN 1 AND 5'),
                                      ('6-20','distinct_count BETWEEN 6 AND 20'),
                                      ('21+','distinct_count>20')):
            for cost,cost_predicate in (('1-100','expected_postings BETWEEN 1 AND 100'),
                                         ('101-10000','expected_postings BETWEEN 101 AND 10000'),
                                         ('10001+','expected_postings>10000')):
                where=f'{predicate} AND {cost_predicate}'
                population=db.execute(f'SELECT count(*) FROM costs WHERE {where}').fetchone()[0]
                selected=rows_parameters(db,f'''SELECT *, ? cardinality_band, ? cost_band,
                    ? stratum_population FROM costs WHERE {where}
                    ORDER BY sha256(? || ':' || column_id),column_id LIMIT ?''',
                    [cardinality,cost,population,str(seed),per_stratum])
                for rank,item in enumerate(selected,1):
                    item['selection_rank']=rank
                probes.extend(selected)
        probes.sort(key=lambda item:(item['cardinality_band'],item['cost_band'],item['selection_rank']))
    else:
        probes = rows_parameters(db, query, [str(seed), per_stratum])
    return {'scope': manifest['input']['scope'], 'snapshot': manifest['generation'],
            'raw_sha256': manifest['raw_sha256'], 'totals': totals,
            'shape_log2_bins': shape, 'dimension_statistics': stats, 'dimension_comparison': dimensions,
            'physical_density_tenths': density, 'rejection_reasons_nonexclusive': rejection_reasons,
            'physical_states': states, 'declared_positions': slots, 'key_map_tenths': key_map,
            'key_categories': categories, 'undefined_ratios': undefined,
            'concentration_by_df': concentration, 'provenance': provenance,
            'article_groups_log2_bins': article_groups, 'screening_suggestions': probes,
            'selection': {'seed': seed, 'per_stratum': per_stratum,
                          'algorithm': 'ascending SHA256(seed:column_id), then column_id',
                          'status': 'not screened; use experiments.ai_campaign for 10 pilot/50 final'},
            'limits': ['No latency, observed postings, AI judgments or verified joins measured.',
                       'Articles use recognized DBpedia resource URIs; link resolution means target article has a table in this snapshot.',
                       'Source/index compatibility must be verified before running probes.']}


def rows_parameters(db, sql, parameters):
    cursor = db.execute(sql, parameters)
    return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor.fetchall()]


def render(data, output):
    cards = []
    plt.rcParams.update({'text.parse_math': False, 'font.size': 10})

    def save(fig, name, title, explanation):
        fig.suptitle(title, x=.06, ha='left', fontsize=15, weight='bold')
        fig.text(.06,.015, f"Scope: {data['scope']} · raw SHA256 {data['raw_sha256'][:12]}\n"
                 + explanation, fontsize=8, wrap=True)
        fig.tight_layout(rect=(.02,.16,.99,.9))
        for extension in ('svg','png'):
            fig.savefig(output/f'{name}.{extension}', dpi=150)
        plt.close(fig)
        cards.append({'id':name,'title':title,'explanation':explanation})

    t = data['totals']
    if 'concentration_top_only' in data:
        fig, axes = plt.subplots(1,2,figsize=(11,5.5))
        for ax, labels, counts, denominator in (
            (axes[0],['Accettate','Scartate'],[t['accepted_tables'],t['rejected_tables']],t['input_lines']),
            (axes[1],['Non vuote','Vuote'],[t['nonempty_columns'],t['empty_columns']],t['columns'])):
            ax.bar(labels,counts,color=['#277b9e','#bc7140'])
            ax.set_title(f'Denominatore: {denominator:,}')
            for i,n in enumerate(counts):
                ax.annotate(f'{n:,}\n{n/denominator:.2%}' if denominator else f'{n} (N/A)',
                            (i,n),ha='center',va='bottom')
            ax.set_ylim(0,max(counts,default=0)*1.3+1)
        save(fig,'D01_retention','Quanto corpus resta utilizzabile?',
             'Unità separate: tabelle e colonne. Non vuote = candidabili per valori; '+
             ('indici ES verificati.' if data.get('index_statistics') else 'indicizzazione ES non verificata.'))
        fig, ax = plt.subplots(figsize=(11,5.5))
        points=data['concentration_top_only']
        ax.plot([p[0] for p in points],[p[1] for p in points],marker='o',color='#277b9e')
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set(xlabel='Numero dei valori più frequenti inclusi',ylabel='Quota di tutte le appartenenze')
        save(fig,'D02_top_concentration','Quanto pesano i primi 20 valori?',
             f"Somma df / {data['concentration_denominator']:,} appartenenze. Solo top-20; coda non disponibile.")
        fig, ax=plt.subplots(figsize=(11,5.5))
        issues=data['issues_nonexclusive']
        ax.barh(list(issues),list(issues.values()),color='#277b9e')
        ax.set_xlabel('Tabelle accettate con il fenomeno (categorie non esclusive)')
        for i,n in enumerate(issues.values()):
            ax.text(n,i,f' {n:,} ({n/t["accepted_tables"]:.2%})',va='center')
        ax.set_xlim(0,max(issues.values(),default=1)*1.55)
        save(fig,'D03_structure','Quante tabelle richiedono attenzione agli header?',
             f"Denominatore: {t['accepted_tables']:,} tabelle. Fenomeni sovrapposti, non scarti.")
    else:
        for key,x,y,name,title,labels in (
            ('shape_log2_bins','column_bin','row_bin','D04_shape','Righe e colonne crescono insieme?',
             ('Colonne: esponente b della classe [2^b, 2^(b+1))','Righe: stesso intervallo')),
            ('key_map_tenths','coverage_bin','uniqueness_bin','D05_keys','Quali colonne sembrano chiavi utili?',
             ('Copertura: classe b = [b/10, (b+1)/10)','Unicità: stessa convenzione; ultima classe include 1'))):
            fig,ax=plt.subplots(figsize=(10,6))
            values=data[key]
            if values:
                scatter=ax.scatter([r[x] for r in values],[r[y] for r in values],c=[r['n'] for r in values],
                                   s=130,marker='s',norm=matplotlib.colors.LogNorm(),cmap='Blues')
                fig.colorbar(scatter,ax=ax,label='Conteggio (scala log)')
            ax.set(xlabel=labels[0],ylabel=labels[1])
            note=('Unità: tabelle. Classi log2; celle vuote della mappa = zero.' if key=='shape_log2_bins' else
                  f"Unità: colonne con entrambi i rapporti definiti. Classi [a,b), ultima include 1. N/A: {data['undefined_ratios']}.")
            save(fig,name,title,note)
        fig,ax=plt.subplots(figsize=(11,5.5))
        states=data['physical_states']
        cumulative=0
        for state in states:
            ax.barh(['Griglia dichiarata'],[state['n']],left=cumulative,height=.3,
                    label=f"{state['state']}: {state['n']:,}")
            cumulative+=state['n']
        ax.set_xlabel('Posizioni della griglia dichiarata')
        ax.set_ylim(-.6,.6)
        ax.legend(loc='lower center',bbox_to_anchor=(.5,.02),ncol=3,fontsize=8)
        save(fig,'D06_cells','Dove mancano i dati nella griglia?',
             f"Categorie esclusive; header ha precedenza sul testo. Denominatore: {data['declared_positions']:,} posizioni.")
        fig,axes=plt.subplots(1,2,figsize=(12,5.5))
        axes[0].bar(['Accettate','Scartate'],[t['accepted_tables'],t['rejected_tables']],color='#277b9e')
        axes[1].bar(['Non vuote','Vuote'],[t['nonempty_columns'],t['empty_columns']],color='#277b9e')
        axes[0].set_ylabel(f"Tabelle su {t['input_lines']:,}")
        axes[1].set_ylabel(f"Colonne su {t['columns']:,}")
        save(fig,'D09_snapshot_retention','Quanto corpus arriva alla ricerca per valori?',
             'Conteggi completi nello snapshot. Colonne non vuote = indicizzabili; '+
             ('indici ES verificati.' if data.get('index_statistics') else 'disponibilità indice da verificare separatamente.'))
        fig,ax=plt.subplots(figsize=(11,5.5))
        points=data['concentration_by_df']
        ax.plot([r['values_seen'] for r in points],
                [r['memberships_seen']/t['distinct_memberships'] for r in points],color='#277b9e')
        ax.set(xscale='log',xlabel='Valori inclusi, dal df maggiore (scala log)',ylabel='Quota appartenenze')
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        save(fig,'D07_concentration','Quanto si concentra il lavoro nelle posting?',
             'Curva esatta agli estremi dei gruppi a pari df; segmenti intermedi interpolati. Denominatore: tutte le appartenenze.')
        fig,axes=plt.subplots(1,2,figsize=(12,5.5))
        p=data['provenance']
        axes[0].bar(['Fonte','Contesto','Articolo DBpedia'],[p['with_source'],p['with_context'],p['with_parsed_article']],color='#277b9e')
        axes[0].set_ylabel(f"Tabelle su {p['tables']:,} (categorie sovrapposte)")
        groups=data['article_groups_log2_bins']
        axes[1].bar([r['size_bin'] for r in groups],[r['n'] for r in groups],color='#277b9e')
        axes[1].set(xlabel='Tabelle/articolo: classe b = [2^b, 2^(b+1))',ylabel='Articoli riconosciuti')
        save(fig,'D08_provenance','Quale contesto accompagna le tabelle?',
             'Fonte e contesto non vuoti dopo trim; gruppi da URI DBpedia. Non misura utilità del grafo.')
        fig,ax=plt.subplots(figsize=(11,5.5))
        ax.bar(['Osservati','Riconosciuti','Risolti nel corpus'],
               [p['observed_links'],p['recognized_links'],p['resolved_links']],color='#277b9e')
        ax.set_ylabel('Occorrenze di link nelle celle; stesso universo, categorie annidate')
        save(fig,'D10_links','Quanti link portano ad articoli presenti nel corpus?',
             f"Denominatore: {p['observed_links']:,} link; {p['tables_with_links']:,} tabelle con link. Risoluzione offline per articolo, non verifica HTTP.")
        fig,axes=plt.subplots(1,2,figsize=(12,5.5))
        d=data['physical_density_tenths']
        axes[0].bar([r['density_bin'] for r in d],[r['n'] for r in d],color='#277b9e')
        axes[0].set(xlabel='Densità: classe b = [b/10,(b+1)/10), ultima include 1',ylabel='Tabelle')
        comparison=data['dimension_comparison']
        axes[1].bar(['Righe','Colonne'],[comparison['row_extent_differs'],comparison['column_extent_differs']],color='#277b9e')
        axes[1].set_ylabel('Tabelle con estensione osservata diversa dalla dichiarata')
        save(fig,'D11_density','Quanta griglia è fisicamente osservata?',
             f"Coordinate distinte / posizioni dichiarate; denominatore positivo. N/A: {comparison['undefined_density']}. Estensione osservata=max coordinata+1.")
    return cards


def publish(data, output, inputs):
    output=output.resolve()
    protected=[ROOT/'data',ROOT/'results/figures/overview',*(p.resolve() for p in inputs)]
    if any(output==p or p in output.parents or output in p.parents for p in protected):
        raise ValueError('Output must be separate from data, overview and input files')
    output.mkdir(parents=True,exist_ok=False)
    (output/'aggregates.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    cards=render(data,output)
    sections=''.join(f'<h2>{html.escape(c["title"])}</h2><img src="{c["id"]}.svg" '
                     f'alt="{html.escape(c["title"])}"><p>{html.escape(c["explanation"])}</p>' for c in cards)
    page='<!doctype html><meta charset="utf-8"><html lang="it"><title>Analisi aggiuntive Mentor</title>'
    page+='<style>body{font:16px/1.5 system-ui;max-width:1100px;margin:30px auto}img{width:100%}</style>'
    page+=f'<h1>Analisi aggiuntive · {html.escape(data["scope"])}</h1>'
    page+='<p>'+html.escape(' '.join(data['limits']))+'</p>'+sections+'</html>'
    (output/'index.html').write_text(page,encoding='utf-8')
    git=subprocess.run(['git','rev-parse','HEAD'],capture_output=True,text=True,check=False)
    record={'created_at_utc':datetime.now(timezone.utc).isoformat(),'scope':data['scope'],
            'raw_sha256':data['raw_sha256'],'git_revision':git.stdout.strip() or None,
            'git_available':git.returncode==0,'python':platform.python_version(),
            'matplotlib':matplotlib.__version__,'duckdb':duckdb.__version__,
            'code_sha256':digest(Path(__file__)),
            'inputs':{str(p):digest(p) for p in inputs},'charts':cards,
            'outputs':{p.name:digest(p) for p in sorted(output.iterdir())}}
    (output/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='mode',required=True)
    reports=sub.add_parser('reports')
    reports.add_argument('--report',type=Path,default=ROOT/'results/statistics/m2-full.json')
    reports.add_argument('--output',type=Path,required=True)
    snapshot=sub.add_parser('snapshot')
    snapshot.add_argument('source',type=Path)
    snapshot.add_argument('--output',type=Path,required=True)
    snapshot.add_argument('--descriptions',type=Path,help='Directory of the separately manifested sixth Parquet')
    snapshot.add_argument('--memory-limit',default='512MB')
    args=parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output directory; existing figures are preserved')
    if args.mode=='reports':
        data=report_aggregates(args.report)
        inputs=[args.report]
    else:
        from experiments.ai_common import Snapshot, verify_descriptions
        source=args.source.resolve()
        with Snapshot(source) as checked:
            manifest=checked.manifest
            inputs=[source/'manifest.json',*(source/name for name in manifest['artifacts'])]
            derived_stamps={}
            with duckdb.connect(config={'memory_limit':args.memory_limit,'threads':'2'}) as db:
                for name,file in zip(('r','t','c','x','f'),('registry','catalog','columns','cells','frequencies'),strict=True):
                    db.read_parquet(str(source/f'{file}.parquet')).create_view(name)
                data=snapshot_aggregates(db,manifest)
                if args.descriptions:
                    derived=args.descriptions
                    path=derived/'description_inputs.parquet'
                    derived_stamps={p:(p.stat().st_size,p.stat().st_mtime_ns)
                                    for p in (derived/'manifest.json',path)}
                    verify_descriptions(checked, derived)
                    db.read_parquet(str(path)).create_view('descriptions')
                    data['description_status']=rows(db,'SELECT status,skip_reason,count(*) n FROM descriptions GROUP BY ALL ORDER BY status,skip_reason')
                    inputs.extend([derived/'manifest.json',path])
            if any((p.stat().st_size,p.stat().st_mtime_ns)!=stamp for p,stamp in derived_stamps.items()):
                raise ValueError('Sixth Parquet changed during analysis')
        data['configuration']={'memory_limit':args.memory_limit,'threads':2,
                               'percentiles':'DuckDB quantile_cont, exact continuous interpolation'}
    result=publish(data,args.output,inputs)
    print(json.dumps({'scope':result['scope'],'charts':len(result['charts']),'output':str(args.output)}))


if __name__=='__main__':
    main()
