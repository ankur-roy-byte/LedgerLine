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
    InMemoryAuthorizationStore,
    InMemoryEventStore,
    InMemoryMessageBus,
    InMemorySagaStore,
    InMemoryScheduler,
)


@dataclass
class World:
    store: InMemoryEventStore
    bus: InMemoryMessageBus
    sagas: InMemorySagaStore
    auths: InMemoryAuthorizationStore
    scheduler: InMemoryScheduler

    def unit_of_work(self) -> UnitOfWork:
        from ledgerline.infrastructure.repositories.card_repository import CardRepository
        from ledgerline.infrastructure.repositories.customer_repository import CustomerRepository

        return UnitOfWork(
            session=FakeSession(),
            event_store=self.store,
            accounts=AccountRepository(self.store, snapshot_every=0),
            customers=CustomerRepository(self.store),
            cards=CardRepository(self.store),
            message_bus=self.bus,
            sagas=self.sagas,
            authorizations=self.auths,
            scheduler=self.scheduler,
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

        from ledgerline.infrastructure.fx.static_fx_provider import StaticFxProvider

        fx = StaticFxProvider(
            {
                "USD": {"INR": "83.0"},
                "INR": {"USD": "0.012"},
                "EUR": {"INR": "90.0"},
                "GBP": {"INR": "105.0"},
            }
        )
        from ledgerline.application.command_handlers.customer_kyc import (
            SubmitKycDocumentsHandler,
            VerifyKycHandler,
        )
        from ledgerline.application.command_handlers.register_customer import (
            RegisterCustomerHandler,
        )
        from ledgerline.domain.commands.customer_commands import (
            RegisterCustomer,
            SubmitKycDocuments,
            VerifyKyc,
        )

        bus = CommandBus(self.unit_of_work)
        bus.register(OpenAccount, OpenAccountHandler())
        bus.register(DepositMoney, DepositMoneyHandler())
        bus.register(WithdrawMoney, WithdrawMoneyHandler())
        bus.register(FreezeAccount, FreezeAccountHandler())
        bus.register(UnfreezeAccount, UnfreezeAccountHandler())
        bus.register(InitiateTransfer, InitiateTransferHandler(fx))
        bus.register(RegisterCustomer, RegisterCustomerHandler())
        bus.register(SubmitKycDocuments, SubmitKycDocumentsHandler())
        bus.register(VerifyKyc, VerifyKycHandler())

        from ledgerline.application.command_handlers.card_authorization import (
            ReleaseExpiredHoldHandler,
            RequestAuthorizationHandler,
            SettleAuthorizationHandler,
            VoidAuthorizationHandler,
        )
        from ledgerline.application.command_handlers.card_lifecycle import (
            ActivateCardHandler,
            IssueCardHandler,
            LockCardHandler,
        )
        from ledgerline.application.sagas.auth_settle_saga import AuthSettleSaga
        from ledgerline.domain.commands.card_commands import (
            ActivateCard,
            IssueCard,
            LockCard,
            ReleaseExpiredHold,
            RequestAuthorization,
            SettleAuthorization,
            VoidAuthorization,
        )

        auth_saga = AuthSettleSaga()
        bus.register(IssueCard, IssueCardHandler())
        bus.register(ActivateCard, ActivateCardHandler())
        bus.register(LockCard, LockCardHandler())
        bus.register(RequestAuthorization, RequestAuthorizationHandler(auth_saga))
        bus.register(SettleAuthorization, SettleAuthorizationHandler(auth_saga))
        bus.register(VoidAuthorization, VoidAuthorizationHandler(auth_saga))
        bus.register(ReleaseExpiredHold, ReleaseExpiredHoldHandler(auth_saga))
        return bus


@pytest.fixture
def world() -> World:
    return World(
        InMemoryEventStore(),
        InMemoryMessageBus(),
        InMemorySagaStore(),
        InMemoryAuthorizationStore(),
        InMemoryScheduler(),
    )
