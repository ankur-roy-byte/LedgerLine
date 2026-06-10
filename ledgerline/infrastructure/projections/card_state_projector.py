"""Builds the ``card_state`` read model from card lifecycle events.

Idempotent via ``last_event_seq``. The authorization *history* lives in
``card_authorizations`` (maintained synchronously by the auth-settle flow), not
here.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ledgerline.application.ports.event_store import StoredEvent
from ledgerline.domain.events.card_events import CardIssued
from ledgerline.infrastructure.db.models import CardStateModel

_STATUS = {
    "CardActivated": "ACTIVE",
    "CardLocked": "LOCKED",
    "CardUnlocked": "ACTIVE",
    "CardCancelled": "CANCELLED",
}


class CardStateProjector:
    name = "card_state"
    handles = {
        "CardIssued",
        "CardActivated",
        "CardLocked",
        "CardUnlocked",
        "CardCancelled",
    }

    def apply(self, session: Session, se: StoredEvent) -> None:
        event = se.event
        now = datetime.now(timezone.utc)

        if isinstance(event, CardIssued):
            if session.get(CardStateModel, event.aggregate_id) is None:
                session.add(
                    CardStateModel(
                        card_id=event.aggregate_id,
                        account_id=event.account_id,
                        last_four=event.last_four,
                        status="INACTIVE",
                        expires_at=event.expires_at,
                        last_event_seq=se.global_seq,
                        updated_at=now,
                    )
                )
            return

        row = session.get(CardStateModel, event.aggregate_id)
        if row is None or row.last_event_seq >= se.global_seq:
            return
        row.status = _STATUS[se.event_type]
        row.last_event_seq = se.global_seq
        row.updated_at = now
