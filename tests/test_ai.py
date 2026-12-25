"""The AI layer is tested against a scripted server, so no model is needed."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from auditor import ai
from auditor.engine import run_audit
from auditor.model import Study
from test_audit import load


class FakeLLM(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeLLM.received.append(body)
        used = sum(m["role"] == "tool" for m in body["messages"])
        calls = [("list_findings", {}), ("explain_finding", {"rule_id": "FOR-01"}), ("list_columns", {}),
                 ("list_checks_not_run", {}), ("column_statistics", {"sheet": "dirty_tracker.xlsx / Visit 1", "header": "Vital signs | Weight (kg)"})]
        if "response_format" in body:
            message = {"role": "assistant", "content": json.dumps({"items": [
                {"header": "Wt.", "role": "weight"}, {"header": "Wt.x", "role": "weight"}, {"header": "Odd", "role": "invented"}]})}
        elif used < len(calls):
            name, args = calls[used]
            message = {"role": "assistant", "content": None, "tool_calls": [
                {"id": f"c{used}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
        else:
            message = {"role": "assistant", "content": "Start with FOR-01."}
        reply = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": "fake", "choices": [
            {"index": 0, "message": message, "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    FakeLLM.received = []
    http = HTTPServer(("127.0.0.1", 0), FakeLLM)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{http.server_port}/v1")
    monkeypatch.setenv("LLM_MODEL", "fake")
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield
    http.shutdown()


def test_agent_uses_tools_and_sends_no_subject_data(server):
    audit = run_audit(Study([load("dirty_tracker.xlsx")]))
    assert ai.ask(audit, [{"role": "user", "content": "What first?"}]) == "Start with FOR-01."
    results = [m["content"] for m in FakeLLM.received[-1]["messages"] if m["role"] == "tool"]
    assert len(results) == 5 and "mean =" in results[-1]
    sent = json.dumps(FakeLLM.received)
    assert not re.search(r"CH\d{3}", sent)
    initials = {h.value.split(" / ")[0] for f in audit.findings if f.rule_id == "DUP-03" for h in f.hits}
    assert not any(re.search(rf"\b{i}\b", sent) for i in initials)


def test_only_valid_suggestions_are_kept(server):
    assert ai.suggest_roles(["Wt.", "Odd"]) == {"Wt.": "weight"}


def test_missing_settings_stop_the_ai(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="LLM_MODEL"):
        ai.model()
