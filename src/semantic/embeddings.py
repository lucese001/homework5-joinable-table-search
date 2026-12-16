"""Prepare, resume and publish a generation of Mentor embeddings."""

import argparse
from contextlib import closing
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from uuid import uuid4

from elasticsearch import ApiError, TransportError
import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from src.index.identity import client_for
from src.lexical.generation import generation_path
from src.semantic.descriptions import atomic_json, file_digest
from src.semantic.embedding_batches import (BATCH_TOKEN_NANODOLLARS, INPUTS_PER_JOB, initialize,
                                            load_json, run_batches, single_writer)
from src.semantic.embedding_inputs import Corpus, DIMENSIONS, INPUT, MODEL
from src.semantic.openai_embeddings import OpenAI, api_key
from src.semantic.vector_index import (PROGRESS, directory, load_publication, preflight, publish, verify)


GIB = 1024**3
NANODOLLARS = 10**9


def build_plan(corpus, output=None):
    import tiktoken

    tokenizer = tiktoken.encoding_for_model(MODEL)
    chunks = []
    counts = dict(tables=0, columns=0)
    rows = []

    def flush():
        shard = len(chunks)
        chunk = {"shard": shard, "count": len(rows), "tokens": sum(len(row["tokens"]) for row in rows)}
        if output is not None:
            path = output / f"{shard:04d}.parquet"
            pq.write_table(pa.Table.from_pylist(rows, schema=INPUT), path, compression="zstd")
            chunk["sha256"] = file_digest(path)
        chunks.append(chunk)
        rows.clear()

    for row in corpus.documents(tokenizer):
        counts[row["role"]] += 1
        rows.append(row)
        if len(rows) == INPUTS_PER_JOB:
            flush()
    if rows:
        flush()
    if counts["tables"] != corpus.coverage["profiled_tables"] or not all(counts.values()):
        raise ValueError("Il corpus non contiene i profili validati attesi per tabelle e colonne.")
    return {"run": uuid4().hex, "identity": corpus.identity, "coverage": corpus.coverage, "counts": counts,
            "chunks": chunks, "tokens": sum(chunk["tokens"] for chunk in chunks)}


