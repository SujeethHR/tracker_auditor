"""Run every registered check and collect the outcome."""
from dataclasses import dataclass

from . import checks  # noqa: F401  (registers the checks)
from .model import Finding, NotRun, Study
from .registry import CHECKS, SEVERITIES


@dataclass
class Audit:
    study: Study
    findings: list[Finding]
    passed: list[str]
    not_run: list[tuple[str, str]]

    def count(self, severity: str) -> int:
        return sum(f.severity == severity for f in self.findings)

    @property
    def verdict(self) -> str:
        if self.count("Critical"):
            return "Not ready for analysis"
        if self.count("Major"):
            return "Analysis can start only after the major findings are resolved"
        return "No blocking issue found by the checks that ran"


def validate(study: Study) -> None:
    for book in study.books:
        for sheet in book.sheets:
            if sheet.column("subject_id") is None:
                raise ValueError(f"{book.name}, sheet '{sheet.name}': no column is mapped to subject_id.")
            if sheet.kind == "visit" and (sheet.day is None or sheet.window is None):
                raise ValueError(f"{book.name}, sheet '{sheet.name}': enter the planned day and window.")
        if not book.visits:
            raise ValueError(f"{book.name}: mark at least one sheet as a visit.")
        days = [s.day for s in book.visits]
        if len(set(days)) != len(days):
            raise ValueError(f"{book.name}: two visit sheets have the same planned day.")


def run_audit(study: Study) -> Audit:
    validate(study)
    audit = Audit(study, [], [], [])
    for c in CHECKS:
        try:
            hits = c.run(study)
        except NotRun as reason:
            audit.not_run.append((f"{c.rule_id} {c.title}", str(reason)))
            continue
        if hits:
            audit.findings.append(Finding(c.rule_id, c.title, c.severity, c.impact, c.action, hits))
        else:
            audit.passed.append(f"{c.rule_id} {c.title}")
    audit.findings.sort(key=lambda f: (SEVERITIES.index(f.severity), -len(f.hits)))
    return audit
