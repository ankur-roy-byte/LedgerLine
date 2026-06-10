"""Unit of Work.

The UoW owns the transaction boundary and the "collect changes, commit, then
publish" sequence that keeps the event store and the message bus consistent:

    with uow:
        acc = uow.accounts.load(id)
        acc.deposit(...)
        uow.accounts.save(acc)     # appends events (no commit yet)
        uow.commit()               # commit DB, THEN publish to the bus

Publishing happens *after* commit so we never announce an event that was rolled
back. (The remaining gap — crash between commit and publish — is closed by the
transactional outbox listed as a stretch goal; see the README.)

To keep the application layer free of SQLAlchemy, the UoW treats ``session`` as
an opaque object exposing ``commit``/``rollback``. Concrete wiring lives in the
composition root.
"""
from __future__ import annotations

from typing import Any, Protocol

from ledgerline.application.ports.event_store import IEventStore
from ledgerline.application.ports.message_bus import IMessageBus
from ledgerline.application.ports.repository import IAccountRepository
from ledgerline.application.ports.saga_store import ISagaStore


class IUnitOfWork(Protocol):
    accounts: IAccountRepository
    events: IEventStore
    bus: IMessageBus
    sagas: ISagaStore

    def __enter__(self) -> "IUnitOfWork": ...
    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class UnitOfWork:
    def __init__(
        self,
        *,
        session: Any,
        event_store: IEventStore,
        accounts: IAccountRepository,
        message_bus: IMessageBus,
        sagas: ISagaStore,
    ) -> None:
        self._session = session
        self.events = event_store
        self.accounts = accounts
        self.bus = message_bus
        self.sagas = sagas

    def __enter__(self) -> "UnitOfWork":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        # Auto-rollback on exception; never auto-commit (handlers commit explicitly).
        if exc_type is not None:
            self.rollback()

    def commit(self) -> None:
        self._session.commit()
        pending = self.events.pop_pending()
        if pending:
            self.bus.publish_many(pending)

    def rollback(self) -> None:
        self._session.rollback()
        # Discard any buffered-but-unpublished events; they were rolled back.
        self.events.pop_pending()