def describe(plan):
    count = sum(plan["counts"].values())
    # Measured on 4096 Mentor profiles and their columns, with float32
    # fixture vectors. Allow additional room for shard growth and merges.
    elastic = (plan["counts"]["tables"] * (5 * DIMENSIONS + 3200)
               + plan["counts"]["columns"] * (5 * DIMENSIONS + 3000))
    return dict(identity=plan["identity"], coverage=plan["coverage"], counts=plan["counts"],
                input_tokens=plan["tokens"], batches=len(plan["chunks"]),
                estimated_usd=plan["tokens"] * BATCH_TOKEN_NANODOLLARS / NANODOLLARS,
                archive_bytes_estimate=count * (4 * DIMENSIONS + 380),
                elastic_bytes_estimate=elastic * 135 // 100)


def free_space(path, needed):
    free = shutil.disk_usage(path).free
    if free < needed:
        raise RuntimeError(f"Spazio insufficiente per {path}: {free / GIB:.1f} GiB disponibili, "
                           f"{needed / GIB:.1f} GiB stimati. Puoi usare --work-dir su un altro volume.")


def plan_for(work, corpus, dry_run):
    if (work / "plan" / "manifest.json").exists():
        plan = load_json(work / "plan" / "manifest.json")
        if plan["identity"] != corpus.identity:
            raise ValueError("La directory di lavoro contiene un altro snapshot o un altro export.")
        if not dry_run:
            for chunk in plan["chunks"]:
                path = work / "plan" / f"{chunk['shard']:04d}.parquet"
                if file_digest(path) != chunk["sha256"]:
                    raise ValueError(f"Hash del piano non valido: {path}")
        return plan
    if dry_run:
        return build_plan(corpus)
    pending = work / "plan.tmp"
    pending.mkdir(exist_ok=True)
    free_space(work, GIB)
    plan = build_plan(corpus, pending)
    atomic_json(pending / "manifest.json", plan)
    pending.rename(work / "plan")
    return plan


def status_writer(public, plan):
    last = None

    def save(phase, db, charged=None, *, indexed=None):
        nonlocal last
        summary = db.execute("SELECT coalesce(sum(saved), 0), coalesce(sum(charged), 0), "
                             "count(CASE WHEN state = 'submitted' THEN 1 END) FROM jobs").fetchone()
        saved, spent, running = summary
        total = sum(plan["counts"].values())
        indexed = total if phase == "ready" else (indexed if indexed is not None else (last or {}).get("indexed", 0))
        status = {"run": plan["run"], "snapshot_sha256": plan["identity"]["snapshot_sha256"], "phase": phase,
                  "saved": saved, "indexed": indexed, "total": total, "running_batches": running,
                  "estimated_spend_usd": (spent if charged is None else charged) * BATCH_TOKEN_NANODOLLARS / NANODOLLARS,
                  "coverage": plan["coverage"]}
        if status != last:
            atomic_json(public / PROGRESS, status)
            print(f"{phase}: {saved:,}/{status['total']:,} embedding in archivio · "
                  f"{indexed:,} indicizzati · {running} batch attivi · USD {status['estimated_spend_usd']:.2f}", flush=True)
            last = status

    return save


def index_only_stage(client, work):
    stage = work / "indexing.json"
    if stage.exists() and any(spec.get("uuid") and not client.indices.exists(index=spec["index"])
                              for spec in load_json(stage)["indexes"].values()):
        stage.rename(work / f"indexing-missing-{uuid4().hex}.json")


def run(args):
    root = args.lexical_root.resolve()
    generation = args.generation or load_json(root / "active.json")["generation"]
    snapshot = generation_path(root, generation)
    public = directory(root, generation)
    profiles = args.profiles_dir or public
    work = (args.work_dir or public / "embeddings").resolve()
    if args.dry_run:
        corpus = Corpus(snapshot, profiles / "profiles.parquet", profiles / "report.json")
        existing_path = next(path for path in (work, *work.parents) if path.exists())
        estimate = describe(plan_for(work, corpus, True)) | {
            "work_directory": str(work), "local_free_bytes": shutil.disk_usage(existing_path).free}
        print(json.dumps(estimate, indent=2, ensure_ascii=False))
        return
    if args.index_only and not (work / "plan" / "manifest.json").exists():
        raise FileNotFoundError(f"Archivio e piano assenti: {work}")
    work.mkdir(parents=True, exist_ok=True)
    public.mkdir(parents=True, exist_ok=True)
    with single_writer(public / ".embedding.lock"), single_writer(work / ".writer.lock"):
        if args.index_only:
            plan = load_json(work / "plan" / "manifest.json")
            if (plan["identity"]["snapshot_sha256"] != file_digest(snapshot / "manifest.json")
                    or plan["identity"]["generation"] != generation):
                raise ValueError("L’archivio non corrisponde allo snapshot selezionato.")
            if not (work / "checkpoint.sqlite").exists():
                raise FileNotFoundError("Checkpoint SQLite dell’archivio assente.")
        else:
            corpus = Corpus(snapshot, profiles / "profiles.parquet", profiles / "report.json")
            plan = plan_for(work, corpus, False)
        estimate = describe(plan)
        print(json.dumps(estimate, indent=2, ensure_ascii=False), flush=True)
        progress = status_writer(public, plan)
        budget = int(args.budget_usd * NANODOLLARS) // BATCH_TOKEN_NANODOLLARS
        if not args.index_only and plan["tokens"] > budget:
            raise ValueError(f"Stima di USD {estimate['estimated_usd']:.2f} oltre il tetto di USD {args.budget_usd}.")
        if not args.index_only and max(chunk["tokens"] for chunk in plan["chunks"]) > args.queue_tokens:
            raise ValueError("Aumenta --queue-tokens per contenere lo shard più grande.")
        with closing(sqlite3.connect(work / "checkpoint.sqlite")) as db, client_for(args.elastic_url, timeout=60) as client:
            initialize(db)
            saved = db.execute("SELECT coalesce(sum(saved), 0) FROM jobs").fetchone()[0]
            total = sum(plan["counts"].values())
            if not 0 <= saved <= total or (args.index_only and saved != total):
                raise ValueError(f"Archivio con {saved} vettori registrati su {total} attesi. Riprendi la generazione.")
            if not args.index_only:
                try:
                    old = load_publication(public, generation, plan["identity"]["snapshot_sha256"])
                except FileNotFoundError:
                    old = None
                if old and old["run"] == plan["run"]:
                    verify(client, old["identity"], old["indexes"])
                    progress("ready", db)
                    return
            else:
                index_only_stage(client, work)
            staging = work / "indexing.json"
            staged_bytes = 0
            if staging.exists():
                for spec in load_json(staging)["indexes"].values():
                    if client.indices.exists(index=spec["index"]):
                        stats = client.indices.stats(index=spec["index"], metric="store")
                        staged_bytes += stats["_all"]["primaries"]["store"]["size_in_bytes"]
            archive_left = estimate["archive_bytes_estimate"] * (total - saved) // total
            elastic_left = max(0, estimate["elastic_bytes_estimate"] - staged_bytes)
            free_space(work, archive_left + GIB)
            # Docker Desktop's local Elasticsearch volume can grow on the same host disk.
            host = args.elastic_storage_dir
            if host is None and os.name == "nt" and httpx.URL(args.elastic_url).host in {"localhost", "127.0.0.1", "::1"}:
                host = Path(os.environ.get("LOCALAPPDATA", str(work)))
            if host is not None:
                host = host.resolve()
                shared = archive_left if host.stat().st_dev == work.stat().st_dev else 0
                free_space(host, shared + elastic_left + GIB)
            preflight(client, elastic_left)
            try:
                if not args.index_only and saved < total:
                    key = api_key()
                    if not key:
                        raise ValueError("Inserisci OPENAI_API_KEY nel .env o nell’ambiente.")
                    with OpenAI(key) as provider:
                        run_batches(work, db, provider, plan, budget, args.queue_tokens, progress,
                                    retry_unconfirmed=args.retry_unconfirmed)
                if plan["identity"]["snapshot_sha256"] != file_digest(snapshot / "manifest.json"):
                    raise ValueError("Lo snapshot lessicale è cambiato durante la generazione.")
                progress("indexing", db)
                publish(client, work, public, db, plan, progress)
                progress("ready", db)
            except BaseException:
                progress("interrupted", db)
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", help="Snapshot lessicale, predefinito quello attivo.")
    parser.add_argument("--lexical-root", type=Path, default=Path("data/processed/lexical"))
    parser.add_argument("--profiles-dir", type=Path)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--elastic-url", default=os.environ.get("MENTOR_ELASTIC_URL", "http://127.0.0.1:9220"))
    parser.add_argument("--elastic-storage-dir", type=Path, help="Percorso locale effettivo del volume dati di Elasticsearch.")
    parser.add_argument("--budget-usd", type=Decimal, default=Decimal("8.50"))
    parser.add_argument("--queue-tokens", type=int, default=15_000_000)
    parser.add_argument("--retry-unconfirmed", metavar="TENTATIVO",
                        help="Ritenta un invio incerto dopo aver verificato che OpenAI non lo ha accettato.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--index-only", action="store_true")
    args = parser.parse_args()
    if not args.budget_usd.is_finite() or args.budget_usd <= 0 or args.queue_tokens <= 0:
        parser.error("Budget e token in coda devono essere positivi.")
    try:
        run(args)
    except KeyboardInterrupt:
        print("Interrotto. Ripeti lo stesso comando per riprendere.", file=sys.stderr)
        return 130
    except (ValueError, KeyError, OSError, RuntimeError, sqlite3.Error, ApiError, TransportError, httpx.HTTPError) as error:
        print(f"Generazione interrotta. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
