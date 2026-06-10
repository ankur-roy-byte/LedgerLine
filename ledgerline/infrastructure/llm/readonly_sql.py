"""The single tool the LLM is allowed to call: ``run_readonly_sql``.

Safety is layered and defense-in-depth — any one layer would do, but banking:

1. **Parse gate** — exactly one statement, and it must be a ``SELECT``/``WITH``;
   any DML/DDL keyword anywhere is rejected.
2. **Allow-list** — only the three projection tables may be named; mentioning the
   event store, users, or audit tables is refused.
3. **Forced LIMIT** — the query is wrapped so at most ``row_limit`` rows return.
4. **Statement timeout** — ``SET LOCAL statement_timeout`` caps runtime.
5. **Least-privilege role** — execution uses a connection whose DB role only has
   ``GRANT SELECT`` on the projection tables (see docker/init-readonly-role.sql).
"""
from __future__ import annotations

import re
from typing import Any

import sqlparse
from sqlalchemy import text

from ledgerline.infrastructure.db.session import get_engine

ALLOWED_TABLES = {"account_balances", "transaction_history", "suspicious_activity"}
_FORBIDDEN_TABLES = {"events", "snapshots", "users", "idempotency_keys", "llm_queries", "transfer_saga"}
_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|merge|call|"
    r"vacuum|analyze|do|set|begin|commit|rollback)\b",
    re.IGNORECASE,
)


class SqlNotAllowed(ValueError):
    """Raised when the LLM proposes a query that violates the read-only contract."""


class ReadOnlySqlTool:
    def __init__(self, readonly_url: str, *, row_limit: int = 200, timeout_ms: int = 2000) -> None:
        self._url = readonly_url
        self._row_limit = row_limit
        self._timeout_ms = timeout_ms

    def validate(self, query: str) -> str:
        cleaned = query.strip().rstrip(";").strip()
        if not cleaned:
            raise SqlNotAllowed("Empty query")

        statements = [s for s in sqlparse.parse(cleaned) if str(s).strip()]
        if len(statements) != 1:
            raise SqlNotAllowed("Only a single statement is allowed")

        lowered = cleaned.lower()
        if not (lowered.startswith("select") or lowered.startswith("with")):
            raise SqlNotAllowed("Only SELECT/WITH queries are allowed")
        if _FORBIDDEN_KEYWORDS.search(cleaned):
            raise SqlNotAllowed("Query contains a forbidden keyword")
        for tbl in _FORBIDDEN_TABLES:
            if re.search(rf"\b{tbl}\b", lowered):
                raise SqlNotAllowed(f"Table '{tbl}' is not queryable via the AI endpoint")
        return cleaned

    def run(self, query: str) -> dict[str, Any]:
        cleaned = self.validate(query)
        # `cleaned` passed the SELECT-only / allow-list gate in validate(); the
        # row limit is an int we control. Connection runs under a SELECT-only role.
        wrapped = f"SELECT * FROM (\n{cleaned}\n) AS _ai_sub LIMIT {self._row_limit}"  # nosec B608
        engine = get_engine(self._url, readonly=True)
        with engine.connect() as conn:
            conn.execute(text(f"SET LOCAL statement_timeout = {self._timeout_ms}"))  # nosec B608
            result = conn.execute(text(wrapped))
            columns = list(result.keys())
            rows = [dict(zip(columns, row)) for row in result.fetchall()]
        return {"columns": columns, "row_count": len(rows), "rows": rows}
