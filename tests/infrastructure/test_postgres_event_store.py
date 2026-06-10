"""Integration tests for the Postgres event store (requires Postgres).

Proves the two things that make the write side safe: events round-trip through
JSONB faithfully, and optimistic concurrency rejects a stale append.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from ledgerline.domain.events import AccountOpened, MoneyDeposited
from ledgerline.domain.exceptions import ConcurrencyError
from ledgerline.domain.value_objects import Currency

pytestmark = pytest.mark.integration


def _store(session):
    from ledgerline.infrastructure.event_store.postgres_event_store import PostgresEventStore

    return PostgresEventStore(session)


def test_append_and_replay_roundtrip(session):
    store = _store(session)
    acc = uuid.uuid4()
    owner = uuid.uuid4()
    store.append(
        "Account",
        acc,
        0,
        [
            AccountOpened(aggregate_id=acc, owner_id=owner, currency=Currency.INR),
            MoneyDeposited(aggregate_id=acc, amount=Decimal("100.50"), currency=Currency.INR, source="x"),
        ],
    )
    session.commit()

    stream = store.load_stream(acc)
    assert [se.event_type for se in stream] == ["AccountOpened", "MoneyDeposited"]
    assert stream[1].event.amount == Decimal("100.5000")
    assert stream[0].aggregate_version == 1 and stream[1].aggregate_version == 2


def test_optimistic_concurrency_rejects_stale_expected_version(session):
    store = _store(session)
    acc = uuid.uuid4()
    store.append("Account", acc, 0, [AccountOpened(aggregate_id=acc, owner_id=uuid.uuid4(), currency=Currency.INR)])
    session.commit()

    # second writer still thinks the stream is at v0 → conflict
    with pytest.raises(ConcurrencyError):
        store.append(
            "Account",
            acc,
            0,
            [MoneyDeposited(aggregate_id=acc, amount=Decimal("1"), currency=Currency.INR, source="y")],
        )


def test_snapshot_save_and_load(session):
    store = _store(session)
    acc = uuid.uuid4()
    store.save_snapshot(acc, 7, {"balance": "42.0000", "currency": "INR", "is_frozen": False, "owner_id": str(uuid.uuid4())})
    session.commit()

    snap = store.load_snapshot(acc)
    assert snap is not None and snap.aggregate_version == 7


def test_append_writes_matching_unpublished_outbox_row(session):
    from sqlalchemy import select

    from ledgerline.infrastructure.db.models import EventModel, OutboxModel

    store = _store(session)
    acc = uuid.uuid4()
    store.append(
        "Account", acc, 0, [AccountOpened(aggregate_id=acc, owner_id=uuid.uuid4(), currency=Currency.INR)]
    )
    session.commit()

    events = session.execute(select(EventModel).where(EventModel.aggregate_id == acc)).scalars().all()
    outbox = session.execute(select(OutboxModel).where(OutboxModel.aggregate_id == acc)).scalars().all()
    assert len(events) == 1 and len(outbox) == 1
    assert outbox[0].event_id == events[0].event_id
    assert outbox[0].published_at is None


def test_rollback_leaves_neither_event_nor_outbox(session):
    from sqlalchemy import select

    from ledgerline.infrastructure.db.models import EventModel, OutboxModel

    store = _store(session)
    acc = uuid.uuid4()
    store.append(
        "Account", acc, 0, [AccountOpened(aggregate_id=acc, owner_id=uuid.uuid4(), currency=Currency.INR)]
    )
    session.rollback()

    assert session.execute(select(EventModel).where(EventModel.aggregate_id == acc)).first() is None
    assert session.execute(select(OutboxModel).where(OutboxModel.aggregate_id == acc)).first() is None
