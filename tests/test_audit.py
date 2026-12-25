from pathlib import Path

import pytest

from auditor.engine import run_audit
from auditor.loader import load_book
from auditor.model import Study
from auditor.registry import CHECKS
from auditor.roles import match_role

SAMPLES = Path(__file__).parent.parent / "samples"
PLANTED = {
    "AE-01", "CT-13", "DT-01", "DT-07", "DUP-03", "FOR-01", "FOR-02", "FOR-03", "FOR-04", "FOR-06", "MIS-02",
    "NUM-02", "NUM-15", "NUM-16", "NUM-17", "STR-13", "STR-16", "SUB-01", "SUB-02", "SUB-06", "SUB-08", "SUB-12",
    "SUB-18", "TYP-04", "VIS-04", "VIS-07", "XD-16", "XD-17",
}


def load(name):
    book = load_book(name, (SAMPLES / name).read_bytes())
    for sheet, day in zip([s for s in book.sheets if s.kind == "visit"], (0, 30, 60)):
        sheet.day, sheet.window = day, 3 if day else 0
    return book


@pytest.fixture(scope="module")
def dirty():
    return run_audit(Study([load("dirty_tracker.xlsx")]))


def hits(audit, rule):
    return next(f.hits for f in audit.findings if f.rule_id == rule)


def test_clean_tracker_raises_nothing_blocking():
    audit = run_audit(Study([load("clean_tracker.xlsx")]))
    assert [(f.rule_id, f.hits[:3]) for f in audit.findings if f.severity in ("Critical", "Major")] == []


@pytest.mark.parametrize("rule", sorted(PLANTED))
def test_planted_error_is_found(dirty, rule):
    assert rule in {f.rule_id for f in dirty.findings}


def test_no_unplanted_blocking_rule_fires(dirty):
    assert {f.rule_id for f in dirty.findings if f.severity in ("Critical", "Major")} <= PLANTED


@pytest.mark.parametrize("rule,subject", [
    ("NUM-02", "CH005"), ("NUM-17", "CH024"), ("SUB-12", "CH008"), ("SUB-08", "CH010"), ("NUM-15", "CH012"), ("SUB-06", "CH017"),
    ("VIS-04", "CH011"), ("DT-01", "CH014"), ("SUB-18", "CH016"), ("MIS-02", "CH019"), ("XD-16", "CH029"),
    ("STR-13", "CH034"), ("DT-07", "CH020"), ("FOR-01", "CH046"), ("VIS-07", "CH026"), ("TYP-04", "CH015")])
def test_finding_names_the_right_subject(dirty, rule, subject):
    assert subject in {h.subject for h in hits(dirty, rule)}


def test_copies_between_sites_are_found():
    audit = run_audit(Study([load("dirty_tracker.xlsx"), load("second_site_tracker.xlsx")]))
    copied = {h.subject for h in hits(audit, "FOR-01") if h.book == "second_site_tracker.xlsx"}
    assert copied == {"SV001", "SV002", "SV003", "SV004", "SV005"}


def test_every_check_ends_in_exactly_one_list(dirty):
    assert len(dirty.findings) + len(dirty.passed) + len(dirty.not_run) == len(CHECKS)


def test_missing_schedule_stops_the_audit():
    book = load_book("x.xlsx", (SAMPLES / "clean_tracker.xlsx").read_bytes())
    with pytest.raises(ValueError, match="planned day"):
        run_audit(Study([book]))


def test_old_excel_format_is_refused():
    with pytest.raises(ValueError, match="only .xlsx"):
        load_book("old.xls", b"")


@pytest.mark.parametrize("header,role", [
    ("Lipid Profile | HDL (mg/dL)", "hdl"), ("Lipid Profile | LDL (mg/dL)", "ldl"), ("Lipid Profile | VLDL (mg/dL)", "vldl"),
    ("Lipid Profile | LDL/HDL Ratio", ""), ("Lipid Profile | Total Cholesterol (mg/dL)", "total_cholesterol"),
    ("CBC | MCH (pg)", "mch"), ("CBC | MCHC (g/dL)", "mchc"), ("Screening No.", "subject_id"), ("LFT | Indirect Bilirubin", "bili_indirect")])
def test_header_is_recognised(header, role):
    assert match_role(header) == role
