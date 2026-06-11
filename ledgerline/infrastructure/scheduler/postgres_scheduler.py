"""Postgres-backed scheduler — implements ``IScheduler`` and the claim side.

``claim_due`` uses ``FOR UPDATE SKIP LOCKED`` so multiple dispatcher replicas
share the backlog safely. A claim that goes stale (worker crashed mid-execute)
is reclaimed after a timeout.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerline.infrastructure.db.models import ScheduledCommandModel

_BACKOFF_SECONDS = [30, 120, 600, 3600, 21600]  # 30s, 2m, 10m, 1h, 6h
_MAX_ATTEMPTS = 5


class PostgresScheduler:
    def __init__(self, session: Session) -> None:
        self._session = session

    def schedule(self, command_type: str, payload: dict[str, Any], at: datetime) -> None:
        self._session.add(
            ScheduledCommandModel(
                command_type=command_type, payload=payload, scheduled_for=at, status="PENDING"
            )
        )

    def claim_due(self, *, worker_id: str, limit: int = 50) -> list[ScheduledCommandModel]:
        now = datetime.now(timezone.utc)
        rows = (
            self._session.execute(
                select(ScheduledCommandModel)
                .where(
                    ScheduledCommandModel.status == "PENDING",
                    ScheduledCommandModel.scheduled_for <= now,
                )
                .order_by(ScheduledCommandModel.scheduled_for)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            .scalars()
            .all()
        )
        for row in rows:
            row.status = "CLAIMED"
            row.claimed_by = worker_id
            row.claimed_at = now
        self._session.commit()
        return rows

    def mark_executed(self, row: ScheduledCommandModel) -> None:
        row.status = "EXECUTED"
        self._session.commit()

    def mark_failure(self, row: ScheduledCommandModel, error: str) -> None:
        row.attempts += 1
        row.last_error = error[:500]
        if row.attempts >= _MAX_ATTEMPTS:
            row.status = "FAILED"
        else:
            backoff = _BACKOFF_SECONDS[min(row.attempts - 1, len(_BACKOFF_SECONDS) - 1)]
            row.status = "PENDING"
            row.scheduled_for = datetime.now(timezone.utc) + timedelta(seconds=backoff)
            row.claimed_by = None
            row.claimed_at = None
        self._session.commit()

    def reclaim_stale(self, *, older_than_seconds: int = 300) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=older_than_seconds)
        rows = (
            self._session.execute(
                select(ScheduledCommandModel).where(
                    ScheduledCommandModel.status == "CLAIMED",
                    ScheduledCommandModel.claimed_at < cutoff,
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            row.status = "PENDING"
            row.claimed_by = None
            row.claimed_at = None
        self._session.commit()
        return len(rows)
