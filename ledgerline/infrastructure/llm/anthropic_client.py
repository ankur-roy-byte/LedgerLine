"""Anthropic adapter for ``ILLMClient`` — a bounded tool-use loop.

The model is given exactly one tool (``run_readonly_sql``). It may call the tool,
read the rows, and decide to call again or answer — capped at ``max_iterations``
so a confused model cannot loop forever. A small circuit breaker trips after
repeated provider failures so the API degrades instead of hanging.

Provider is swappable via ``LLM_PROVIDER``; only this file imports ``anthropic``.
"""
from __future__ import annotations

import json
import time
from typing import Any

from ledgerline.application.ports.llm_client import LLMResult, ToolRunner, ToolSpec
from ledgerline.logging import get_logger

log = get_logger("llm.anthropic")


class CircuitOpenError(RuntimeError):
    """The breaker is open; the provider is temporarily not called."""


class _CircuitBreaker:
    def __init__(self, *, threshold: int = 5, reset_seconds: int = 30) -> None:
        self._threshold = threshold
        self._reset_seconds = reset_seconds
        self._failures = 0
        self._opened_at = 0.0

    def before(self) -> None:
        if self._failures >= self._threshold:
            if time.monotonic() - self._opened_at < self._reset_seconds:
                raise CircuitOpenError("LLM provider circuit is open")
            self._failures = 0  # half-open: allow a trial call

    def success(self) -> None:
        self._failures = 0

    def failure(self) -> None:
        self._failures += 1
        self._opened_at = time.monotonic()


class AnthropicClient:
    def __init__(self, *, api_key: str, model: str, max_tokens: int = 1024) -> None:
        self._api_key = api_key
        self._model = model
        self._max_tokens = max_tokens
        self._client = None
        self._breaker = _CircuitBreaker()

    def _ensure_client(self):
        if self._client is None:
            import anthropic

            if not self._api_key:
                raise RuntimeError("ANTHROPIC_API_KEY is not configured")
            self._client = anthropic.Anthropic(api_key=self._api_key)
        return self._client

    def chat_with_tools(
        self,
        *,
        system: str,
        question: str,
        tools: list[ToolSpec],
        run_tool: ToolRunner,
        max_iterations: int = 4,
    ) -> LLMResult:
        client = self._ensure_client()
        tool_defs = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in tools
        ]
        messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
        tool_calls: list[dict[str, Any]] = []
        in_tokens = out_tokens = 0

        for _ in range(max_iterations):
            self._breaker.before()
            try:
                resp = client.messages.create(
                    model=self._model,
                    max_tokens=self._max_tokens,
                    system=system,
                    tools=tool_defs,
                    messages=messages,
                )
                self._breaker.success()
            except Exception:
                self._breaker.failure()
                log.error("llm_call_failed", exc_info=True)
                raise

            in_tokens += resp.usage.input_tokens
            out_tokens += resp.usage.output_tokens

            if resp.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": resp.content})
                results = []
                for block in resp.content:
                    if getattr(block, "type", None) != "tool_use":
                        continue
                    tool_calls.append({"name": block.name, "input": block.input})
                    try:
                        output = run_tool(block.name, block.input)
                    except Exception as exc:  # surface tool errors back to the model
                        output = {"error": str(exc)}
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(output, default=str),
                        }
                    )
                messages.append({"role": "user", "content": results})
                continue

            answer = "".join(
                getattr(b, "text", "") for b in resp.content if getattr(b, "type", None) == "text"
            )
            return LLMResult(
                answer=answer,
                tool_calls=tool_calls,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
            )

        return LLMResult(
            answer="I couldn't complete the analysis within the allowed steps.",
            tool_calls=tool_calls,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
        )
