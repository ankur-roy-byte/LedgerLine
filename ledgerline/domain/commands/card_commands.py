"""Card commands."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, kw_only=True)
class IssueCard:
    account_id: uuid.UUID
    last_four: str
    expires_at: datetime


@dataclass(frozen=True, kw_only=True)
class ActivateCard:
    card_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class LockCard:
    card_id: uuid.UUID
    reason: str


@dataclass(frozen=True, kw_only=True)
class UnlockCard:
    card_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class CancelCard:
    card_id: uuid.UUID


# --- authorization / settlement ---
@dataclass(frozen=True, kw_only=True)
class RequestAuthorization:
    card_id: uuid.UUID
    merchant: str
    amount: Decimal


@dataclass(frozen=True, kw_only=True)
class SettleAuthorization:
    auth_id: uuid.UUID
    settled_amount: Decimal | None = None


@dataclass(frozen=True, kw_only=True)
class VoidAuthorization:
    auth_id: uuid.UUID


@dataclass(frozen=True, kw_only=True)
class ReleaseExpiredHold:
    auth_id: uuid.UUID
