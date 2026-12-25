"""Dates, visit windows, attendance and drop-outs."""
import datetime as dt

import pandas as pd

from ..model import Hit, NotRun
from ..registry import check
from ..values import blank, date, dates, dropout_rows, is_numeric, number
from .common import all_sheets, by_subject, hit, visit_pairs, visit_sheets, with_roles

DATE_ROLES = ("dob", "consent_date", "visit_date", "ae_start", "ae_end")


@check("DT-01", "Date stored as text or not readable", "Major",
       "Text dates sort and subtract wrongly. Day and month can be swapped on import.",
       "Re-enter as a true Excel date.")
def text_dates(study):
    hits = []
    for sheet in all_sheets(study):
        dropped = dropout_rows(sheet)
        for col in (c for c in sheet.columns if c.role in DATE_ROLES):
            for row, value in sheet.values[col.letter].items():
                if blank(value) or isinstance(value, dt.date) or dropped[row]:
                    continue
                parsed = date(value)
                note = "Not readable as a date" if pd.isna(parsed) else f"Text date, read as {parsed:%d %b %Y}"
                hits.append(hit(sheet, row, col, value, note))
    return hits


@check("DT-13", "Date is in the future or before 1900", "Major",
       "Time on study and age are wrong.", "Correct from the source document.")
def impossible_dates(study):
    today = pd.Timestamp.today().normalize()
    return [hit(s, r, c, f"{d:%d %b %Y}", "Impossible date") for s in all_sheets(study) for c in s.columns
            if c.role in DATE_ROLES for r, d in dates(s, c.letter).items()
            if pd.notna(d) and (d > today or d.year < 1900)]


@check("VIS-04", "Visit outside its window", "Major",
       "The subject may leave the per-protocol population.",
       "Confirm the date. If it is correct, record a protocol deviation.")
def visit_window(study):
    hits, compared = [], 0
    for book in study.books:
        base = book.visits[0]
        if base.column("visit_date") is None:
            continue
        start = by_subject(base, dates(base, base.column("visit_date").letter))
        for sheet in book.visits[1:]:
            col = sheet.column("visit_date")
            if col is None:
                continue
            compared += 1
            for row, actual in dates(sheet, col.letter).items():
                first = start.get(sheet.ids[row])
                if pd.isna(actual) or first is None or pd.isna(first):
                    continue
                day, planned = (actual - first).days, sheet.day - base.day
                if abs(day - planned) > sheet.window:
                    hits.append(hit(sheet, row, col, f"{actual:%d %b %Y}",
                                    f"Day {day}, planned day {planned:g} +/- {sheet.window:g}"))
    if not compared:
        raise NotRun("No visit date column at baseline and a later visit")
    return hits


@check("SUB-12", "Visit took place before consent", "Critical",
       "Data collected before consent cannot be used.",
       "Check the signed consent form and inform the monitor.")
def before_consent(study):
    hits = []
    for sheet, (consent, visit) in with_roles(visit_sheets(study), "consent_date", "visit_date"):
        signed, seen = dates(sheet, consent.letter), dates(sheet, visit.letter)
        hits += [hit(sheet, r, visit, f"{seen[r]:%d %b %Y}", f"Consent is dated {signed[r]:%d %b %Y}")
                 for r in seen.index[seen < signed]]
    return hits


@check("SUB-08", "Age does not match the birth date", "Major",
       "Age is a baseline characteristic and an eligibility criterion.",
       "Recalculate age from the verified birth date.")
def age_matches(study):
    hits = []
    for sheet, (age, dob, visit) in with_roles(visit_sheets(study), "age", "dob", "visit_date"):
        born, seen = dates(sheet, dob.letter), dates(sheet, visit.letter)
        for row in sheet.values.index:
            stated = number(sheet.values.at[row, age.letter])
            if pd.isna(stated) or pd.isna(born[row]) or pd.isna(seen[row]):
                continue
            actual = (seen[row] - born[row]).days / 365.25
            if abs(stated - actual) > 1.05:
                hits.append(hit(sheet, row, age, f"{stated:g}", f"Birth date gives {actual:.1f} years"))
    return hits


def dropouts(book) -> dict[str, int]:
    """First visit index at which each subject is marked as dropped out."""
    marked = {}
    for index, sheet in enumerate(book.visits):
        for sid in sheet.ids[dropout_rows(sheet)]:
            marked.setdefault(sid, index)
    return marked


@check("VIS-07", "Subject missing from a later visit with no drop-out record", "Major",
       "The reason for missing data is unknown, so the missing data method cannot be justified.",
       "Record the drop-out date and reason, or add the visit.")
def missing_visits(study):
    hits = []
    for book in study.books:
        marked = dropouts(book)
        for sheet in book.visits[1:]:
            present = set(sheet.ids)
            hits += [Hit(sheet.book, sheet.name, sid, "", "Subject row", "", "No row and no drop-out record")
                     for sid in dict.fromkeys(book.visits[0].ids) if sid not in present and sid not in marked]
    return hits


@check("XD-16", "Data recorded after the subject dropped out", "Critical",
       "Values exist for a visit that did not happen, so their source is in doubt.",
       "Ask the site for source documents for every value listed.")
def data_after_dropout(study):
    visit_pairs(study)
    hits = []
    for book in study.books:
        for sid, first in dropouts(book).items():
            for sheet in book.visits[first:]:
                visit = sheet.column("visit_date")
                for row in sheet.ids.index[sheet.ids == sid]:
                    attended = visit is not None and pd.notna(date(sheet.values.at[row, visit.letter]))
                    if sheet is book.visits[first] and (attended or visit is None):
                        continue
                    typed = [c for c in sheet.columns if c.role not in ("subject_id", "age") and is_numeric(sheet, c.letter)
                             and not sheet.formulas.at[row, c.letter] and pd.notna(number(sheet.values.at[row, c.letter]))]
                    if len(typed) >= 3:
                        hits.append(hit(sheet, row, typed[0], f"{len(typed)} values",
                                        "First 5 cells: " + ", ".join(f"{c.letter}{row}" for c in typed[:5])))
    return hits


@check("MIS-02", "Missing value at an attended visit", "Major",
       "Reduces the number of subjects in the analysis of that variable.",
       "Complete from the source, or record 'not done' with a reason.")
def missing_values(study):
    hits = []
    for sheet in visit_sheets(study):
        dropped = dropout_rows(sheet)
        filled = ~sheet.values.map(blank)
        attended = filled.index[(filled.mean(axis=1) >= 0.5) & ~dropped]
        for col in sheet.columns:
            if col.role == "arm" or filled.loc[attended, col.letter].mean() < 0.7:   # SUB-06 covers the arm
                continue
            hits += [hit(sheet, r, col, "", "Blank") for r in attended if not filled.at[r, col.letter]]
    return hits


@check("MIS-12", "Variable empty at one visit but collected at others", "Major",
       "Change from baseline cannot be calculated for this variable.",
       "Confirm against the protocol schedule whether it was due at this visit.")
def empty_columns(study):
    hits = []
    for book in study.books:
        filled_keys = {c.key for s in book.visits for c in s.columns if not s.values[c.letter].map(blank).all()}
        for sheet in book.visits:
            hits += [Hit(sheet.book, sheet.name, "All", c.letter, c.header, "", "Whole column is empty")
                     for c in sheet.columns if c.key in filled_keys and sheet.values[c.letter].map(blank).all()]
    return hits
