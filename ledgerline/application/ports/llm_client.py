"""``ILLMClient`` port — provider-agnostic tool-using chat (Phase 8)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class LLMResult:
    answer: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class ToolRunner(Protocol):
    def __call__(self, name: str, arguments: dict[str, Any]) -> Any:
        ...


class ILLMClient(Protocol):
    def chat_with_tools(
        self,
        *,
        system: str,
        question: str,
        tools: list[ToolSpec],
        run_tool: ToolRunner,
        max_iterations: int = 4,
    ) -> LLMResult:
        """Drive a tool-use loop: model proposes tool calls, ``run_tool``
        executes them, results feed back, until a final answer or the iteration
        cap is hit."""
        ...
