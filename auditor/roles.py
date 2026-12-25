"""Header patterns that identify the variables the checks need."""
import re

ROLE_PATTERNS = {
    "subject_id": r"\b(subject|screening|participant|patient|enrol\w*|randomi[sz]ation)\s*(id|no|number|code)\b|^usubjid$|^subjid$",
    "initials": r"\binitials?\b",
    "sex": r"\b(sex|gender)\b",
    "dob": r"\b(dob|date of birth|birth date)\b",
    "age": r"^age\b",
    "arm": r"\b(arm|treatment group|study group|group code)\b",
    "consent_date": r"\b(consent|icf)\b.*\bdate\b|\bdate\b.*\b(consent|icf)\b",
    "visit_date": r"\b(date of visit|visit date|visit \d+ date|date of assessment)\b",
    "height": r"\bheight\b",
    "weight": r"\b(body )?weight\b",
    "bmi": r"\bbmi\b|body mass index",
    "sbp": r"\b(sbp|systolic)\b",
    "dbp": r"\b(dbp|diastolic)\b",
    "pulse": r"\b(pulse|heart rate)\b",
    "resp": r"\brespirat\w* rate\b",
    "spo2": r"\bspo2\b",
    "hb": r"\bha?emoglobin\b|^hb\b",
    "hct": r"\b(ha?ematocrit|hct|pcv)\b",
    "rbc": r"\brbc\b|red blood cell",
    "mcv": r"\bmcv\b",
    "mch": r"\bmch\b",
    "mchc": r"\bmchc\b",
    "neutrophils": r"^neutrophils?\b(?!.*(abs|count))",
    "lymphocytes": r"^lymphocytes?\b(?!.*(abs|count))",
    "monocytes": r"^monocytes?\b(?!.*(abs|count))",
    "eosinophils": r"^eosinophils?\b(?!.*(abs|count))",
    "basophils": r"^basophils?\b(?!.*(abs|count))",
    "total_cholesterol": r"total cholesterol|^cholesterol\b",
    "triglycerides": r"\btriglycerides?\b",
    "hdl": r"(?<!/)\bhdl\b(?!\s*/)(?!.*ratio)",
    "ldl": r"(?<!/)\bldl\b(?!\s*/)(?!.*ratio)",
    "vldl": r"\bvldl\b(?!\s*/)(?!.*ratio)",
    "bili_total": r"total bilirubin|bilirubin.*total",
    "bili_direct": r"(?<!in)direct bilirubin|bilirubin.*\bdirect",
    "bili_indirect": r"indirect bilirubin|bilirubin.*indirect",
    "total_protein": r"total protein",
    "albumin": r"\balbumin\b(?!.*ratio)",
    "globulin": r"\bglobulin\b(?!.*ratio)",
    "ae_term": r"(adverse event|ae)\b.*\b(term|name|description)|^adverse event$|^event$",
    "ae_start": r"\b(start|onset)\b.*\bdate\b|\bdate\b.*\b(start|onset)\b",
    "ae_end": r"\b(end|stop|resolution|resolved)\b.*\bdate\b|\bdate\b.*\b(end|stop|resolution)\b",
    "ae_severity": r"\b(severity|intensity)\b",
    "ae_causality": r"\b(causality|relationship)\b",
    "ae_outcome": r"\boutcome\b",
}
AE_ONLY = {r for r in ROLE_PATTERNS if r.startswith("ae_")}


def match_role(header: str) -> str:
    """Match on the lowest header level first, then on the full header text."""
    leaf = header.split(" | ")[-1].strip().lower()
    for text in (leaf, header.lower()):
        for role, pattern in ROLE_PATTERNS.items():
            if re.search(pattern, text):
                return role
    return ""


def assign_roles(sheet_kind: str, headers: list[str]) -> list[str]:
    """Give each role to the first matching column only."""
    used, roles = set(), []
    for header in headers:
        role = match_role(header)
        if role in used or (role in AE_ONLY and sheet_kind != "ae"):
            role = ""
        used.add(role)
        roles.append(role)
    return roles
