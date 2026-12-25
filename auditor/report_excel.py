"""Excel query log for the site and the data manager."""
import io

import pandas as pd

from .engine import Audit

FILL = {"Critical": "#F4B6B6", "Major": "#FAD7A0", "Minor": "#FFF2B3", "Info": "#E2EFDA"}


def findings_table(audit: Audit) -> pd.DataFrame:
    return pd.DataFrame([{"Rule": f.rule_id, "Severity": f.severity, "Finding": f.title, "Records": len(f.hits),
                          "Effect on the analysis": f.impact, "Action": f.action} for f in audit.findings],
                        columns=["Rule", "Severity", "Finding", "Records", "Effect on the analysis", "Action"])


def query_table(audit: Audit) -> pd.DataFrame:
    rows = [{"Rule": f.rule_id, "Severity": f.severity, "File": h.book, "Sheet": h.sheet, "Subject": h.subject,
             "Cell": h.cell, "Variable": h.column, "Value": h.value, "Issue": f.title, "Detail": h.note,
             "Status": "Open", "Site response": ""} for f in audit.findings for h in f.hits]
    table = pd.DataFrame(rows, columns=["Rule", "Severity", "File", "Sheet", "Subject", "Cell", "Variable", "Value",
                                        "Issue", "Detail", "Status", "Site response"])
    table.insert(0, "Query", [f"Q{i:04d}" for i in range(1, len(table) + 1)])
    return table


def checks_table(audit: Audit) -> pd.DataFrame:
    rows = [(f"{f.rule_id} {f.title}", f"Found {len(f.hits)}") for f in audit.findings]
    rows += [(name, "Passed") for name in audit.passed] + [(name, f"Not run: {why}") for name, why in audit.not_run]
    return pd.DataFrame(rows, columns=["Check", "Result"])


def build_excel(audit: Audit) -> bytes:
    buffer = io.BytesIO()
    options = {"strings_to_formulas": False, "strings_to_urls": False}
    with pd.ExcelWriter(buffer, engine="xlsxwriter", engine_kwargs={"options": options}) as writer:
        for title, table in (("Findings", findings_table(audit)), ("Query log", query_table(audit)), ("Checks", checks_table(audit))):
            table.to_excel(writer, sheet_name=title, index=False)
            style_sheet(writer.book, writer.sheets[title], table)
    return buffer.getvalue()


def style_sheet(book, ws, table: pd.DataFrame) -> None:
    head = book.add_format({"bold": True, "font_color": "white", "bg_color": "#1F3864", "valign": "top", "text_wrap": True})
    wrap = book.add_format({"text_wrap": True, "valign": "top"})
    for c, name in enumerate(table.columns):
        longest = max([len(name), *table[name].astype(str).str.len()]) if len(table) else len(name)
        ws.set_column(c, c, min(max(longest + 2, 9), 48), wrap)
        ws.write(0, c, name, head)
    ws.freeze_panes(1, 0)
    if not len(table):
        return
    ws.autofilter(0, 0, len(table), len(table.columns) - 1)
    if "Severity" in table:
        col = table.columns.get_loc("Severity")
        for level, colour in FILL.items():
            ws.conditional_format(1, col, len(table), col, {"type": "cell", "criteria": "==", "value": f'"{level}"',
                                                             "format": book.add_format({"bg_color": colour})})
