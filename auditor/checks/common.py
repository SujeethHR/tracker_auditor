"""Helpers used by several checks."""
from ..model import Hit, NotRun


def hit(sheet, row, column, value, note) -> Hit:
    return Hit(sheet.book, sheet.name, sheet.ids[row], f"{column.letter}{row}", column.header, str(value), note)


def all_sheets(study):
    return [s for b in study.books for s in b.sheets]


def visit_sheets(study):
    return [s for b in study.books for s in b.visits]


def with_roles(sheets, *roles):
    """Yield sheets that hold all the roles. Fail the check when none does."""
    found = [(s, [s.column(r) for r in roles]) for s in sheets if all(s.column(r) for r in roles)]
    if not found:
        raise NotRun("Columns not found: " + ", ".join(roles))
    return found


def visit_pairs(study):
    pairs = [(a, b) for book in study.books for a, b in zip(book.visits, book.visits[1:])]
    if not pairs:
        raise NotRun("Needs at least two visit sheets")
    return pairs


def by_subject(sheet, series):
    """Re-index a row series by subject, keeping the first row of a duplicated ID."""
    out = series.copy()
    out.index = sheet.ids
    return out[~out.index.duplicated()]


def shared_columns(a, b):
    right = {c.key: c for c in b.columns}
    return [(c, right[c.key]) for c in a.columns if c.key in right]
