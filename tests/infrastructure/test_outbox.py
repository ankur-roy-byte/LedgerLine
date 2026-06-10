"""Integration tests for the outbox publisher (requires Postgres + Redis)."""
from __future__ import annotations

import os
import uuid

import pytest

from ledgerline.domain.events import AccountOpened
from ledgerline.domain.value_objects import Currency

pytestmark = pytest.mark.integration

redis_lib = pytest.importorskip("redis")


@pytest.fixture
def redis_client():
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("outbox test requires TEST_REDIS_URL")
    client = redis_lib.from_url(url, decode_responses=True)
    stream = f"test_outbox_{uuid.uuid4().hex}"
    yield client, stream
    client.delete(stream)


def test_publisher_drains_and_marks_published(session, redis_client):
    from sqlalchemy import select

    from ledgerline.infrastructure.db.models import OutboxModel
    from ledgerline.infrastructure.event_store.postgres_event_store import PostgresEventStore
    from ledgerline.infrastructure.outbox.publisher import OutboxPublisher

    client, stream = redis_client
    acc = uuid.uuid4()
    PostgresEventStore(session).append(
        "Account", acc, 0, [AccountOpened(aggregate_id=acc, owner_id=uuid.uuid4(), currency=Currency.INR)]
    )
    session.commit()

    publisher = OutboxPublisher(session, client, stream=stream)
    published = publisher.drain_once()
    assert published == 1
    # second drain finds nothing left
    assert publisher.drain_once() == 0

    # the stream got exactly one message and the row is marked published
    assert client.xlen(stream) == 1
    row = session.execute(select(OutboxModel).where(OutboxModel.aggregate_id == acc)).scalar_one()
    assert row.published_at is not None
