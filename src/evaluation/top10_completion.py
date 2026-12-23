"""Prepare a separate, blinded census of unaudited union-top-10 pairs."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import secrets
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq

from src.data.pipeline import sha256_file
from src.evaluation.human import ANNOTATORS, evidence
from src.lexical.store import Store


ENGINES = ("lexical", "semantic", "hybrid")
MANIFEST_SCHEMA = pa.schema([
    ("query_id", pa.string()), ("source_id", pa.string()),
    ("candidate_column_id", pa.string()), ("annotator", pa.string()),
    ("ranks", pa.struct([(name, pa.int32()) for name in ENGINES])),
])


def missing_pairs(runs, judged):
    """Deduplicate by query/candidate, retaining all contributing engine ranks."""
    head, positions = {}, set()
    for row in runs:
        if row["engine"] not in ENGINES or type(row["rank"]) is not int or row["rank"] < 1:
            raise ValueError("Invalid frozen engine or rank")
        if row["rank"] > 10:
            continue
        position = (row["query_id"], row["engine"], row["rank"])
        if position in positions:
            raise ValueError("Duplicate frozen rank")
        positions.add(position)
        key = (row["query_id"], row["candidate_column_id"])
        ranks = head.setdefault(key, dict.fromkeys(ENGINES))
        if ranks[row["engine"]] is not None:
            raise ValueError("Repeated candidate in one engine")
        ranks[row["engine"]] = row["rank"]
    return head, {key: ranks for key, ranks in head.items() if key not in judged}


def prepare(generation, audit, output, *, annotator="Luca", seed=20261220):
    generation, audit, output = map(lambda p: Path(p).resolve(), (generation, audit, output))
    if output.exists():
        raise FileExistsError(output)
    if annotator not in ANNOTATORS:
        raise ValueError("Unknown annotator")
    complete_path = generation / "complete.json"
    complete = json.loads(complete_path.read_text(encoding="utf-8"))
    if complete.get("status") != "complete" or not complete.get("m4_complete"):
        raise ValueError("Incomplete frozen pools")
    hashes = {str(complete_path): sha256_file(complete_path), str(audit): sha256_file(audit)}
    for name, entry in complete["artifacts"].items():
        path = generation / name
        if sha256_file(path) != entry["sha256"]:
            raise ValueError("Changed frozen artifact: " + name)
        hashes[str(path)] = entry["sha256"]
    with closing(sqlite3.connect(audit.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        meta = json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])
        if not meta.get("dual_labels"):
            raise ValueError("Dual-label human reference required")
        human = db.execute("SELECT t.query_id,t.candidate_id,f.label,f.semantic_label "
                           "FROM tasks t JOIN final_judgments f USING(task_id)").fetchall()
        task_count = db.execute("SELECT count(*) FROM tasks").fetchone()[0]
        revisions = db.execute("SELECT count(*) FROM revisions").fetchone()[0]
        schemas = [db.execute("SELECT sql FROM sqlite_master WHERE name=?", (name,)).fetchone()[0]
                   for name in ("metadata", "tasks", "judgments", "revisions")]
        schemas += [r[0] for r in db.execute(
            "SELECT sql FROM sqlite_master WHERE type IN ('trigger','view') ORDER BY type,name")]
    if len(human) != task_count or len({r[:2] for r in human}) != len(human):
        raise ValueError("Incomplete or duplicate human reference")
    if any(type(y) is not int or y not in (0, 1) for r in human for y in r[2:]):
        raise ValueError("Both human labels must be final and binary")
    if (meta["snapshot_sha256"] != complete["snapshot_sha256"]
            or meta["pool_complete_sha256"] != hashes[str(complete_path)]):
        raise ValueError("Audit/pool identity mismatch")
    lexical = Path(meta["lexical_path"])
    if sha256_file(lexical / "manifest.json") != complete["snapshot_sha256"]:
        raise ValueError("Corpus manifest mismatch")
    for name, stamp in meta["corpus_stamps"].items():
        stat = (lexical / name).stat()
        if [stat.st_size, stat.st_mtime_ns] != stamp:
            raise ValueError("Changed attested corpus: " + name)
    queries = {r["query_id"]: r for r in pq.read_table(generation / "queries.parquet").to_pylist()}
    pool = pq.read_table(generation / "pool.parquet").to_pylist()
    pool_keys = {(r["query_id"], r["candidate_column_id"]) for r in pool}
    if len(pool_keys) != len(pool):
        raise ValueError("Duplicate pool pair")
    runs = pq.read_table(generation / "runs.parquet").to_pylist()
    judged = {r[:2] for r in human}
    head, missing = missing_pairs(runs, judged)
    if (not set(head) <= pool_keys or not judged <= pool_keys
            or set(head) != {(r["query_id"], r["candidate_column_id"]) for r in pool if r["top10"]}):
        raise ValueError("Frozen top-10/pool/human membership mismatch")
    ordered = sorted(missing)
    random.Random(seed).shuffle(ordered)
    rows = [dict(query_id=q, source_id=queries[q]["column_id"], candidate_column_id=c,
                 annotator=annotator, ranks=missing[q, c]) for q, c in ordered]
    store = Store(lexical)
    try:
        for row in rows:
            q = queries[row["query_id"]]
            if store.column(row["candidate_column_id"])["table_id"] == q["table_id"]:
                raise ValueError("Source table in candidate queue")
            evidence(store, row["source_id"])
            evidence(store, row["candidate_column_id"])
    finally:
        store.close()
    used = meta["prior_human_acts"] + len(human) + revisions
    reserve = meta["total_human_budget"] - used
    if reserve < 0:
        raise ValueError("Invalid previous human ledger")
    report = dict(stage="top10_completion", status="ready_for_human_annotation",
        design="census_missing_union_top10", seed=seed, pairs=len(rows), queries=len(queries),
        union_top10_pairs=len(head), already_judged_top10_pairs=len(head) - len(rows),
        deduplication_key=["query_id", "candidate_column_id"],
        assignment="single_annotator_shuffled", annotators=[annotator],
        assignment_counts={annotator: len(rows)},
        per_query_counts=dict(sorted(Counter(r["query_id"] for r in rows).items())),
        dual_labels=True, allow_revisions=True, human_session=secrets.token_hex(16),
        prior_human_acts=used, total_human_budget=meta["total_human_budget"] + len(rows),
        correction_reserve=reserve, additional_pair_budget=len(rows),
        budget_note="Existing correction reserve is shared with the original audit, not an additional reserve; repeated pilot ledger remains separate.",
        snapshot_sha256=meta["snapshot_sha256"], lexical_path=str(lexical),
        corpus_stamps=meta["corpus_stamps"], source_audit=str(audit),
        source_audit_sha256=hashes[str(audit)], inputs_sha256=hashes,
        original_audit="preserved; original SRSWOR probabilities unchanged",
        inference="supplementary top-10 census; do not append as additional SRSWOR draws",
        human_labels_collected=0, created_at_utc=datetime.now(timezone.utc).isoformat())
    if any(sha256_file(Path(path)) != digest for path, digest in hashes.items()):
        raise ValueError("Frozen input changed during preparation")
    output.mkdir(parents=True, exist_ok=False)
    manifest_path = output / "census_manifest.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=MANIFEST_SCHEMA), manifest_path, compression="zstd")
    report["census_manifest_sha256"] = sha256_file(manifest_path)
    queue_path = output / "queue.sqlite"
    with queue_path.open("xb"):
        pass
    with closing(sqlite3.connect(queue_path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        for sql in schemas:
            db.execute(sql)
        db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(report),))
        db.executemany("INSERT INTO tasks VALUES(?,?,?,?,?,?)", [
            (secrets.token_urlsafe(18), i, annotator, r["query_id"], r["source_id"], r["candidate_column_id"])
            for i, r in enumerate(rows)])
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Invalid supplementary queue")
    (output / "ready.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--annotator", choices=ANNOTATORS, default="Luca")
    args = parser.parse_args()
    report = prepare(args.generation, args.audit, args.output, annotator=args.annotator)
    print(json.dumps({k: report[k] for k in ("pairs", "union_top10_pairs", "already_judged_top10_pairs")}))


if __name__ == "__main__":
    main()
