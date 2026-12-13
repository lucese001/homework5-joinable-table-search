"""Handoff and final efficacy reports for the current three-label evaluation."""
from pathlib import Path
import zipfile
from experiments.ai_common import bundle, checked_bundle, load, sha, write
from experiments.ai_v2 import evaluation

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
               'Nessuna recall o F1 sul corpus. nDCG usa come ideale le stesse dieci coppie giudicate.','']
        if meta.get('query_slots_pending'):
            lines += [f'Posti query ancora da completare: **{meta["query_slots_pending"]}**. '
                      'Il target della campagna non è ancora raggiunto.','']
        for split,result in reports.items():
            lines += [f'## {split}', '',f'Stato: `{result["status"]}`. Giudizi '
                      f'{result["received_pairs"]}/{result["required_pairs"]}; '
                      f'riletture mancanti {len(result["missing_audit_pair_ids"])}.', '',
                      '| Misura macro | Valore | IC bootstrap 95% |',
                      '|---|---:|---|']
            def number(value): return 'N/A' if value is None else f'{value:.4f}'
            for k,metrics in result['metrics']['macro'].items():
                for name in ('precision','success',*(('mrr','ndcg') if k=='10' else ())):
                    value=metrics[name]
                    ci=value.get('bootstrap_95')
                    interval='N/A' if ci is None else '['+', '.join(number(v) for v in ci)+']'
                    lines.append(f'| {name}@{k} | {number(value["mean"])} | {interval} |')
            lines += ['',f'Etichette effettive: `{result["label_counts"]}`. '
                      f'Accordo sulla seconda lettura: `{result["agreement"]}`.', '',
                      'Risultati per query e per strato, N/A e denominatori sono in [metrics.json](metrics.json). '
                      'Nel protocollo binario i disaccordi richiedono decisione esplicita e restano N/A fino ad allora. '
                      'Originali e decisioni restano nei bundle score referenziati dal manifest.','']
        (stage/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return {'status':'complete' if completed else 'provisional'}

