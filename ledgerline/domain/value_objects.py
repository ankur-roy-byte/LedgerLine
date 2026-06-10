"""Value objects: ``Currency``, ``Money``, and id helpers.

Value objects are immutable and compared by value. ``Money`` carries its own
arithmetic invariants (no negative amounts, no mixing currencies) so that the
aggregate never has to re-check them.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from enum import Enum
from typing import NewType

from ledgerline.domain.exceptions import CurrencyMismatchError, InvalidAmountError

# Strongly-named ids. They are UUIDs at runtime but the alias documents intent
# at call sites and in signatures.
AccountId = NewType("AccountId", uuid.UUID)
TransferId = NewType("TransferId", uuid.UUID)
OwnerId = NewType("OwnerId", uuid.UUID)


def new_account_id() -> AccountId:
    return AccountId(uuid.uuid4())


def new_transfer_id() -> TransferId:
    return TransferId(uuid.uuid4())


class Currency(str, Enum):
    """ISO-4217 subset. ``str`` mixin makes it trivially JSON-serializable."""

    INR = "INR"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"

    @classmethod
    def parse(cls, value: str | Currency) -> Currency:
        if isinstance(value, Currency):
            return value
        try:
            return cls(value.upper())
        except ValueError as exc:
            raise CurrencyMismatchError(f"Unsupported currency: {value!r}") from exc


_CENTS = Decimal("0.0001")  # 4 decimal places, matching NUMERIC(20,4)


@dataclass(frozen=True, order=False)
class Money:
    """A non-negative amount in a single currency, quantized to 4 dp."""

    amount: Decimal
    currency: Currency

    def __post_init__(self) -> None:
        try:
            amount = Decimal(self.amount).quantize(_CENTS, rounding=ROUND_HALF_EVEN)
        except (InvalidOperation, TypeError) as exc:
            raise InvalidAmountError(f"Not a valid amount: {self.amount!r}") from exc
        if amount < 0:
            raise InvalidAmountError("Money cannot be negative")
        # frozen dataclass: bypass the immutability guard to store normalized data.
        object.__setattr__(self, "amount", amount)
        object.__setattr__(self, "currency", Currency.parse(self.currency))

    # --- constructors ---
    @classmethod
    def of(cls, amount: Decimal | int | str, currency: Currency | str) -> Money:
        return cls(Decimal(str(amount)), Currency.parse(currency))

    @classmethod
    def zero(cls, currency: Currency | str) -> Money:
        return cls(Decimal("0"), Currency.parse(currency))

    # --- guarded arithmetic ---
    def _ensure_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(
                f"Cannot operate across currencies: {self.currency} vs {other.currency}"
            )

    def add(self, other: Money) -> Money:
        self._ensure_same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def subtract(self, other: Money) -> Money:
        self._ensure_same_currency(other)
        # Money.__post_init__ enforces non-negativity; a negative result raises
        # InvalidAmountError. Callers that want a domain-specific message
        # (InsufficientFunds) must guard before calling.
        return Money(self.amount - other.amount, self.currency)

    def scale(self, factor: Decimal | int | str) -> Money:
        """Multiply by a scalar (e.g. an FX rate), keeping the same currency."""
        return Money(self.amount * Decimal(str(factor)), self.currency)

    # Operator sugar over the guarded methods above.
    def __add__(self, other: Money) -> Money:
        return self.add(other)

    def __sub__(self, other: Money) -> Money:
        return self.subtract(other)

    def __mul__(self, factor: Decimal | int) -> Money:
        return self.scale(factor)

    # --- predicates ---
    def is_zero(self) -> bool:
        return self.amount == 0

    def is_positive(self) -> bool:
        return self.amount > 0

    def __ge__(self, other: Money) -> bool:
        self._ensure_same_currency(other)
        return self.amount >= other.amount

    def __gt__(self, other: Money) -> bool:
        self._ensure_same_currency(other)
        return self.amount > other.amount

    def __lt__(self, other: Money) -> bool:
        self._ensure_same_currency(other)
        return self.amount < other.amount

    def __str__(self) -> str:
        return f"{self.amount} {self.currency.value}"
