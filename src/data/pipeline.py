"""Shared streaming writers, explicit schemas and reconciliation for lexical generations."""

from __future__ import annotations

from collections.abc import Sequence
import hashlib
from pathlib import Path
import platform
import os
import shutil

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq


VERSION = "mentor-processing-v1"


def _schema(strings: Sequence[str], integers: Sequence[str], extra: list) -> pa.Schema:
    return pa.schema([(name, pa.string()) for name in strings]
                     + [(name, pa.int64()) for name in integers] + extra)


COLUMN_SCHEMA = _schema(
    ["table_id", "column_id", "source", "header"],
    ["line_number", "column_index", "row_count", "header_count", "missing_cell_count",
     "null_count", "non_null_count", "distinct_count", "distinct_value_utf8_bytes",
     "missing_text_count", "json_null_count", "blank_count", "max_value_utf8_bytes",
     "overlong_value_count"],
    [("values", pa.list_(pa.string())), ("is_key_column", pa.bool_())],
)
TABLE_SCHEMA = _schema(
    ["source_line_sha256", "table_id", "source", "parse_error"],
    ["line_number", "byte_offset", "row_count", "column_count", "cell_count",
     "header_count", "blank_text_count", "missing_text_count", "json_null_count", "missing_cell_count"],
    [("valid_structure", pa.bool_()), ("accepted", pa.bool_()), ("issues", pa.list_(pa.string()))],
)


def sha256_file(path: Path) -> str:
    """Hash an artifact with bounded memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024**2):
            digest.update(chunk)
    return digest.hexdigest()


def code_fingerprint() -> dict[str, str]:
    return {name: sha256_file(Path(__file__).with_name(name + ".py")) for name in
            ("pipeline", "dataset_reader", "column_extractor", "preprocessing", "discovery")}


def resource_snapshot() -> dict:
    """Record real host/process resources; Windows peak working set is process RSS."""
    result = {"logical_cpus": os.cpu_count(), "cpu": platform.processor(),
              "disk_free_bytes": shutil.disk_usage(".").free}
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                (name, ctypes.c_ulonglong) for name in
                ("total_physical", "available_physical", "total_pagefile", "available_pagefile",
                 "total_virtual", "available_virtual", "available_extended_virtual")]

        class ProcessMemory(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in
                ("peak_working_set", "working_set", "peak_paged_pool", "paged_pool",
                 "peak_nonpaged_pool", "nonpaged_pool", "pagefile", "peak_pagefile")]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            result.update(total_physical_bytes=status.total_physical,
                          available_physical_bytes=status.available_physical)
        counters = ProcessMemory()
        counters.cb = ctypes.sizeof(counters)
        current = ctypes.windll.kernel32.GetCurrentProcess
        current.restype = ctypes.c_void_p
        if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(current()), ctypes.byref(counters), counters.cb):
            result.update(process_peak_working_set_bytes=counters.peak_working_set,
                          process_working_set_bytes=counters.working_set)
    return result


class BatchWriter:
    """Flush on either row or estimated payload budget; one record may exceed it."""

    def __init__(self, path: Path, schema: pa.Schema, rows: int, budget_bytes: int):
        self.writer = pq.ParquetWriter(path, schema, compression="zstd")
        self.schema, self.rows, self.budget_bytes = schema, rows, budget_bytes
        self.batch: list[dict] = []
        self.size = 0
        self.max_batch_rows = self.max_batch_payload_bytes = 0

    def append(self, item: dict) -> None:
        size = 256
        for value in item.values():
            if isinstance(value, str):
                size += len(value.encode("utf-8"))
            elif isinstance(value, list):
                size += sum(len(v.encode("utf-8")) + 8 for v in value)
        if self.batch and (len(self.batch) >= self.rows or self.size + size > self.budget_bytes):
            self.flush()
        self.batch.append(item)
        self.size += size

    def flush(self) -> None:
        if self.batch:
            self.max_batch_rows = max(self.max_batch_rows, len(self.batch))
            self.max_batch_payload_bytes = max(self.max_batch_payload_bytes, self.size)
            self.writer.write_table(pa.Table.from_pylist(self.batch, schema=self.schema))
            self.batch.clear()
            self.size = 0

    def close(self) -> None:
        try:
            self.flush()
        finally:
            self.writer.close()


def connect_analytics(temp_directory: Path, memory_limit: str, threads: int) -> duckdb.DuckDBPyConnection:
    """DuckDB may spill to this run's dedicated directory instead of growing RAM."""
    return duckdb.connect(config={"memory_limit": memory_limit, "threads": str(threads),
                                  "temp_directory": str(temp_directory),
                                  "preserve_insertion_order": "false"})


def reconcile(connection: duckdb.DuckDBPyConnection, columns: Path, tables: Path) -> dict:
    """Fail if IDs, per-column partitions or accepted table/column counts disagree."""
    connection.read_parquet(str(columns)).create_view("checked_columns", replace=True)
    connection.read_parquet(str(tables)).create_view("checked_tables", replace=True)
    result = connection.execute('''
        SELECT count(*) AS columns, count(DISTINCT column_id) AS unique_column_ids,
          count(*) FILTER (WHERE distinct_count > 0) AS nonempty_columns,
          coalesce(sum(distinct_count), 0) AS distinct_memberships,
          coalesce(sum(overlong_value_count), 0) AS overlong_memberships,
          coalesce(max(max_value_utf8_bytes), 0) AS max_value_utf8_bytes,
          count(*) FILTER (WHERE row_count != header_count + null_count + non_null_count
             OR distinct_count > non_null_count OR distinct_count != array_length(values)
             OR distinct_count != list_unique(values)
             OR null_count != missing_cell_count + missing_text_count + json_null_count + blank_count
             OR least(row_count, header_count, null_count, non_null_count, distinct_count) < 0)
             AS invariant_failures
        FROM checked_columns
    ''').fetchone()
    names = [entry[0] for entry in connection.description]
    totals = dict(zip(names, result))
    table_counts = connection.execute('''
        SELECT count(*), count(*) FILTER (WHERE accepted),
               coalesce(sum(column_count) FILTER (WHERE accepted), 0)
        FROM checked_tables
    ''').fetchone()
    totals.update(input_lines=table_counts[0], accepted_tables=table_counts[1],
                  rejected_tables=table_counts[0] - table_counts[1])
    mismatch = connection.execute('''
        SELECT count(*) FROM checked_tables t
        LEFT JOIN (SELECT table_id, count(*) n FROM checked_columns GROUP BY table_id) c USING (table_id)
        WHERE (t.accepted AND coalesce(c.n, 0) != t.column_count)
           OR (NOT t.accepted AND coalesce(c.n, 0) != 0)
    ''').fetchone()[0]
    if (totals["columns"] != totals["unique_column_ids"] or totals["invariant_failures"]
            or totals["columns"] != table_counts[2] or mismatch):
        raise AssertionError(f"Parquet reconciliation failed: {totals}; table mismatches={mismatch}")
    return totals



def estimated_payload(value) -> int:
    """Recursive estimate including nested containers, independent of JSON serialization."""
    if isinstance(value, str):
        return 32 + len(value.encode("utf-8"))
    if isinstance(value, dict):
        return 64 + sum(estimated_payload(v) for v in value.values())
    if isinstance(value, list):
        return 32 + sum(8 + estimated_payload(v) for v in value)
    return 8

