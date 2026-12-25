"""Every check registers itself here with its rule ID and report text."""
from dataclasses import dataclass
from typing import Callable

SEVERITIES = ["Critical", "Major", "Minor", "Info"]


@dataclass
class Check:
    rule_id: str
    title: str
    severity: str
    impact: str
    action: str
    run: Callable


CHECKS: list[Check] = []


def check(rule_id: str, title: str, severity: str, impact: str, action: str):
    if severity not in SEVERITIES:
        raise ValueError(f"{rule_id}: unknown severity {severity}")

    def register(function):
        if any(c.rule_id == rule_id for c in CHECKS):
            raise ValueError(f"Rule {rule_id} is defined twice.")
        CHECKS.append(Check(rule_id, title, severity, impact, action, function))
        return function
    return register
