"""Structural diagnostics shared by the streaming column extractor."""
from collections import Counter, defaultdict
import sys
from typing import Any

def deep_size(value: Any) -> int:
    """Approximate a decoded record's Python object footprint, excluding shared objects."""
    pending = [value]
    seen: set[int] = set()
    total = 0
    while pending:
        item = pending.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        total += sys.getsizeof(item)
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, (list, tuple, set)):
            pending.extend(item)
    return total

def _position(value: Any) -> tuple[int, int] | None:
    if not isinstance(value, dict):
        return None
    row, column = value.get("row"), value.get("column")
    if type(row) is not int or type(column) is not int or min(row, column) < 0:
        return None
    return row, column

def inspect_table(record: Any) -> dict[str, Any]:
    """Diagnose actual coordinates and conservative baseline counts in one record.

    Bad schemas are reported, not repaired. Provisional search cardinalities are
    provided only for structurally valid tables; this is not a column extractor.
    """
    if not isinstance(record, dict):
        return {"record_id": None, "issues": ["not_an_object"], "valid_structure": False,
                "counts": {}, "columns": [], "field_types": {}}
    issues: set[str] = set()
    counts: Counter[str] = Counter()
    oid = record.get("_id")
    oid = oid.get("$oid") if isinstance(oid, dict) else None
    if not isinstance(oid, str) or not oid:
        issues.add("missing_stable_id")
        oid = None
    dimensions = _position(record.get("maxDimensions"))
    if dimensions is None:
        issues.add("invalid_dimensions")
    rows = dimensions[0] + 1 if dimensions else None
    width = dimensions[1] + 1 if dimensions else None
    cells = record.get("cells")
    if not isinstance(cells, list):
        issues.add("invalid_cells")
        cells = []
    seen: set[tuple[int, int]] = set()
    headers_by_row: Counter[int] = Counter()
    per_column: dict[int, Counter[str]] = defaultdict(Counter)
    values: dict[int, set[str]] = defaultdict(set)
    coordinate_shapes: Counter[str] = Counter()
    for cell in cells:
        counts["cells"] += 1
        if not isinstance(cell, dict):
            issues.add("invalid_cell")
            continue
        coordinates = cell.get("Coordinates")
        coordinate_shapes[",".join(sorted(coordinates)) if isinstance(coordinates, dict)
                          else type(coordinates).__name__] += 1
        position = _position(coordinates)
        if position is None:
            issues.add("invalid_coordinates")
            continue
        row, column = position
        if dimensions and (row > dimensions[0] or column > dimensions[1]):
            issues.add("out_of_bounds")
            continue
        if position in seen:
            counts["duplicate_coordinates"] += 1
            issues.add("duplicate_coordinates")
        seen.add(position)
        per_column[column]["present_count"] += 1
        header = cell.get("isHeader")
        counts["isHeader_type_" + type(header).__name__] += 1
        if type(header) is not bool:
            issues.add("invalid_header_flag")
            continue
        if header:
            counts["header_cells"] += 1
            headers_by_row[row] += 1
            per_column[column]["header_count"] += 1
        text = cell.get("cleanedText")
        if "cleanedText" not in cell:
            counts["missing_text_field"] += 1
            category = "missing_text_count"
        elif text is None:
            counts["json_null_text"] += 1
            category = "json_null_count"
        elif not isinstance(text, str):
            counts["non_string_text"] += 1
            issues.add("non_string_text")
            continue
        elif not text.strip():
            counts["blank_text"] += 1
            category = "blank_count"
        else:
            try:
                text_bytes = len(text.encode("utf-8"))
            except UnicodeEncodeError:
                issues.add("invalid_unicode_text")
                continue
            counts["max_text_utf8_bytes"] = max(counts["max_text_utf8_bytes"], text_bytes)
            category = "non_null_count"
            if not header:
                values[column].add(text.strip())
                if text.strip() in {"0", "-", "NA", "null"}:
                    counts["literal_" + text.strip()] += 1
        if not header:
            per_column[column][category] += 1
        html = cell.get("innerHTML")
        if isinstance(html, str) and any(word in html.lower() for word in ("rowspan", "colspan")):
            counts["cells_with_span_markup"] += 1
    if not headers_by_row:
        issues.add("no_headers")
    if any(row > 0 for row in headers_by_row):
        issues.add("headers_after_first_row")
    if len(headers_by_row) > 1:
        issues.add("multiple_header_rows")
    if rows is not None and width is not None:
        counts["unoccupied_coordinates"] = rows * width - len(seen)
        if counts["unoccupied_coordinates"]:
            issues.add("unoccupied_coordinates")
    nonfatal = {"no_headers", "headers_after_first_row", "multiple_header_rows", "unoccupied_coordinates"}
    valid = not (issues - nonfatal)
    key_column = record.get("keyColumn")
    key_valid = type(key_column) is int and width is not None and 0 <= key_column < width
    counts["key_column_in_bounds"] = int(key_valid)
    profiles = []
    if valid and width is not None and rows is not None:
        for column in range(width):
            item = per_column[column]
            absent = rows - item["present_count"]
            nulls = absent + sum(item[key] for key in ("missing_text_count", "json_null_count", "blank_count"))
            profiles.append({
                "column_index": column, "row_count": rows, "header_count": item["header_count"],
                "missing_cell_count": absent, "null_count": nulls,
                "non_null_count": item["non_null_count"], "distinct_count": len(values[column]),
                "distinct_value_utf8_bytes": sum(len(value.encode("utf-8")) for value in values[column]),
            })
    return {"record_id": oid, "source_id": record.get("id"), "rows": rows, "width": width,
            "valid_structure": valid, "issues": sorted(issues), "counts": dict(counts),
            "headers_by_row": {str(row): count for row, count in headers_by_row.items()}, "columns": profiles,
            "coordinate_shapes": dict(coordinate_shapes),
            "field_types": {key: type(value).__name__ for key, value in record.items()}}
