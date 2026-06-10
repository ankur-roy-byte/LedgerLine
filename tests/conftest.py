"""Shared pytest fixtures.

The ``world`` fixture assembles the real application stack (command bus, unit of
work, account repository) over in-memory adapters — so application-layer tests
exercise genuine orchestration logic without Postgres or Redis.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from ledgerline.application.command_bus import CommandBus
from ledgerline.application.query_bus import QueryBus
from ledgerline.application.unit_of_work import UnitOfWork
from ledgerline.infrastructure.repositories.account_repository import AccountRepository
from tests.fakes import (
    FakeSession,
    InMemoryEventStore,
    InMemoryMessageBus,
    InMemorySagaStore,
)


@dataclass
class World:
    store: InMemoryEventStore
    bus: InMemoryMessageBus
    sagas: InMemorySagaStore

    def unit_of_work(self) -> UnitOfWork:
        return UnitOfWork(
            session=FakeSession(),
            event_store=self.store,
            accounts=AccountRepository(self.store, snapshot_every=0),
            message_bus=self.bus,
            sagas=self.sagas,
        )

    def command_bus(self) -> CommandBus:
        from ledgerline.application.command_handlers.deposit_money import DepositMoneyHandler
        from ledgerline.application.command_handlers.freeze_account import (
            FreezeAccountHandler,
            UnfreezeAccountHandler,
        )
        from ledgerline.application.command_handlers.initiate_transfer import (
            InitiateTransferHandler,
        )
        from ledgerline.application.command_handlers.open_account import OpenAccountHandler
        from ledgerline.application.command_handlers.withdraw_money import WithdrawMoneyHandler
        from ledgerline.domain.commands import (
            DepositMoney,
            FreezeAccount,
            InitiateTransfer,
            OpenAccount,
            UnfreezeAccount,
            WithdrawMoney,
        )

        bus = CommandBus(self.unit_of_work)
        bus.register(OpenAccount, OpenAccountHandler())
        bus.register(DepositMoney, DepositMoneyHandler())
        bus.register(WithdrawMoney, WithdrawMoneyHandler())
        bus.register(FreezeAccount, FreezeAccountHandler())
        bus.register(UnfreezeAccount, UnfreezeAccountHandler())
        bus.register(InitiateTransfer, InitiateTransferHandler())
        return bus


@pytest.fixture
def world() -> World:
    return World(InMemoryEventStore(), InMemoryMessageBus(), InMemorySagaStore())
