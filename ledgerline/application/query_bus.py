"""Query bus — the read side of CQRS.

Deliberately minimal and transaction-free: queries only read projection tables
(or, for audit endpoints, the event store). There is no aggregate, no invariant,
no commit. Keeping reads on a separate bus from writes is the whole point of CQRS
— the two have nothing in common and optimizing one model for both is how
systems get slow.
"""
from __future__ import annotations

from typing import Any, Callable

QueryHandler = Callable[[Any], Any]


class QueryBus:
    def __init__(self) -> None:
        self._handlers: dict[type, QueryHandler] = {}

    def register(self, query_type: type, handler: QueryHandler) -> None:
        self._handlers[query_type] = handler

    def dispatch(self, query: Any) -> Any:
        handler = self._handlers.get(type(query))
        if handler is None:
            raise KeyError(f"No handler registered for {type(query).__name__}")
        return handler(query)
