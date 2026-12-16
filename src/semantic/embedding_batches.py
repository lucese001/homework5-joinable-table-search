"""Reconcile submitted OpenAI batches with durable, immutable Parquet fragments."""

from contextlib import contextmanager
import json
import os
import shutil
import sqlite3
import time

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from src.semantic.descriptions import atomic_json, file_digest
from src.semantic.embedding_inputs import MODEL, REPRESENTATION, VECTOR
from src.semantic.openai_embeddings import APIError, ENDPOINT, embedding_body, unpack_vectors


INPUTS_PER_JOB = 20_000
INPUTS_PER_REQUEST = 32
BATCH_TOKEN_NANODOLLARS = 65
MAX_ATTEMPTS = 3
MAX_ACTIVE_JOBS = 20
VECTOR_COMPRESSION = {"compression": "zstd", "use_dictionary": [name for name in VECTOR.names if name != "vector"],
                      "use_byte_stream_split": ["vector.list.element"]}
TERMINAL = {"completed", "expired", "cancelled", "failed"}
RETRYABLE_CODES = {"batch_expired", "batch_cancelled", "request_timeout", "server_error", "rate_limit_exceeded",
                   "token_limit_exceeded", "batch_token_limit_exceeded"}


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def single_writer(path):
    """An OS lock is released even when the process is killed."""
    with path.open("a+b") as lock:
        if lock.seek(0, os.SEEK_END) == 0:
            lock.write(b"\x00")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("Una generazione semantica è già in esecuzione in questa directory.") from error
        yield


