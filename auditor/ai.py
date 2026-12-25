"""LLM layer. It suggests and explains. It never decides whether a value is wrong.

The model sees column headers, counts and group statistics. It is never given
subject numbers, cell values or dates.
"""
import json
import os

os.environ["LANGSMITH_TRACING"] = "false"     # nothing leaves this computer through tracing
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from langchain.agents import create_agent  # noqa: E402
from langchain.tools import tool  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from .engine import Audit  # noqa: E402
from .roles import ROLE_PATTERNS  # noqa: E402
from .values import blank, is_numeric, numbers  # noqa: E402

AUDITOR_PROMPT = """You are a clinical data auditor who helps a biostatistician.
Use the tools for every fact. Never invent a count, a rule or a subject number.
Explain what a finding does to the statistical analysis and what to do first.
You cannot see subject-level data. For subject numbers, point to the query log.
Write in plain, short English."""


class Mapping(BaseModel):
    header: str
    role: str


class Mappings(BaseModel):
    items: list[Mapping]


def model() -> ChatOpenAI:
    missing = [k for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY") if not os.environ.get(k)]
    if missing:
        raise RuntimeError("Missing settings: " + ", ".join(missing) + ". See the README.")
    return ChatOpenAI(base_url=os.environ["LLM_BASE_URL"], model=os.environ["LLM_MODEL"],
                      api_key=os.environ["LLM_API_KEY"], temperature=0)


def suggest_roles(headers: list[str]) -> dict[str, str]:
    """Suggest a role for headers the patterns did not recognise."""
    prompt = ("Match clinical tracker column headers to variable roles. Return only headers with a certain match, "
              f"copied exactly.\nRoles: {', '.join(ROLE_PATTERNS)}\nHeaders: {json.dumps(headers)}")
    reply = model().with_structured_output(Mappings, method="json_schema").invoke(prompt)
    return {m.header: m.role for m in reply.items if m.header in headers and m.role in ROLE_PATTERNS}


def audit_tools(audit: Audit) -> list:
    sheets = {f"{s.book} / {s.name.strip()}": s for b in audit.study.books for s in b.sheets}

    @tool
    def list_findings() -> str:
        """List every finding with its rule ID, severity and number of records, plus the verdict."""
        lines = [f"{f.rule_id} | {f.severity} | {f.title} | {len(f.hits)} records" for f in audit.findings]
        return "\n".join([f"Verdict: {audit.verdict}", *lines])

    @tool
    def explain_finding(rule_id: str) -> str:
        """Give the effect, action and affected sheets and variables of one finding."""
        for f in audit.findings:
            if f.rule_id == rule_id.strip().upper():
                places = sorted({f"{h.sheet.strip()}: {h.column}" for h in f.hits})
                return f"{f.title} ({f.severity}), {len(f.hits)} records\nEffect: {f.impact}\nAction: {f.action}\nWhere: " + "; ".join(places[:30])
        return f"No finding has rule ID {rule_id}."

    @tool
    def list_checks_not_run() -> str:
        """List the checks that could not run and the reason."""
        return "\n".join(f"{name}: {why}" for name, why in audit.not_run) or "All checks ran."

    @tool
    def list_columns() -> str:
        """List every sheet and its column headers."""
        return "\n".join(f"{name}: " + "; ".join(c.header for c in s.columns) for name, s in sheets.items())

    @tool
    def column_statistics(sheet: str, header: str) -> str:
        """Give n, missing, mean and SD of one numeric column. Copy the names from list_columns."""
        if sheet not in sheets:
            return "Unknown sheet. Use one of: " + "; ".join(sheets)
        column = next((c for c in sheets[sheet].columns if c.header == header), None)
        if column is None:
            return "Unknown header. Use list_columns first."
        if not is_numeric(sheets[sheet], column.letter):
            return "This column is not numeric."
        nums = numbers(sheets[sheet], column.letter)
        empty = int(sheets[sheet].values[column.letter].map(blank).sum())
        return f"n = {nums.count()}, missing = {empty}, mean = {nums.mean():.2f}, SD = {nums.std():.2f}"

    return [list_findings, explain_finding, list_checks_not_run, list_columns, column_statistics]


def ask(audit: Audit, history: list[dict]) -> str:
    agent = create_agent(model(), tools=audit_tools(audit), system_prompt=AUDITOR_PROMPT)
    return agent.invoke({"messages": history}, {"recursion_limit": 25})["messages"][-1].text
