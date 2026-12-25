"""Plausibility and arithmetic of numeric results."""
import pandas as pd

from ..registry import check
from ..model import NotRun
from ..values import is_continuous, numbers
from .common import hit, visit_sheets

# Limits outside which a value cannot be real in a living outpatient of any age.
LIMITS = {
    "age": (0, 110), "height": (40, 220), "weight": (2, 250), "bmi": (8, 70),
    "sbp": (60, 250), "dbp": (30, 150), "pulse": (35, 220), "resp": (8, 70), "spo2": (70, 100),
    "hb": (3, 24), "hct": (10, 75), "mcv": (45, 140), "mch": (12, 50), "mchc": (20, 45),
    "total_cholesterol": (50, 600), "triglycerides": (15, 2500), "hdl": (5, 150), "ldl": (5, 450),
    "bili_total": (0.05, 30), "total_protein": (3, 12), "albumin": (1, 7),
}

# name: (target role, source roles, formula, absolute tolerance, relative tolerance)
DERIVED = [
    ("BMI", "bmi", ("weight", "height"), lambda w, h: w / (h / 100) ** 2, 0.5, 0.02),
    ("MCV", "mcv", ("hct", "rbc"), lambda h, r: h / r * 10, 1, 0.05),
    ("MCH", "mch", ("hb", "rbc"), lambda h, r: h / r * 10, 0.5, 0.05),
    ("MCHC", "mchc", ("hb", "hct"), lambda b, c: b / c * 100, 0.5, 0.05),
    ("Total cholesterol", "total_cholesterol", ("hdl", "ldl", "vldl"), lambda a, b, c: a + b + c, 3, 0.05),
    ("VLDL", "vldl", ("triglycerides",), lambda t: t / 5, 2, 0.1),
    ("Indirect bilirubin", "bili_indirect", ("bili_total", "bili_direct"), lambda t, d: t - d, 0.1, 0.1),
    ("Globulin", "globulin", ("total_protein", "albumin"), lambda p, a: p - a, 0.2, 0.05),
]
DIFFERENTIAL = ("neutrophils", "lymphocytes", "monocytes", "eosinophils", "basophils")


@check("NUM-02", "Value is not physiologically possible", "Critical",
       "One impossible value can change a mean, an SD and a p-value.",
       "Correct from the source report. Check the unit as well.")
def impossible_values(study):
    if not any(c.role in LIMITS for s in visit_sheets(study) for c in s.columns):
        raise NotRun("No column with known physiological limits")
    hits = []
    for sheet in visit_sheets(study):
        for col in (c for c in sheet.columns if c.role in LIMITS):
            low, high = LIMITS[col.role]
            hits += [hit(sheet, r, col, f"{v:g}", f"Accepted range is {low:g} to {high:g}")
                     for r, v in numbers(sheet, col.letter).items() if pd.notna(v) and not low <= v <= high]
    return hits


@check("NUM-17", "Derived value does not match its components", "Major",
       "At least one of the values is wrong, and it is not clear which.",
       "Compare every component with the laboratory report.")
def derived_values(study):
    hits, compared = [], 0
    for sheet in visit_sheets(study):
        for name, target, sources, formula, absolute, relative in DERIVED:
            cols = [sheet.column(r) for r in (target, *sources)]
            if not all(cols):
                continue
            compared += 1
            stated, *parts = [numbers(sheet, c.letter) for c in cols]
            expected = formula(*parts)
            wrong = (stated - expected).abs() > (expected.abs() * relative).clip(lower=absolute)
            hits += [hit(sheet, r, cols[0], f"{stated[r]:g}", f"{name} from components is {expected[r]:.2f}")
                     for r in stated.index[wrong]]
    if not compared:
        raise NotRun("No derived value with all of its components")
    return hits


@check("NUM-18", "White cell differential does not add up to 100%", "Major",
       "At least one cell type is wrong.", "Compare with the laboratory report.")
def differential(study):
    hits, compared = [], 0
    for sheet in visit_sheets(study):
        cols = [sheet.column(r) for r in DIFFERENTIAL]
        if not all(cols):
            continue
        parts = [numbers(sheet, c.letter) for c in cols]
        if parts[0].median() <= 15:      # absolute counts, not percentages
            continue
        compared += 1
        total = sum(parts)
        hits += [hit(sheet, r, cols[0], f"{t:g}", "Sum of the five cell types") for r, t in total.items() if abs(t - 100) > 2]
    if not compared:
        raise NotRun("The five cell types were not all found as percentages")
    return hits


@check("NUM-16", "Extreme value compared with the other subjects", "Minor",
       "May be a true result or a misplaced decimal point.",
       "Confirm against the source before analysis.")
def outliers(study):
    hits = []
    for sheet in visit_sheets(study):
        for col in sheet.columns:
            if not is_continuous(sheet, col.letter):
                continue
            nums = numbers(sheet, col.letter)
            spread = (nums - nums.median()).abs().median() * 1.4826
            if spread == 0:
                continue
            score = (nums - nums.median()).abs() / spread
            hits += [hit(sheet, r, col, f"{nums[r]:g}", f"Median is {nums.median():g}, robust z = {score[r]:.1f}")
                     for r in nums.index[score > 6]]
    return hits
