"""Publish compact v2 evidence and scientific figures without running a judge."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path
import statistics
import zipfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from experiments.ai_common import bundle, checked_bundle, load, sha, write
from experiments.ai_v2 import evaluation


def build(root, synthetic_gold, synthetic_report, mini_score, timing_pilot, timing_final, output):
    meta, queries, _ = evaluation(root)
    inputs = [root, synthetic_gold, synthetic_report, mini_score, timing_pilot, timing_final]
    manifests = {str(p): checked_bundle(p) for p in inputs}
    for path in (mini_score, timing_pilot, timing_final):
        saved = manifests[str(path)]
        if (saved.get('evaluation_id') != meta['evaluation_id'] or
                saved.get('evaluation_manifest_sha256') != sha(Path(root)/'manifest.json')):
            raise ValueError('Report inputs belong to another evaluation')
    if manifests[str(synthetic_report)]['gold_manifest_sha256'] != sha(Path(synthetic_gold)/'manifest.json'):
        raise ValueError('Synthetic report has a different exhaustive gold set')
    mini = load(Path(mini_score)/'metrics.json')
    synthetic = load(Path(synthetic_report)/'metrics.json')
    mini_count = len(meta['mini_query_ids'])
    mini_pairs = mini_count * 10
    counts_by_split = Counter(q['split'] for q in queries)
    if mini['split'] != 'mini' or mini['received_pairs'] != mini_pairs or mini['missing_pair_ids']:
        raise ValueError('Mini report requires every retained original judgment')
    by_id = {q['query_id']: q for q in queries}
    efficiency = {}
    for split, path, count, repeats in (('pilot', timing_pilot, counts_by_split['pilot'], 5),
                                        ('final', timing_final, counts_by_split['final'], 20)):
        rows = load(Path(path)/'measurements.json')
        if (manifests[str(path)]['split'] != split or manifests[str(path)]['k'] != 10
                or len(rows) != count or len({r['query_id'] for r in rows}) != count
                or {r['query_id'] for r in rows} != {q['query_id'] for q in queries if q['split'] == split}):
            raise ValueError('Unexpected measurement query set or requested k')
        for r in rows:
            if (r['attempted'] != repeats or len(r['repetitions']) != r['completed']
                    or any(v['postings_read'] != by_id[r['query_id']]['expected_postings']
                           or v['candidate_count'] != by_id[r['query_id']]['candidate_count'] for v in r['repetitions'])):
                raise ValueError('Measurement repetitions or full-posting counters do not reconcile')
        times = sorted(v['elapsed_ms'] for r in rows for v in r['repetitions'])
        efficiency[split] = {'queries': count, 'repeats_per_query': repeats, 'warmups_per_query': 1,
            'successful_requests': len(times), 'expected_requests': count*repeats,
            'errors_including_warmup': len(load(Path(path)/'errors.json')),
            'p50_ms_pooled_requests': statistics.median(times) if times else None,
            'p95_ms_pooled_requests': times[math.ceil(.95*len(times))-1] if times else None,
            'query_level': [{k: r[k] for k in ('query_id','expected_postings','completed','p50_ms','p95_ms')} for r in rows]}
    summary = {'protocol': meta['protocol'], 'evaluation_id': meta['evaluation_id'],
        'generation': meta['generation'], 'snapshot_sha256': meta['snapshot_sha256'],
        'campaign_manifest_sha256': meta['campaign_manifest_sha256'], 'rubric_sha256': meta['rubric_sha256'],
        'index_identity': meta['index_identity'], 'selection': {'seed':42,'pilot_queries':counts_by_split['pilot'],
        'final_queries':counts_by_split['final'], 'future_source_policy':meta.get('future_source_policy'),
        'judged_depth':10,'minimum_complete_external_candidates':20,'mini_query_ids':meta['mini_query_ids']},
        'synthetic': synthetic['macro'], 'mini': {k: mini[k] for k in ('status','label_counts','required_pairs','received_pairs')},
        'mini_macro': mini['metrics']['macro'], 'efficiency': efficiency,
        'remaining': {'pilot_primary_pairs':counts_by_split['pilot']*10-mini_pairs,
                      'final_primary_pairs':counts_by_split['final']*10,
                      'query_slots_pending':meta.get('query_slots_pending',0),
                      'mini_blind_reread_pairs':len(mini['missing_audit_pair_ids']),
                      'complete_campaign_blind_reread': 'two per query plus all undetermined; future labels required'},
        'milestone_status':'partial; external judgments and blind rereads outstanding',
        'input_manifest_sha256':{str(p).replace('\\','/'):sha(Path(p)/'manifest.json') for p in inputs},
        'limits':['No corpus recall, F1 or nDCG. Synthetic recall has an exhaustive denominator.',
                  'Mini judgments are from the protocol author in the implementation conversation, not an independent evaluator.',
                  'Mini uncertainty bounds are not confidence intervals and are not corpus estimates.',
                  'Latency is serial, warm-up excluded, cache uncontrolled; not a concurrent load test.',
                  'Host shared with offline verification/documentation tasks during this run; not an isolated performance baseline.',
                  'Resource snapshots are not sampled peak ES/container memory; see raw resources.json.',
                  'Pooled timing repetitions are not independent query samples.']}
    with bundle(output, {'kind':'semantic-relevance-public-report', 'evaluation_id':meta['evaluation_id'],
                         'snapshot_sha256':meta['snapshot_sha256']}, inputs=inputs) as stage:
        write(stage/'summary.json', summary)
        (stage/'synthetic.md').write_text((Path(synthetic_report)/'report.md').read_text(encoding='utf-8'), encoding='utf-8')
        lines = [f'# Mini test reale · {mini_count} query, {mini_pairs} coppie', '',
            '**Provvisorio: seconda lettura cieca ancora assente.** Valutatore: assistente autore del protocollo, '
            'sessione `codex-mini-semantic-20261213`, modello non verificabile (`unknown`). Nessuna fonte esterna. '
            'I giudizi sono stati salvati prima dell’associazione al ranking; questo non equivale a una valutazione indipendente.', '',
            f'Snapshot: `analisi-full-02`. {mini_count} pilot mantenute dalla selezione con seed 42; top-10 congelato. '
            'Rilevanza semantica anche condizionata a trasformazioni, distinta dalla possibilità di eseguire il join.', '',
            'La popolazione è stata revisionata su richiesta: le query rimosse non entrano in conteggi, '
            'metriche, pacchetti o figure correnti. Il cambiamento del gruppo non è un miglioramento del motore.', '',
            '## Risultati', '',
            '| Query | Rilevanti | Non rilevanti | Non determinabili | P@10 min–max |', '|---|---:|---:|---:|---:|']
        for qid, row in mini['metrics']['per_query'].items():
            v=row['10']
            lines.append(f'| {qid} | {v["relevant"]} | {10-v["relevant"]-v["undetermined"]} | '
                         f'{v["undetermined"]} | {v["precision_lower"]:.0%}–{v["precision_upper"]:.0%} |')
        lines += ['', '| Misura macro | Minimo | Massimo |', '|---|---:|---:|']
        for k in ('1','5','10'):
            v=mini['metrics']['macro'][k]
            for name in ('precision','success',*(('mrr',) if k=='10' else ())):
                lines.append(f'| {name}@{k} | {v[name+"_lower"]["mean"]:.3f} | {v[name+"_upper"]["mean"]:.3f} |')
        counts = mini['label_counts']
        r, u, n = (counts.get(k, 0) for k in ('relevant', 'undetermined', 'not_relevant'))
        lines += ['', f'Annotazioni ricevute: **{mini_pairs}/{mini_pairs}**. Rilevanti **{r}**, non rilevanti **{n}**, '
            f'non determinabili **{u} ({u/mini_pairs:.0%})**. Per P@10: {r}/{mini_pairs} = {r/mini_pairs:.0%}; '
            f'trattando i {u} casi non determinabili come positivi si ottiene '
            f'({r}+{u})/{mini_pairs} = {(r+u)/mini_pairs:.0%}. Non è un intervallo di confidenza.', '',
            '## Casi osservati', '',
            '- Le categorie elettorali Majority e Turnout sono compatibili come tipi di indicatore. '
            'Nelle colonne miste con persone o partiti, il giudizio positivo richiede di isolare i riepiloghi; '
            'non implica che persone e indicatori siano la stessa chiave.',
            '- Nomi di mulini, stazioni, carceri e stadi non diventano compatibili per la sola somiglianza geografica.',
            '- Scritture e codici di scrittura possono essere compatibili mediante mappatura; '
            'le ambiguità fra lingua, scrittura e notazione restano esplicite.', '',
            '## Limiti e prossima lettura', '',
            f'Restano {len(mini["missing_audit_pair_ids"])} coppie da rileggere, selezionate '
            'dall’unione di due estrazioni per query e di tutti i non determinabili. '
            f'Le {mini_pairs} motivazioni originali e i riferimenti '
            'sono conservati integralmente nei cinque JSON locali di `responses-mini/`. '
            'Nessuna recall del corpus è calcolata. La qualità del giudice non è dimostrata da questo mini test.']
        (stage/'mini-real.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
        lines = ['# Valutazione semantica v2 · stato della milestone 5', '',
            '**Parte eseguibile completata; giudizi esterni e audit ancora pendenti.**', '',
            '- [Mini test sintetico](synthetic.md): 16 tabelle, quattro query, 60 giudizi completi congelati prima della ricerca.',
            f'- [Mini test reale](mini-real.md): {mini_pairs} giudizi originali, ancora da rileggere in cieco.',
            '- [Numeri, hash e denominatori](summary.json). [Manifest](manifest.json).', '',
            '## Efficienza', '',
            '| Fase | Query | Ripetizioni valide | Errori incl. warm-up | p50 ms | p95 ms |',
            '|---|---:|---:|---:|---:|---:|']
        def ms(value):
            return 'N/A' if value is None else f'{value:.2f}'
        for split,v in efficiency.items():
            lines.append(f'| {split} | {v["queries"]} | {v["successful_requests"]}/{v["expected_requests"]} | '
                         f'{v["errors_including_warmup"]} | {ms(v["p50_ms_pooled_requests"])} | {ms(v["p95_ms_pooled_requests"])} |')
        lines += ['', 'Unità dei percentili: richiesta riuscita; ripetizioni seriali dello stesso insieme di query, '
            'un warm-up escluso per query, cache non controllata. p50 mediana; p95 nearest-rank. '
            'Tempi del giudice e Brute Force esclusi. La parità col ranking congelato verifica stabilità tecnica, non rilevanza.', '',
            'Durante questa esecuzione il PC è stato condiviso con test offline e attività di documentazione; '
            'le latenze non costituiscono una baseline in ambiente isolato.', '',
            '## Evidenze mancanti', '',
            f'Restano {summary["remaining"]["pilot_primary_pairs"]} giudizi primari pilot e '
            f'{summary["remaining"]["final_primary_pairs"]} finali; poi seconda lettura cieca di due coppie per query '
            'più tutti i non determinabili, conservando disaccordi e originali. I pacchetti finali non sono stati '
            'usati per modificare la rubrica. Nessun report finale di efficacia viene dichiarato concluso.']
        if summary['remaining']['query_slots_pending']:
            lines += ['', f'La selezione ha {summary["remaining"]["query_slots_pending"]} posti query da completare '
                      'con le nuove regole: almeno 7 record validi e sorgenti testuali. Nessuna sostituzione automatica.']
        (stage/'README.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
        def save(fig,name,note):
            fig.text(.02,.015,'Snapshot analisi-full-02 · '+note,fontsize=8)
            fig.tight_layout(rect=(0,.13,1,1))
            for ext in ('svg','png'):fig.savefig(stage/f'{name}.{ext}',dpi=150)
            plt.close(fig)
        fig,ax=plt.subplots(figsize=(8,4))
        lower=[mini['metrics']['macro'][k]['precision_lower']['mean'] for k in ('1','5','10')]
        upper=[mini['metrics']['macro'][k]['precision_upper']['mean'] for k in ('1','5','10')]
        ax.bar(['P@1','P@5','P@10'],lower,label='Rilevanti confermati')
        ax.bar(['P@1','P@5','P@10'],[u-l for l,u in zip(lower,upper)],bottom=lower,alpha=.35,label='Non determinabili')
        ax.set(ylim=(0,1.05),ylabel='Precisione macro',title='Mini test: quanto pesa l’incertezza?');ax.legend()
        save(fig,'mini-precision',f'{mini_count} query pilot × top-10; {mini_pairs} giudizi; macro sulle query. Audit pendente.\nLimiti semantici, non intervalli di confidenza; nessuna recall del corpus.')
        fig,ax=plt.subplots(figsize=(9,5))
        for split,path in (('pilot',timing_pilot),('final',timing_final)):
            rows=[r for r in load(Path(path)/'measurements.json') if r['p50_ms'] is not None]
            ax.scatter([r['expected_postings'] for r in rows],[r['p50_ms'] for r in rows],label=split,alpha=.8)
        ax.set(xscale='log',yscale='log',xlabel='Appartenenze lette per richiesta completa',ylabel='Latenza p50 per query (ms)',
               title='Posting lette e latenza delle query top-10');ax.legend()
        save(fig,'postings-latency',f'{len(queries)} query condizionate a >=20 candidati; posting includono la tabella sorgente.\np50 mediana, 5/20 ripetizioni pilot/finali, cache non controllata; unità: query. Un warm-up escluso.')
    return summary


def handoff(evaluation_root, mini_audit, output):
    """Only blinded packet archives and template; never previous labels or rankings."""
    meta, queries, _ = evaluation(evaluation_root)
    am = checked_bundle(mini_audit)
    if (am['evaluation_id'] != meta['evaluation_id'] or am['split'] != 'mini'
            or am['evaluation_manifest_sha256'] != sha(Path(evaluation_root)/'manifest.json')):
        raise ValueError('Mini audit differs from evaluation')
    mini_ids = set(meta['mini_query_ids'])
    remaining = sum(len(q['hits']) for q in queries if q['split']=='pilot' and q['query_id'] not in mini_ids)
    final_count = sum(len(q['hits']) for q in queries if q['split']=='final')
    audit_count = len(load(Path(mini_audit)/'assigned.json'))
    with bundle(output, {'kind':'semantic-relevance-handoff','evaluation_id':meta['evaluation_id'],
                         'evaluation_manifest_sha256':sha(Path(evaluation_root)/'manifest.json'),
                         'mini_audit_manifest_sha256':sha(Path(mini_audit)/'manifest.json')},
                inputs=[evaluation_root,mini_audit]) as stage:
        for prefix, root in (('pilot-remaining',evaluation_root),('final',evaluation_root),('audit-mini',mini_audit)):
            with zipfile.ZipFile(stage/f'{prefix}-packets.zip','w',zipfile.ZIP_DEFLATED) as archive:
                for path in sorted((Path(root)/'packets').glob(f'{prefix}-[0-9]*.md')):
                    archive.write(path,path.name)
            with zipfile.ZipFile(stage/f'{prefix}-packets.zip') as archive:
                if archive.testzip() is not None or not archive.namelist():
                    raise ValueError('Invalid or empty handoff archive')
                for name in archive.namelist():
                    if archive.read(name) != (Path(root)/'packets'/name).read_bytes():
                        raise ValueError('Handoff packet byte mismatch')
        write(stage/'response-template.json',load(Path(evaluation_root)/'response-template.json'))
        (stage/'ISTRUZIONI.md').write_text(
            f'# Consegna v2\n\n1. Completare il pilot con pilot-remaining-packets.zip: {remaining} coppie.\n'
            f'2. Usare audit-mini-packets.zip in una nuova chat: {audit_count} coppie da rileggere, senza giudizi precedenti.\n'
            f'3. Dopo il pilot usare final-packets.zip: {final_count} coppie.\n\n'
            'Una scheda per risposta. Salvare JSON originali in directory separate per fase e sessione. '
            'Conservare protocol, evaluation_id, pair_id, evidence_hash e rubric_sha256. '
            'Non usare i vecchi ZIP v1. Non inviare report, ranking o giudizi già assegnati al valutatore. '
            'La successiva rilettura completa pilot/finale richiederà nuovi pacchetti audit dopo le annotazioni primarie.\n',encoding='utf-8')


def effectiveness(root, pilot_score, final_score, output):
    """Publish the eventual full efficacy report, or explicitly provisional evidence."""
    meta, queries, _ = evaluation(root)
    reports = {}
    for split, path in (('pilot',pilot_score),('final',final_score)):
        saved = checked_bundle(path)
        result = load(Path(path)/'metrics.json')
        expected = {h['pair_id'] for q in queries if q['split']==split for h in q['hits']}
        expected_queries = {q['query_id'] for q in queries if q['split']==split}
        if (saved.get('kind')!='semantic-relevance-scores' or saved.get('evaluation_id')!=meta['evaluation_id']
                or saved.get('evaluation_manifest_sha256')!=sha(Path(root)/'manifest.json')
                or result['split']!=split or result['required_pairs']!=len(expected)
                or set(result['metrics']['per_query'])!=expected_queries
                or set(load(Path(path)/'qrels.json'))!=expected):
            raise ValueError('Efficacy score inputs do not match the frozen evaluation/split')
        reports[split]=result
    completed=(not meta.get('query_slots_pending',0) and
               all(r['status'] in {'complete','complete_with_uncertainty'} for r in reports.values()))
    with bundle(output,{'kind':'semantic-relevance-efficacy-report','evaluation_id':meta['evaluation_id'],
                        'evaluation_manifest_sha256':sha(Path(root)/'manifest.json'),
                        'score_manifest_sha256':{'pilot':sha(Path(pilot_score)/'manifest.json'),
                                                 'final':sha(Path(final_score)/'manifest.json')},
                        'status':'complete' if completed else 'provisional'},inputs=[root,pilot_score,final_score]) as stage:
        write(stage/'metrics.json',reports)
        lines=['# Efficacia semantica · campagna top-10','',
               '**Completata con eventuale incertezza residua.**' if completed else
               '**PROVVISORIA: annotazioni o seconde letture ancora mancanti.**','',
               f'Snapshot `{meta["generation"]}`; valutazione `{meta["evaluation_id"]}`. '
               'Ground truth operativa AI. Risultati condizionati ad almeno 20 candidati esterni con overlap positivo; '
               'nessuna recall, F1 o nDCG sul corpus. I limiti delle etichette sono distinti dagli intervalli bootstrap.','']
        if meta.get('query_slots_pending'):
            lines += [f'Posti query ancora da completare: **{meta["query_slots_pending"]}**. '
                      'Il target della campagna non è ancora raggiunto.','']
        for split,result in reports.items():
            lines += [f'## {split}', '',f'Stato: `{result["status"]}`. Giudizi '
                      f'{result["received_pairs"]}/{result["required_pairs"]}; '
                      f'riletture mancanti {len(result["missing_audit_pair_ids"])}.', '',
                      '| Misura macro | Minimo | Massimo | IC bootstrap 95% minimo / massimo |',
                      '|---|---:|---:|---|']
            def number(value): return 'N/A' if value is None else f'{value:.4f}'
            for k,metrics in result['metrics']['macro'].items():
                for name in ('precision','success',*(('mrr',) if k=='10' else ())):
                    lower,upper=metrics[name+'_lower'],metrics[name+'_upper']
                    intervals=[]
                    for endpoint in (lower,upper):
                        ci=endpoint.get('bootstrap_95')
                        intervals.append('N/A' if ci is None else '['+', '.join(number(v) for v in ci)+']')
                    lines.append(f'| {name}@{k} | {number(lower["mean"])} | {number(upper["mean"])} | '
                                 +' / '.join(intervals)+' |')
            lines += ['',f'Etichette effettive: `{result["label_counts"]}`. '
                      f'Accordo sulla seconda lettura: `{result["agreement"]}`.', '',
                      'Risultati per query e per strato, N/A e denominatori sono in [metrics.json](metrics.json). '
                      'I disaccordi sono non determinabili salvo decisione esplicita. '
                      'Originali e decisioni restano nei bundle score referenziati dal manifest.','']
        (stage/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return {'status':'complete' if completed else 'provisional'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    cmd=sub.add_parser('handoff');cmd.add_argument('evaluation',type=Path);cmd.add_argument('mini_audit',type=Path)
    cmd.add_argument('--output',type=Path,required=True)
    cmd=sub.add_parser('build')
    for name in ('evaluation','synthetic-gold','synthetic-report','mini-score','timing-pilot','timing-final','output'):
        cmd.add_argument('--'+name,type=Path,required=True)
    cmd=sub.add_parser('effectiveness');cmd.add_argument('evaluation',type=Path)
    cmd.add_argument('--pilot-score',type=Path,required=True);cmd.add_argument('--final-score',type=Path,required=True)
    cmd.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.action=='handoff':handoff(args.evaluation,args.mini_audit,args.output)
    elif args.action=='effectiveness':effectiveness(args.evaluation,args.pilot_score,args.final_score,args.output)
    else:build(args.evaluation,args.synthetic_gold,args.synthetic_report,args.mini_score,args.timing_pilot,args.timing_final,args.output)
    print('Published',args.output)


if __name__=='__main__':main()
