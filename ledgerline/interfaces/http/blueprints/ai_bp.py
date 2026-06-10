"""AI blueprint — natural-language questions over the read models (Phase 8).

The model may ONLY call ``run_readonly_sql`` against the three projection tables.
It never sees the event store, never gets a write tool, and runs under a
least-privilege DB role with a forced row limit and statement timeout. Every
call is rate-limited per user and audited to ``llm_queries``.
"""
from __future__ import annotations

import time

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from ledgerline.application.ports.llm_client import ToolSpec
from ledgerline.errors import error_body
from ledgerline.extensions import db
from ledgerline.infrastructure.db.models import LLMQueryModel
from ledgerline.infrastructure.llm.anthropic_client import CircuitOpenError
from ledgerline.infrastructure.llm.readonly_sql import ReadOnlySqlTool, SqlNotAllowed
from ledgerline.interfaces.http.decorators import container, current_user_id
from ledgerline.interfaces.http.schemas.ai import AskSchema

ai_bp = Blueprint("ai", __name__, url_prefix="/ai")

_RATE_LIMIT = 10  # requests/minute/user

SYSTEM_PROMPT = """You are LedgerLine's banking analytics assistant.

You answer questions using ONLY the `run_readonly_sql` tool, which runs read-only
SQL against these PostgreSQL projection tables (and nothing else):

  account_balances(account_id uuid, owner_id uuid, currency text, balance numeric,
                   is_frozen bool, updated_at timestamptz)
  transaction_history(id bigint, account_id uuid, kind text, amount numeric,
                      counterparty uuid, transfer_id uuid, occurred_at timestamptz)
        -- kind is one of: deposit, withdraw, transfer_in, transfer_out
  suspicious_activity(id bigint, account_id uuid, rule text, amount numeric,
                      metadata jsonb, detected_at timestamptz)
        -- rule is one of: LARGE_WITHDRAWAL, RAPID_TRANSFERS, ROUND_TRIP

Rules:
- Only SELECT statements. Never attempt INSERT/UPDATE/DELETE/DDL.
- Never reference any other table (events, users, etc.) — they are off limits.
- Prefer aggregates and explicit time filters. Results are capped at 200 rows.
- After gathering data, give a concise natural-language answer with the numbers.
"""

TOOLS = [
    ToolSpec(
        name="run_readonly_sql",
        description="Run a single read-only SELECT against the projection tables and return rows.",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "A single SELECT statement"}},
            "required": ["query"],
        },
    )
]


def _rate_limited(user_id) -> bool:
    redis = container().redis
    key = f"airate:{user_id}:{int(time.time() // 60)}"
    count = redis.incr(key)
    if count == 1:
        redis.expire(key, 60)
    return count > _RATE_LIMIT


@ai_bp.post("/ask")
@jwt_required()
def ask():
    user_id = current_user_id()
    if _rate_limited(user_id):
        return jsonify(error_body("rate_limited", "Too many AI requests; try again shortly")), 429

    data = AskSchema().load(request.get_json(force=True))

    cfg = container().app.config
    sql_tool = ReadOnlySqlTool(
        cfg["DATABASE_URL_READONLY"],
        row_limit=cfg["AI_SQL_ROW_LIMIT"],
        timeout_ms=cfg["AI_SQL_TIMEOUT_MS"],
    )

    queries_used: list[str] = []
    rows_sampled: list[dict] = []

    def run_tool(name: str, arguments: dict):
        if name != "run_readonly_sql":
            raise SqlNotAllowed(f"Unknown tool: {name}")
        query = (arguments or {}).get("query", "")
        queries_used.append(query)
        result = sql_tool.run(query)  # validates; raises SqlNotAllowed on bad SQL
        rows_sampled.extend(result["rows"][:5])
        return result

    started = time.time()
    try:
        result = container().llm_client().chat_with_tools(
            system=SYSTEM_PROMPT,
            question=data["question"],
            tools=TOOLS,
            run_tool=run_tool,
            max_iterations=cfg["AI_MAX_ITERATIONS"],
        )
    except CircuitOpenError:
        return jsonify(error_body("llm_unavailable", "AI provider temporarily unavailable")), 503

    latency_ms = int((time.time() - started) * 1000)

    db.session.add(
        LLMQueryModel(
            user_id=user_id,
            question=data["question"],
            queries_used=queries_used,
            answer=result.answer,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=latency_ms,
        )
    )
    db.session.commit()

    return {
        "answer": result.answer,
        "queries_used": queries_used,
        "rows_sampled": rows_sampled,
    }, 200
