"""Post-Terra stratified probability audit, original-cell queue and append-only corrections."""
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
from src.evaluation.pooling import capped_allocate
from src.lexical.store import Store


def revision_schema(db):
    db.executescript("""
        CREATE TABLE revisions(id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL REFERENCES tasks, annotator TEXT NOT NULL,
            previous_label INTEGER NOT NULL CHECK(previous_label IN (0,1)),
            label INTEGER NOT NULL CHECK(label IN (0,1)), saved_at_utc TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL, expected_revision INTEGER NOT NULL,
            event_id TEXT NOT NULL UNIQUE);
        CREATE TRIGGER immutable_revisions_update BEFORE UPDATE ON revisions
            BEGIN SELECT RAISE(ABORT,'Immutable revision'); END;
        CREATE TRIGGER immutable_revisions_delete BEFORE DELETE ON revisions
            BEGIN SELECT RAISE(ABORT,'Immutable revision'); END;
        CREATE VIEW final_judgments AS SELECT j.task_id,j.annotator,j.label AS original_label,
            coalesce((SELECT r.label FROM revisions r WHERE r.task_id=j.task_id ORDER BY id DESC LIMIT 1),j.label) AS label,
            coalesce((SELECT r.id FROM revisions r WHERE r.task_id=j.task_id ORDER BY id DESC LIMIT 1),0) AS revision
            FROM judgments j;
    """)


def sample(pool, predictions, *, pairs=420, seed=46):
    """Four global SRSWOR strata: union top-10 crossed with frozen Terra vote."""
    keys = [(r["query_id"],r["candidate_column_id"]) for r in pool]
    if len(set(keys)) != len(keys) or not 1 <= pairs <= len(pool):
        raise ValueError("Invalid audit frame or sample size")
    predicted = {(r["query_id"],r["candidate_column_id"]):r["relevant"] for r in predictions}
    if len(predicted)!=len(predictions) or set(predicted)!=set(keys) or any(type(v) is not int or v not in (0,1) for v in predicted.values()):
        raise ValueError("Complete unique binary Terra predictions required")
    groups = {name:[] for name in ("G1","G2","G3","G4")}
    for r in pool:
        vote = predicted[r["query_id"],r["candidate_column_id"]]
        name = ("G1" if vote else "G2") if r["top10"] else ("G3" if vote else "G4")
        groups[name].append(r)
    capacities = {name:len(rows) for name,rows in groups.items()}
    quotas = capped_allocate(pairs,dict(G1=124,G2=100,G3=99,G4=124),capacities)
    selected, report = [], {}
    for name,rows in groups.items():
        n,N = quotas[name],len(rows)
        if N and not n:
            raise ValueError("Nonempty stratum needs positive inclusion probability")
        rows = sorted(rows,key=lambda r:(r["query_id"],r["candidate_column_id"]))
        chosen = random.Random(f"{seed}:{name}").sample(rows,n)
        selected.extend({**r,"audit_group":name,"M_g":N,"m_g":n,
                         "rho":n/N} for r in chosen)
        report[name] = {"population":N,"sample":n,"rho":n/N if N else None}
    random.Random(f"{seed}:assignment").shuffle(selected)
    return selected, report


def load_predictions(runs, expected_snapshot=None):
    result, hashes, freeze = [], {}, None
    for run in runs:
        complete = json.loads((run/"complete.json").read_text(encoding="utf-8"))
        if complete.get("status") != "complete" or complete.get("unresolved_pairs") != 0:
            raise ValueError("Incomplete Terra run")
        if expected_snapshot is not None and complete.get("snapshot_sha256") != expected_snapshot:
            raise ValueError("Terra snapshot mismatch")
        if not complete.get("m5_freeze_sha256") or freeze is not None and complete["m5_freeze_sha256"] != freeze:
            raise ValueError("Terra judge freeze mismatch")
        freeze = complete["m5_freeze_sha256"]
        path = run/"judgments_llm.parquet"
        if sha256_file(path) != complete["judgments_sha256"]:
            raise ValueError("Changed Terra predictions")
        hashes[str(path.resolve())] = complete["judgments_sha256"]
        hashes[str((run/"complete.json").resolve())] = sha256_file(run/"complete.json")
        rows = pq.read_table(path).to_pylist()
        if any(r.get("status") != "judged" for r in rows):
            raise ValueError("Unjudged Terra row")
        result.extend(rows)
    return result, hashes


