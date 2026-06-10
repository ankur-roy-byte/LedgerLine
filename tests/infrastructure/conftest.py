"""Fixtures for integration tests that need a real Postgres (and sometimes Redis).

Skipped automatically unless ``TEST_DATABASE_URL`` is set (e.g. pointed at a
testcontainers-managed Postgres), so the default ``pytest`` run stays green on a
machine without infrastructure.
"""
from __future__ import annotations

import os

import pytest

# If the framework isn't even installed, skip the whole integration tree cleanly.
pytest.importorskip("sqlalchemy")
pytest.importorskip("flask")


@pytest.fixture
def app():
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("integration test requires TEST_DATABASE_URL (a Postgres instance)")
    from ledgerline import create_app
    from ledgerline.config import TestConfig
    from ledgerline.extensions import db

    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        try:
            yield application
        finally:
            db.session.remove()
            db.drop_all()


@pytest.fixture
def session(app):
    from ledgerline.extensions import db

    return db.session
