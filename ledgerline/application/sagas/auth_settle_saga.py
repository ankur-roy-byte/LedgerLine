"""Authorization → settlement coordinator.

The two-leg card flow:

    authorize: card.request → account.hold → card.approve/decline
    settle:    account.settle_hold (→ withdrawal) → card.settle
    void:      account.release_hold → card.void
    expire:    account.release_expired_hold → mark EXPIRED   (driven by scheduler)

Each operation touches the Card and Account aggregates plus the synchronous
authorization index, all within one unit of work. A settlement may exceed the
original hold (restaurant tips) up to a configurable cap.
"""
from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from ledgerline.application.ports.authorization_store import (
    AUTH_APPROVED,
    AUTH_DECLINED,
    AUTH_EXPIRED,
    AUTH_REQUESTED,
    AUTH_SETTLED,
    AUTH_VOIDED,
    AuthorizationRecord,
)
from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.events.base import utcnow
from ledgerline.domain.exceptions import (
    AuthorizationNotFoundError,
    DomainError,
    InvalidAmountError,
    InvalidCardStateError,
)


class AuthSettleSaga:
    def __init__(self, *, hold_days: int = 7, max_settle_over_pct: Decimal = Decimal("0.25")) -> None:
        self._hold_days = hold_days
        self._max_over = max_settle_over_pct

    def authorize(
        self, uow: IUnitOfWork, *, card_id: uuid.UUID, merchant: str, amount: Decimal
    ) -> tuple[uuid.UUID, str]:
        auth_id = uuid.uuid4()
        expires_at = utcnow() + timedelta(days=self._hold_days)

        card = uow.cards.load(card_id)
        card.request_authorization(auth_id, merchant, amount, expires_at)  # raises if not ACTIVE
        account = uow.accounts.load(card.account_id)

        record = AuthorizationRecord(
            auth_id=auth_id,
            card_id=card_id,
            account_id=card.account_id,
            merchant=merchant,
            amount=amount,
            currency=account.currency.value,  # type: ignore[union-attr]
            status=AUTH_REQUESTED,
            expires_at=expires_at,
        )
        try:
            account.authorize_hold(auth_id, amount, expires_at)
            card.approve_authorization(auth_id)
            uow.accounts.save(account)
            record.status = AUTH_APPROVED
            # Schedule auto-release of the hold at expiry; idempotent if the
            # authorization is settled/voided before then.
            uow.scheduler.schedule(
                "ReleaseExpiredHold", {"auth_id": str(auth_id)}, expires_at
            )
        except DomainError as exc:
            card.decline_authorization(auth_id, str(exc))
            record.status = AUTH_DECLINED

        uow.cards.save(card)
        uow.authorizations.create(record)
        return auth_id, record.status

    def settle(
        self, uow: IUnitOfWork, *, auth_id: uuid.UUID, settled_amount: Decimal | None = None
    ) -> None:
        record = self._approved(uow, auth_id)
        amount = settled_amount if settled_amount is not None else record.amount
        cap = record.amount * (Decimal("1") + self._max_over)
        if amount > cap:
            raise InvalidAmountError(f"Settlement {amount} exceeds cap {cap}")

        account = uow.accounts.load(record.account_id)
        account.settle_hold(auth_id, amount)
        uow.accounts.save(account)

        card = uow.cards.load(record.card_id)
        card.settle_authorization(auth_id, amount)
        uow.cards.save(card)

        record.status = AUTH_SETTLED
        record.settled_amount = amount
        uow.authorizations.update(record)

    def void(self, uow: IUnitOfWork, *, auth_id: uuid.UUID) -> None:
        record = self._approved(uow, auth_id)
        account = uow.accounts.load(record.account_id)
        account.release_hold(auth_id, reason="voided")
        uow.accounts.save(account)

        card = uow.cards.load(record.card_id)
        card.void_authorization(auth_id)
        uow.cards.save(card)

        record.status = AUTH_VOIDED
        uow.authorizations.update(record)

    def release_expired(self, uow: IUnitOfWork, *, auth_id: uuid.UUID) -> None:
        """Idempotent: a no-op if the authorization was already settled/voided."""
        record = uow.authorizations.get(auth_id)
        if record is None or record.status != AUTH_APPROVED:
            return
        account = uow.accounts.load(record.account_id)
        account.release_expired_hold(auth_id)
        uow.accounts.save(account)
        record.status = AUTH_EXPIRED
        uow.authorizations.update(record)

    # ------------------------------------------------------------------ #
    def _approved(self, uow: IUnitOfWork, auth_id: uuid.UUID) -> AuthorizationRecord:
        record = uow.authorizations.get(auth_id)
        if record is None:
            raise AuthorizationNotFoundError(f"Unknown authorization {auth_id}")
        if record.status != AUTH_APPROVED:
            raise InvalidCardStateError(f"Authorization {auth_id} is {record.status}, not APPROVED")
        return record
