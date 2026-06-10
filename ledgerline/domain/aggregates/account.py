"""The Account aggregate.

This is the write model. State is never stored directly — it is *derived* by
replaying events through ``apply``. Command methods (``open``, ``deposit``,
``withdraw``, …) enforce invariants and, if valid, record a new event via
``_record`` which both mutates in-memory state and appends to ``changes`` for
the repository to persist.

Invariants enforced here:
  * balance never goes negative;
  * frozen accounts cannot withdraw or transfer out (or receive a transfer);
  * currency is immutable once set;
  * amounts must be strictly positive.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Iterable

from ledgerline.domain.events import (
    AccountFrozen,
    AccountOpened,
    AccountUnfrozen,
    Event,
    FundsHeld,
    FundsReleased,
    MoneyDeposited,
    MoneyWithdrawn,
    TransferCredited,
    TransferDebited,
)
from ledgerline.domain.exceptions import (
    AccountFrozenError,
    AccountNotFrozenError,
    AlreadyOpenedError,
    AuthorizationNotFoundError,
    CurrencyMismatchError,
    DomainError,
    InsufficientFundsError,
    InvalidAmountError,
    NotOpenedError,
)
from ledgerline.domain.value_objects import Currency, Money

SNAPSHOTTABLE_VERSION = "version"


class Account:
    def __init__(self, account_id: uuid.UUID) -> None:
        self.id: uuid.UUID = account_id
        self.owner_id: uuid.UUID | None = None
        self.customer_id: uuid.UUID | None = None
        self.account_type: str = "SAVINGS"
        self.nickname: str | None = None
        self.currency: Currency | None = None
        self.balance: Money | None = None
        self.is_frozen: bool = False
        self.held: Money | None = None  # total funds held by open authorizations
        self._holds: dict[str, Decimal] = {}  # auth_id -> held amount
        self.version: int = 0
        self.changes: list[Event] = []

    # ------------------------------------------------------------------ #
    # Reconstitution
    # ------------------------------------------------------------------ #
    @classmethod
    def load(cls, account_id: uuid.UUID, events: Iterable[Event]) -> "Account":
        """Rebuild from history. Replays without recording new changes."""
        account = cls(account_id)
        for event in events:
            account.apply(event)
        return account

    @classmethod
    def from_snapshot(cls, account_id: uuid.UUID, state: dict[str, Any], version: int) -> "Account":
        account = cls(account_id)
        account.owner_id = uuid.UUID(state["owner_id"]) if state.get("owner_id") else None
        account.customer_id = uuid.UUID(state["customer_id"]) if state.get("customer_id") else None
        account.account_type = state.get("account_type", "SAVINGS")
        account.nickname = state.get("nickname")
        currency = Currency.parse(state["currency"]) if state.get("currency") else None
        account.currency = currency
        account.balance = (
            Money(Decimal(state["balance"]), currency) if currency is not None else None
        )
        account.held = (
            Money(Decimal(state.get("held", "0")), currency) if currency is not None else None
        )
        account._holds = {k: Decimal(v) for k, v in (state.get("holds") or {}).items()}
        account.is_frozen = bool(state["is_frozen"])
        account.version = version
        return account

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "owner_id": str(self.owner_id) if self.owner_id else None,
            "customer_id": str(self.customer_id) if self.customer_id else None,
            "account_type": self.account_type,
            "nickname": self.nickname,
            "currency": self.currency.value if self.currency else None,
            "balance": str(self.balance.amount) if self.balance else None,
            "held": str(self.held.amount) if self.held else "0",
            "holds": {k: str(v) for k, v in self._holds.items()},
            "is_frozen": self.is_frozen,
        }

    # ------------------------------------------------------------------ #
    # apply: the ONLY method that mutates state. Pure, no validation.
    # ------------------------------------------------------------------ #
    def apply(self, event: Event) -> None:
        match event:
            case AccountOpened():
                self.owner_id = event.owner_id
                self.customer_id = event.customer_id
                self.account_type = event.account_type
                self.nickname = event.nickname
                self.currency = event.currency
                self.balance = Money.zero(event.currency)
                self.held = Money.zero(event.currency)
                self.is_frozen = False
            case FundsHeld():
                self.held = self._held().add(Money(event.amount, event.currency))
                self._holds[str(event.auth_id)] = Money(event.amount, event.currency).amount
            case FundsReleased():
                amount = self._holds.pop(str(event.auth_id), Decimal("0"))
                self.held = self._held().subtract(Money(amount, self._ccy()))
            case MoneyDeposited():
                self.balance = self._bal().add(Money(event.amount, event.currency))
            case MoneyWithdrawn():
                self.balance = self._bal().subtract(Money(event.amount, event.currency))
            case TransferDebited():
                self.balance = self._bal().subtract(Money(event.amount, event.currency))
            case TransferCredited():
                self.balance = self._bal().add(Money(event.amount, event.currency))
            case AccountFrozen():
                self.is_frozen = True
            case AccountUnfrozen():
                self.is_frozen = False
            case _:
                raise DomainError(f"Account cannot apply event of type {type(event).__name__}")
        self.version += 1

    # ------------------------------------------------------------------ #
    # Command methods: validate invariants, then record.
    # ------------------------------------------------------------------ #
    def open(
        self,
        owner_id: uuid.UUID,
        currency: Currency | str,
        customer_id: uuid.UUID | None = None,
        account_type: str = "SAVINGS",
        nickname: str | None = None,
    ) -> None:
        if self.is_open:
            raise AlreadyOpenedError(f"Account {self.id} is already open")
        self._record(
            AccountOpened(
                aggregate_id=self.id,
                owner_id=owner_id,
                currency=Currency.parse(currency),
                customer_id=customer_id,
                account_type=account_type,
                nickname=nickname,
            )
        )

    def deposit(self, amount: Decimal | str | int, source: str) -> None:
        self._require_open()
        money = self._positive(amount)
        self._record(
            MoneyDeposited(
                aggregate_id=self.id, amount=money.amount, currency=self._ccy(), source=source
            )
        )

    def withdraw(self, amount: Decimal | str | int, destination: str) -> None:
        self._require_open()
        self._guard_not_frozen()
        money = self._positive(amount)
        if self._bal() < money:
            raise InsufficientFundsError(f"Balance {self._bal()} < requested {money}")
        self._record(
            MoneyWithdrawn(
                aggregate_id=self.id,
                amount=money.amount,
                currency=self._ccy(),
                destination=destination,
            )
        )

    def freeze(self, reason: str) -> None:
        self._require_open()
        if self.is_frozen:
            raise AccountFrozenError(f"Account {self.id} is already frozen")
        self._record(AccountFrozen(aggregate_id=self.id, reason=reason))

    def unfreeze(self) -> None:
        self._require_open()
        if not self.is_frozen:
            raise AccountNotFrozenError(f"Account {self.id} is not frozen")
        self._record(AccountUnfrozen(aggregate_id=self.id))

    # --- transfer participation (driven by the saga) ---
    def debit_for_transfer(
        self, transfer_id: uuid.UUID, amount: Decimal | str | int, to_account_id: uuid.UUID
    ) -> None:
        self._require_open()
        self._guard_not_frozen()
        money = self._positive(amount)
        if self._bal() < money:
            raise InsufficientFundsError(f"Balance {self._bal()} < transfer {money}")
        self._record(
            TransferDebited(
                aggregate_id=self.id,
                transfer_id=transfer_id,
                counterparty_id=to_account_id,
                amount=money.amount,
                currency=self._ccy(),
            )
        )

    def credit_for_transfer(
        self,
        transfer_id: uuid.UUID,
        amount: Decimal | str | int,
        from_account_id: uuid.UUID,
        currency: Currency | str,
    ) -> None:
        self._require_open()
        # A frozen destination rejects credit — the saga compensates with a refund.
        self._guard_not_frozen()
        if Currency.parse(currency) != self._ccy():
            raise CurrencyMismatchError(
                f"Transfer currency {currency} != account currency {self._ccy()}"
            )
        money = self._positive(amount)
        self._record(
            TransferCredited(
                aggregate_id=self.id,
                transfer_id=transfer_id,
                counterparty_id=from_account_id,
                amount=money.amount,
                currency=self._ccy(),
            )
        )

    def refund_for_transfer(
        self, transfer_id: uuid.UUID, amount: Decimal | str | int, to_account_id: uuid.UUID
    ) -> None:
        """Compensating credit back to the source account.

        Permitted even when frozen: a freeze must never trap money that was
        debited for a transfer that ultimately failed.
        """
        self._require_open()
        money = self._positive(amount)
        self._record(
            TransferCredited(
                aggregate_id=self.id,
                transfer_id=transfer_id,
                counterparty_id=to_account_id,
                amount=money.amount,
                currency=self._ccy(),
                is_refund=True,
            )
        )

    # ------------------------------------------------------------------ #
    # Card authorization holds
    # ------------------------------------------------------------------ #
    def authorize_hold(
        self, auth_id: uuid.UUID, amount: Decimal | str | int, expires_at: datetime
    ) -> None:
        """Place a hold against *available* funds (balance minus existing holds)."""
        self._require_open()
        self._guard_not_frozen()
        money = self._positive(amount)
        if self.available < money:
            raise InsufficientFundsError(f"Available {self.available} < authorization {money}")
        self._record(
            FundsHeld(
                aggregate_id=self.id,
                auth_id=auth_id,
                amount=money.amount,
                currency=self._ccy(),
                expires_at=expires_at,
            )
        )

    def release_hold(self, auth_id: uuid.UUID, reason: str) -> None:
        self._require_open()
        if str(auth_id) not in self._holds:
            raise AuthorizationNotFoundError(f"No open hold for authorization {auth_id}")
        self._record(FundsReleased(aggregate_id=self.id, auth_id=auth_id, reason=reason))

    def settle_hold(self, auth_id: uuid.UUID, settled_amount: Decimal | str | int) -> None:
        """Convert a hold into an actual withdrawal of ``settled_amount``.

        The settled amount may differ from the original hold (e.g. a restaurant
        tip). We release the hold first, then withdraw — so the withdrawal is
        validated against the real balance.
        """
        self._require_open()
        if str(auth_id) not in self._holds:
            raise AuthorizationNotFoundError(f"No open hold for authorization {auth_id}")
        money = self._positive(settled_amount)
        self._record(FundsReleased(aggregate_id=self.id, auth_id=auth_id, reason="settled"))
        if self._bal() < money:
            raise InsufficientFundsError(f"Balance {self._bal()} < settlement {money}")
        self._record(
            MoneyWithdrawn(
                aggregate_id=self.id,
                amount=money.amount,
                currency=self._ccy(),
                destination=f"card-settle:{auth_id}",
            )
        )

    def release_expired_hold(self, auth_id: uuid.UUID) -> None:
        """Idempotent release for hold expiry — a no-op if already gone."""
        self._require_open()
        if str(auth_id) not in self._holds:
            return
        self._record(FundsReleased(aggregate_id=self.id, auth_id=auth_id, reason="expired"))

    @property
    def available(self) -> Money:
        """Balance minus held funds — what a new authorization can draw on."""
        return self._bal().subtract(self._held())

    def held_for(self, auth_id: uuid.UUID) -> Decimal | None:
        return self._holds.get(str(auth_id))

    # ------------------------------------------------------------------ #
    # Repository protocol
    # ------------------------------------------------------------------ #
    def pull_changes(self) -> list[Event]:
        """Return and clear newly recorded events for persistence."""
        changes, self.changes = self.changes, []
        return changes

    @property
    def is_open(self) -> bool:
        return self.version > 0 and self.currency is not None

    # ------------------------------------------------------------------ #
    # internals
    # ------------------------------------------------------------------ #
    def _record(self, event: Event) -> None:
        self.apply(event)
        self.changes.append(event)

    def _require_open(self) -> None:
        if not self.is_open:
            raise NotOpenedError(f"Account {self.id} has not been opened")

    def _guard_not_frozen(self) -> None:
        if self.is_frozen:
            raise AccountFrozenError(f"Account {self.id} is frozen")

    def _ccy(self) -> Currency:
        assert self.currency is not None  # guaranteed by _require_open
        return self.currency

    def _bal(self) -> Money:
        assert self.balance is not None  # guaranteed by _require_open
        return self.balance

    def _held(self) -> Money:
        assert self.held is not None  # guaranteed by _require_open
        return self.held

    def _positive(self, amount: Decimal | str | int) -> Money:
        money = Money(Decimal(str(amount)), self._ccy())
        if not money.is_positive():
            raise InvalidAmountError("Amount must be strictly positive")
        return money

    def __repr__(self) -> str:
        return (
            f"Account(id={self.id}, v={self.version}, balance={self.balance}, "
            f"frozen={self.is_frozen})"
        )
