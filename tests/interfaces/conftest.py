"""End-to-end fixtures: a real app + Postgres + Redis, driven over HTTP.

Skipped unless both ``TEST_DATABASE_URL`` and ``TEST_REDIS_URL`` are set. The
``drain`` fixture synchronously applies whatever has been published to the events
stream (projections + saga), standing in for the background workers so a test can
assert on the eventually-consistent read side deterministically.
"""
from __future__ import annotations

import os

import pytest

pytest.importorskip("flask")
pytest.importorskip("sqlalchemy")
pytest.importorskip("redis")


@pytest.fixture
def app():
    if not (os.getenv("TEST_DATABASE_URL") and os.getenv("TEST_REDIS_URL")):
        pytest.skip("e2e test requires TEST_DATABASE_URL and TEST_REDIS_URL")
    from ledgerline import create_app
    from ledgerline.config import TestConfig
    from ledgerline.extensions import db

    application = create_app(TestConfig)
    application.config["REDIS_URL"] = os.environ["TEST_REDIS_URL"]
    application.config["EVENT_STREAM"] = "test_events_stream"

    with application.app_context():
        db.create_all()
        application.extensions["container"].redis.delete("test_events_stream")
        try:
            yield application
        finally:
            db.session.remove()
            db.drop_all()
            application.extensions["container"].redis.delete("test_events_stream")


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth(client, app):
    """Register + login a customer; return an Authorization header dict."""
    client.post("/auth/register", json={"email": "a@example.com", "password": "password123"})
    resp = client.post("/auth/login", json={"email": "a@example.com", "password": "password123"})
    token = resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def drain(app):
    """Apply published events to read models + saga, like the real workers do."""
    from ledgerline.application.sagas.transfer_saga import TransferSaga
    from ledgerline.extensions import db
    from ledgerline.infrastructure.message_bus.redis_streams_bus import decode_event
    from ledgerline.infrastructure.projections.factory import build_projection_runner

    runner = build_projection_runner(app.config)
    saga = TransferSaga()
    container = app.extensions["container"]
    stream = app.config["EVENT_STREAM"]

    def _drain():
        for _id, fields in container.redis.xrange(stream, "-", "+"):
            se = decode_event(fields)
            runner.handle(db.session, se)
            if se.event_type == "TransferDebited":
                uow = container.unit_of_work(db.session)
                with uow:
                    saga.on_transfer_debited(se.event, uow)
                    uow.commit()
        db.session.commit()

    return _drain
