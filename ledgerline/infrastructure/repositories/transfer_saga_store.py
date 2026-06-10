"""Postgres-backed saga store — implements ``ISagaStore``."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ledgerline.application.ports.saga_store import TransferSagaState
from ledgerline.infrastructure.db.models import TransferSagaModel


class PostgresSagaStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, transfer_id: uuid.UUID) -> TransferSagaState | None:
        row = self._session.get(TransferSagaModel, transfer_id)
        if row is None:
            return None
        return TransferSagaState(
            transfer_id=row.transfer_id,
            from_account_id=row.from_account_id,
            to_account_id=row.to_account_id,
            amount=row.amount,
            currency=row.currency,
            status=row.status,
            reason=row.reason,
            processed_event_ids=set((row.processed_event_ids or {}).get("ids", [])),
        )

    def create(self, state: TransferSagaState) -> None:
        self._session.add(
            TransferSagaModel(
                transfer_id=state.transfer_id,
                from_account_id=state.from_account_id,
                to_account_id=state.to_account_id,
                amount=state.amount,
                currency=state.currency,
                status=state.status,
                reason=state.reason,
                processed_event_ids={"ids": sorted(state.processed_event_ids)},
            )
        )

    def update(self, state: TransferSagaState) -> None:
        row = self._session.get(TransferSagaModel, state.transfer_id)
        if row is None:
            self.create(state)
            return
        row.status = state.status
        row.reason = state.reason
        row.processed_event_ids = {"ids": sorted(state.processed_event_ids)}
        row.updated_at = datetime.now(timezone.utc)
