"""Adverse event log."""
import pandas as pd

from ..model import NotRun
from ..registry import check
from ..values import blank, dates
from .common import by_subject, hit, with_roles


def ae_sheets(study):
    sheets = [s for b in study.books for s in b.ae_sheets if len(s.values)]
    if not sheets:
        raise NotRun("No adverse event records found")
    return sheets


@check("DT-07", "Adverse event ends before it starts", "Critical",
       "The duration is negative and the safety listing is wrong.", "Correct the dates from the source.")
def end_before_start(study):
    hits = []
    for sheet, (start, end) in with_roles(ae_sheets(study), "ae_start", "ae_end"):
        begins, ends = dates(sheet, start.letter), dates(sheet, end.letter)
        hits += [hit(sheet, r, end, f"{ends[r]:%d %b %Y}", f"Starts {begins[r]:%d %b %Y}") for r in begins.index[ends < begins]]
    return hits


@check("AE-01", "Adverse event record is incomplete", "Major",
       "Safety tables by severity and causality cannot be produced.",
       "The investigator must complete the missing assessment.")
def incomplete_ae(study):
    return [hit(s, r, c, "", "Blank") for s in ae_sheets(study) for c in s.columns
            if c.role in ("ae_term", "ae_start", "ae_severity", "ae_causality", "ae_outcome")
            for r, v in s.values[c.letter].items() if blank(v)]


@check("XD-17", "Adverse event starts before the first visit", "Major",
       "The event is not treatment-emergent and may be medical history.",
       "Confirm the start date, or move the event to medical history.")
def ae_before_baseline(study):
    hits, compared = [], 0
    for book in study.books:
        base = book.visits[0]
        for sheet in book.ae_sheets:
            if not (base.column("visit_date") and sheet.column("ae_start")):
                continue
            compared += 1
            first = by_subject(base, dates(base, base.column("visit_date").letter))
            for row, begin in dates(sheet, sheet.column("ae_start").letter).items():
                day0 = first.get(sheet.ids[row], pd.NaT)
                if begin < day0:
                    hits.append(hit(sheet, row, sheet.column("ae_start"), f"{begin:%d %b %Y}", f"First visit is {day0:%d %b %Y}"))
    if not compared:
        raise NotRun("Needs an AE start date and a baseline visit date")
    return hits
