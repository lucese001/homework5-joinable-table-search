"""Verify and atomically import one annotator's original dual-label audit export."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.human import ANNOTATORS, evidence
from src.lexical.store import Store


JUDGMENT = ('task_id', 'annotator', 'label', 'saved_at_utc', 'evidence_sha256', 'semantic_label')
REVISION = ('task_id', 'annotator', 'previous_label', 'label', 'saved_at_utc',
            'evidence_sha256', 'expected_revision', 'event_id', 'semantic_label')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def state(db):
    return {name: [dict(row) for row in db.execute(f'SELECT * FROM {name} ORDER BY {order}')]
            for name, order in [('metadata', 'payload'), ('tasks', 'task_id'),
                                ('judgments', 'task_id'), ('revisions', 'id')]}


def rows_by_id(rows):
    result = {row['task_id']: row for row in rows}
    require(len(result) == len(rows), 'Duplicate task IDs')
    return result


def check_history(originals, revisions, tasks):
    current = {}
    for row in originals.values():
        require(set(row) == set(JUDGMENT), 'Invalid original fields')
        require(row['task_id'] in tasks and row['annotator'] == tasks[row['task_id']]['annotator'],
                'Judgment not assigned to annotator')
        current[row['task_id']] = (row['label'], row['semantic_label'], 0)
    events, ids = set(), set()
    for row in [*originals.values(), *revisions]:
        require(all(type(row[k]) is int and row[k] in (0, 1) for k in ('label', 'semantic_label')),
                'Both labels must be binary integers')
        stamp = datetime.fromisoformat(row['saved_at_utc'])
        require(stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0, 'UTC timestamp required')
        require(isinstance(row['evidence_sha256'], str) and len(row['evidence_sha256']) == 64,
                'Invalid evidence digest')
    for row in sorted(revisions, key=lambda r: r['id']):
        require(set(row) == {'id', *REVISION}, 'Invalid revision fields')
        require(type(row['id']) is int and row['id'] > 0 and row['id'] not in ids, 'Invalid revision ID')
        require(isinstance(row['event_id'], str) and 1 <= len(row['event_id']) <= 100
                and row['event_id'] not in events, 'Duplicate or invalid revision event')
        require(row['task_id'] in originals and row['annotator'] == tasks[row['task_id']]['annotator'],
                'Revision not assigned to annotator')
        old = current[row['task_id']]
        require(type(row['previous_label']) is int and row['previous_label'] == old[0]
                and type(row['expected_revision']) is int and row['expected_revision'] == old[2],
                'Broken revision chain')
        require((row['label'], row['semantic_label']) != old[:2], 'Revision does not change either label')
        require(datetime.fromisoformat(row['saved_at_utc']) >=
                datetime.fromisoformat(originals[row['task_id']]['saved_at_utc']), 'Revision precedes original')
        current[row['task_id']] = (row['label'], row['semantic_label'], row['id'])
        events.add(row['event_id'])
        ids.add(row['id'])
    return current


def verify_inputs(queue, meta, tasks):
    require(meta.get('stage') == 'audit_post_terra' and meta.get('dual_labels') is True,
            'Active dual-label M7 queue required')
    manifest = queue.parent / 'audit_manifest.parquet'
    require(sha256_file(manifest) == meta['audit_manifest_sha256'], 'Audit manifest mismatch')
    assignments = pq.read_table(manifest).to_pylist()
    expected = Counter((r['query_id'], r['source_id'], r['candidate_column_id'], r['annotator'])
                       for r in assignments)
    actual = Counter((r['query_id'], r['source_id'], r['candidate_id'], r['annotator']) for r in tasks.values())
    require(expected == actual and len(tasks) == meta['pairs'], 'Audit assignments changed')
    group_counts = Counter(r['audit_group'] for r in assignments)
    for name, group in meta['groups'].items():
        require(group_counts[name] == group['sample'], 'Audit sample size changed')
    for row in assignments:
        group = meta['groups'][row['audit_group']]
        require((row['M_g'], row['m_g'], row['rho']) ==
                (group['population'], group['sample'], group['rho'])
                and row['rho'] == row['m_g'] / row['M_g'], 'Audit probabilities changed')
    lexical = Path(meta['lexical_path'])
    require(sha256_file(lexical / 'manifest.json') == meta['snapshot_sha256'], 'Snapshot mismatch')
    for name, stamp in meta['corpus_stamps'].items():
        stat = (lexical / name).stat()
        require([stat.st_size, stat.st_mtime_ns] == stamp, 'Corpus changed')
    for name, digest in meta['prediction_sources_sha256'].items():
        require(sha256_file(Path(name)) == digest, 'Frozen predictions changed')
    return lexical


def verify_evidence(lexical, session, tasks, rows):
    store, views = Store(lexical), {}
    try:
        for row in rows:
            task = tasks[row['task_id']]
            for key in ('source_id', 'candidate_id'):
                oid = task[key]
                if oid not in views:
                    views[oid] = evidence(store, oid)
            payload = [views[task['source_id']], views[task['candidate_id']], session]
            digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            require(digest == row['evidence_sha256'], 'Evidence receipt mismatch')
    finally:
        store.close()
    return len(rows)


def import_export(queue, source, output=None, *, apply=False):
    """Default is read-only. Apply requires a new private artifact directory."""
    queue, source = Path(queue).resolve(), Path(source).resolve()
    raw = source.read_bytes()
    exported = json.loads(raw.decode('utf-8-sig'))
    source_digest = hashlib.sha256(raw).hexdigest()
    with closing(sqlite3.connect(queue.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        require(db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'Invalid queue')
        require(not db.execute('PRAGMA foreign_key_check').fetchall(), 'Invalid queue references')
        before = state(db)
        require(len(before['metadata']) == 1, 'One queue metadata record required')
        meta = json.loads(before['metadata'][0]['payload'])
        tasks = rows_by_id(before['tasks'])
        lexical = verify_inputs(queue, meta, tasks)
        require(exported.get('campaign') == queue.parent.name, 'Campaign mismatch')
        for key in ('human_session', 'snapshot_sha256', 'audit_manifest_sha256'):
            require(exported.get(key) == meta[key], 'Export identity mismatch: ' + key)
        annotator = exported.get('annotator')
        require(annotator in ANNOTATORS, 'Invalid annotator')
        require(exported.get('labels') == {'label': 'joinability', 'semantic_label': 'semantic_relevance'},
                'Label definitions mismatch')
        incoming = rows_by_id(exported['judgments'])
        final = rows_by_id(exported['final_judgments'])
        assigned = {oid for oid, row in tasks.items() if row['annotator'] == annotator}
        require(set(incoming) == set(final) == assigned and assigned, 'Incomplete annotator export')
        require(all(r['annotator'] == annotator for r in
                    [*incoming.values(), *exported['revisions'], *final.values()]), 'Mixed annotators')
        exported_state = check_history(incoming, exported['revisions'], tasks)
        for oid, row in final.items():
            require(all(type(row[k]) is int and row[k] in (0, 1) for k in
                        ('original_label', 'original_semantic_label', 'label', 'semantic_label'))
                    and type(row['revision']) is int, 'Invalid final label types')
            require((row['label'], row['semantic_label'], row['revision']) == exported_state[oid]
                    and (row['original_label'], row['original_semantic_label']) ==
                    (incoming[oid]['label'], incoming[oid]['semantic_label']), 'Final labels disagree with history')
        originals = rows_by_id(before['judgments'])
        check_history(originals, before['revisions'], tasks)
        new_originals = []
        for oid, row in incoming.items():
            if oid in originals:
                require(row == originals[oid], 'Conflicting original judgment')
            else:
                new_originals.append(row)
        events = {r['event_id']: r for r in before['revisions']}
        require(not any(r['task_id'] in assigned and r['event_id'] not in
                        {v['event_id'] for v in exported['revisions']} for r in before['revisions']),
                'Local revisions absent from export')
        sequence = db.execute("SELECT seq FROM sqlite_sequence WHERE name='revisions'").fetchone()
        next_id = max([sequence[0] if sequence else 0, *[r['id'] for r in before['revisions']]]) + 1
        revision_map, new_revisions = {0: 0}, []
        for row in sorted(exported['revisions'], key=lambda r: r['id']):
            translated = {**row, 'expected_revision': revision_map[row['expected_revision']]}
            existing = events.get(row['event_id'])
            if existing:
                require(all(existing[k] == translated[k] for k in REVISION), 'Conflicting revision event')
                revision_map[row['id']] = existing['id']
            else:
                revision_map[row['id']] = next_id
                new_revisions.append({**translated, 'id': next_id})
                next_id += 1
        merged_originals = {**originals, **incoming}
        merged_revisions = before['revisions'] + new_revisions
        merged_state = check_history(merged_originals, merged_revisions, tasks)
        for oid, row in final.items():
            require(merged_state[oid] == (row['label'], row['semantic_label'], revision_map[row['revision']]),
                    'Imported final labels mismatch')
        acts = meta['prior_human_acts'] + len(tasks) + len(merged_revisions)
        require(acts <= meta['total_human_budget'], 'Human act budget exceeded')
        receipts = verify_evidence(lexical, meta['human_session'], tasks,
                                  [*merged_originals.values(), *merged_revisions])
        report = {'version': 'm7-human-import-v1', 'status': 'verified',
                  'created_at_utc': datetime.now(timezone.utc).isoformat(),
                  'source_sha256': source_digest, 'annotator': annotator,
                  'human_session': meta['human_session'], 'snapshot_sha256': meta['snapshot_sha256'],
                  'audit_manifest_sha256': meta['audit_manifest_sha256'],
                  'inserted_originals': len(new_originals), 'inserted_revisions': len(new_revisions),
                  'revision_id_map': revision_map, 'judgments': len(merged_originals),
                  'by_annotator': dict(Counter(r['annotator'] for r in merged_originals.values())),
                  'revisions': len(merged_revisions), 'verified_evidence_receipts': receipts,
                  'reserved_human_acts': acts, 'human_queue_budget': meta['total_human_budget'],
                  'complete': set(merged_originals) == set(tasks),
                  'queue_before_sha256': sha256_file(queue),
                  'frozen_prediction_sources': meta['prediction_sources_sha256']}
        if not apply or not new_originals and not new_revisions:
            report['status'] = 'already_imported' if apply else 'verified'
            return report
        require(output is not None, 'New private output directory required for apply')
        output = Path(output).resolve()
        require(output != queue.parent and output not in queue.parents, 'Use a separate output directory')
        output.mkdir(parents=True, exist_ok=False)
        (output / source.name).write_bytes(raw)
        require(sha256_file(output / source.name) == source_digest, 'Invalid archived export')
        backup = output / 'queue-before.sqlite'
        with closing(sqlite3.connect(backup)) as saved:
            saved.row_factory = sqlite3.Row
            db.backup(saved)
            require(saved.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'Invalid backup')
            require(state(saved) == before, 'Backup does not match verified queue')
        report['backup_sha256'] = sha256_file(backup)
    # Lock before comparing the snapshot. Concurrent revisions must never be overwritten.
    with closing(sqlite3.connect(queue, timeout=15)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        require(state(db) == before, 'Queue changed during verification; import cancelled')
        for row in new_originals:
            db.execute(f"INSERT INTO judgments({','.join(JUDGMENT)}) VALUES({','.join('?' for _ in JUDGMENT)})",
                       tuple(row[k] for k in JUDGMENT))
        for row in new_revisions:
            fields = ('id', *REVISION)
            db.execute(f"INSERT INTO revisions({','.join(fields)}) VALUES({','.join('?' for _ in fields)})",
                       tuple(row[k] for k in fields))
        actual_final = rows_by_id([dict(r) for r in db.execute('SELECT * FROM final_judgments')])
        require(set(actual_final) == set(merged_state), 'Final coverage mismatch')
        require(all((r['label'], r['semantic_label'], r['revision']) == merged_state[oid]
                    for oid, r in actual_final.items()), 'Final state mismatch')
        for oid in originals.keys() - assigned:
            require(dict(db.execute('SELECT * FROM judgments WHERE task_id=?', (oid,)).fetchone()) == originals[oid],
                    'Another annotator changed')
        require(not db.execute('PRAGMA foreign_key_check').fetchall(), 'Invalid imported references')
        meta.update(human_labels_collected=len(actual_final),
                    status='complete_human_annotation' if report['complete'] else 'human_annotation_in_progress')
        db.execute('UPDATE metadata SET payload=?', (json.dumps(meta),))
    report.update(status='imported', queue_after_sha256=sha256_file(queue))
    (output / 'import-report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--queue', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    result = import_export(args.queue, args.input, args.output, apply=args.apply)
    # Detailed history and provenance remain only in the private artifact directory.
    print(json.dumps({k: result[k] for k in ('status', 'inserted_originals', 'inserted_revisions',
        'judgments', 'by_annotator', 'revisions', 'verified_evidence_receipts', 'complete')}, indent=2))


if __name__ == '__main__':
    main()
