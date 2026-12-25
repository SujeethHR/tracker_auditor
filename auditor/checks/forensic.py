"""Signs that values were copied, shifted or filled instead of measured."""
import numpy as np
import pandas as pd

from ..model import Hit, NotRun
from ..registry import check
from ..values import dropout_rows, is_continuous, is_numeric, numbers
from .common import by_subject, hit, shared_columns, visit_pairs, visit_sheets

STABLE = {"subject_id", "age", "height", "dob", "consent_date"}


def measured(sheet):
    """Typed columns with enough spread that a match is unlikely by chance."""
    return [c for c in sheet.columns if c.role not in STABLE and is_continuous(sheet, c.letter)
            and sheet.formulas[c.letter].isna().all()]


def aligned(a, b, left, right):
    """Values of two matching columns for the subjects present in both sheets."""
    pair = pd.concat([by_subject(a, numbers(a, left.letter)), by_subject(b, numbers(b, right.letter))],
                     axis=1, keys=["a", "b"], join="inner", sort=False)
    return pair


@check("FOR-01", "Different subjects share the same results", "Critical",
       "Results may have been copied from one person to another. The analysis would rest on data that were never measured.",
       "Stop the analysis of this site. Request the original laboratory reports for every pair listed.")
def copied_subjects(study):
    records, order = [], []
    for sheet in visit_sheets(study):
        cols = measured(sheet)
        for c in cols:
            if c.key not in order:
                order.append(c.key)
        table = pd.DataFrame({c.key: numbers(sheet, c.letter) for c in cols}, index=sheet.values.index)
        records += [(sheet, row, table.loc[row]) for row in table.index]
    if len(order) < 6:
        raise NotRun("Needs at least 6 measured numeric columns")
    matrix = np.array([r[2].reindex(order).to_numpy(float) for r in records])
    hits = []
    for i in range(len(records) - 1):
        same = matrix[i + 1:] == matrix[i]
        both = ~np.isnan(matrix[i + 1:]) & ~np.isnan(matrix[i])
        share = same.sum(1) / np.maximum(both.sum(1), 1)
        flagged = ((both.sum(1) >= 8) & (share >= 0.6)) | (longest_run(same) >= 6)
        for j in np.flatnonzero(flagged) + i + 1:
            (sa, ra, _), (sb, rb, _) = records[i], records[j]
            if sa.book == sb.book and sa.ids[ra] == sb.ids[rb]:
                continue
            equal = int((matrix[i] == matrix[j]).sum())
            total = int((~np.isnan(matrix[i]) & ~np.isnan(matrix[j])).sum())
            hits.append(Hit(sb.book, sb.name, sb.ids[rb], f"Row {rb}", "Measured values", f"{equal} of {total} identical",
                            f"Same as {sa.ids[ra]} in {sa.book}, {sa.name}, row {ra}"))
    return hits


def longest_run(same: np.ndarray) -> np.ndarray:
    best = run = np.zeros(len(same), int)
    for column in same.T:
        run = np.where(column, run + 1, 0)
        best = np.maximum(best, run)
    return best


@check("FOR-02", "Values carried forward from the previous visit", "Critical",
       "The variable shows no change because it was copied, so the treatment effect cannot be estimated.",
       "Verify a sample of subjects against the source before using the variable.")
def carried_forward(study):
    hits = []
    for a, b in visit_pairs(study):
        for left, right in shared_columns(a, b):
            if left.role in STABLE or not (is_continuous(a, left.letter) and is_continuous(b, right.letter)):
                continue
            pair = aligned(a, b, left, right).dropna()
            share = (pair.a == pair.b).mean() if len(pair) >= 10 else 0
            if share >= 0.6:
                hits.append(Hit(b.book, b.name, f"{int((pair.a == pair.b).sum())} of {len(pair)}", right.letter,
                                right.header, f"{share:.0%} identical", f"Compared with {a.name}"))
    return hits


@check("FOR-03", "Questionnaire answers identical to the previous visit", "Critical",
       "The questionnaire endpoint shows no change because answers were copied.",
       "Verify the completed questionnaires for a sample of subjects.")
