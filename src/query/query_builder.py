"""V2 selections use original coordinates and preserve whole cell values."""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping, Iterable

from src.data.preprocessing import normalize_value
from src.tables.table_catalog import preview_row_indices


@dataclass(frozen=True)
class QueryColumn:
    column_id: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class BuiltQuery:
    source_table_id: str
    columns: tuple[QueryColumn, ...]
    ignored_columns: tuple[int, ...]


def cell_value(cell: dict) -> str | None:
    """Header, null, missing and blank cells never become query terms."""
    if cell['is_header'] or cell['text_status'] not in {'present', 'blank'}:
        return None
    value = normalize_value(cell['text'])
    if value is not None and len(value.encode('utf-8')) > 32766:
        raise ValueError('Un valore supera 32.766 byte UTF-8; non viene troncato.')
    return value


def build_query(table: dict, selection: Mapping[int, Iterable[int] | None]) -> BuiltQuery:
    """None selects a whole physical column; row sets select individual cells.

    A selected whole column reads every persisted cell, independently of viewport.
    Empty selected columns are reported and omitted from the query denominator.
    """
    physical = {c['column_index']: c for c in table['columns']}
    queries, ignored = [], []
    for index in sorted(selection):
        if type(index) is not int or index not in physical:
            raise ValueError('Colonna sorgente non valida.')
        selected = selection[index]
        rows = None if selected is None else frozenset(selected)
        if rows is not None and any(type(r) is not int or not 0 <= r < table['row_count'] for r in rows):
            raise ValueError('Coordinata di riga non valida.')
        values = set()
        for cell in physical[index]['cells']:
            if rows is None or cell['row_index'] in rows:
                value = cell_value(cell)
                if value is not None:
                    values.add(value)
        if values:
            queries.append(QueryColumn(physical[index]['column_id'], tuple(sorted(values))))
        else:
            ignored.append(index)
    return BuiltQuery(table['table_id'], tuple(queries), tuple(ignored))


def apply_selection(selection: dict, columns: Iterable[int] = (),
                    cells: Iterable[tuple[int, int]] = ()) -> dict:
    """Return a new cumulative selection: cell coordinates are (row, column)."""
    result = {c: None if rows is None else set(rows) for c, rows in selection.items()}
    for col in columns:
        result[col] = None
    for row, col in cells:
        if col not in result:
            result[col] = {row}
        elif result[col] is not None:
            result[col].add(row)
    return result


def viewport_columns(table: dict, summaries: list[dict], offset: int, limit: int,
                     show_empty: bool) -> list[dict]:
    allowed = {c['column_index'] for c in summaries if show_empty or c['distinct_count'] > 0}
    return [c for c in table['columns'] if c['column_index'] in allowed][offset:offset + limit]


def selected_viewport_cells(table: dict, visible_columns: list[dict], row_offset: int,
                            row_limit: int, coordinates: Iterable[tuple[int, str]]) -> list[tuple[int, int]]:
    """Translate viewport row/name pairs into valid original coordinates."""
    names = {f"column_{c['column_index']}": c for c in visible_columns}
    result = []
    physical_rows = preview_row_indices(table, row_offset, row_limit)
    for local_row, name in coordinates:
        column = names.get(name)
        if column is None or type(local_row) is not int or not 0 <= local_row < len(physical_rows):
            continue
        row = physical_rows[local_row]
        cell = next((c for c in column['cells'] if c['row_index'] == row), None)
        if row < table['row_count'] and cell is not None and cell_value(cell) is not None:
            result.append((row, column['column_index']))
    return result
