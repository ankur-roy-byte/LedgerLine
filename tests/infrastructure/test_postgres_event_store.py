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
