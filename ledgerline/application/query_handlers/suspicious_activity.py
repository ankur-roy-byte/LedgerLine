from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerline.infrastructure.db.models import SuspiciousActivityModel


@dataclass(frozen=True)
class GetSuspiciousActivity:
    from_ts: datetime | None = None
    to_ts: datetime | None = None
    rule: str | None = None
    account_id: uuid.UUID | None = None
    limit: int = 100


@dataclass(frozen=True)
class SuspiciousDTO:
    id: int
    account_id: uuid.UUID
    rule: str
    amount: Decimal | None
    metadata: dict[str, Any] | None
    detected_at: datetime


class SuspiciousActivityQueryHandler:
    def __init__(self, session: Session) -> None:
        self._session = session

    def __call__(self, query: GetSuspiciousActivity) -> list[SuspiciousDTO]:
        stmt = select(SuspiciousActivityModel)
        if query.account_id is not None:
            stmt = stmt.where(SuspiciousActivityModel.account_id == query.account_id)
        if query.rule is not None:
            stmt = stmt.where(SuspiciousActivityModel.rule == query.rule)
        if query.from_ts is not None:
            stmt = stmt.where(SuspiciousActivityModel.detected_at >= query.from_ts)
        if query.to_ts is not None:
            stmt = stmt.where(SuspiciousActivityModel.detected_at <= query.to_ts)
        stmt = stmt.order_by(SuspiciousActivityModel.detected_at.desc()).limit(
            min(query.limit, 500)
        )
        rows = self._session.execute(stmt).scalars().all()
        return [
            SuspiciousDTO(
                id=r.id,
                account_id=r.account_id,
                rule=r.rule,
                amount=r.amount,
                metadata=r.metadata_,
                detected_at=r.detected_at,
            )
            for r in rows
        ]
