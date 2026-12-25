"""Read tracker workbooks with multi-row, merged headers."""
import hashlib
import io
import re

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .model import Book, Column, Sheet
from .roles import ROLE_PATTERNS, assign_roles

HEADER_SEARCH_ROWS = 15
TITLE_WIDTH = 0.6     # a merged cell wider than this share of the sheet is a title


def load_book(name: str, content: bytes) -> Book:
    if not name.lower().endswith((".xlsx", ".xlsm")):
        raise ValueError(f"{name}: only .xlsx and .xlsm files are supported.")
    cached = load_workbook(io.BytesIO(content), data_only=True)
    source = load_workbook(io.BytesIO(content), data_only=False)
    book = Book(name, hashlib.sha256(content).hexdigest(), [])
    for ws in source.worksheets:
        sheet = read_sheet(name, ws, cached[ws.title])
        if sheet is None:
            book.skipped.append(ws.title)
        else:
            book.sheets.append(sheet)
    if not book.sheets:
        raise ValueError(f"{name}: no sheet has a subject or screening number column.")
    return book


def read_sheet(book: str, ws, ws_cached) -> Sheet | None:
    labels = expand_merged(ws_cached)
    anchor = find_id_header(ws_cached, labels)
    if anchor is None:
        return None
    id_row, id_col = anchor
    first = first_data_row(ws_cached, labels, id_row, id_col)
    if first is None:
        return None
    rows = [r for r in range(first, ws_cached.max_row + 1) if is_id(ws_cached.cell(r, id_col).value)]
    headers = flatten_headers(ws_cached, labels, first)
    letters = [get_column_letter(c) for c in headers]
    values = pd.DataFrame([[ws_cached.cell(r, c).value for c in headers] for r in rows],
                          index=rows, columns=letters, dtype=object)
    formulas = pd.DataFrame([[formula_text(ws.cell(r, c).value) for c in headers] for r in rows],
                            index=rows, columns=letters, dtype=object)
    require_cached_values(book, ws.title, values, formulas)
    kind = guess_kind(ws.title)
    names = unique_names(list(headers.values()))
    roles = assign_roles(kind, names)
    columns = [Column(l, n, r) for l, n, r in zip(letters, names, roles)]
    return Sheet(book, ws.title, kind, columns, values, formulas)


def expand_merged(ws) -> dict[tuple[int, int], tuple[object, int]]:
    """Map every merged cell to its top-left value and the width of the merge."""
    cells = {}
    for area in ws.merged_cells.ranges:
        value = ws.cell(area.min_row, area.min_col).value
        width = area.max_col - area.min_col + 1
        for row in range(area.min_row, area.max_row + 1):
            for col in range(area.min_col, area.max_col + 1):
                cells[row, col] = (value, width)
    return cells


def find_id_header(ws, labels) -> tuple[int, int] | None:
    for row in range(1, min(HEADER_SEARCH_ROWS, ws.max_row) + 1):
        for col in range(1, ws.max_column + 1):
            value = ws.cell(row, col).value
            width = labels.get((row, col), (None, 1))[1]
            if isinstance(value, str) and width == 1 and re.search(ROLE_PATTERNS["subject_id"], clean(value).lower()):
                return row, col
    return None


def is_id(value) -> bool:
    return value is not None and bool(re.search(r"\d", str(value))) and len(str(value).strip()) <= 25


def first_data_row(ws, labels, id_row: int, id_col: int) -> int | None:
    for row in range(id_row + 1, ws.max_row + 1):
        if (row, id_col) not in labels and is_id(ws.cell(row, id_col).value):
            return row
    return None


def flatten_headers(ws, labels, first: int) -> dict[int, str]:
    """Join the header levels above each column into one label."""
    headers = {}
    for col in range(1, ws.max_column + 1):
        parts = []
        for row in range(1, first):
            value, width = labels.get((row, col), (ws.cell(row, col).value, 1))
            if value is None or width > TITLE_WIDTH * ws.max_column:
                continue
            text = clean(str(value))
            if text and text not in parts:
                parts.append(text)
        if parts:
            headers[col] = " | ".join(parts)
    return headers


def clean(text: str) -> str:
    return " ".join(text.replace("\u00a0", " ").split())


def formula_text(value) -> str | None:
    text = getattr(value, "text", value)
    return text if isinstance(text, str) and text.startswith("=") else None


def require_cached_values(book, sheet, values, formulas) -> None:
    has_formula = formulas.notna()
    if has_formula.to_numpy().any() and not (has_formula & values.notna()).to_numpy().any():
        raise ValueError(f"{book}, sheet '{sheet}': formulas have no saved results. "
                         "Open the file in Excel, save it, and upload it again.")


def unique_names(names: list[str]) -> list[str]:
    seen, result = {}, []
    for name in names:
        seen[name] = seen.get(name, 0) + 1
        result.append(name if seen[name] == 1 else f"{name} #{seen[name]}")
    return result


def guess_kind(title: str) -> str:
    text = title.strip().lower()
    if re.search(r"\bs?ae\b|adverse", text):
        return "ae"
    if re.search(r"visit|baseline|\bday\b|^v\s*-?\d", text):
        return "visit"
    return "other"
