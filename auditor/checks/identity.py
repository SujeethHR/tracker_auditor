"""Subject identity across visits, sheets and sites."""
from collections import Counter

import pandas as pd

from ..model import NotRun
from ..registry import check
from ..values import blank, date
from .common import by_subject, hit, visit_sheets


@check("SUB-01", "Subject number appears twice in a sheet", "Critical",
       "The subject is counted twice and the visits cannot be joined.",
       "Confirm the correct subject number from the source.")
def duplicate_ids(study):
    return [hit(s, row, s.column("subject_id"), sid, "Repeated subject number")
            for s in visit_sheets(study) for row, sid in s.ids[s.ids.duplicated(keep=False)].items()]


@check("SUB-02", "Subject not present at baseline", "Critical",
       "The record has no baseline, arm or demographics.",
       "Correct the subject number or add the missing baseline record.")
def orphans(study):
    hits = []
    for book in study.books:
        known = set(book.visits[0].ids)
        for sheet in book.visits[1:] + book.ae_sheets:
            hits += [hit(sheet, r, sheet.column("subject_id"), i, "Not in the baseline sheet")
                     for r, i in sheet.ids.items() if i not in known]
    return hits


def comparable(role, value):
    if blank(value):
        return None
    if role == "dob":
        return None if pd.isna(date(value)) else date(value).strftime("%d %b %Y")
    text = " ".join(str(value).upper().split())
    return text[0] if role == "sex" else text


@check("SUB-18", "Sex, birth date, initials or arm changes between sheets", "Critical",
       "Records of two people may be joined, or a subject is analysed in the wrong arm.",
       "Verify identity and arm against the source and the randomisation list.")
def identity_changes(study):
    hits, compared = [], 0
    for book in study.books:
        base = book.visits[0]
        for role in ("sex", "dob", "initials", "arm"):
            first = base.column(role)
            if first is None:
                continue
            reference = by_subject(base, base.values[first.letter])
            for sheet in book.visits[1:] + book.ae_sheets:
                col = sheet.column(role)
                if col is None:
                    continue
                compared += 1
                for row, sid in sheet.ids.items():
                    if sid not in reference.index:
                        continue
                    old, new = comparable(role, reference[sid]), comparable(role, sheet.values.at[row, col.letter])
                    if old and new and old != new:
                        hits.append(hit(sheet, row, col, new, f"Baseline value is {old}"))
    if not compared:
        raise NotRun("No identity column is repeated across sheets")
    return hits


@check("SUB-06", "Treatment arm missing", "Critical",
       "The subject cannot be placed in any arm-based analysis.",
       "Complete from the randomisation list.")
def missing_arm(study):
    bases = [b.visits[0] for b in study.books if b.visits[0].column("arm")]
    if not bases:
        raise NotRun("No arm column in the baseline sheet")
    return [hit(s, r, s.column("arm"), "", "Arm is blank") for s in bases
            for r, v in s.values[s.column("arm").letter].items() if blank(v)]


@check("DUP-03", "Different subject numbers share initials and birth date", "Critical",
       "One person may be enrolled twice, which breaks independence.",
       "Confirm with the site that these are different people.")
def same_person(study):
    people, checked = {}, False
    for book in study.books:
        base = book.visits[0]
        ini, dob = base.column("initials"), base.column("dob")
        if not (ini and dob):
            continue
        checked = True
        for row, sid in base.ids.items():
            key = comparable("initials", base.values.at[row, ini.letter]), comparable("dob", base.values.at[row, dob.letter])
            if all(key):
                people.setdefault(key, []).append((base, row, sid))
    if not checked:
        raise NotRun("Needs initials and date of birth at baseline")
    hits = []
    for key, records in people.items():
        if len({(s.book, sid) for s, _, sid in records}) > 1:
            names = ", ".join(sid for _, _, sid in records)
            hits += [hit(s, r, s.column("initials"), " / ".join(key), f"Shared by {names}") for s, r, _ in records]
    return hits
