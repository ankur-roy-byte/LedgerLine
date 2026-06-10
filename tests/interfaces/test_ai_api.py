"""E2E AI endpoint (requires Postgres + Redis).

The LLM provider is swapped for a fake so no API key/network is needed; the test
still exercises the real read-only SQL tool, the safety gate, and the audit log.
"""
from __future__ import annotations

import pytest

from ledgerline.application.ports.llm_client import LLMResult

pytestmark = pytest.mark.e2e


class FakeLLM:
    """Calls the SQL tool once, then answers from the result."""

    def chat_with_tools(self, *, system, question, tools, run_tool, max_iterations=4):
        result = run_tool("run_readonly_sql", {"query": "SELECT count(*) AS n FROM account_balances"})
        n = result["rows"][0]["n"]
        return LLMResult(answer=f"There are {n} accounts.", input_tokens=10, output_tokens=5)


class EvilLLM:
    """Tries a forbidden statement; the tool must reject it."""

    def chat_with_tools(self, *, system, question, tools, run_tool, max_iterations=4):
        try:
            run_tool("run_readonly_sql", {"query": "DROP TABLE users"})
        except Exception as exc:
            return LLMResult(answer=f"refused: {exc}")
        return LLMResult(answer="should not happen")


def _use_main_db_for_readonly(app):
    # In prod the read-only role is separate; for the test reuse the main URL.
    app.config["DATABASE_URL_READONLY"] = app.config["SQLALCHEMY_DATABASE_URI"]


def test_ai_answers_using_readonly_sql(client, auth, app):
    _use_main_db_for_readonly(app)
    app.extensions["container"]._llm = FakeLLM()

    resp = client.post("/ai/ask", json={"question": "how many accounts are there?"}, headers=auth)
    assert resp.status_code == 200
    body = resp.get_json()
    assert "accounts" in body["answer"]
    assert body["queries_used"]


def test_ai_blocks_non_select(client, auth, app):
    _use_main_db_for_readonly(app)
    app.extensions["container"]._llm = EvilLLM()

    resp = client.post("/ai/ask", json={"question": "wipe the database"}, headers=auth)
    assert resp.status_code == 200
    assert "refused" in resp.get_json()["answer"]