def initialize(db):
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            shard INTEGER NOT NULL, attempt INTEGER NOT NULL, state TEXT NOT NULL, tokens INTEGER NOT NULL,
            file_id TEXT, batch_id TEXT, charged INTEGER, saved INTEGER, PRIMARY KEY (shard, attempt)
        );
        CREATE TABLE IF NOT EXISTS done (shard INTEGER PRIMARY KEY);
    """)


def locations(work, job):
    name = f"{job['shard']:04d}-{job['attempt']:02d}"
    return work / f"{name}.jsonl", work / "fragments" / name


def archive_info(path):
    return load_json(path / "outcome.json")


def document_key(row):
    return f"{row['role']}/{row['id']}"


def completed_ids(work, db, shard):
    result = set()
    for job in db.execute("SELECT * FROM jobs WHERE shard = ? AND state = 'archived' ORDER BY attempt", (shard,)):
        _, path = locations(work, job)
        result.update(archive_info(path)["ids"])
    return result


def requests_for(work, db, job):
    done = completed_ids(work, db, job["shard"])
    planned = work / "plan" / f"{job['shard']:04d}.parquet"
    pending = [row for row in pq.read_table(planned).to_pylist() if document_key(row) not in done]
    return {f"r{start // INPUTS_PER_REQUEST:04d}": pending[start:start + INPUTS_PER_REQUEST]
            for start in range(0, len(pending), INPUTS_PER_REQUEST)}


def write_job(path, requests):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for request_id, rows in requests.items():
            stream.write(json.dumps({"custom_id": request_id, "method": "POST", "url": ENDPOINT,
                                     "body": embedding_body([row["tokens"] for row in rows])},
                                    separators=(",", ":")) + "\n")
    if path.stat().st_size >= 200_000_000 or sum(map(len, requests.values())) > 50_000:
        raise ValueError("Il file supera i limiti OpenAI Batch per gli embedding.")


def archive_output(work, db, provider, run, job, remote):
    input_path, target = locations(work, job)
    if not target.exists():
        temporary = target.with_name(target.name + ".tmp")
        temporary.mkdir(parents=True, exist_ok=True)
        requests = requests_for(work, db, job)
        received, ids, failures = set(), [], []
        token_usage = 0
        parquet = temporary / "vectors.parquet"
        schema = VECTOR.with_metadata({"model": MODEL, "representation": REPRESENTATION,
                                       "run": run, "batch_id": job["batch_id"]})
        with pq.ParquetWriter(parquet, schema, **VECTOR_COMPRESSION) as writer:
            rows = []
            for file_id in filter(None, (remote.get("output_file_id"), remote.get("error_file_id"))):
                for line in provider.output(file_id):
                    if not line:
                        continue
                    entry = json.loads(line)
                    key = entry.get("custom_id")
                    if key not in requests or key in received:
                        raise ValueError("Output Batch con custom_id sconosciuto o duplicato.")
                    received.add(key)
                    response = entry.get("response") or {}
                    status = response.get("status_code")
                    body = response.get("body") or {}
                    usage = body.get("usage") or {}
                    token_usage += usage.get("prompt_tokens") or 0
                    if status == 200 and not entry.get("error"):
                        vectors = unpack_vectors(body, len(requests[key]))
                        ids.extend(document_key(row) for row in requests[key])
                        rows.extend({k: v for k, v in row.items() if k != "tokens"} | {"vector": vector}
                                    for row, vector in zip(requests[key], vectors))
                        if len(rows) >= 1024:
                            writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                            rows.clear()
                    else:
                        code = (entry.get("error") or body.get("error") or {}).get("code") or ""
                        failures.append({"request": key, "status": status, "code": code,
                                         "retryable": code in RETRYABLE_CODES or status in {408, 429, 500, 502, 503, 504}})
            if rows:
                writer.write_table(pa.Table.from_pylist(rows, schema=schema))
        with parquet.open("r+b") as stream:
            os.fsync(stream.fileno())
        missing = requests.keys() - received
        if missing:
            errors = (remote.get("errors") or {}).get("data") or []
            rejected = (remote["status"] == "failed" and errors
                        and all(error.get("code") in RETRYABLE_CODES for error in errors)
                        and (remote.get("request_counts") or {}).get("completed") == 0)
            retryable = remote["status"] in {"cancelled", "expired"} or bool(rejected)
            failures.extend({"request": key, "code": remote["status"], "retryable": retryable}
                            for key in sorted(missing))
        reported_usage = (remote.get("usage") or {}).get("input_tokens") or 0
        saved = set(ids)
        minimum = sum(len(row["tokens"]) for group in requests.values() for row in group if document_key(row) in saved)
        atomic_json(temporary / "outcome.json", {
            "batch_id": job["batch_id"], "status": remote["status"], "ids": ids, "failures": failures,
            "charged_tokens": max(reported_usage, token_usage, minimum), "sha256": file_digest(parquet),
        })
        temporary.rename(target)
    outcome = archive_info(target)
    if outcome["batch_id"] != job["batch_id"] or outcome["sha256"] != file_digest(target / "vectors.parquet"):
        raise ValueError("Il frammento di embedding non coincide con il batch registrato.")
    with db:
        db.execute("UPDATE jobs SET state = 'archived', charged = ?, saved = ? WHERE shard = ? AND attempt = ?",
                   (outcome["charged_tokens"], len(outcome["ids"]), job["shard"], job["attempt"]))
    input_path.unlink(missing_ok=True)
    return outcome


def advance_job(work, db, provider, run, job, retry_unconfirmed=None):
    def update(state, **fields):
        changes = {"state": state, **fields}
        assignments = ", ".join(f"{key} = ?" for key in changes)
        with db:
            db.execute(f"UPDATE jobs SET {assignments} WHERE shard = ? AND attempt = ?",
                       (*changes.values(), job["shard"], job["attempt"]))
        job.update(changes)

    path, fragment = locations(work, job)
    attempt = path.stem
    if job["state"] == "queued":
        write_job(path, requests_for(work, db, job))
        update("uploaded", file_id=provider.upload(path))
    if job["state"] == "creating":
        batch_id = provider.find_batch(job["file_id"], run, attempt)
        if batch_id:
            update("submitted", batch_id=batch_id)
        elif retry_unconfirmed == attempt:
            update("uploaded")
        else:
            raise RuntimeError(f"Invio del batch {attempt} incerto (file {job['file_id']}, run {run}). "
                               "Ripeti con la stessa chiave per riconciliare il batch. Se hai verificato che "
                               f"l’invio non è stato accettato, aggiungi --retry-unconfirmed {attempt}.")
    if job["state"] == "uploaded":
        update("creating")
        try:
            batch_id = provider.create(job["file_id"], run, attempt)
        except APIError as error:
            if 400 <= error.status < 500 and error.status not in {408, 409}:
                update("uploaded")
            if error.status == 429 or error.code in {"token_limit_exceeded", "batch_token_limit_exceeded"}:
                return "throttled"
            raise
        update("submitted", batch_id=batch_id)
    if fragment.exists():
        archive_output(work, db, provider, run, job, None)
    else:
        remote = provider.batch(job["batch_id"])
        if remote["status"] not in TERMINAL:
            return "waiting"
        archive_output(work, db, provider, run, job, remote)
    return "archived"


def run_batches(work, db, provider, plan, budget, queue_tokens, progress, *, poll_seconds=45, retry_unconfirmed=None):
    chunks = {chunk["shard"]: chunk for chunk in plan["chunks"]}
    (work / "fragments").mkdir(exist_ok=True)
    idle_throttles = 0
    while True:
        active = [dict(job) for job in db.execute("SELECT * FROM jobs WHERE state != 'archived' "
                                                 "ORDER BY state NOT IN ('submitted', 'creating'), shard")]
        throttled = False
        for job in active:
            result = advance_job(work, db, provider, plan["run"], job, retry_unconfirmed)
            throttled |= result == "throttled"
            if throttled:
                break
        active = {job["shard"]: job for job in db.execute("SELECT * FROM jobs WHERE state != 'archived'")}
        idle_throttles = idle_throttles + 1 if throttled and not any(
            job["state"] == "submitted" for job in active.values()) else 0
        if idle_throttles >= 5:
            raise RuntimeError("OpenAI limita la coda Batch. Verifica quota, credito e --queue-tokens, poi riprendi.")
        charged = db.execute("SELECT coalesce(sum(charged), 0) FROM jobs").fetchone()[0]
        reserved = sum(job["tokens"] for job in active.values())
        progress("embedding", db, charged)
        done = {row[0] for row in db.execute("SELECT shard FROM done")}
        last_jobs = {job["shard"]: job for job in db.execute("SELECT * FROM jobs ORDER BY shard, attempt")}
        scheduled = False
        for shard, chunk in chunks.items():
            if shard in done or shard in active:
                continue
            last = last_jobs.get(shard)
            attempt = 1
            tokens = chunk["tokens"]
            if last:
                _, path = locations(work, last)
                outcome = archive_info(path)
                saved = completed_ids(work, db, shard)
                if len(saved) == chunk["count"]:
                    with db:
                        db.execute("INSERT INTO done VALUES (?)", (shard,))
                    done.add(shard)
                    continue
                if last["attempt"] >= MAX_ATTEMPTS or any(not item["retryable"] for item in outcome["failures"]):
                    raise RuntimeError(f"Shard {shard}: embedding mancanti. Consulta {path / 'outcome.json'}.")
                attempt = last["attempt"] + 1
                tokens = sum(len(row["tokens"]) for group in requests_for(work, db, last).values() for row in group)
            if throttled or len(active) >= MAX_ACTIVE_JOBS or reserved + tokens > queue_tokens:
                continue
            # Keep capacity for first attempts across the remaining shards before paying for retries.
            future = sum(item["tokens"] for key, item in chunks.items()
                         if key not in last_jobs and key not in active and key != shard)
            if charged + reserved + tokens + future > budget:
                if active:
                    continue
                raise RuntimeError("Budget insufficiente per i token ancora da elaborare.")
            if shutil.disk_usage(work).free < 256 * 1024**2:
                raise RuntimeError("Spazio esaurito per archiviare i risultati Batch.")
            with db:
                db.execute("INSERT INTO jobs (shard, attempt, state, tokens) VALUES (?, ?, 'queued', ?)",
                           (shard, attempt, tokens))
            active[shard] = {"tokens": tokens}
            reserved += tokens
            scheduled = True
        if len(done) == len(chunks):
            return
        if not active:
            raise ValueError("Il limite dei token in coda è inferiore alla dimensione di uno shard.")
        if not scheduled:
            time.sleep(poll_seconds)


def fragments(work, db, plan):
    """Yield each verified fragment in plan order, once, independently of OpenAI."""
    for chunk in plan["chunks"]:
        seen = set()
        for job in db.execute("SELECT * FROM jobs WHERE shard = ? AND state = 'archived' ORDER BY attempt",
                              (chunk["shard"],)):
            _, path = locations(work, job)
            outcome = archive_info(path)
            parquet = path / "vectors.parquet"
            ids = outcome["ids"]
            if len(set(ids)) != len(ids) or seen.intersection(ids) or file_digest(parquet) != outcome["sha256"]:
                raise ValueError(f"Frammento duplicato o corrotto: {path}")
            seen.update(ids)
            yield parquet, len(ids)
        if len(seen) != chunk["count"]:
            raise ValueError(f"Archivio incompleto per lo shard {chunk['shard']}.")
