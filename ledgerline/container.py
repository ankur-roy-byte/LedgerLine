"""Composition root.

The ONE place that knows about both ports and concrete adapters. It builds the
command/query buses, the unit of work, and the infrastructure clients, wiring
domain-agnostic interfaces to PostgreSQL/Redis/Anthropic implementations.
Everything else depends on abstractions; only this file does the assembly.

Per-request services are built fresh against Flask-SQLAlchemy's scoped
``db.session``; the Redis client and LLM client are process-wide singletons.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ledgerline.application.command_bus import CommandBus
from ledgerline.application.ports.event_store import EventMetadata
from ledgerline.application.query_bus import QueryBus
from ledgerline.application.unit_of_work import UnitOfWork


class Container:
    def __init__(self, app: Any) -> None:
        self.app = app
        self._redis = None
        self._llm = None
        self._fx = None

    # ------------------------------------------------------------------ #
    # process-wide singletons
    # ------------------------------------------------------------------ #
    @property
    def redis(self):
        if self._redis is None:
            import redis

            self._redis = redis.from_url(self.app.config["REDIS_URL"], decode_responses=True)
        return self._redis

    def message_bus(self):
        from ledgerline.infrastructure.message_bus.redis_streams_bus import RedisStreamsBus

        return RedisStreamsBus(self.redis, self.app.config["EVENT_STREAM"])

    def idempotency_store(self):
        from ledgerline.infrastructure.idempotency.redis_idempotency import RedisIdempotencyStore

        return RedisIdempotencyStore(
            self.redis, ttl_hours=self.app.config["IDEMPOTENCY_TTL_HOURS"]
        )

    def fx_provider(self):
        if self._fx is None:
            from ledgerline.infrastructure.fx.static_fx_provider import StaticFxProvider

            self._fx = StaticFxProvider.from_yaml(self.app.config["FX_RATES_PATH"])
        return self._fx

    def llm_client(self):
        if self._llm is None:
            from ledgerline.infrastructure.llm.anthropic_client import AnthropicClient

            self._llm = AnthropicClient(
                api_key=self.app.config["ANTHROPIC_API_KEY"],
                model=self.app.config["ANTHROPIC_MODEL"],
            )
        return self._llm

    # ------------------------------------------------------------------ #
    # per-request / per-session services
    # ------------------------------------------------------------------ #
    def _session(self, session=None):
        if session is not None:
            return session
        from ledgerline.extensions import db

        return db.session

    def event_store(self, session=None):
        from ledgerline.infrastructure.event_store.postgres_event_store import PostgresEventStore

        return PostgresEventStore(self._session(session))

    def unit_of_work(self, session=None) -> UnitOfWork:
        from ledgerline.infrastructure.repositories.account_repository import AccountRepository
        from ledgerline.infrastructure.repositories.authorization_store import (
            PostgresAuthorizationStore,
        )
        from ledgerline.infrastructure.repositories.card_repository import CardRepository
        from ledgerline.infrastructure.repositories.customer_repository import CustomerRepository
        from ledgerline.infrastructure.repositories.transfer_saga_store import PostgresSagaStore
        from ledgerline.infrastructure.scheduler.postgres_scheduler import PostgresScheduler

        session = self._session(session)
        store = self.event_store(session)
        accounts = AccountRepository(
            store,
            snapshot_every=self.app.config["SNAPSHOT_EVERY"],
            metadata_provider=self._metadata_provider,
        )
        customers = CustomerRepository(store, metadata_provider=self._metadata_provider)
        cards = CardRepository(store, metadata_provider=self._metadata_provider)
        return UnitOfWork(
            session=session,
            event_store=store,
            accounts=accounts,
            customers=customers,
            cards=cards,
            message_bus=self.message_bus(),
            sagas=PostgresSagaStore(session),
            authorizations=PostgresAuthorizationStore(session),
            scheduler=PostgresScheduler(session),
        )

    def command_bus(self, session=None) -> CommandBus:
        from ledgerline.application.command_handlers.deposit_money import DepositMoneyHandler
        from ledgerline.application.command_handlers.freeze_account import (
            FreezeAccountHandler,
            UnfreezeAccountHandler,
        )
        from ledgerline.application.command_handlers.initiate_transfer import (
            InitiateTransferHandler,
        )
        from ledgerline.application.command_handlers.customer_kyc import (
            RejectKycHandler,
            RequestKycResubmissionHandler,
            SubmitKycDocumentsHandler,
            VerifyKycHandler,
        )
        from ledgerline.application.command_handlers.open_account import OpenAccountHandler
        from ledgerline.application.command_handlers.register_customer import (
            RegisterCustomerHandler,
        )
        from ledgerline.application.command_handlers.withdraw_money import WithdrawMoneyHandler
        from ledgerline.domain.commands import (
            DepositMoney,
            FreezeAccount,
            InitiateTransfer,
            OpenAccount,
            UnfreezeAccount,
            WithdrawMoney,
        )
        from ledgerline.domain.commands.customer_commands import (
            RegisterCustomer,
            RejectKyc,
            RequestKycResubmission,
            SubmitKycDocuments,
            VerifyKyc,
        )

        bus = CommandBus(lambda: self.unit_of_work(session))
        bus.register(OpenAccount, OpenAccountHandler())
        bus.register(DepositMoney, DepositMoneyHandler())
        bus.register(WithdrawMoney, WithdrawMoneyHandler())
        bus.register(FreezeAccount, FreezeAccountHandler())
        bus.register(UnfreezeAccount, UnfreezeAccountHandler())
        bus.register(InitiateTransfer, InitiateTransferHandler(self.fx_provider()))
        bus.register(RegisterCustomer, RegisterCustomerHandler())
        bus.register(SubmitKycDocuments, SubmitKycDocumentsHandler())
        bus.register(VerifyKyc, VerifyKycHandler())
        bus.register(RejectKyc, RejectKycHandler())
        bus.register(RequestKycResubmission, RequestKycResubmissionHandler())

        # --- cards ---
        from ledgerline.application.command_handlers.card_authorization import (
            ReleaseExpiredHoldHandler,
            RequestAuthorizationHandler,
            SettleAuthorizationHandler,
            VoidAuthorizationHandler,
        )
        from ledgerline.application.command_handlers.card_lifecycle import (
            ActivateCardHandler,
            CancelCardHandler,
            IssueCardHandler,
            LockCardHandler,
            UnlockCardHandler,
        )
        from ledgerline.application.sagas.auth_settle_saga import AuthSettleSaga
        from ledgerline.domain.commands.card_commands import (
            ActivateCard,
            CancelCard,
            IssueCard,
            LockCard,
            ReleaseExpiredHold,
            RequestAuthorization,
            SettleAuthorization,
            UnlockCard,
            VoidAuthorization,
        )

        auth_saga = AuthSettleSaga(
            hold_days=self.app.config["CARD_HOLD_DAYS"],
            max_settle_over_pct=Decimal(str(self.app.config["CARD_MAX_SETTLE_OVER_PCT"])),
        )
        bus.register(IssueCard, IssueCardHandler())
        bus.register(ActivateCard, ActivateCardHandler())
        bus.register(LockCard, LockCardHandler())
        bus.register(UnlockCard, UnlockCardHandler())
        bus.register(CancelCard, CancelCardHandler())
        bus.register(RequestAuthorization, RequestAuthorizationHandler(auth_saga))
        bus.register(SettleAuthorization, SettleAuthorizationHandler(auth_saga))
        bus.register(VoidAuthorization, VoidAuthorizationHandler(auth_saga))
        bus.register(ReleaseExpiredHold, ReleaseExpiredHoldHandler(auth_saga))
        return bus

    def query_bus(self, session=None) -> QueryBus:
        from ledgerline.application.query_handlers.get_balance import (
            GetBalance,
            GetBalanceHandler,
        )
        from ledgerline.application.query_handlers.get_transfer import (
            GetTransferStatus,
            GetTransferStatusHandler,
        )
        from ledgerline.application.query_handlers.list_transactions import (
            ListTransactions,
            ListTransactionsHandler,
        )
        from ledgerline.application.query_handlers.suspicious_activity import (
            GetSuspiciousActivity,
            SuspiciousActivityQueryHandler,
        )

        session = self._session(session)
        bus = QueryBus()
        bus.register(GetBalance, GetBalanceHandler(session))
        bus.register(ListTransactions, ListTransactionsHandler(session))
        bus.register(GetSuspiciousActivity, SuspiciousActivityQueryHandler(session))
        bus.register(GetTransferStatus, GetTransferStatusHandler(session))
        return bus

    # ------------------------------------------------------------------ #
    def _metadata_provider(self) -> EventMetadata:
        """Build event metadata from the current request (correlation id + actor)."""
        correlation_id = None
        actor = None
        try:
            from flask import g, has_request_context

            if has_request_context():
                correlation_id = getattr(g, "correlation_id", None)
                from flask_jwt_extended import get_jwt_identity

                actor = get_jwt_identity()
        except Exception:
            pass
        return EventMetadata(
            correlation_id=correlation_id, actor=str(actor) if actor else None
        )
