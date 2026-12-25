"""Word audit report."""
import datetime as dt
import io
from collections import Counter
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from .engine import Audit
from .registry import SEVERITIES

NAVY = "1F3864"
FILL = {"Critical": "F4B6B6", "Major": "FAD7A0", "Minor": "FFF2B3", "Info": "E2EFDA"}
EXAMPLES = 8
PAGE_WIDTH = 257       # mm between the margins, A4 landscape


def build_word(audit: Audit, study_name: str) -> bytes:
    if not study_name.strip():
        raise ValueError("Enter the study number before creating the report.")
    doc = new_document()
    doc.add_heading(f"{study_name}: Tracker Audit Report", 0)
    doc.add_paragraph(f"Audit date: {dt.date.today():%d %b %Y}")
    add_conclusion(doc, audit)
    add_overview(doc, audit)
    add_summary(doc, audit)
    add_details(doc, audit)
    add_checks(doc, audit)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def new_document() -> Document:
    doc = Document()
    page = doc.sections[0]
    page.orientation = WD_ORIENT.LANDSCAPE
    page.page_width, page.page_height = Mm(297), Mm(210)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Mm(20)
    for name, size in (("Normal", 11), ("Title", 22), ("Heading 1", 15), ("Heading 2", 12)):
        style = doc.styles[name]
        style.font.name, style.font.size = "Arial", Pt(size)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attribute in list(fonts.attrib):
            if "Theme" in attribute:
                del fonts.attrib[attribute]
        fonts.set(qn("w:eastAsia"), "Arial")
        if name != "Normal":
            style.font.color.rgb = RGBColor.from_string(NAVY)
    return doc


def shade(cell, colour: str) -> None:
    fill = OxmlElement("w:shd")
    fill.set(qn("w:val"), "clear")
    fill.set(qn("w:fill"), colour)
    cell._tc.get_or_add_tcPr().append(fill)


def add_table(doc, headers: list[str], rows: list[tuple], widths: list[int]) -> None:
    scale = PAGE_WIDTH / sum(widths)
    table = doc.add_table(rows=1, cols=len(headers), style="Table Grid")
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = Mm(width * scale)
    for values in [headers, *rows]:
        cells = table.rows[0].cells if values is headers else table.add_row().cells
        for cell, value, width in zip(cells, values, widths):
            cell.width = Mm(width * scale)
            run = cell.paragraphs[0].add_run(str(value))
            run.font.size = Pt(10)
            if values is headers:
                run.bold, run.font.color.rgb = True, RGBColor(255, 255, 255)
                shade(cell, NAVY)
            elif value in FILL:
                shade(cell, FILL[value])
    for row in table.rows:
        no_split = OxmlElement("w:cantSplit")
        row._tr.get_or_add_trPr().append(no_split)
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    doc.add_paragraph()


def add_conclusion(doc, audit: Audit) -> None:
    doc.add_heading("1. Conclusion", 1)
    doc.add_paragraph().add_run(audit.verdict + ".").bold = True
    counts = [(level, audit.count(level), sum(len(f.hits) for f in audit.findings if f.severity == level)) for level in SEVERITIES]
    add_table(doc, ["Severity", "Findings", "Records affected"], counts, [40, 40, 40])
    if audit.not_run:
        doc.add_paragraph(f"Checks that could not run: {len(audit.not_run)}. The tracker lacks the columns they need. See section 5.")


def add_overview(doc, audit: Audit) -> None:
    doc.add_heading("2. What was audited", 1)
    rows = []
    for book in audit.study.books:
        for s in book.sheets:
            plan = f"Day {s.day:g} +/- {s.window:g}" if s.kind == "visit" else ""
            rows.append((book.name, s.name.strip(), s.kind, len(s.values), len(s.columns), plan))
        rows += [(book.name, name, "not audited", "", "", "No subject number column") for name in book.skipped]
    add_table(doc, ["File", "Sheet", "Type", "Rows", "Columns", "Planned visit"], rows, [70, 40, 25, 18, 20, 45])
    for book in audit.study.books:
        doc.add_paragraph(f"SHA-256 of {book.name}: {book.sha256}")


def add_summary(doc, audit: Audit) -> None:
    doc.add_heading("3. Findings in order of priority", 1)
    if not audit.findings:
        doc.add_paragraph("No findings.")
        return
    rows = [(i, f.severity, f.rule_id, f.title, where(audit, f), len(f.hits), f.impact)
            for i, f in enumerate(audit.findings, 1)]
    add_table(doc, ["No.", "Severity", "Rule", "Finding", "Where", "Records", "Effect on the analysis"], rows, [10, 19, 18, 55, 48, 18, 80])


def place(audit: Audit, h) -> str:
    """Name the file as well when more than one tracker was audited."""
    sheet = h.sheet.strip()
    return f"{Path(h.book).stem}: {sheet}" if len(audit.study.books) > 1 else sheet


def where(audit: Audit, finding) -> str:
    places = Counter(place(audit, h) for h in finding.hits)
    return ", ".join(f"{sheet} ({n})" for sheet, n in places.most_common(4))


def add_details(doc, audit: Audit) -> None:
    doc.add_heading("4. Evidence and actions", 1)
    for i, f in enumerate(audit.findings, 1):
        doc.add_heading(f"{i}. {f.title} ({f.severity}, {f.rule_id})", 2)
        action = doc.add_paragraph()
        action.paragraph_format.keep_with_next = True
        action.add_run("Action: ").bold = True
        action.add_run(f.action)
        if len(f.hits) > EXAMPLES:
            doc.add_paragraph(f"First {EXAMPLES} of {len(f.hits)} records. The Excel query log lists all of them.")
        rows = [(place(audit, h), h.subject, h.cell, h.column.split(" | ")[-1], h.value, h.note) for h in f.hits[:EXAMPLES]]
        add_table(doc, ["Sheet", "Subject", "Cell", "Variable", "Value", "Detail"], rows, [45, 26, 20, 50, 40, 80])


def add_checks(doc, audit: Audit) -> None:
    doc.add_heading("5. Checks without findings", 1)
    rows = [(name, "Passed") for name in audit.passed] + [(name, f"Not run: {why}") for name, why in audit.not_run]
    add_table(doc, ["Check", "Result"], rows, [130, 120])
