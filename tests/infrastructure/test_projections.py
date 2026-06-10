"""Integration tests for projectors (requires Postgres).

Feeds stored events through the runner and asserts the read models converge,
including idempotency on redelivery.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from ledgerline.application.ports.event_store import EventMetadata, StoredEvent
from ledgerline.domain.events import AccountOpened, MoneyDeposited, MoneyWithdrawn
from ledgerline.domain.value_objects import Currency

pytestmark = pytest.mark.integration


def _stored(event, seq, version):
    return StoredEvent(
        global_seq=seq,
        aggregate_type="Account",
        aggregate_id=event.aggregate_id,
        aggregate_version=version,
        event_type=event.event_type,
        event=event,
        metadata=EventMetadata(),
        appended_at=datetime.now(timezone.utc),
    )


def test_balance_projection_converges_and_is_idempotent(session, app):
    from ledgerline.infrastructure.db.models import AccountBalanceModel
    from ledgerline.infrastructure.projections.factory import build_projection_runner

    runner = build_projection_runner(app.config)
    acc = uuid.uuid4()
    owner = uuid.uuid4()
    events = [
        _stored(AccountOpened(aggregate_id=acc, owner_id=owner, currency=Currency.INR), 1, 1),
        _stored(MoneyDeposited(aggregate_id=acc, amount=Decimal("1000"), currency=Currency.INR, source="x"), 2, 2),
        _stored(MoneyWithdrawn(aggregate_id=acc, amount=Decimal("250"), currency=Currency.INR, destination="y"), 3, 3),
    ]
    for se in events:
        runner.handle(session, se)
    session.commit()

    row = session.get(AccountBalanceModel, acc)
    assert row.balance == Decimal("750.0000")

    # redeliver everything — must not double count
    for se in events:
        runner.handle(session, se)
    session.commit()
    row = session.get(AccountBalanceModel, acc)
    assert row.balance == Decimal("750.0000")


def test_large_withdrawal_flagged(session, app):
    from ledgerline.infrastructure.db.models import AccountBalanceModel, SuspiciousActivityModel
    from ledgerline.infrastructure.projections.factory import build_projection_runner
    from sqlalchemy import select

    runner = build_projection_runner(app.config)
    acc = uuid.uuid4()
    runner.handle(session, _stored(AccountOpened(aggregate_id=acc, owner_id=uuid.uuid4(), currency=Currency.INR), 1, 1))
    runner.handle(session, _stored(MoneyDeposited(aggregate_id=acc, amount=Decimal("100000"), currency=Currency.INR, source="x"), 2, 2))
    runner.handle(session, _stored(MoneyWithdrawn(aggregate_id=acc, amount=Decimal("60000"), currency=Currency.INR, destination="y"), 3, 3))
    session.commit()

    flags = session.execute(select(SuspiciousActivityModel).where(SuspiciousActivityModel.account_id == acc)).scalars().all()
    assert any(f.rule == "LARGE_WITHDRAWAL" for f in flags)
    assert session.get(AccountBalanceModel, acc).balance == Decimal("40000.0000")
