"""Create dummy trackers. No real patient data. Run: python samples/make_samples.py"""
import datetime as dt
from pathlib import Path

import numpy as np
import xlsxwriter

HERE = Path(__file__).parent
N = 60
DAYS = [0, 30, 60]
FIELDS = [  # group, label, key
    ("Subject", "Screening No.", "id"), ("Subject", "Subject Initials", "ini"), ("Subject", "Gender", "sex"),
    ("Subject", "Date of Birth", "dob"), ("Subject", "Age (years)", "age"), ("Subject", "Arm", "arm"),
    ("Subject", "ICF Date", "icf"), ("Subject", "Date of Visit", "visit"),
    ("Vital signs", "Height (cm)", "height"), ("Vital signs", "Weight (kg)", "weight"), ("Vital signs", "BMI (kg/m2)", "bmi"),
    ("Vital signs", "Systolic BP (mmHg)", "sbp"), ("Vital signs", "Diastolic BP (mmHg)", "dbp"), ("Vital signs", "Pulse Rate (bpm)", "pulse"),
    ("Laboratory", "Haemoglobin (g/dL)", "hb"), ("Laboratory", "RBC (million/uL)", "rbc"), ("Laboratory", "Haematocrit (%)", "hct"),
    ("Laboratory", "MCV (fL)", "mcv"), ("Laboratory", "Triglycerides (mg/dL)", "tg"), ("Laboratory", "HDL (mg/dL)", "hdl"),
    ("Laboratory", "LDL (mg/dL)", "ldl"), ("Laboratory", "VLDL (mg/dL)", "vldl"), ("Laboratory", "Total Cholesterol (mg/dL)", "tc"),
    ("Laboratory", "ALT (U/L)", "alt"), ("Laboratory", "Creatinine (mg/dL)", "creat"),
    *[("Quality of life", f"Q{i}", f"q{i}") for i in range(1, 7)], ("Quality of life", "Total score", "total"),
]
KEYS = [k for _, _, k in FIELDS]
COL = {k: i for i, k in enumerate(KEYS)}
FIRST_ROW = 5       # Excel row of the first subject


