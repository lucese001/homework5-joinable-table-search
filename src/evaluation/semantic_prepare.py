"""Offline-only Luna payload preparation; never imports a provider or reads credentials."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import psutil
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import tiktoken

from src.data.pipeline import sha256_file
from src.lexical.generation import ROW_BLOCK


ITEM_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "id": {"type": "string"},
    "status": {"type": "string", "enum": ["judged", "insufficient_evidence"]},
    "semantic_label": {"type": ["integer", "null"], "enum": [0, 1, None]}},
    "required": ["id", "status", "semantic_label"]}
SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "judgments": {"type": "array", "items": ITEM_SCHEMA}}, "required": ["judgments"]}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def sampled_rows(total, headers, limit):
    """Select data ranks evenly, then map them to original physical coordinates."""
    excluded = sorted(set(headers))
    count = total - len(excluded)
    n = min(count, limit)
    if n < 1:
        raise ValueError("Table has no data rows")
    ranks = [0] if n == 1 else [i * (count - 1) // (n - 1) for i in range(n)]
    indexes = []
    for rank in ranks:
        physical = rank
        for header in excluded:
            if header > physical:
                break
            physical += 1
        indexes.append(physical)
    return indexes


def examples_from_queue(queue, choices):
    if len(choices) != 4 or Counter(r["semantic_label"] for r in choices) != {0: 2, 1: 2}:
        raise ValueError("Exactly four balanced semantic examples required")
    result = []
    with closing(readonly(queue)) as db:
        db.row_factory = sqlite3.Row
        for choice in choices:
            row = db.execute("""SELECT t.task_id,t.annotator,t.query_id,t.source_id,t.candidate_id,
                j.semantic_label,j.revision FROM tasks t JOIN final_judgments j USING(task_id)
                WHERE t.task_id=?""", (choice["task_id"],)).fetchone()
            if row is None or row["semantic_label"] != choice["semantic_label"]:
                raise ValueError("Selected semantic example is missing or changed")
            result.append(dict(row))
    if len({r["task_id"] for r in result}) != 4:
        raise ValueError("Repeated example")
    return result


def context_tokens(value, encoder):
    return len(encoder.encode(compact(value), disallowed_special=()))


def table_context(table, headers, summary, indexes, grid, total_data_rows, encoder, cap):
    """Preserve every column and original cell; reduce rows only when necessary."""
    original = list(indexes)
    value = {"table_id": table["table_id"], "title": table["reference_context"],
             "source": table["source"], "summary": summary,
             "summary_status": "existing" if summary is not None else "not_available_in_existing_profiles",
             "headers": headers, "rows": [], "sampling": {}}
    n = len(original)
    while n:
        positions = [0] if n == 1 else [i * (len(original) - 1) // (n - 1) for i in range(n)]
        chosen = [original[i] for i in positions]
        value["rows"] = [[grid.get((r, c)) for c in range(table["column_count"])] for r in chosen]
        value["sampling"] = {"total_data_rows": total_data_rows, "shown_rows": n,
            "original_row_indexes": chosen, "all_columns": True, "rows_complete": n == total_data_rows,
            "rule": "evenly_spaced_data_rows_including_endpoints",
            "rows_reduced_for_token_limit": n < len(original), "cells_truncated": False}
        if context_tokens(value, encoder) <= cap:
            return value
        n -= 1
    raise ValueError("Even a single complete row exceeds the table token limit")


def build_contexts(lexical, profiles, table_ids, example_tables, output, config, encoder):
    """Read each relevant Parquet group once; cache the sampled original cells on disk."""
    tables, headers, header_rows = {}, defaultdict(dict), defaultdict(list)
    with closing(readonly(lexical / "lookup.sqlite")) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute("SELECT * FROM catalog"):
            if row["table_id"] in table_ids:
                tables[row["table_id"]] = dict(row)
        if set(tables) != table_ids:
            raise ValueError("Unknown table")
        ordered = sorted(table_ids)
        for start in range(0, len(ordered), 400):
            batch = ordered[start:start + 400]
            marks = ",".join("?" for _ in batch)
            for oid, index, text in db.execute(f"SELECT table_id,column_index,header FROM columns WHERE table_id IN ({marks})", batch):
                headers[oid][index] = text
            for oid, index in db.execute(f"SELECT table_id,row_index FROM header_rows WHERE table_id IN ({marks})", batch):
                header_rows[oid].append(index)
        indexes = {oid: sampled_rows(t["row_count"], header_rows[oid], config["max_rows"]) for oid, t in tables.items()}
        example_indexes = {oid: sampled_rows(tables[oid]["row_count"], header_rows[oid], config["example_rows"]) for oid in example_tables}
        wanted = {oid: set(rows) | set(example_indexes.get(oid, [])) for oid, rows in indexes.items()}
        blocks = {oid: {r // ROW_BLOCK for r in rows} for oid, rows in wanted.items()}
        groups = defaultdict(set)
        for oid, rb, group in db.execute("SELECT DISTINCT table_id,row_block,row_group FROM cell_groups"):
            if oid in wanted and rb in blocks[oid]:
                groups[group].add(oid)
    summaries = {}
    with pq.ParquetFile(profiles) as file:
        for batch in file.iter_batches(batch_size=2048, columns=["table_id", "description"]):
            for row in batch.to_pylist():
                if row["table_id"] in table_ids:
                    if row["table_id"] in summaries:
                        raise ValueError("Duplicate existing summary")
                    summaries[row["table_id"]] = row["description"] or None
    missing_summaries = {oid for oid in table_ids if not summaries.get(oid)}
    for oid in missing_summaries:
        summaries[oid] = None
    peak = psutil.Process().memory_info().rss
    with closing(sqlite3.connect(output)) as cache:
        cache.executescript("""
            CREATE TABLE cells(table_id TEXT,row_index INTEGER,column_index INTEGER,text TEXT,
                PRIMARY KEY(table_id,row_index,column_index)) WITHOUT ROWID;
            CREATE TABLE contexts(table_id TEXT,kind TEXT,payload TEXT NOT NULL,sha256 TEXT NOT NULL,
                PRIMARY KEY(table_id,kind)) WITHOUT ROWID;
        """)
        with pq.ParquetFile(lexical / "cells.parquet") as file:
            for i, (group, ids) in enumerate(sorted(groups.items())):
                block = file.read_row_group(group, columns=["table_id", "row_index", "column_index", "text"])
                block = block.filter(pc.is_in(block["table_id"], value_set=pa.array(sorted(ids))))
                rows = [(c["table_id"], c["row_index"], c["column_index"], c["text"])
                        for c in block.to_pylist() if c["row_index"] in wanted[c["table_id"]]]
                cache.executemany("INSERT INTO cells VALUES(?,?,?,?)", rows)
                if i % 200 == 0:
                    cache.commit()
                    peak = max(peak, psutil.Process().memory_info().rss)
                    print(f"Sampled original cells: {i}/{len(groups)} groups", flush=True)
        cache.commit()
        for oid, table in sorted(tables.items()):
            if set(headers[oid]) != set(range(table["column_count"])):
                raise ValueError("Missing column headers")
            grid = {(r, c): text for r, c, text in cache.execute("SELECT row_index,column_index,text FROM cells WHERE table_id=?", (oid,))}
            for kind, selected in (("target", indexes[oid]), ("example", example_indexes.get(oid))):
                if selected is None:
                    continue
                value = table_context(table, [headers[oid][i] for i in range(table["column_count"])],
                    summaries[oid], selected, grid, table["row_count"] - len(header_rows[oid]), encoder, config["max_table_tokens"])
                text = compact(value)
                cache.execute("INSERT INTO contexts VALUES(?,?,?,?)", (oid, kind, text, hashlib.sha256(text.encode()).hexdigest()))
        cache.commit()
    return {"unique_tables": len(tables), "parquet_groups_read": len(groups), "observed_rss_bytes": peak,
            "tables_without_existing_summary": len(missing_summaries)}


def request_body(query, candidates, examples, prompt, config):
    if not 1 <= len(candidates) <= config["max_candidates_per_request"]:
        raise ValueError("Invalid candidate group size")
    return {"model": config["model"], "reasoning": {"effort": config["reasoning"]},
        "store": False, "max_output_tokens": config["max_output_tokens"] * len(candidates),
        "input": [{"role": "developer", "content": prompt}, {"role": "user", "content": compact({
            "examples": examples, "query": query, "candidates": candidates})}],
        "text": {"format": {"type": "json_schema", "name": "semantic_relevance", "strict": True, "schema": SCHEMA}}}


def estimate_tokens(body, encoder):
    # Local tokenizer estimate, not a provider token-count guarantee.
    return sum(len(encoder.encode(m["content"], disallowed_special=())) for m in body["input"]) + context_tokens(body["text"], encoder) + 32


def validate_context(value, limit):
    sampling = value["sampling"]
    n = sampling["shown_rows"]
    if (not 0 < n <= limit or len(value["rows"]) != n or len(sampling["original_row_indexes"]) != n
            or any(len(row) != len(value["headers"]) for row in value["rows"])
            or not sampling["all_columns"] or sampling["cells_truncated"]
            or not 0 <= value["target_column_index"] < len(value["headers"])
            or value["target_header"] != value["headers"][value["target_column_index"]]
            or value["summary_status"] != ("existing" if value["summary"] is not None else "not_available_in_existing_profiles")):
        raise ValueError("Invalid aligned table context")
    if set(value) != {"column_id", "target_column_index", "target_header", "table_id", "title", "source",
                      "summary", "summary_status", "headers", "rows", "sampling"}:
        raise ValueError("Unexpected context fields, including labels or ranking")


def verify(output):
    """Verify wire files against frozen targets; no provider, credentials or writes."""
    output = Path(output)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["artifacts"].items():
        if sha256_file(output / name) != digest:
            raise ValueError("Prepared artifact changed: " + name)
    for name, digest in manifest["immutable_sources"].items():
        if sha256_file(Path(name)) != digest:
            raise ValueError("Source changed: " + name)
    for name, stamp in manifest["corpus_stamps"].items():
        stat = Path(name).stat()
        if [stat.st_size, stat.st_mtime_ns] != stamp:
            raise ValueError("Corpus file changed: " + name)
    targets = pq.read_table(output / "pool_for_luna.parquet").to_pylist()
    expected = {r["pair_id"]: r for r in targets}
    if len(expected) != manifest["pairs"]:
        raise ValueError("Repeated target ID")
    examples = json.loads((output / "examples.json").read_text(encoding="utf-8"))
    config = manifest["config"]
    if Counter(e["semantic_label"] for e in examples) != {0: 2, 1: 2} or len(examples) != 4:
        raise ValueError("Examples must be balanced")
    for example in examples:
        for side in ("query", "candidate"):
            validate_context(example[side], config["example_rows"])
    seen, seen_requests = set(), set()
    prompt = (output / "prompt.txt").read_text(encoding="utf-8")
    for name in manifest["request_files"]:
        with (output / name).open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                body = row["body"]
                payload = json.loads(body["input"][1]["content"])
                if row["custom_id"] in seen_requests:
                    raise ValueError("Unexpected or repeated request ID")
                seen_requests.add(row["custom_id"])
                if set(payload) != {"examples", "query", "candidates"} or payload["examples"] != examples:
                    raise ValueError("Labels/ranking leaked or examples changed")
                validate_context(payload["query"], config["max_rows"])
                for candidate in payload["candidates"]:
                    if set(candidate) != {"id", "column"} or candidate["id"] not in expected or candidate["id"] in seen:
                        raise ValueError("Unexpected or repeated pair ID")
                    target = expected[candidate["id"]]
                    if (payload["query"]["column_id"] != target["source_column_id"]
                            or candidate["column"]["column_id"] != target["candidate_column_id"]
                            or target["request_id"] != row["custom_id"]):
                        raise ValueError("Wrong pair mapping")
                    validate_context(candidate["column"], config["max_rows"])
                    seen.add(candidate["id"])
                rebuilt = request_body(payload["query"], payload["candidates"], examples, prompt, config)
                if body != rebuilt or row["url"] != "/v1/responses" or row["method"] != "POST":
                    raise ValueError("Changed model, prompt, schema or request options")
    if seen != set(expected):
        raise ValueError("Missing requests")
    return {"pairs": len(seen), "request_files": len(manifest["request_files"]),
            "requests": len(seen_requests), "status": "verified_offline", "api_calls": 0}


def prepare(root, generation, queue, output, config_path=None, prompt_path=None):
    root, generation, queue, output = map(lambda p: Path(p).resolve(), (root, generation, queue, output))
    if output.exists():
        raise FileExistsError(output)
    config_path = Path(config_path or root / "config/evaluation_semantic_luna.json")
    prompt_path = Path(prompt_path or root / "prompts/evaluation/semantic_relevance_it_v1.txt")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    prompt = prompt_path.read_text(encoding="utf-8")
    if config["model"] != "gpt-6-luna" or config["reasoning"] != "none":
        raise ValueError("Expected the approved Luna semantic configuration")
    complete_path = generation / "complete.json"
    complete = json.loads(complete_path.read_text(encoding="utf-8"))
    if complete.get("status") != "complete" or not complete.get("m4_complete"):
        raise ValueError("Incomplete pool generation")
    sources = {config_path.resolve(): sha256_file(config_path), prompt_path.resolve(): sha256_file(prompt_path),
               complete_path: sha256_file(complete_path)}
    for name in ("pool.parquet", "queries.parquet", "development.parquet"):
        path = generation / name
        if sha256_file(path) != complete["artifacts"][name]["sha256"]:
            raise ValueError("Changed pool artifact: " + name)
        sources[path] = sha256_file(path)
    pool = pq.read_table(generation / "pool.parquet").to_pylist()
    queries = {q["query_id"]: q for q in pq.read_table(generation / "queries.parquet").to_pylist()}
    pairs = {(r["query_id"], r["candidate_column_id"]) for r in pool}
    dev = {(r["query_id"], r["candidate_column_id"]) for r in pq.read_table(generation / "development.parquet").to_pylist()}
    if (len(pairs) != len(pool) or len(queries) != config["expected_query_count"] or pairs & dev
            or Counter(r["query_id"] for r in pool) != {qid: config["pairs_per_query"] for qid in queries}):
        raise ValueError("Pool identity, counts or development split invalid")
    provenance = examples_from_queue(queue, config["examples"])
    if any((e["query_id"], e["candidate_id"]) not in pairs or e["source_id"] != queries[e["query_id"]]["column_id"] for e in provenance):
        raise ValueError("Example not in the approved pool")
    lexical = root / "data/processed/lexical" / complete["generation"]
    semantic = root / "data/processed/semantic" / complete["generation"]
    publication = json.loads((semantic / "embeddings.json").read_text(encoding="utf-8"))
    profiles = semantic / "profiles.parquet"
    if (sha256_file(lexical / "manifest.json") != complete["snapshot_sha256"]
            or publication["identity"]["snapshot_sha256"] != complete["snapshot_sha256"]
            or sha256_file(profiles) != publication["identity"]["profiles_sha256"]):
        raise ValueError("Snapshot or existing profiles mismatch")
    for path in (lexical / "manifest.json", profiles, semantic / "embeddings.json"):
        sources[path] = sha256_file(path)
    with closing(readonly(queue)) as db:
        meta = json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])
    if meta["snapshot_sha256"] != complete["snapshot_sha256"]:
        raise ValueError("Human examples refer to a different snapshot")
    stamps = {}
    for name, stamp in meta["corpus_stamps"].items():
        path = lexical / name
        stat = path.stat()
        if [stat.st_size, stat.st_mtime_ns] != stamp:
            raise ValueError("Corpus stamp changed: " + name)
        stamps[str(path)] = stamp
    oids = {r["candidate_column_id"] for r in pool} | {q["column_id"] for q in queries.values()}
    columns = {}
    with closing(readonly(lexical / "lookup.sqlite")) as db:
        db.row_factory = sqlite3.Row
        ordered = sorted(oids)
        for i in range(0, len(ordered), 400):
            batch = ordered[i:i + 400]
            marks = ",".join("?" for _ in batch)
            columns.update((r["column_id"], dict(r)) for r in db.execute(f"SELECT * FROM columns WHERE column_id IN ({marks})", batch))
    if set(columns) != oids or any(c["distinct_count"] < 1 for c in columns.values()):
        raise ValueError("Missing or empty selected column")
    if any(columns[q["column_id"]]["table_id"] != q["table_id"] for q in queries.values()):
        raise ValueError("Wrong source table")
    for row in pool:
        if (columns[row["candidate_column_id"]]["table_id"] != row["table_id"]
                or row["table_id"] == queries[row["query_id"]]["table_id"]):
            raise ValueError("Wrong candidate or source-table exclusion")
    table_ids = {c["table_id"] for c in columns.values()}
    example_tables = {columns[e[side]]["table_id"] for e in provenance for side in ("source_id", "candidate_id")}
    output.mkdir(parents=True, exist_ok=False)
    encoder = tiktoken.get_encoding("o200k_base")
    context_report = build_contexts(lexical, profiles, table_ids, example_tables, output / "evidence.sqlite", config, encoder)
    request_files, token_counts, target_rows = [], [], []
    with closing(readonly(output / "evidence.sqlite")) as db:
        def context(oid, kind):
            column = columns[oid]
            value = json.loads(db.execute("SELECT payload FROM contexts WHERE table_id=? AND kind=?", (column["table_id"], kind)).fetchone()[0])
            return {"column_id": oid, "target_column_index": column["column_index"], "target_header": column["header"], **value}
        examples = [{"query": context(e["source_id"], "example"), "candidate": context(e["candidate_id"], "example"),
                     "semantic_label": e["semantic_label"]} for e in provenance]
        write_json(output / "examples.json", examples)
        write_json(output / "examples_provenance.json", {"rows": provenance, "source": str(queue),
            "evaluation_rule": "These four pairs were seen in the prompt; exclude them from independent agreement diagnostics"})
        (output / "prompt.txt").write_text(prompt, encoding="utf-8", newline="\n")
        stream = None
        try:
            ordered_pool = sorted(pool, key=lambda r: (r["query_id"], r["candidate_column_id"]))
            groups = []
            for qid in sorted(queries):
                chosen = [r for r in ordered_pool if r["query_id"] == qid]
                groups.extend(chosen[i:i + config["max_candidates_per_request"]] for i in range(0, len(chosen), config["max_candidates_per_request"]))
            for request_index, group in enumerate(groups):
                if request_index % config["requests_per_file"] == 0:
                    if stream:
                        stream.close()
                    name = f"requests-{request_index // config['requests_per_file']:03d}.jsonl"
                    request_files.append(name)
                    stream = (output / name).open("x", encoding="utf-8", newline="\n")
                source_id = queries[group[0]["query_id"]]["column_id"]
                query_context = context(source_id, "target")
                candidates = [{"id": f"luna-{r['query_id']}-{len(target_rows) + i:04d}",
                               "column": context(r["candidate_column_id"], "target")} for i, r in enumerate(group)]
                body = request_body(query_context, candidates, examples, prompt, config)
                n = estimate_tokens(body, encoder)
                if n > config["max_request_tokens"]:
                    raise ValueError("Request exceeds configured short-context limit")
                token_counts.append(n)
                request_id = f"semantic-{request_index:04d}"
                wire = {"custom_id": request_id, "method": "POST", "url": "/v1/responses", "body": body}
                stream.write(compact(wire) + "\n")
                for row, candidate in zip(group, candidates):
                    target_rows.append({"pair_id": candidate["id"], "request_id": request_id, "query_id": row["query_id"], "source_column_id": source_id,
                        "candidate_column_id": row["candidate_column_id"], "table_id": row["table_id"],
                        "used_as_fewshot": any(e["query_id"] == row["query_id"] and e["candidate_id"] == row["candidate_column_id"] for e in provenance),
                        "query_rows": query_context["sampling"]["shown_rows"], "candidate_rows": candidate["column"]["sampling"]["shown_rows"],
                        "request_input_tokens_estimated": n})
                if len(target_rows) % 400 == 0:
                    print(f"Prepared {len(target_rows)}/{len(pool)} semantic pairs", flush=True)
        finally:
            if stream:
                stream.close()
    if examples_from_queue(queue, config["examples"]) != provenance:
        raise ValueError("Selected human examples changed during preparation")
    pq.write_table(pa.Table.from_pylist(target_rows), output / "pool_for_luna.parquet", compression="zstd")
    input_cost = sum(token_counts) * config["pricing"]["batch_input_usd_per_million"] / 1e6
    output_cost = len(pool) * config["max_output_tokens"] * config["pricing"]["batch_output_usd_per_million"] / 1e6
    reserved = (input_cost + output_cost) * config["token_cost_reserve_factor"]
    reduced, max_columns = 0, 0
    with closing(readonly(output / "evidence.sqlite")) as db:
        for row in db.execute("SELECT payload FROM contexts WHERE kind='target'"):
            value = json.loads(row[0])
            reduced += value["sampling"]["rows_reduced_for_token_limit"]
            max_columns = max(max_columns, len(value["headers"]))
    report = {"status": "prepared_offline", "api_calls": 0, "pairs": len(pool), "queries": len(queries),
        "examples": 4, "positive_examples": 2, "negative_examples": 2, "fewshot_overlap_pairs": 4,
        "max_target_rows": max(max(r["query_rows"], r["candidate_rows"]) for r in target_rows),
        "max_example_rows": max(len(e[s]["rows"]) for e in examples for s in ("query", "candidate")),
        "tables_reduced_for_token_limit": reduced,
        "max_columns": max_columns, "request_files": len(request_files), "requests": len(token_counts),
        "max_candidates_per_request": config["max_candidates_per_request"],
        "input_tokens_estimated": sum(token_counts), "maximum_request_tokens_estimated": max(token_counts),
        "examples_tokens_estimated": context_tokens(examples, encoder),
        "tokenizer": "o200k_base local estimate; provider billing may differ",
        "input_cost_estimated_usd": input_cost, "maximum_output_cost_estimated_usd": output_cost,
        "cost_with_reserve_usd": reserved, "budget_usd": config["budget_usd"],
        "within_planned_budget": reserved <= config["budget_usd"], "no_cache_savings_assumed": True,
        "future_output_names": ["judgments_semantic_llm.parquet", "judgments_semantic_llm.jsonl"],
        **context_report}
    write_json(output / "preflight.json", report)
    manifest = {"stage": "semantic_relevance_luna", "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_sha256": complete["snapshot_sha256"], "pairs": len(pool), "model": config["model"], "config": config,
        "request_files": request_files, "immutable_sources": {str(p): h for p, h in sources.items()}, "corpus_stamps": stamps,
        "artifacts": {p.name: sha256_file(p) for p in output.iterdir() if p.is_file()},
        "preparation_code_sha256": sha256_file(Path(__file__)),
        "network_execution_authorized_in_this_step": False}
    write_json(output / "manifest.json", manifest)
    verified = verify(output)
    write_json(output / "ready.json", {**verified, "manifest_sha256": sha256_file(output / "manifest.json"),
        "within_planned_budget": report["within_planned_budget"], "submission_started": False})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--root", type=Path, default=Path("."))
    for name in ("generation", "queue", "output"):
        prep.add_argument("--" + name, type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.root, args.generation, args.queue, args.output) if args.action == "prepare" else verify(args.run)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
