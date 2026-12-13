"""Read the published snapshot through indexed lookups and bounded Parquet reads."""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from threading import RLock

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.data.preprocessing import normalize_value
from src.lexical.generation import COLUMN_BLOCK, ROW_BLOCK
from src.lexical.indexes import sqlite_lookup


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = RLock()
        self.readers = {}
        self._query_frequencies = None

    def sql(self, query, parameters=()):
        with closing(sqlite_lookup(self.path / "lookup.sqlite")) as db:
            return [dict(row) for row in db.execute(query, parameters)]

    def table(self, oid):
        rows = self.sql("SELECT * FROM catalog WHERE table_id = ?", (oid,))
        if not rows:
            raise KeyError(oid)
        return rows[0]

    def shortcuts(self, limit):
        return self.sql("SELECT * FROM catalog ORDER BY table_id LIMIT ?", (limit,))

    def headers(self, oid, start, limit):
        return self.sql("""SELECT column_index, column_id, header, distinct_count FROM columns
                         WHERE table_id = ? AND column_index >= ? ORDER BY column_index LIMIT ?""",
                        (oid, start, limit))

    def column(self, oid):
        rows = self.sql("SELECT * FROM columns WHERE column_id = ?", (oid,))
        if not rows:
            raise KeyError(oid)
        return rows[0]

    def selected_headers(self, oid, columns):
        placeholders = ",".join("?" for _ in columns)
        rows = self.sql(f"""SELECT column_index, header FROM columns
                         WHERE table_id = ? AND column_index IN ({placeholders})""", (oid, *columns))
        return {row["column_index"]: row["header"] for row in rows}

    def frequency(self, value):
        rows = self.sql("SELECT df FROM frequencies WHERE value = ?", (value,))
        return rows[0]["df"] if rows else 0

    def query_frequencies(self, terms):
        """Use precomputed Parquet df for informative overlap scoring."""
        from src.search.frequencies import SnapshotFrequencies
        with self.lock:
            if self._query_frequencies is None:
                self._query_frequencies = SnapshotFrequencies(self.path)
            return self._query_frequencies.lookup(terms)

    def read_group(self, filename, group, fields):
        with self.lock:
            if filename not in self.readers:
                self.readers[filename] = pq.ParquetFile(self.path / filename)
            return self.readers[filename].read_row_group(group, columns=fields)

    def close(self):
        with self.lock:
            for reader in self.readers.values():
                reader.close()
            self.readers.clear()

    def distinct(self, column):
        block = self.read_group("columns.parquet", column["row_group"], ["column_id", "values"])
        row = block.slice(column["row_in_group"], 1).to_pylist()[0]
        if row["column_id"] != column["column_id"]:
            raise ValueError("Distinct-value locator does not match the column")
        return row["values"]

    def filter_value(self, ids, value):
        matching = []
        current_group, block = None, None
        with closing(sqlite_lookup(self.path / "lookup.sqlite")) as db:
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                placeholders = ",".join("?" for _ in chunk)
                rows = db.execute(f"""SELECT column_id, row_group, row_in_group FROM columns
                                      WHERE column_id IN ({placeholders}) ORDER BY row_group""", chunk).fetchall()
                if len(rows) != len(chunk):
                    raise ValueError("Digest candidate is missing from this snapshot")
                for row in rows:
                    if row["row_group"] != current_group:
                        current_group = row["row_group"]
                        block = self.read_group("columns.parquet", current_group, ["column_id", "values"])
                    stored = block.slice(row["row_in_group"], 1).to_pylist()[0]
                    if stored["column_id"] != row["column_id"]:
                        raise ValueError("Digest candidate locator does not match the column")
                    if value in stored["values"]:
                        matching.append(row["column_id"])
        return matching

    def cells(self, oid, start, stop, columns):
        if not columns or start >= stop:
            return []
        blocks = sorted({column // COLUMN_BLOCK for column in columns})
        placeholders = ",".join("?" for _ in blocks)
        groups = self.sql(f"""SELECT DISTINCT row_group FROM cell_groups WHERE table_id = ?
                          AND column_block IN ({placeholders}) AND row_block BETWEEN ? AND ?
                          ORDER BY row_group""", (oid, *blocks, start // ROW_BLOCK, (stop - 1) // ROW_BLOCK))
        result = []
        wanted = pa.array(columns, type=pa.int64())
        for group in groups:
            block = self.read_group("cells.parquet", group["row_group"],
                                    ["table_id", "column_index", "row_index", "text", "is_header", "text_status"])
            mask = pc.equal(block["table_id"], oid)
            mask = pc.and_(mask, pc.is_in(block["column_index"], value_set=wanted))
            mask = pc.and_(mask, pc.and_(pc.greater_equal(block["row_index"], start), pc.less(block["row_index"], stop)))
            result.extend(block.filter(mask).drop(["table_id"]).to_pylist())
        return sorted(result, key=lambda cell: (cell["row_index"], cell["column_index"]))


def join_preview(store, source, target, pairs, attributes, *, scan_rows=10000, sample_rows=25):
    left_columns = [left for left, _ in pairs]
    right_keys = [right for _, right in pairs]
    if (not pairs or len(set(left_columns)) != len(pairs) or len(set(right_keys)) != len(pairs)
            or not attributes or len(set(attributes)) != len(attributes)):
        raise ValueError("Servono coppie di chiavi e attributi validi e distinti.")
    if any(not 0 <= i < source["column_count"] for i in left_columns) or any(
        not 0 <= i < target["column_count"] for i in right_keys + attributes
    ):
        raise ValueError("Le colonne devono appartenere alle tabelle confermate.")

    def data(table, columns):
        limit = min(table["row_count"], scan_rows, 250000 // len(columns))
        grid = defaultdict(dict)
        header_rows = {row["row_index"] for row in store.sql(
            "SELECT row_index FROM header_rows WHERE table_id = ? AND row_index < ?", (table["table_id"], limit))}
        for cell in store.cells(table["table_id"], 0, limit, columns):
            if not cell["is_header"]:
                grid[cell["row_index"]][cell["column_index"]] = cell["text"]
        rows = [r for r in range(limit) if r not in header_rows]
        return grid, rows, limit

    def key(values, columns):
        result = tuple(normalize_value(values.get(i)) for i in columns)
        return None if None in result else result

    # Limit the left output to a viewport while always reading every confirmed key.
    left_output = list(dict.fromkeys([*range(min(source["column_count"], 24)), *left_columns]))
    left, left_rows, left_limit = data(source, left_output)
    right, right_rows, right_limit = data(target, list(dict.fromkeys(right_keys + attributes)))
    index = defaultdict(list)
    for row in right_rows:
        value = key(right[row], right_keys)
        if value is not None:
            index[value].append(row)
    target_complete = right_limit == target["row_count"]
    complete = left_limit == source["row_count"] and target_complete
    examples = {"zero": [], "single": [], "multiple": [], "indeterminate": []}
    counts = dict.fromkeys(examples, 0)
    output_count = 0
    for row in left_rows:
        value = key(left[row], left_columns)
        matches = index.get(value, ())
        size = len(matches)
        label = ("multiple" if size > 1 else "indeterminate" if value is not None and not target_complete
                 else "single" if size == 1 else "zero")
        counts[label] += 1
        output_count += max(1, size)
        if len(examples[label]) < sample_rows:
            for candidate in (matches or (None,))[:sample_rows - len(examples[label])]:
                examples[label].append({
                    "source_row": row, "target_row": candidate, "observed_matches": size,
                    "values": [left[row].get(i) for i in left_output] +
                              [right[candidate].get(i) if candidate is not None else None for i in attributes],
                })
    schema = []
    for side, table, columns in (("source", source, left_output), ("target", target, attributes)):
        names = store.selected_headers(table["table_id"], columns)
        schema.extend({"side": side, "column_index": i, "header": names[i]} for i in columns)
    return {
        "schema": schema,
        "normalization": "trim-case-sensitive-v1", "counts": counts, "examples": examples,
        "measurement": "complete" if complete else "sample",
        "source_rows_scanned": left_limit, "target_rows_scanned": right_limit,
        "source_columns_returned": len(left_output), "source_columns_total": source["column_count"],
        "output_rows": output_count if complete else None,
    }