def build(seed: int, prefix: str) -> list[list[dict]]:
    """Return visits[subject] dictionaries of internally consistent data."""
    rng = np.random.default_rng(seed)
    people = []
    for i in range(N):
        start = dt.date(2025, 1, 6) + dt.timedelta(days=int(i // 3))
        age = int(rng.integers(20, 60))
        people.append({
            "id": f"{prefix}{i + 1:03d}", "ini": "".join(rng.choice(list("ABCDEGHKLMNPRSTV"), 3)),
            "sex": str(rng.choice(["Male", "Female"])), "dob": start - dt.timedelta(days=int(age * 365.25 + 100)),
            "age": age, "arm": "Arm A" if i % 2 else "Arm B", "icf": start, "start": start,
            "height": round(float(rng.normal(165, 8)), 1), "weight": rng.normal(68, 9), "sbp": rng.normal(122, 9),
            "dbp": rng.normal(78, 6), "pulse": rng.normal(76, 7), "hb": rng.normal(13.6, 1.1), "mcv": rng.normal(88, 4),
            "tg": rng.normal(140, 28), "hdl": rng.normal(47, 7), "ldl": rng.normal(112, 20), "alt": rng.normal(27, 6),
            "creat": rng.normal(0.85, 0.12), "q": rng.integers(1, 6, 6)})
    visits = []
    for v, day in enumerate(DAYS):
        rows = []
        for p in people:
            r = {k: p[k] for k in ("id", "ini", "sex", "dob", "age", "arm", "icf", "height")}
            r["visit"] = p["start"] + dt.timedelta(days=day + (int(rng.integers(-2, 3)) if v else 0))
            r["weight"] = round(p["weight"] + rng.normal(0, 1), 1)
            r["bmi"] = round(r["weight"] / (p["height"] / 100) ** 2, 1)
            for k, sd in (("sbp", 4), ("dbp", 3), ("pulse", 3), ("tg", 10), ("hdl", 2), ("ldl", 7)):
                r[k] = round(p[k] + rng.normal(0, sd))
            r["alt"], r["creat"] = round(p["alt"] + rng.normal(0, 2), 1), round(p["creat"] + rng.normal(0, .04), 2)
            r["hb"] = round(p["hb"] + rng.normal(0, .3), 1)
            r["rbc"] = round(r["hb"] / 2.95 + rng.normal(0, .05), 2)
            r["mcv"] = round(p["mcv"] + rng.normal(0, 1), 1)
            r["hct"] = round(r["mcv"] * r["rbc"] / 10, 1)
            r["vldl"] = round(r["tg"] / 5, 1)
            r["tc"] = round(r["hdl"] + r["ldl"] + r["vldl"], 1)
            for i in range(6):
                r[f"q{i + 1}"] = int(np.clip(p["q"][i] + rng.integers(-1, 2), 1, 5))
            rows.append(r)
        visits.append(rows)
    return visits


def plant_errors(visits) -> None:
    v1, v2, v3 = visits
    v1[4]["weight"] = 680                                       # NUM-02, NUM-17
    v1[7]["visit"] = v1[7]["icf"] - dt.timedelta(days=3)        # SUB-12
    v1[9]["age"] = v1[9]["age"] + 6                             # SUB-08
    v1[11]["hb"] = "13.2 "                                      # NUM-15
    v1[12]["arm"] = "Arm A "                                    # CT-13
    v1[14]["q3"] = 2.5                                          # TYP-04
    v1[16]["arm"] = None                                        # SUB-06
    v1[21]["ini"], v1[21]["dob"] = v1[20]["ini"], v1[20]["dob"]  # DUP-03
    v1[21]["age"] = v1[20]["age"]
    v2[10]["visit"] = v2[10]["visit"] + dt.timedelta(days=15)   # VIS-04
    v2[13]["visit"] = v2[13]["visit"].strftime("%d/%m/%Y")      # DT-01
    v2[15]["sex"] = "Male" if v2[15]["sex"] == "Female" else "Female"   # SUB-18
    v2[18]["creat"] = None                                      # MIS-02
    v2[23]["tc"] = v2[23]["tc"] + 60                            # NUM-17
    v2[25]["id"] = v2[24]["id"]                                 # SUB-01, VIS-07
    v2[30]["alt"] = 240                                         # NUM-16
    for i, row in enumerate(v2[35:43]):                         # FOR-06
        row["q5"] = i + 1
    for before, after in zip(v2, v3):
        after["sbp"] = before["sbp"]                            # FOR-02
        for i in range(1, 5):                                   # FOR-03
            after[f"q{i}"] = before[f"q{i}"]
    shifted = [r["ldl"] for r in v3]                            # FOR-04
    for i in range(3, N):
        v3[i]["ldl"] = shifted[i - 3]
    v3[28]["visit"] = "Dropped out"                             # XD-16, STR-16
    for i in range(1, 7):
        v3[28][f"q{i}"] = None
    v3[40]["id"] = "CH999"                                      # SUB-02
    v3[33]["total_formula"] = "=SUM(Z{r}:AC{r})"                # STR-13
    for k in ("pulse", "hb", "rbc", "hct", "mcv", "tg", "hdl", "ldl", "vldl", "tc", "alt", "creat"):   # FOR-01
        v3[45][k] = v3[44][k]


def write(path: Path, visits, events) -> None:
    book = xlsxwriter.Workbook(str(path))
    bold, date = book.add_format({"bold": True, "align": "center"}), book.add_format({"num_format": "dd-mmm-yyyy"})
    for title, rows in zip(["Visit 1", "Visit 2 ", "Visit 3"], visits):
        ws = book.add_worksheet(title)
        ws.merge_range(0, 0, 0, len(KEYS) - 1, "DUMMY STUDY TRACKER", bold)
        groups = [g for g, _, _ in FIELDS]
        for group in dict.fromkeys(groups):
            ws.merge_range(1, groups.index(group), 1, len(groups) - 1 - groups[::-1].index(group), group, bold)
        for c, (_, label, _) in enumerate(FIELDS):
            ws.merge_range(2, c, 3, c, label, bold)
        for i, row in enumerate(rows):
            r = FIRST_ROW - 1 + i
            for key in KEYS[:-1]:
                value = row[key]
                if isinstance(value, dt.date):
                    ws.write_datetime(r, COL[key], dt.datetime.combine(value, dt.time()), date)
                elif value is not None:
                    ws.write(r, COL[key], value)
            formula = row.get("total_formula", "=SUM(Z{r}:AE{r})").format(r=r + 1)
            ws.write_formula(r, COL["total"], formula, None, sum(row[f"q{q}"] or 0 for q in range(1, 7)))
    ws = book.add_worksheet("AE Sheet")
    labels = ["Screening No.", "AE Term", "Onset Date", "End Date", "Severity", "Causality", "Outcome"]
    ws.write_row(0, 0, labels, bold)
    for r, event in enumerate(events, 1):
        for c, value in enumerate(event):
            if isinstance(value, dt.date):
                ws.write_datetime(r, c, dt.datetime.combine(value, dt.time()), date)
            elif value is not None:
                ws.write(r, c, value)
    book.add_worksheet("Notes").write(0, 0, "Free text sheet")
    book.close()


def make() -> None:
    d = dt.date
    good = [["CH003", "Headache", d(2025, 1, 20), d(2025, 1, 21), "Mild", "Unlikely", "Recovered"],
            ["CH017", "Nausea", d(2025, 2, 3), d(2025, 2, 4), "Mild", "Possible", "Recovered"]]
    bad = good + [["CH020", "Fever", d(2025, 2, 10), d(2025, 2, 1), "Moderate", "Unlikely", "Recovered"],    # DT-07
                  ["CH022", "Rash", d(2024, 12, 1), d(2025, 2, 1), None, "Possible", "Recovered"]]           # AE-01, XD-17
    clean = build(1, "CH")
    write(HERE / "clean_tracker.xlsx", clean, good)
    dirty = build(2, "CH")
    plant_errors(dirty)
    write(HERE / "dirty_tracker.xlsx", dirty, bad)
    second = build(3, "SV")
    for i in range(5):          # five subjects copied from the first site
        for k in ("weight", "sbp", "dbp", "pulse", "hb", "rbc", "hct", "mcv", "tg", "hdl", "ldl", "vldl", "tc", "alt", "creat"):
            second[0][i][k] = dirty[0][30 + i][k]
    write(HERE / "second_site_tracker.xlsx", second, [])


if __name__ == "__main__":
    make()
