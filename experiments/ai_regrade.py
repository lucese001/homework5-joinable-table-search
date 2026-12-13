"""Apply an explicit complete regrading of one frozen query, preserving history."""
from __future__ import annotations

import argparse
from pathlib import Path

from experiments.ai_common import bundle, fingerprint, load, sha, write
from experiments.ai_v2 import evaluation, import_judgments, response, RUBRIC, VERSION


def prepare(parent, responses, decisions_path, output):
    meta, queries, pairs = evaluation(parent)
    if meta['protocol'] != VERSION:
        raise ValueError('Three-label v2 evidence required')
    decisions = load(decisions_path)
    position = decisions['query_position']
    if type(position) is not int or not 1 <= position <= len(queries):
        raise ValueError('Query position outside frozen evaluation')
    query = queries[position-1]
    if query['column_id'] != decisions['source_column_id']:
        raise ValueError('Source identity differs from frozen query')
    selected = {h['pair_id'] for h in query['hits']}
    revised = decisions['judgments']
    ids = [j['pair_id'] for j in revised]
    if len(set(ids)) != len(ids) or set(ids) != selected:
        raise ValueError('Exactly the complete selected top-10 must be regraded')
    labels, originals = import_judgments(responses, meta, pairs)
    required = {h['pair_id'] for q in queries for h in q['hits']}
    if set(labels) != required:
        raise ValueError('Complete parent judgments required')
    base = {k: v for k, v in meta.items() if k not in ('files', 'environment', 'evaluation_id')}
    base['regrade'] = {
        'query_position': position, 'query_id': query['query_id'],
        'evaluation_manifest_sha256': sha(Path(parent)/'manifest.json'),
        'evaluation_id': meta['evaluation_id'], 'decisions_sha256': sha(decisions_path),
        'limitations': decisions['limitations'], 'retained': len(labels)-len(ids), 'rejudged': len(ids),
    }
    base['evaluation_id'] = fingerprint(base)
    with bundle(output, base, inputs=[parent, responses, decisions_path]) as stage:
        write(stage/'queries.json', queries)
        write(stage/'pairs.json', pairs)
        write(stage/'regrading-decisions.json', decisions)
        write(stage/'parent-originals.json', originals)
        (stage/'rubric.txt').write_text(RUBRIC, encoding='utf-8')
        for i, original in enumerate(originals):
            carried = [j for j in original['response']['judgments'] if j['pair_id'] not in selected]
            if carried:
                judge = original['response']['judge']
                write(stage/'responses'/f'carried-{i:03}.json',
                      response(base, carried, judge['session_id'], judge['model']))
        judge = decisions['judge']
        write(stage/'responses'/'query-regrading.json', response(base, revised, judge['session_id'], judge['model']))
        import_judgments(stage/'responses', base, pairs, required)
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent', type=Path)
    parser.add_argument('responses', type=Path)
    parser.add_argument('decisions', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.parent, args.responses, args.decisions, args.output)['evaluation_id'])


if __name__ == '__main__':
    main()
