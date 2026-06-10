"""Events for the transfer saga.

Two streams are involved:

* The **account** streams carry the money movement: ``TransferDebited`` on the
  source account, ``TransferCredited`` on the destination account (and the
  source account again on a refund).
* A lightweight **transfer** stream (``aggregate_id == transfer_id``) carries
  the saga lifecycle: ``TransferInitiated`` → ``TransferCompleted`` /
  ``TransferFailed``. This gives ``GET /transfers/{id}`` an auditable history.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from ledgerline.domain.events.base import Event
from ledgerline.domain.value_objects import Currency


@dataclass(frozen=True, kw_only=True)
class TransferInitiated(Event):
    # aggregate_id == transfer_id
    transfer_id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Decimal  # in the source account's currency
    currency: Currency  # source currency
    # FX is locked here, at initiation, and is immutable thereafter.
    target_currency: Currency | None = None
    fx_rate: Decimal = Decimal("1")


@dataclass(frozen=True, kw_only=True)
class TransferConverted(Event):
    # aggregate_id == transfer_id — records the locked-rate conversion for audit.
    transfer_id: uuid.UUID
    source_amount: Decimal
    target_amount: Decimal
    fx_rate: Decimal
    source_currency: Currency
    target_currency: Currency


@dataclass(frozen=True, kw_only=True)
class TransferDebited(Event):
    # aggregate_id == from_account_id
    transfer_id: uuid.UUID
    counterparty_id: uuid.UUID
    amount: Decimal
    currency: Currency


@dataclass(frozen=True, kw_only=True)
class TransferCredited(Event):
    # aggregate_id == to_account_id (or from_account_id when is_refund)
    transfer_id: uuid.UUID
    counterparty_id: uuid.UUID
    amount: Decimal
    currency: Currency
    is_refund: bool = False


@dataclass(frozen=True, kw_only=True)
class TransferCompleted(Event):
    # aggregate_id == transfer_id
    transfer_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class TransferFailed(Event):
    # aggregate_id == transfer_id
    transfer_id: uuid.UUID
    reason: str