def carried_items(study):
    hits, compared = [], 0
    for a, b in visit_pairs(study):
        items = []
        for left, right in shared_columns(a, b):
            if left.role or not (is_numeric(a, left.letter) and is_numeric(b, right.letter)):
                continue
            pair = aligned(a, b, left, right).dropna()
            if len(pair) >= 10 and 3 <= pair.a.nunique() < 10:
                items.append((right, (pair.a == pair.b).mean()))
        if len(items) < 3:
            continue
        compared += 1
        copied = [(c, share) for c, share in items if share >= 0.95]
        if len(copied) >= 3:
            hits += [Hit(b.book, b.name, "All", c.letter, c.header, f"{share:.0%} identical", f"Compared with {a.name}")
                     for c, share in copied]
    if not compared:
        raise NotRun("Needs at least 3 questionnaire items repeated across visits")
    return hits


@check("FOR-04", "Column shifted onto the wrong subjects", "Critical",
       "Each subject carries another person's result from the point of the shift.",
       "Re-align the column with the source reports and re-check every row.")
def shifted_rows(study):
    hits = []
    for a, b in visit_pairs(study):
        for left, right in shared_columns(a, b):
            if left.role in STABLE or not (is_continuous(a, left.letter) and is_continuous(b, right.letter)):
                continue
            pair = aligned(a, b, left, right)
            if pair.dropna().shape[0] < 20:
                continue
            fit = {k: pair.a.corr(pair.b.shift(-k), method="spearman") for k in range(-5, 6)}
            best = max(fit, key=lambda k: -1 if pd.isna(fit[k]) else fit[k])
            if best and fit[best] >= 0.6 and fit[best] - fit[0] >= 0.35:
                hits.append(Hit(b.book, b.name, "Many", right.letter, right.header, f"shift of {best:+d} rows",
                                f"Correlation with {a.name} is {fit[0]:.2f} in place and {fit[best]:.2f} when shifted"))
    return hits


@check("FOR-05", "Results unrelated to the same subject's previous visit", "Major",
       "Stable measurements should track within a person. If most do not, the values may not be real or may be misaligned.",
       "Verify 10% of subjects against the source before the analysis.")
def no_tracking(study):
    hits, compared = [], 0
    for a, b in visit_pairs(study):
        fits = []
        for left, right in shared_columns(a, b):
            if left.role in STABLE or left not in measured(a) or right not in measured(b):
                continue
            pair = aligned(a, b, left, right).dropna()
            if len(pair) >= 20:
                fits.append((right, pair.a.corr(pair.b, method="spearman")))
        if len(fits) < 5:
            continue
        compared += 1
        weak = [(c, r) for c, r in fits if r < 0.2]
        if len(weak) >= 0.5 * len(fits):
            hits += [Hit(b.book, b.name, "All", c.letter, c.header, f"r = {r:.2f}", f"Compared with {a.name}") for c, r in weak]
    if not compared:
        raise NotRun("Needs 5 measured columns and 20 subjects at two visits")
    return hits


@check("FOR-06", "Drag-fill pattern: values rise by 1 in each row", "Critical",
       "Excel filled a series, so the values are not real answers.",
       "Re-enter the listed rows from the source.")
def drag_fill(study):
    hits = []
    for sheet in visit_sheets(study):
        for col in sheet.columns:
            if col.role in ("subject_id",) or not is_numeric(sheet, col.letter) or sheet.formulas[col.letter].notna().any():
                continue
            nums = numbers(sheet, col.letter)
            if (nums.diff() == 1).mean() > 0.9:     # a serial number column
                continue
            groups = (nums.diff() != 1).cumsum()
            for _, run in nums.groupby(groups):
                if len(run) >= 6:
                    hits.append(hit(sheet, run.index[0], col, f"{run.iloc[0]:g} to {run.iloc[-1]:g}",
                                    f"Rows {run.index[0]} to {run.index[-1]}"))
    return hits


@check("FOR-07", "Same value for every subject", "Minor",
       "The variable carries no information and may be a default entry.",
       "Confirm that it was really measured.")
def constant_columns(study):
    hits = []
    for sheet in visit_sheets(study):
        present = ~dropout_rows(sheet)
        for col in sheet.columns:
            nums = numbers(sheet, col.letter)[present].dropna()
            if len(nums) >= 20 and nums.nunique() == 1 and is_numeric(sheet, col.letter):
                hits.append(Hit(sheet.book, sheet.name, "All", col.letter, col.header, f"{nums.iloc[0]:g}", f"{len(nums)} subjects"))
    return hits
