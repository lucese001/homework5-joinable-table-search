"""Build and activate immutable lexical generations from Mentor JSONL."""
from __future__ import annotations

from contextlib import closing, ExitStack
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time
from uuid import uuid4

import pyarrow as pa
import pyarrow.parquet as pq

from src.data.column_extractor import ID_VERSION, extract_table
from src.data.dataset_reader import ReadState, read_jsonl
from src.data.pipeline import (BatchWriter, COLUMN_SCHEMA, TABLE_SCHEMA, code_fingerprint,
                               connect_analytics, reconcile, resource_snapshot, sha256_file)
from src.data.preprocessing import NORMALIZATION_VERSION, normalize_value
from src.tables.full_tables import estimated_payload
from src.tables.full_table_schema import CELL, TABLE_METADATA, audit_raw, project_accepted

VERSION = "mentor-lexical-v1"
ROW_BLOCK = 128
COLUMN_BLOCK = 32
CATALOG = pa.schema([TABLE_SCHEMA.field(name) for name in (
    "table_id", "source", "row_count", "column_count", "line_number",
    "byte_offset", "source_line_sha256", "issues", "cell_count",
)] + [("reference_context", pa.string()), ("key_column", pa.int64()),
      ("table_metadata", TABLE_METADATA)])
CELLS = pa.schema([("table_id", pa.string()), ("column_index", pa.int64()),
                   ("row_block", pa.int64()), ("column_block", pa.int64()), *CELL])
FILES = ("registry.parquet", "catalog.parquet", "columns.parquet", "cells.parquet",
         "frequencies.parquet", "rejections.jsonl", "lookup.sqlite")


@dataclass(frozen=True)
class Options:
    batch_rows: int = 8192
    batch_bytes: int = 8 * 1024**2
    max_line_bytes: int = 64 * 1024**2
    max_columns: int = 100000
    memory_limit: str = "512MB"
    threads: int = 2


class Writer(BatchWriter):
    def append(self, item: dict) -> None:
        # Flat rows may carry nested source metadata.
        size = estimated_payload(item) + 128
        if self.batch and (len(self.batch) >= self.rows or self.size + size > self.budget_bytes):
            self.flush()
        self.batch.append(item)
        self.size += size


def write_json(path: Path, payload: dict) -> None:
    temporary = path.with_name(f".{path.name}.{uuid4().hex}")
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def generation_path(root: Path, name: str) -> Path:
    if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name) is None:
        raise ValueError("Generation must be a lowercase Elasticsearch-safe identifier")
    return root / name


def project_raw(source, staging, options, selection, audit, progress=None):
    state = ReadState()
    size = source.stat().st_size
    if progress:
        progress("1/3 Elaborazione raw (byte)", 0, size)
    specs = {"registry": TABLE_SCHEMA, "catalog": CATALOG, "columns": COLUMN_SCHEMA, "cells": CELLS}
    with ExitStack() as stack:
        writers = {}
        for name, schema in specs.items():
            writer = Writer(staging / f"{name}.parquet", schema, options.batch_rows, options.batch_bytes)
            stack.callback(writer.close)
            writers[name] = writer
        numbers = selection["source_line_numbers"] if selection else None
        offsets = dict(zip(numbers, selection["source_byte_offsets"], strict=True)) if (
            selection and "source_byte_offsets" in selection) else {}
        for line in read_jsonl(source, state=state, max_line_bytes=options.max_line_bytes,
                               source_line_numbers=numbers):
            if offsets:
                line = replace(line, byte_offset=offsets[line.line_number])
            diagnostic, columns = extract_table(line, max_columns=options.max_columns)
            if diagnostic["accepted"]:
                try:
                    table = project_accepted(line, diagnostic, columns)
                except (ValueError, UnicodeError) as error:
                    diagnostic.update(accepted=False, valid_structure=False, parse_error=str(error)[:160],
                                      issues=sorted(set(diagnostic["issues"]) | {"invalid_projection_metadata"}))
                else:
                    if audit:
                        audit_raw(table, line)
                    writers["catalog"].append(diagnostic | table)
                    for column, metrics in zip(table["columns"], columns, strict=True):
                        writers["columns"].append(metrics)
                        index = column["column_index"]
                        for cell in column["cells"]:
                            writers["cells"].append(cell | {
                                "table_id": table["table_id"], "column_index": index,
                                "column_block": index // COLUMN_BLOCK, "row_block": cell["row_index"] // ROW_BLOCK,
                            })
            writers["registry"].append(diagnostic)
            if progress:
                progress("1/3 Elaborazione raw (byte)", state.bytes_read, size)
    return state


