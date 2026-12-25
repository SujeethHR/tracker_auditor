"""Turn raw cells into numbers and dates."""
import datetime as dt
import re

import pandas as pd

DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
                "%d-%b-%Y", "%d %b %Y", "%d-%b-%y", "%d %B %Y", "%Y-%m-%d"]
DROPOUT = re.compile(r"^(?!no\b|not\b|nil\b).*(drop\s*-?\s*(ped\s*)?out|withdr[ae]w|lost to follow|ltfu|discontinued)", re.I)


def blank(value) -> bool:
    return value is None or value is pd.NaT or (isinstance(value, float) and pd.isna(value)) \
        or (isinstance(value, str) and not value.strip())


def number(value) -> float:
    if isinstance(value, bool) or blank(value) or isinstance(value, (dt.date, dt.time)):
        return float("nan")
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except ValueError:
        return float("nan")


def date(value) -> pd.Timestamp:
    """Text dates are read day first."""
    if isinstance(value, dt.date):
        return pd.Timestamp(value).normalize()
    if isinstance(value, str):
        for fmt in DATE_FORMATS:
            try:
                return pd.Timestamp(dt.datetime.strptime(value.strip(), fmt))
            except ValueError:
                continue
    return pd.NaT


def numbers(sheet, letter: str) -> pd.Series:
    return sheet.values[letter].map(number).astype(float)


def dates(sheet, letter: str) -> pd.Series:
    return pd.to_datetime(sheet.values[letter].map(date))


def is_numeric(sheet, letter: str) -> bool:
    """At least 70% of the filled cells hold a number."""
    filled = ~sheet.values[letter].map(blank)
    return filled.sum() >= 5 and numbers(sheet, letter)[filled].notna().mean() >= 0.7


def is_continuous(sheet, letter: str) -> bool:
    return is_numeric(sheet, letter) and numbers(sheet, letter).nunique() >= 10


def dropout_rows(sheet) -> pd.Series:
    return sheet.values.apply(lambda row: any(isinstance(v, str) and bool(DROPOUT.search(v)) for v in row), axis=1)
