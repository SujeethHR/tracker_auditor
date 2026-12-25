"""Suggest the planned visit days from the sheet names and header titles."""
import re

from .model import Book


def suggest_schedule(book: Book) -> None:
    """Fill the day only when a sheet name states it. The first visit is day 0."""
    visits = [s for s in book.sheets if s.kind == "visit"]
    for index, sheet in enumerate(visits):
        stated = re.search(r"\bday\s*-?\s*(\d+)", sheet.name, re.I)
        if stated:
            sheet.day = float(stated[1])
        elif index == 0:
            sheet.day = 0.0
        if sheet.day == 0:
            sheet.window = 0.0
