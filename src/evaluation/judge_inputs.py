"""Bounded original-cell evidence and strict, explanation-free judge payloads."""
import json


SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "judgments": {"type": "array", "items": {"type": "object", "additionalProperties": False,
        "properties": {"candidate_column_id": {"type": "string"},
            "status": {"type": "string", "enum": ["judged", "insufficient_evidence"]},
            "relevant": {"type": ["integer", "null"], "enum": [0, 1, None]}},
        "required": ["candidate_column_id", "status", "relevant"]}}}, "required": ["judgments"]}


def column_evidence(store, oid, config, *, max_rows=None):
    column = store.column(oid)
    table = store.table(column["table_id"])
    index = column["column_index"]
    if column["distinct_count"] <= 0:
        raise ValueError("Empty evidence column")
    neighbors = sorted((i for i in range(table["column_count"]) if i != index),
                       key=lambda i: (abs(i - index), i))[:config["adjacent_columns"]]
    indexes = sorted([index, *neighbors])
    headers = store.projected_headers(table["table_id"], indexes)
    total = store.data_row_count(table)
    n = min(total, max_rows or config["max_rows"])
    if n <= 0:
        raise ValueError("No original data rows")
    positions = [0] if n == 1 else [i * (total - 1) // (n - 1) for i in range(n)]
    header_rows = [r["row_index"] for r in store.sql(
        "SELECT row_index FROM header_rows WHERE table_id=? ORDER BY row_index", (table["table_id"],))]
    rows = []
    for position in positions:
        row = position
        for header_row in header_rows:
            if header_row > row:
                break
            row += 1
        rows.append(row)
    cells = store.cells(table["table_id"], rows[0], rows[-1] + 1, indexes, row_indexes=rows)
    grid = {(c["row_index"], c["column_index"]): c["text"] for c in cells}
    truncated = []
    def clip(text, coordinate):
        if text is not None and len(text) > config["max_cell_characters"]:
            truncated.append(coordinate)
            return text[:config["max_cell_characters"]]
        return text
    distinct = None
    if column["distinct_count"] <= config["max_complete_distinct_values"]:
        distinct = [clip(v, f"distinct:{i}") for i, v in enumerate(store.distinct(column))]
    return {"column_id": oid, "key_index": index, "header": column["header"],
        "distinct_count": column["distinct_count"], "normalized_distinct_values": distinct,
        "table": {k: table[k] for k in ("source", "reference_context")},
        "context_columns": [{"index": h["column_index"], "header": h["header"]} for h in headers],
        "rows": [{"original_row_index": r, "values": [clip(grid.get((r, i)), f"{r}:{i}") for i in indexes]} for r in rows],
        "sampling": {"total_data_rows": total, "shown_rows": n, "rule": "evenly_spaced_including_endpoints",
            "rows_complete": n == total, "distinct_values_complete": distinct is not None and not any(t.startswith('distinct:') for t in truncated),
            "truncated_cells": truncated}}


def body(prompt, source, candidates, examples, *, model="gpt-6.1-terra", max_output_tokens=4096):
    if not 1 <= len(candidates) <= 10 or len({c["column_id"] for c in candidates}) != len(candidates):
        raise ValueError("One to ten unique candidates required")
    payload = {"examples": examples, "source": source, "candidates": candidates}
    return {"model": model, "reasoning": {"effort": "low"}, "store": False,
        "max_output_tokens": max_output_tokens,
        "input": [{"role": "developer", "content": prompt},
                  {"role": "user", "content": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}],
        "text": {"format": {"type": "json_schema", "name": "column_join_judgments", "strict": True, "schema": SCHEMA}}}


def parse_response(response, expected):
    if response.get("status") != "completed":
        raise ValueError("Incomplete response")
    content = [part for item in response.get("output", []) if item.get("type") == "message"
               for part in item.get("content", [])]
    if any(part.get("type") == "refusal" for part in content):
        raise ValueError("Refused response")
    texts = [part["text"] for part in content if part.get("type") == "output_text"]
    if len(texts) != 1:
        raise ValueError("Expected one structured result")
    result = json.loads(texts[0])
    if set(result) != {"judgments"} or not isinstance(result["judgments"], list):
        raise ValueError("Invalid output shape")
    rows = result["judgments"]
    seen = set()
    for row in rows:
        if set(row) != {"candidate_column_id", "status", "relevant"}:
            raise ValueError("Unexpected output fields, including explanations")
        oid, status, label = row["candidate_column_id"], row["status"], row["relevant"]
        if oid in seen or oid not in expected:
            raise ValueError("Unexpected or duplicate candidate")
        seen.add(oid)
        if status == "judged":
            if type(label) is not int or label not in (0, 1):
                raise ValueError("Nonbinary judgment")
        elif status != "insufficient_evidence" or label is not None:
            raise ValueError("Invalid insufficient-evidence result")
    if seen != set(expected):
        raise ValueError("Missing candidates")
    return rows
