"""Postgres-backed authorization store — implements ``IAuthorizationStore``."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ledgerline.application.ports.authorization_store import AuthorizationRecord
from ledgerline.infrastructure.db.models import CardAuthorizationModel


class PostgresAuthorizationStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, auth_id: uuid.UUID) -> AuthorizationRecord | None:
        row = self._session.get(CardAuthorizationModel, auth_id)
        if row is None:
            return None
        return AuthorizationRecord(
            auth_id=row.auth_id,
            card_id=row.card_id,
            account_id=row.account_id,
            merchant=row.merchant,
            amount=row.amount,
            currency=row.currency,
            status=row.status,
            expires_at=row.expires_at,
            settled_amount=row.settled_amount,
        )

    def create(self, record: AuthorizationRecord) -> None:
        self._session.add(
            CardAuthorizationModel(
                auth_id=record.auth_id,
                card_id=record.card_id,
                account_id=record.account_id,
                merchant=record.merchant,
                amount=record.amount,
                currency=record.currency,
                status=record.status,
                settled_amount=record.settled_amount,
                expires_at=record.expires_at,
            )
        )

    def update(self, record: AuthorizationRecord) -> None:
        row = self._session.get(CardAuthorizationModel, record.auth_id)
        if row is None:
            self.create(record)
            return
        row.status = record.status
        row.settled_amount = record.settled_amount
        if record.status in ("SETTLED", "VOIDED", "EXPIRED"):
            row.settled_at = datetime.now(timezone.utc)
