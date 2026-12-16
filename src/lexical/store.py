"""Read the published snapshot through indexed lookups and bounded Parquet reads."""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from itertools import islice
from threading import RLock

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.data.preprocessing import normalize_value
from src.lexical.generation import COLUMN_BLOCK, ROW_BLOCK
from src.lexical.indexes import sqlite_lookup


class IncompatibleStore(RuntimeError):
    """A lookup refers to data outside the verified generation."""


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = RLock()
        self.readers = {}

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

    def columns_by_id(self, ids):
        ids = list(dict.fromkeys(ids))
        rows = {}
        with closing(sqlite_lookup(self.path / "lookup.sqlite")) as db:
            for start in range(0, len(ids), 500):
                batch = ids[start:start + 500]
                marks = ",".join("?" for _ in batch)
                rows.update((row["column_id"], dict(row)) for row in db.execute(
                    f"SELECT * FROM columns WHERE column_id IN ({marks})", batch))
        return rows

    def searchable_count(self, oid):
        return self.sql("SELECT count(*) AS n FROM columns WHERE table_id = ? AND distinct_count > 0", (oid,))[0]["n"]

    def searchable(self, oid, limit):
        return self.sql("""SELECT * FROM columns WHERE table_id = ? AND distinct_count > 0
                         ORDER BY column_index LIMIT ?""", (oid, limit))

    def data_row_count(self, table):
        headers = self.sql("SELECT count(*) AS n FROM header_rows WHERE table_id = ?", (table["table_id"],))
        return table["row_count"] - headers[0]["n"]

    def data_window(self, table, offset, limit, columns):
        oid = table["table_id"]
        headers = [row["row_index"] for row in self.sql(
            "SELECT row_index FROM header_rows WHERE table_id = ? ORDER BY row_index", (oid,))]
        count = table["row_count"] - len(headers)
        offset = min(offset, count)
        start = offset
        for header in headers:
            if header > start:
                break
            start += 1
        excluded = set(headers)
        indexes = list(islice((row for row in range(start, table["row_count"]) if row not in excluded), limit))
        cells = self.cells(oid, indexes[0], indexes[-1] + 1, columns, row_indexes=indexes) if indexes else []
        return offset, count, indexes, cells

    def projected_headers(self, oid, indexes):
        marks = ",".join("?" for _ in indexes)
        rows = self.sql(f"""SELECT column_index, column_id, header, distinct_count FROM columns
                         WHERE table_id = ? AND column_index IN ({marks})""", (oid, *indexes))
        positions = {row["column_index"]: row for row in rows}
        return [positions[index] for index in indexes]

    def selected_headers(self, oid, columns):
        placeholders = ",".join("?" for _ in columns)
        rows = self.sql(f"""SELECT column_index, header FROM columns
                         WHERE table_id = ? AND column_index IN ({placeholders})""", (oid, *columns))
        return {row["column_index"]: row["header"] for row in rows}

    def frequency(self, value):
        rows = self.sql("SELECT df FROM frequencies WHERE value = ?", (value,))
        return rows[0]["df"] if rows else 0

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
            raise IncompatibleStore("Distinct-value locator does not match the column")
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
                    raise IncompatibleStore("Digest candidate is missing from this snapshot")
                for row in rows:
                    if row["row_group"] != current_group:
                        current_group = row["row_group"]
                        block = self.read_group("columns.parquet", current_group, ["column_id", "values"])
                    stored = block.slice(row["row_in_group"], 1).to_pylist()[0]
                    if stored["column_id"] != row["column_id"]:
                        raise IncompatibleStore("Digest candidate locator does not match the column")
                    if value in stored["values"]:
                        matching.append(row["column_id"])
        return matching

    def cells(self, oid, start, stop, columns, *, row_indexes=None):
        if not columns or start >= stop:
            return []
        blocks = sorted({column // COLUMN_BLOCK for column in columns})
        placeholders = ",".join("?" for _ in blocks)
        row_clause = "row_block BETWEEN ? AND ?"
        row_blocks = (start // ROW_BLOCK, (stop - 1) // ROW_BLOCK)
        if row_indexes is not None:
            row_blocks = sorted({row // ROW_BLOCK for row in row_indexes})
            row_clause = f"row_block IN ({','.join('?' for _ in row_blocks)})"
        groups = self.sql(f"""SELECT DISTINCT row_group FROM cell_groups WHERE table_id = ?
                          AND column_block IN ({placeholders}) AND {row_clause}
                          ORDER BY row_group""", (oid, *blocks, *row_blocks))
        result = []
        wanted_columns = pa.array(columns, type=pa.int64())
        wanted_rows = pa.array(row_indexes, type=pa.int64()) if row_indexes is not None else None
        for group in groups:
            block = self.read_group("cells.parquet", group["row_group"],
                                    ["table_id", "column_index", "row_index", "text", "is_header", "text_status"])
            mask = pc.equal(block["table_id"], oid)
            mask = pc.and_(mask, pc.is_in(block["column_index"], value_set=wanted_columns))
            rows = block["row_index"]
            row_mask = (pc.is_in(rows, value_set=wanted_rows) if wanted_rows is not None
                        else pc.and_(pc.greater_equal(rows, start), pc.less(rows, stop)))
            mask = pc.and_(mask, row_mask)
            result.extend(block.filter(mask).drop(["table_id"]).to_pylist())
        return sorted(result, key=lambda cell: (cell["row_index"], cell["column_index"]))


def join_preview(store, source, target, pairs, attributes, *, scan_rows=10000, sample_rows=25):
    scan_cells = 250_000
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
        limit = min(table["row_count"], scan_rows, scan_cells // len(columns))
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
    left_output = sorted(set(range(min(source["column_count"], 24))).union(left_columns))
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
        "source_rows_considered": len(left_rows), "target_rows_considered": len(right_rows),
        "source_complete": left_limit == source["row_count"], "target_complete": target_complete,
        "source_columns_returned": len(left_output), "source_columns_total": source["column_count"],
        "limits": {"rows_per_table": scan_rows, "cell_positions_per_table": scan_cells,
                   "examples_per_outcome": sample_rows},
        "output_rows": output_count if complete else None,
    }
