"""Unit of Work.

The UoW owns the transaction boundary:

    with uow:
        acc = uow.accounts.load(id)
        acc.deposit(...)
        uow.accounts.save(acc)     # appends events + outbox rows (no commit yet)
        uow.commit()               # one atomic commit: events AND outbox

Publishing is **not** done here. Each appended event also writes an ``outbox``
row in the same transaction (see the event store), and a dedicated outbox
publisher worker drains those into Redis Streams. This closes the dual-write gap
that a "commit then publish to Redis" sequence would leave open on a crash.

To keep the application layer free of SQLAlchemy, the UoW treats ``session`` as
an opaque object exposing ``commit``/``rollback``. Concrete wiring lives in the
composition root.
"""
from __future__ import annotations

from typing import Any, Protocol

from ledgerline.application.ports.authorization_store import IAuthorizationStore
from ledgerline.application.ports.card_repository import ICardRepository
from ledgerline.application.ports.customer_repository import ICustomerRepository
from ledgerline.application.ports.event_store import IEventStore
from ledgerline.application.ports.message_bus import IMessageBus
from ledgerline.application.ports.repository import IAccountRepository
from ledgerline.application.ports.saga_store import ISagaStore
from ledgerline.application.ports.scheduler import IScheduler


class IUnitOfWork(Protocol):
    accounts: IAccountRepository
    customers: ICustomerRepository
    cards: ICardRepository
    events: IEventStore
    bus: IMessageBus
    sagas: ISagaStore
    authorizations: IAuthorizationStore
    scheduler: IScheduler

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
        customers: ICustomerRepository,
        cards: ICardRepository,
        message_bus: IMessageBus,
        sagas: ISagaStore,
        authorizations: IAuthorizationStore,
        scheduler: IScheduler,
    ) -> None:
        self._session = session
        self.events = event_store
        self.accounts = accounts
        self.customers = customers
        self.cards = cards
        self.bus = message_bus
        self.sagas = sagas
        self.authorizations = authorizations
        self.scheduler = scheduler

    def __enter__(self) -> "UnitOfWork":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        # Auto-rollback on exception; never auto-commit (handlers commit explicitly).
        if exc_type is not None:
            self.rollback()

    def commit(self) -> None:
        # Events and their outbox rows are committed atomically. Publishing to
        # the bus is the outbox publisher's job, not ours.
        self._session.commit()
        self.events.pop_pending()  # drain the buffer; nothing to publish here

    def rollback(self) -> None:
        self._session.rollback()
        self.events.pop_pending()