def export_parquet(db, sql, path, schema, options, register=None):
    reader = db.execute(sql).to_arrow_reader(options.batch_rows)
    with closing(reader), pq.ParquetWriter(path, schema, compression="zstd") as writer:
        group = 0
        for incoming in reader:
            upcoming = pa.Table.from_batches([incoming]).cast(schema)
            step = max(1, min(upcoming.num_rows, options.batch_bytes * upcoming.num_rows // max(1, upcoming.nbytes)))
            for start in range(0, upcoming.num_rows, step):
                block = upcoming.slice(start, step)
                writer.write_table(block, row_group_size=block.num_rows)
                if register:
                    register(group, block)
                group += 1


def create_lookup(db):
    db.executescript("""
        CREATE TABLE catalog (table_id TEXT PRIMARY KEY, source TEXT, reference_context TEXT,
                              row_count INTEGER, column_count INTEGER) WITHOUT ROWID;
        CREATE TABLE columns (table_id TEXT, column_index INTEGER, column_id TEXT UNIQUE,
                              header TEXT, distinct_count INTEGER, row_group INTEGER, row_in_group INTEGER,
                              PRIMARY KEY(table_id, column_index)) WITHOUT ROWID;
        CREATE TABLE cell_groups (table_id TEXT, column_block INTEGER, row_block INTEGER, row_group INTEGER,
                                  PRIMARY KEY(table_id, column_block, row_block, row_group)) WITHOUT ROWID;
        CREATE TABLE frequencies (value TEXT PRIMARY KEY, df INTEGER NOT NULL) WITHOUT ROWID;
        CREATE TABLE header_rows (table_id TEXT, row_index INTEGER,
                                  PRIMARY KEY(table_id, row_index)) WITHOUT ROWID;
    """)


def compact(staging, output, options, audit, report_step):
    report_step("registro e scarti")
    with (connect_analytics(staging / "spill", options.memory_limit, options.threads) as db,
          closing(sqlite3.connect(output / "lookup.sqlite")) as lookup, lookup):
        create_lookup(lookup)
        for name in ("registry", "catalog", "columns", "cells"):
            db.read_parquet(str(staging / f"{name}.parquet")).create_view("raw_" + name)
        db.execute("""CREATE TEMP TABLE duplicates AS SELECT table_id FROM raw_registry WHERE table_id IS NOT NULL
                      GROUP BY table_id HAVING count(*) > 1""")
        db.execute("""CREATE VIEW registry AS SELECT r.* REPLACE
                      (accepted AND d.table_id IS NULL AS accepted,
                       CASE WHEN d.table_id IS NULL THEN issues
                       ELSE list_sort(list_distinct(list_append(issues, 'duplicate_table_id'))) END AS issues)
                      FROM raw_registry r LEFT JOIN duplicates d USING(table_id)""")
        export_parquet(db, "SELECT * FROM registry ORDER BY line_number", output / "registry.parquet",
                       TABLE_SCHEMA, options)
        with (output / "rejections.jsonl").open("w", encoding="utf-8") as log:
            reader = db.execute("""SELECT line_number, byte_offset, source_line_sha256, table_id, issues, parse_error
                                  FROM registry WHERE NOT accepted ORDER BY line_number""").to_arrow_reader(8192)
            with closing(reader):
                for batch in reader:
                    for rejection in batch.to_pylist():
                        log.write(json.dumps(rejection, ensure_ascii=False) + "\n")

        def catalog_group(_, block):
            fields = ["table_id", "source", "reference_context", "row_count", "column_count"]
            lookup.executemany("INSERT INTO catalog VALUES (?, ?, ?, ?, ?)",
                               zip(*(block[name].to_pylist() for name in fields), strict=True))

        def column_group(group, block):
            fields = ["table_id", "column_index", "column_id", "header", "distinct_count"]
            lookup.executemany("INSERT INTO columns VALUES (?, ?, ?, ?, ?, ?, ?)", (
                (*values, group, index) for index, values in
                enumerate(zip(*(block[name].to_pylist() for name in fields), strict=True))
            ))

        def cell_group(group, block):
            keys = zip(*(block[name].to_pylist() for name in ("table_id", "column_block", "row_block")), strict=True)
            lookup.executemany("INSERT INTO cell_groups VALUES (?, ?, ?, ?)",
                               ((*key, group) for key in dict.fromkeys(keys)))

        for name, order, schema, register in (
            ("catalog", "table_id", CATALOG, catalog_group),
            ("columns", "table_id, column_index", COLUMN_SCHEMA, column_group),
            ("cells", "table_id, column_block, row_block, row_index, column_index", CELLS, cell_group),
        ):
            report_step(name)
            export_parquet(db, f"SELECT * FROM raw_{name} ANTI JOIN duplicates USING(table_id) ORDER BY {order}",
                           output / f"{name}.parquet", schema, options, register)
        return finish_parquet(db, lookup, output, options, audit, report_step)


def finish_parquet(db, lookup, output, options, audit, report_step):
    report_step("riconciliazione e header")
    totals = reconcile(db, output / "columns.parquet", output / "registry.parquet")
    db.read_parquet(str(output / "catalog.parquet")).create_view("catalog")
    db.read_parquet(str(output / "cells.parquet")).create_view("cells")
    catalog_count, expected_cells = db.execute("SELECT count(*), coalesce(sum(cell_count), 0) FROM catalog").fetchone()
    cells = db.execute("SELECT count(*) FROM cells").fetchone()[0]
    if catalog_count != totals["accepted_tables"] or cells != expected_cells:
        raise ValueError("Catalog or sparse cell totals do not reconcile")
    header_rows = db.execute("""SELECT table_id, row_index FROM cells
                                GROUP BY table_id, row_index HAVING bool_and(is_header)
                                ORDER BY table_id, row_index""").to_arrow_reader(options.batch_rows)
    with closing(header_rows):
        for block in header_rows:
            lookup.executemany("INSERT INTO header_rows VALUES (?, ?)",
                               zip(*(column.to_pylist() for column in block), strict=True))
    report_step("frequenze")
    db.execute("""CREATE TEMP TABLE frequencies AS
                  SELECT value, count(*) AS df FROM (SELECT unnest(values) AS value FROM checked_columns)
                  GROUP BY value""")
    frequency_schema = pa.schema([("value", pa.string()), ("df", pa.int64())])

    def frequency_group(_, block):
        lookup.executemany("INSERT INTO frequencies VALUES (?, ?)",
                           zip(block["value"].to_pylist(), block["df"].to_pylist(), strict=True))

    export_parquet(db, "SELECT * FROM frequencies ORDER BY value", output / "frequencies.parquet",
                   frequency_schema, options, frequency_group)
    vocab, memberships = db.execute("SELECT count(*), coalesce(sum(df), 0) FROM frequencies").fetchone()
    if memberships != totals["distinct_memberships"]:
        raise ValueError("Frequency sum differs from distinct column memberships")
    totals.update(cells=cells, vocabulary=vocab)
    if audit:
        report_step("audit delle celle")
        db.create_function("normalize_cell", normalize_value, ["VARCHAR"], "VARCHAR", null_handling="special")
        failure = db.execute("""
            WITH observed AS (
                SELECT table_id, column_index, list_sort(list_distinct(list(value))) AS values
                FROM (SELECT table_id, column_index, normalize_cell(text) AS value FROM cells WHERE NOT is_header)
                WHERE value IS NOT NULL GROUP BY table_id, column_index
            )
            SELECT count(*) FROM checked_columns c FULL JOIN observed o USING(table_id, column_index)
            WHERE c.column_id IS NULL OR c.values <> coalesce(o.values, []::VARCHAR[])
        """).fetchone()[0]
        if failure:
            raise ValueError("Persisted cells and exact column memberships disagree")
    return totals


def read_manifest(path: Path, *, hashes=False, optional_artifacts=()) -> dict:
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["version"] != VERSION or manifest["normalization"] != NORMALIZATION_VERSION
            or manifest["generation"] != path.name or set(manifest["artifacts"]) != set(FILES)):
        raise ValueError("Incompatible lexical manifest")
    for name in FILES:
        if name in optional_artifacts:
            continue
        artifact = path / name
        saved = manifest["artifacts"][name]
        if artifact.stat().st_size != saved["bytes"] or (hashes and sha256_file(artifact) != saved["sha256"]):
            raise ValueError(f"Artifact verification failed for {name}")
    return manifest


def build(source: Path, root: Path, name: str, *, scope="fixture", expected_sha256=None,
          selection=None, options=Options(), audit=False, reserve_bytes=0, progress=None):
    if scope not in {"fixture", "sample", "full"}:
        raise ValueError("Unknown corpus scope")
    if scope != "fixture" and not expected_sha256:
        raise ValueError("Sample and full inputs require the expected SHA-256")
    if scope == "sample":
        if not selection or not selection.get("parent_raw_sha256") or not selection.get("method"):
            raise ValueError("Sample requires parent provenance and selection method")
        numbers = selection["source_line_numbers"]
        if not numbers or any(type(number) is not int or number < 1 for number in numbers) or numbers != sorted(set(numbers)):
            raise ValueError("Sample source line numbers must be increasing and unique")
        if selection.get("sample_sha256") != expected_sha256:
            raise ValueError("Selection manifest must identify the exact sample being built")
        offsets = selection.get("source_byte_offsets")
        if offsets is not None and (len(offsets) != len(numbers)
                                    or any(type(offset) is not int or offset < 0 for offset in offsets)
                                    or offsets != sorted(set(offsets))):
            raise ValueError("Sample byte offsets must be increasing and unique")
    elif selection is not None:
        raise ValueError("A selection manifest is only valid for a sample")
    if min(options.batch_rows, options.batch_bytes, options.threads) < 1 or reserve_bytes < 0:
        raise ValueError("Build budgets must be positive and disk reserve cannot be negative")
    output = generation_path(root, name)
    root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(root).free < reserve_bytes:
        raise OSError("Insufficient free disk for the declared build budget")
    identity = {"scope": scope, "selection": selection, "options": asdict(options), "audit_requested": audit,
                "code": code_fingerprint() | {"generation": sha256_file(Path(__file__)),
                    "projection": sha256_file(Path(__file__).parents[1] / "tables" / "full_table_schema.py")}}
    if output.exists():
        saved = read_manifest(output)
        if saved["input"] != identity or saved["raw_sha256"] != (expected_sha256 or sha256_file(source)):
            raise FileExistsError("Generation differs from requested input; choose a fresh name")
        if progress:
            progress("1-2/3 Raw e Parquet", 1, 1, "Generazione Parquet esistente")
        return saved
    output.mkdir()
    staging = output / "_staging"
    staging.mkdir()
    start = time.perf_counter()
    before = resource_snapshot()
    projected = project_raw(source, staging, options, selection, audit, progress)
    digest = projected.digest.hexdigest()
    if not projected.complete or (expected_sha256 and digest != expected_sha256):
        raise ValueError("Raw input is incomplete or does not match the expected hash")
    ingestion = time.perf_counter() - start
    steps = 8 if audit else 7
    completed = 0

    def report_step(detail):
        nonlocal completed
        if progress:
            progress("2/3 Generazione Parquet (passaggi)", completed, steps, detail)
        completed += 1

    totals = compact(staging, output, options, audit, report_step)
    report_step("manifest e hash degli artefatti")
    if totals["input_lines"] != projected.lines:
        raise ValueError("Raw lines and persisted registry differ")
    for temporary in staging.glob("*.parquet"):
        temporary.unlink()
    spill = staging / "spill"
    if spill.exists():
        spill.rmdir()
    staging.rmdir()
    manifest = {
        "version": VERSION, "normalization": NORMALIZATION_VERSION, "id_version": ID_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "generation": name, "input": identity, "raw_sha256": digest, "raw_bytes": projected.bytes_read,
        "totals": totals, "resources": resource_snapshot(), "resources_before": before,
        "ingestion_seconds": ingestion, "elapsed_seconds": time.perf_counter() - start,
        "artifacts": {file: {"bytes": (output / file).stat().st_size, "sha256": sha256_file(output / file)}
                      for file in FILES},
    }
    write_json(output / "manifest.json", manifest)
    if progress:
        progress("2/3 Generazione Parquet (passaggi)", steps, steps, "Completata")
    return manifest
