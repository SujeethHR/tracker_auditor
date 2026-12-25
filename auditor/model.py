"""Data structures shared by the loader, the checks and the reports."""
from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Column:
    letter: str
    header: str
    role: str = ""

    @property
    def key(self) -> str:
        """Name used to match the same variable across visits and sites."""
        return self.role or " ".join(self.header.lower().split())


@dataclass
class Sheet:
    book: str
    name: str
    kind: str                 # visit, ae or other
    columns: list[Column]
    values: pd.DataFrame      # index = Excel row, columns = Excel letter
    formulas: pd.DataFrame    # same shape, formula text or None
    day: float | None = None
    window: float | None = None

    def column(self, role: str) -> Column | None:
        return next((c for c in self.columns if c.role == role), None)

    @property
    def ids(self) -> pd.Series:
        return self.values[self.column("subject_id").letter].map(lambda v: str(v).strip())


@dataclass
class Book:
    name: str
    sha256: str
    sheets: list[Sheet]
    skipped: list[str] = field(default_factory=list)

    @property
    def visits(self) -> list[Sheet]:
        return sorted((s for s in self.sheets if s.kind == "visit"), key=lambda s: s.day)

    @property
    def ae_sheets(self) -> list[Sheet]:
        return [s for s in self.sheets if s.kind == "ae"]


@dataclass
class Study:
    books: list[Book]


@dataclass
class Hit:
    book: str
    sheet: str
    subject: str
    cell: str
    column: str
    value: str
    note: str


@dataclass
class Finding:
    rule_id: str
    title: str
    severity: str
    impact: str
    action: str
    hits: list[Hit]


class NotRun(Exception):
    """Raised by a check when the tracker lacks the columns it needs."""
