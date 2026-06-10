"""Command bus — maps a command type to its handler and owns the transaction.

Centralizing the unit-of-work here keeps handlers tiny: they do pure domain work
(load aggregate → call a method → save) and never touch ``commit``/``rollback``.
The bus also implements the optimistic-concurrency retry: on ``ConcurrencyError``
it throws away the failed UoW and re-dispatches, so a losing writer simply
reloads the now-newer stream and tries again.
"""
from __future__ import annotations

from typing import Any, Callable

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.exceptions import ConcurrencyError

# A handler does domain work against the provided UoW and returns a result.
CommandHandler = Callable[[Any, IUnitOfWork], Any]


class CommandBus:
    def __init__(self, uow_factory: Callable[[], IUnitOfWork], *, max_retries: int = 3) -> None:
        self._uow_factory = uow_factory
        self._handlers: dict[type, CommandHandler] = {}
        self._max_retries = max_retries

    def register(self, command_type: type, handler: CommandHandler) -> None:
        self._handlers[command_type] = handler

    def dispatch(self, command: Any) -> Any:
        handler = self._handlers.get(type(command))
        if handler is None:
            raise KeyError(f"No handler registered for {type(command).__name__}")

        last_exc: ConcurrencyError | None = None
        for _attempt in range(self._max_retries):
            uow = self._uow_factory()
            try:
                with uow:
                    result = handler(command, uow)
                    uow.commit()
                return result
            except ConcurrencyError as exc:
                last_exc = exc  # reload and retry on the next loop
        assert last_exc is not None
        raise last_exc
