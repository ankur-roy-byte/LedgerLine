"""Outbox publisher worker.

    python -m ledgerline.interfaces.workers.outbox_publisher

Polls the outbox and drains it into Redis Streams. Sleeps briefly only when the
backlog is empty, so steady-state latency stays low. Safe to run as multiple
replicas (the claim uses SKIP LOCKED).
"""
from __future__ import annotations

import os
import signal
import time

from ledgerline import create_app
from ledgerline.extensions import db
from ledgerline.infrastructure.outbox.publisher import OutboxPublisher
from ledgerline.logging import get_logger

log = get_logger("worker.outbox")
_running = True


def _stop(*_a):
    global _running
    _running = False


def main() -> None:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    poll_ms = int(os.getenv("OUTBOX_POLL_INTERVAL_MS", "100"))
    batch = int(os.getenv("OUTBOX_BATCH_SIZE", "100"))

    app = create_app()
    with app.app_context():
        container = app.extensions["container"]
        publisher = OutboxPublisher(
            db.session, container.redis, stream=app.config["EVENT_STREAM"], batch_size=batch
        )
        log.info("outbox_publisher_started", batch_size=batch, poll_ms=poll_ms)
        while _running:
            try:
                count = publisher.drain_once()
            except Exception:
                db.session.rollback()
                log.error("outbox_drain_error", exc_info=True)
                count = 0
            finally:
                db.session.remove()
            if count == 0:
                time.sleep(poll_ms / 1000)
        log.info("outbox_publisher_stopped")


if __name__ == "__main__":
    main()