def prepare(root, generation, output, prediction_runs, *, pairs=420, prior_acts=53, budget=500):
    if output.exists():
        raise FileExistsError(output)
    if prior_acts + pairs > budget:
        raise ValueError("Human budget exceeded")
    complete = json.loads((generation/"complete.json").read_text(encoding="utf-8"))
    if complete.get("status") != "complete" or not complete.get("m4_complete"):
        raise ValueError("Incomplete pools")
    for name,entry in complete["artifacts"].items():
        if sha256_file(generation/name) != entry["sha256"]:
            raise ValueError("Pool artifact changed: "+name)
    lexical = root/"data/processed/lexical"/complete["generation"]
    if sha256_file(lexical/"manifest.json") != complete["snapshot_sha256"]:
        raise ValueError("Snapshot mismatch")
    manifest = json.loads((lexical/"manifest.json").read_text(encoding="utf-8"))
    for name in ("lookup.sqlite","cells.parquet","columns.parquet"):
        if sha256_file(lexical/name) != manifest["artifacts"][name]["sha256"]:
            raise ValueError("Corpus changed: "+name)
    queries = {q["query_id"]:q for q in pq.read_table(generation/"queries.parquet").to_pylist()}
    pool = pq.read_table(generation/"pool.parquet").to_pylist()
    dev = {(r["query_id"],r["candidate_column_id"]) for r in pq.read_table(generation/"development.parquet").to_pylist()}
    if len(queries)!=20 or len(pool)!=8000 or any(sum(r["query_id"]==qid for r in pool)!=400 for qid in queries):
        raise ValueError("Expected twenty approved pools of 400")
    if dev & {(r["query_id"],r["candidate_column_id"]) for r in pool}:
        raise ValueError("Development overlap")
    predictions, prediction_hashes = load_predictions(prediction_runs,complete["snapshot_sha256"])
    selected,groups = sample(pool,predictions,pairs=pairs)
    store = Store(lexical)
    try:
        for row in selected:
            q=queries[row["query_id"]]
            col=store.column(row["candidate_column_id"])
            if col["table_id"] != row["table_id"] or col["table_id"] == q["table_id"]:
                raise ValueError("Invalid candidate")
            evidence(store,q["column_id"])
            evidence(store,col["column_id"])
    finally:
        store.close()
    output.mkdir(parents=True,exist_ok=False)
    rows = [{"query_id":r["query_id"],"source_id":queries[r["query_id"]]["column_id"],
             "candidate_column_id":r["candidate_column_id"],"audit_group":r["audit_group"],
             "M_g":r["M_g"],"m_g":r["m_g"],"rho":r["rho"],"annotator":ANNOTATORS[i%3]}
             for i,r in enumerate(selected)]
    pq.write_table(pa.Table.from_pylist(rows),output/"audit_manifest.parquet",compression="zstd")
    meta = {"stage":"audit_post_terra","status":"ready_for_human_annotation","seed":46,
        "design":"global_top10_cross_terra_srswor","pairs":pairs,"queries":20,"groups":groups,
        "prior_human_acts":prior_acts,"total_human_budget":budget,"correction_reserve":budget-prior_acts-pairs,
        "allow_revisions":True,"annotators":list(ANNOTATORS),"assignment":"shuffled_round_robin",
        "assignment_counts":dict(Counter(r["annotator"] for r in rows)),
        "per_query_counts":dict(sorted(Counter(r["query_id"] for r in rows).items())),
        "snapshot_sha256":complete["snapshot_sha256"],"pool_complete_sha256":sha256_file(generation/"complete.json"),
        "audit_manifest_sha256":sha256_file(output/"audit_manifest.parquet"),
        "lexical_path":str(lexical.resolve()),"created_at_utc":datetime.now(timezone.utc).isoformat(),
        "corpus_stamps":{n:[(lexical/n).stat().st_size,(lexical/n).stat().st_mtime_ns]
                         for n in ("manifest.json","lookup.sqlite","cells.parquet","columns.parquet")},
        "prediction_sources_sha256":prediction_hashes,"human_labels_collected":0}
    with closing(sqlite3.connect(output/"queue.sqlite")) as db,db:
        db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE metadata(payload TEXT NOT NULL);
            CREATE TABLE tasks(task_id TEXT PRIMARY KEY,ordinal INTEGER UNIQUE NOT NULL,
                annotator TEXT NOT NULL,query_id TEXT NOT NULL,source_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,UNIQUE(query_id,candidate_id));
            CREATE TABLE judgments(task_id TEXT PRIMARY KEY REFERENCES tasks,annotator TEXT NOT NULL,
                label INTEGER NOT NULL CHECK(label IN (0,1)),saved_at_utc TEXT NOT NULL,evidence_sha256 TEXT NOT NULL);
            CREATE TRIGGER immutable_judgments_update BEFORE UPDATE ON judgments
                BEGIN SELECT RAISE(ABORT,'Immutable judgment'); END;
            CREATE TRIGGER immutable_judgments_delete BEFORE DELETE ON judgments
                BEGIN SELECT RAISE(ABORT,'Immutable judgment'); END;
        """)
        revision_schema(db)
        db.execute("INSERT INTO metadata VALUES(?)",(json.dumps(meta),))
        db.executemany("INSERT INTO tasks VALUES(?,?,?,?,?,?)",[(secrets.token_urlsafe(18),i,r["annotator"],
            r["query_id"],r["source_id"],r["candidate_column_id"]) for i,r in enumerate(rows)])
    (output/"ready.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--generation",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--predictions",type=Path,nargs="+",required=True)
    args=p.parse_args()
    print(json.dumps(prepare(args.root.resolve(),args.generation.resolve(),args.output.resolve(),[r.resolve() for r in args.predictions])))


if __name__ == "__main__":
    main()
