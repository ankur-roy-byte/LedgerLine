"""``IAuthorizationStore`` — synchronous index/state for card authorizations.

Keyed by ``auth_id``, this lets settle/void/expire resolve the card + account +
original hold immediately (without waiting on the async card_authorizations
projection). Same pattern as the transfer saga's state.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

AUTH_REQUESTED = "REQUESTED"
AUTH_APPROVED = "APPROVED"
AUTH_DECLINED = "DECLINED"
AUTH_SETTLED = "SETTLED"
AUTH_VOIDED = "VOIDED"
AUTH_EXPIRED = "EXPIRED"


@dataclass
class AuthorizationRecord:
    auth_id: uuid.UUID
    card_id: uuid.UUID
    account_id: uuid.UUID
    merchant: str
    amount: Decimal
    currency: str
    status: str
    expires_at: datetime
    settled_amount: Decimal | None = None


class IAuthorizationStore(Protocol):
    def get(self, auth_id: uuid.UUID) -> AuthorizationRecord | None: ...
    def create(self, record: AuthorizationRecord) -> None: ...
    def update(self, record: AuthorizationRecord) -> None: ...
