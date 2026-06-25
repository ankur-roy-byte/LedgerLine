"""Domain exceptions — pure Python, no HTTP/status knowledge.

The mapping from these to HTTP status codes lives entirely in
``ledgerline/errors.py``. The domain only expresses *what business rule was
violated*, never *how a transport should report it*.
"""
from __future__ import annotations


class DomainError(Exception):
    """Base class for every business-rule violation."""


class AlreadyOpenedError(DomainError):
    """An account that already exists cannot be opened again."""


class NotOpenedError(DomainError):
    """Operation attempted on an account that was never opened."""


class AggregateNotFoundError(DomainError):
    """No event stream exists for the requested aggregate id."""


class InvalidAmountError(DomainError):
    """Amount is not strictly positive (deposits/withdrawals/transfers)."""


class InsufficientFundsError(DomainError):
    """Balance would go negative — forbidden invariant."""


class AccountFrozenError(DomainError):
    """A frozen account cannot withdraw, transfer out, or receive credit."""


class AccountNotFrozenError(DomainError):
    """Cannot unfreeze an account that is not frozen."""


class CurrencyMismatchError(DomainError):
    """Operation mixes currencies, or tries to change an immutable currency."""


class FxRateNotFoundError(DomainError):
    """No FX rate is available for the requested currency pair."""


class ConcurrencyError(DomainError):
    """Optimistic concurrency: the aggregate changed since it was loaded.

    Raised by the event store when the expected version does not match the
    stored version. The caller should reload and retry the command.
    """


# --- Customer / KYC ---
class AlreadyRegisteredError(DomainError):
    """A customer that already exists cannot be registered again."""


class NotRegisteredError(DomainError):
    """Operation attempted on a customer that was never registered."""


class InvalidKycTransitionError(DomainError):
    """An illegal KYC state transition was attempted."""


class CustomerNotVerifiedError(DomainError):
    """An account can only be opened for a KYC-verified customer."""


class EmailAlreadyRegisteredError(DomainError):
    """The email is already in use by another customer."""


# --- Cards / authorization ---
class InvalidCardStateError(DomainError):
    """An illegal card lifecycle transition was attempted."""


class CardNotActiveError(DomainError):
    """The card must be ACTIVE for this operation (e.g. authorization)."""


class AuthorizationNotFoundError(DomainError):
    """No matching hold/authorization for settlement or void."""


# --- Standing orders ---
class InvalidStandingOrderStateError(DomainError):
    """An illegal standing-order transition was attempted."""
