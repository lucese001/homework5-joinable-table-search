"""Complete row-frequency measurements for explicitly confirmed key pairs only."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from experiments.ai_common import Snapshot, bundle, checked_bundle, load, sha, write
from src.data.preprocessing import normalize_value


def key_frequencies(store, table_id, columns):
    table = store.table(table_id)
    if not columns or len(set(columns)) != len(columns) or any(
            type(c) is not int or not 0 <= c < table['column_count'] for c in columns):
        raise ValueError('Keys must be distinct physical columns in the confirmed table')
    grid = defaultdict(dict)
    for cell in store.cells(table_id, 0, table['row_count'], columns):
        if not cell['is_header']:
            grid[cell['row_index']][cell['column_index']] = normalize_value(cell['text'])
    header_rows = {r['row_index'] for r in store.sql(
        'SELECT row_index FROM header_rows WHERE table_id=?', (table_id,))}
    frequencies, missing = Counter(), 0
    for row in range(table['row_count']):
        if row in header_rows:
            continue
        key = tuple(grid[row].get(column) for column in columns)
        if None in key:
            missing += 1
        else:
            frequencies[key] += 1
    return frequencies, missing


def join_counts(left, left_missing, right):
    source_rows = sum(left.values()) + left_missing
    matched_rows = sum(n for key, n in left.items() if right[key])
    output_rows = left_missing + sum(n * max(1, right[key]) for key, n in left.items())
    return {'measurement': 'complete', 'source_rows': source_rows, 'matched_source_rows': matched_rows,
            'left_join_rows': output_rows, 'matched_row_fraction': matched_rows / source_rows if source_rows else None,
            'multiplication': output_rows / source_rows if source_rows else None,
            'distinct_coverage': sum(key in right for key in left) / len(left) if left else None}


def measure_joins(root, snapshot, confirmations, output):
    meta = checked_bundle(root)
    confirmed = load(confirmations)
    if (meta['snapshot_sha256'] != snapshot.identity
            or confirmed.get('snapshot_sha256') != snapshot.identity):
        raise ValueError('Confirmation/campaign snapshot mismatch')
    pairs = load(Path(root) / 'pairs.json')
    results, seen = [], set()
    for item in confirmed['pairs']:
        pid, keys = item['pair_id'], item['keys']
        if pid not in pairs or not isinstance(keys, list) or not keys or any(
                not isinstance(k, list) or len(k) != 2 for k in keys):
            raise ValueError('Unknown pair or invalid composite keys')
        identity = (pid, tuple(tuple(k) for k in keys))
        if identity in seen:
            raise ValueError('Duplicate confirmed key set')
        seen.add(identity)
        pair = pairs[pid]
        left, missing = key_frequencies(snapshot.store, pair['source']['table_id'], [k[0] for k in keys])
        right, _ = key_frequencies(snapshot.store, pair['candidate']['table_id'], [k[1] for k in keys])
        results.append({'pair_id': pid, 'keys': keys, **join_counts(left, missing, right)})
    with bundle(output, {'kind': 'ai-chat-joins', 'campaign_id': meta['campaign_id'],
                         'campaign_manifest_sha256': sha(Path(root) / 'manifest.json'),
                         'snapshot_sha256': snapshot.identity, 'confirmation_sha256': sha(confirmations),
                         'population': 'all source rows except rows wholly marked as header'},
                inputs=[root, snapshot.path, confirmations]) as stage:
        write(stage / 'joins.json', results)
        snapshot.guard()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('campaign', type=Path)
    parser.add_argument('confirmations', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with Snapshot(args.snapshot) as snapshot:
        measure_joins(args.campaign, snapshot, args.confirmations, args.output)
    print(args.output)


if __name__ == '__main__':
    main()
