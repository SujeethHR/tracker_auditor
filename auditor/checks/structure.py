"""Formulas, text in number columns, spelling variants."""
import re
from collections import Counter

import pandas as pd
from openpyxl.utils import column_index_from_string

from ..registry import check
from ..values import blank, dropout_rows, is_numeric, number, numbers
from .common import all_sheets, hit, visit_sheets

REFERENCE = re.compile(r"(?<![A-Za-z!'])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(])")


def relative(formula: str, row: int, letter: str) -> str:
    """Rewrite A1 references as offsets, so copied-down formulas compare equal."""
    here = column_index_from_string(letter)

    def offset(m):
        col = m[2] if m[1] else f"C[{column_index_from_string(m[2]) - here}]"
        line = m[4] if m[3] else f"R[{int(m[4]) - row}]"
        return line + col
    return REFERENCE.sub(offset, formula.replace(" ", ""))


@check("STR-13", "Formula differs from the rest of its column", "Major",
       "Totals and derived values are calculated differently for some subjects.",
       "Correct the formula, then recalculate the column.")
def formula_pattern(study):
    hits = []
    for sheet in all_sheets(study):
        for col in sheet.columns:
            cells = sheet.formulas[col.letter].dropna()
            if len(cells) < 5:
                continue
            patterns = {row: relative(f, row, col.letter) for row, f in cells.items()}
            usual, count = Counter(patterns.values()).most_common(1)[0]
            if count / len(cells) < 0.6:
                continue
            hits += [hit(sheet, r, col, cells[r], "Formula does not follow the column pattern")
                     for r, p in patterns.items() if p != usual]
            typed = [r for r in sheet.values.index.difference(cells.index)
                     if pd.notna(number(sheet.values.at[r, col.letter]))]
            if len(cells) >= 0.6 * len(sheet.values):
                hits += [hit(sheet, r, col, sheet.values.at[r, col.letter], "Typed value in a formula column") for r in typed]
    return hits


@check("STR-15", "Formula returns an Excel error", "Major",
       "The value is lost when the data are imported.", "Fix the source cells or the formula.")
def formula_errors(study):
    return [hit(s, row, c, v, "Excel error value") for s in all_sheets(study) for c in s.columns
            for row, v in s.values[c.letter].items() if isinstance(v, str) and re.match(r"#(REF|DIV/0|VALUE|N/A|NAME|NUM|NULL)", v)]


@check("STR-16", "Formula gives 0 for a subject who dropped out", "Major",
       "A false zero enters the analysis as a real score.",
       "Leave the total blank when no items were answered.")
def false_zero(study):
    hits = []
    for sheet in visit_sheets(study):
        for row in sheet.values.index[dropout_rows(sheet)]:
            hits += [hit(sheet, row, c, 0, "Formula result with no source data") for c in sheet.columns
                     if sheet.formulas.at[row, c.letter] and number(sheet.values.at[row, c.letter]) == 0]
    return hits


@check("NUM-15", "Text in a number column", "Major",
       "Excel SUM and AVERAGE skip text, and statistical software reads it as missing.",
       "Convert numbers stored as text. Move comments to a remarks column.")
def text_numbers(study):
    hits = []
    for sheet in all_sheets(study):
        dropped = dropout_rows(sheet)
        for col in sheet.columns:
            if col.role == "subject_id" or not is_numeric(sheet, col.letter):
                continue
            for row, value in sheet.values[col.letter].items():
                if isinstance(value, str) and not blank(value) and not value.startswith("#") and not dropped[row]:
                    note = "Number stored as text" if pd.notna(number(value)) else "Text in a number column"
                    hits.append(hit(sheet, row, col, value, note))
    return hits


@check("CT-13", "Same category written in different ways", "Minor",
       "One group is split into several when tables are produced.",
       "Use one spelling, with no extra spaces.")
def category_variants(study):
    hits = []
    for sheet in all_sheets(study):
        for col in sheet.columns:
            texts = {r: v for r, v in sheet.values[col.letter].items() if isinstance(v, str) and v.strip()}
            if col.role == "subject_id" or len(set(texts.values())) > 15:
                continue
            groups = {}
            for value, count in Counter(texts.values()).items():
                groups.setdefault(" ".join(value.lower().split()), Counter())[value] = count
            usual = {k: c.most_common(1)[0][0] for k, c in groups.items()}
            for row, value in texts.items():
                standard = usual[" ".join(value.lower().split())]
                if value != standard:
                    hits.append(hit(sheet, row, col, repr(value), f"Usual form is {standard!r}"))
    return hits


@check("TYP-04", "Decimal in a whole-number item", "Major",
       "Questionnaire items and counts cannot hold fractions, so the score is invalid.",
       "Check the item against the source form.")
def decimals(study):
    hits = []
    for sheet in visit_sheets(study):
        for col in sheet.columns:
            if not is_numeric(sheet, col.letter) or sheet.formulas[col.letter].notna().any():
                continue
            nums = numbers(sheet, col.letter).dropna()
            fraction = nums[nums % 1 != 0]
            if nums.max() <= 10 and nums[nums % 1 == 0].nunique() <= 11 and 0 < len(fraction) <= 0.4 * len(nums) \
                    and not col.role and len(nums) >= 10:
                hits += [hit(sheet, r, col, v, "Item is otherwise whole numbers") for r, v in fraction.items()]
    return hits
