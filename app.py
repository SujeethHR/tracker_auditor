"""Tracker Auditor. Start with: streamlit run app.py"""
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from auditor import ai
from auditor.engine import run_audit
from auditor.loader import load_book
from auditor.model import Study
from auditor.report_excel import build_excel, findings_table, query_table
from auditor.report_word import build_word
from auditor.roles import ROLE_PATTERNS, assign_roles
from auditor.study_setup import suggest_schedule

load_dotenv()
state = st.session_state
KINDS = ["visit", "ae", "other"]


def read_uploads(files) -> None:
    signature = [(f.name, f.file_id) for f in files]
    if state.get("signature") == signature:
        return
    books = [load_book(f.name, f.getvalue()) for f in files]
    for book in books:
        suggest_schedule(book)
    state.clear()
    state.update(signature=signature, books=books, version=0, chat=[])
    state.columns_table = columns_table()


def sheets():
    return [s for b in state.books for s in b.sheets]


def all_columns():
    return [(s, c) for s in sheets() for c in s.columns]


# The editor keeps the user's edits only while its input table stays the same,
# so the table is stored and rebuilt only when the app itself changes a role.
def columns_table() -> pd.DataFrame:
    return pd.DataFrame([{"File": s.book, "Sheet": s.name, "Cell column": c.letter, "Header": c.header, "Role": c.role or None}
                         for s, c in all_columns()])


def refresh_columns() -> None:
    state.columns_table = columns_table()
    state.version += 1


def change_kind(sheet, kind: str) -> None:
    sheet.kind = kind
    for column, role in zip(sheet.columns, assign_roles(kind, [c.header for c in sheet.columns])):
        column.role = role
    refresh_columns()


def forget_results() -> None:
    state.pop("audit", None)
    state.chat = []


def edit_schedule() -> None:
    st.subheader("2. Confirm the visits")
    st.caption("Enter the planned day and the allowed window from the protocol. The first visit is day 0 with window 0.")
    for i, sheet in enumerate(sheets()):
        name, kind, day, window = st.columns([4, 2, 2, 2], vertical_alignment="bottom")
        name.markdown(f"**{sheet.name.strip()}**  \n{sheet.book}, {len(sheet.values)} rows")
        chosen = kind.selectbox("Type", KINDS, KINDS.index(sheet.kind), key=f"kind{i}", on_change=forget_results)
        if chosen != sheet.kind:
            change_kind(sheet, chosen)
        if chosen == "visit":
            sheet.day = day.number_input("Planned day", value=sheet.day, step=1.0, format="%g", key=f"day{i}", on_change=forget_results)
            sheet.window = window.number_input("Window (+/- days)", value=sheet.window, min_value=0.0, step=1.0, format="%g",
                                               key=f"window{i}", on_change=forget_results)


def edit_columns() -> None:
    st.subheader("3. Confirm the columns")
    columns = all_columns()
    known = sum(bool(c.role) for _, c in columns)
    st.caption(f"{known} of {len(columns)} columns have a known role. The others are still checked for copying, gaps and formulas.")
    if st.button("Suggest roles with AI"):
        apply_suggestions(columns)
    with st.expander("Review column roles"):
        edited = st.data_editor(state.columns_table, hide_index=True, width="stretch", disabled=["File", "Sheet", "Cell column", "Header"],
                                key=f"columns{state.version}", on_change=forget_results,
                                column_config={"Role": st.column_config.SelectboxColumn(options=list(ROLE_PATTERNS))})
    for (_, column), role in zip(columns, edited["Role"]):
        column.role = "" if pd.isna(role) else role


def apply_suggestions(columns) -> None:
    unknown = sorted({c.header for _, c in columns if not c.role})
    with st.spinner("Reading the headers"):
        roles = ai.suggest_roles(unknown)
    added = 0
    for sheet, column in columns:
        role = roles.get(column.header, "")
        if role and not column.role and sheet.column(role) is None:
            column.role = role
            added += 1
    forget_results()
    refresh_columns()
    state.notice = f"AI suggested {added} roles. Review them below before you run the audit."
    st.rerun()


def show_results() -> None:
    audit = state.audit
    st.subheader("4. Results")
    st.markdown(f"**{audit.verdict}**")
    for box, level in zip(st.columns(3), ("Critical", "Major", "Minor")):
        box.metric(level, audit.count(level))
    findings, queries, coverage = st.tabs(["Findings", "Query log", "Checks not run"])
    findings.dataframe(findings_table(audit), hide_index=True, width="stretch")
    queries.dataframe(query_table(audit), hide_index=True, width="stretch")
    coverage.dataframe(pd.DataFrame(audit.not_run, columns=["Check", "Reason"]), hide_index=True, width="stretch")
    left, right = st.columns(2)
    left.download_button("Download Word report", build_word(audit, state.study_name), f"{state.study_name}_Tracker_Audit_Report.docx")
    right.download_button("Download Excel query log", build_excel(audit), f"{state.study_name}_Query_Log.xlsx")


def show_chat() -> None:
    st.subheader("5. Ask about the audit")
    for message in state.chat:
        st.chat_message(message["role"]).write(message["content"])
    if question := st.chat_input("Example: which finding should I fix first, and why?"):
        st.chat_message("user").write(question)
        history = [*state.chat, {"role": "user", "content": question}]
        with st.spinner("Checking the audit"):
            answer = ai.ask(state.audit, history)
        state.chat = [*history, {"role": "assistant", "content": answer}]
        st.chat_message("assistant").write(answer)


def main() -> None:
    st.set_page_config(page_title="Tracker Auditor", layout="wide")
    st.title("Tracker Auditor")
    st.subheader("1. Upload the trackers")
    files = st.file_uploader("Add every site of one study together, so copies between sites are found.", type=["xlsx", "xlsm"], accept_multiple_files=True)
    if not files:
        return
    read_uploads(files)
    if notice := state.pop("notice", None):
        st.success(notice)
    edit_schedule()
    edit_columns()
    name = st.text_input("Study number", placeholder="CTSRS_0000")
    if st.button("Run audit", type="primary"):
        if not name.strip():
            raise ValueError("Enter the study number.")
        state.study_name = name.strip().replace("/", "_")
        state.audit = run_audit(Study(state.books))
        state.chat = []
    if "audit" in state:
        show_results()
        show_chat()


try:
    main()
except (ValueError, RuntimeError) as problem:
    st.error(str(problem))
