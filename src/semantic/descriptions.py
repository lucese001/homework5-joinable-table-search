"""Deterministic profiling helpers for the sixth dataset Parquet; no model runner."""

from datetime import date, datetime, timezone
import hashlib
import json
import re

import pyarrow.parquet as pq

INPUT_VERSION = "mentor-description-input-v1"
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
ISO_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?"
)
NUMBER = re.compile(r"[+-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")



def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))



def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()



def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()



def compact(value, limit):
    return " ".join((value or "").split()).encode()[:limit].decode(errors="ignore")



def data_value(cell):
    if not cell["is_header"] and cell["text_status"] == "present":
        return (cell["text"] or "").strip() or None
    return None



def coverage_counts(row):
    cells = (cell for column in row["columns"] for cell in column["cells"])
    positions = row["row_count"] * row["column_count"]
    present = 0
    for cell in cells:
        positions -= cell["is_header"]
        present += data_value(cell) is not None
    return positions, present



def coverage(row, counts=None):
    positions, present = coverage_counts(row) if counts is None else counts
    missing = positions - present
    if positions and present and missing * 2 <= positions:
        return None
    return {"reason": "no_data" if not present else "missing_majority",
            "data_positions": positions, "present": present, "missing": missing,
            "missing_percent": 100 * missing / positions if positions else None}



def classify(value):
    try:
        if ISO_DATE.fullmatch(value):
            return "date", date.fromisoformat(value)
        if ISO_TIMESTAMP.fullmatch(value):
            timestamp = datetime.fromisoformat(value)
            if timestamp.tzinfo is not None:
                return "timestamp_utc", timestamp.astimezone(timezone.utc)
            return "timestamp_local", timestamp
    except (ValueError, OverflowError):
        return "text", None
    return ("number" if NUMBER.fullmatch(value) else "text"), None



def column_profile(column):
    kind, lower, upper = "unknown", None, None
    for cell in column["cells"]:
        value = data_value(cell)
        if value is None:
            continue
        current, temporal = classify(value)
        if kind not in {"unknown", current}:
            kind, lower, upper = "mixed", None, None
            break
        kind = current
        if temporal is not None:
            lower = temporal if lower is None else min(lower, temporal)
            upper = temporal if upper is None else max(upper, temporal)
    return {"column_id": column["column_id"],
            "type": "timestamp" if kind in {"timestamp_local", "timestamp_utc"} else kind,
            "is_key_column": column["is_key_column"],
            "date_min": lower.isoformat() if lower is not None else None,
            "date_max": upper.isoformat() if upper is not None else None}



def inputs(row, profiles):
    columns = row["columns"]
    observed = sorted({
        cell["row_index"] for column in columns for cell in column["cells"]
        if data_value(cell) is not None
    })
    count = min(5, len(observed))
    positions = [observed[i * (len(observed) - 1) // max(1, count - 1)] for i in range(count)]
    for start in range(0, max(1, len(columns)), 4):
        block = columns[start:start + 4]
        values = [
            {cell["row_index"]: compact(value, 32) for cell in col["cells"]
             if cell["row_index"] in positions and (value := data_value(cell)) is not None}
            for col in block
        ]
        payload = {
            "context": compact(row["reference_context"], 96),
            "describe_table": start == 0,
            "headers": [compact(col["header"], 40) for col in block],
            "column_metadata": [[p["type"], p["is_key_column"], p["date_min"], p["date_max"]]
                                for p in profiles[start:start + 4]],
            "rows": [[cells.get(index) for cells in values] for index in positions],
        }
        while payload["rows"] and len(canonical(payload).encode()) > 650:
            payload["rows"].pop()
        if len(canonical(payload).encode()) > 650:
            payload["context"] = ""
            payload["headers"] = [compact(header, 8) for header in payload["headers"]]
        yield payload, [col["column_id"] for col in block]



def prepared_blocks(row, mode):
    columns = row["columns"]

    def metadata(block):
        return [[col[key] for key in ("type", "is_key_column", "date_min", "date_max")] for col in block]

    if mode == "equivalent":
        for index, saved in enumerate(row["legacy_blocks"]):
            block = columns[index * 4:index * 4 + 4]
            payload = saved | {"describe_table": index == 0, "column_metadata": metadata(block)}
            if len(canonical(payload).encode()) > 650:
                raise ValueError("Equivalent payload exceeds the 650-byte budget")
            yield payload, [col["column_id"] for col in block]
        return

    def fit(block, rows, first):
        payload = {
            "describe_table": first, "context": row["context"], "headers": [compact(col["header"], 40) for col in block],
            "column_metadata": metadata(block), "rows": [values for values in rows if any(v is not None for v in values)],
        }
        if first:
            payload["table_headers"] = row["representative_headers"].copy()

        def too_large():
            return len(canonical(payload).encode()) > 650

        while payload["rows"] and too_large():
            payload["rows"].pop()
        if too_large():
            payload["context"] = compact(payload["context"], 24)
        if too_large() and first:
            payload["table_headers"] = [compact(header, 12) for header in payload["table_headers"]]
        if too_large():
            if len(block) == 1:
                raise ValueError("One column exceeds the 650-byte description budget")
            middle = len(block) // 2
            yield from fit(block[:middle], [values[:middle] for values in rows], first)
            yield from fit(block[middle:], [values[middle:] for values in rows], False)
        else:
            yield payload, [col["column_id"] for col in block]

    for saved in row["blocks"]:
        start = saved["start"]
        yield from fit(columns[start:start+4], [example["values"] for example in saved["examples"]], start == 0)



def validated_prepared(snapshot_path, prepared_path):
    snapshot = file_digest(snapshot_path / "manifest.json")
    source = json.loads((snapshot_path / "manifest.json").read_text(encoding="utf-8"))
    manifest_path = prepared_path / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    path = prepared_path / "description_inputs.parquet"
    expected = {name: source["artifacts"][name]["sha256"]
                for name in ("catalog.parquet", "columns.parquet", "cells.parquet")}
    if (manifest["version"] != INPUT_VERSION or manifest["snapshot"] != snapshot
            or manifest["source_generation"] != source["generation"]
            or manifest["source_artifacts"] != expected or manifest["parquet_sha256"] != file_digest(path)):
        raise ValueError("Description input is incompatible with the selected snapshot")
    catalog = {}
    with pq.ParquetFile(path) as file:
        if (file.schema_arrow.metadata or {}).get(b"description_input_version") != INPUT_VERSION.encode():
            raise ValueError("Unknown description input schema")
        for batch in file.iter_batches(columns=["table_id", "row_count", "column_count", "has_context"]):
            for row in batch.to_pylist():
                catalog[row["table_id"]] = (row["row_count"], row["column_count"], row["has_context"])
        if len(catalog) != file.metadata.num_rows or len(catalog) != source["totals"]["accepted_tables"]:
            raise ValueError("Description input table counts do not reconcile")
    return catalog, snapshot, manifest["parquet_sha256"], file_digest(manifest_path)

