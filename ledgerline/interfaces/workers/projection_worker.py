"""Projection worker.

    python -m ledgerline.interfaces.workers.projection_worker

Consumes the events stream via the projections consumer group and applies each
event to the read models. On startup it first reclaims any messages left pending
by a previously crashed worker (``claim_stale``), giving at-least-once delivery
with crash recovery. The correlation id rides in from the stream so a projection
log line can be traced back to the originating HTTP request.
"""
from __future__ import annotations

import os
import signal
import socket

from ledgerline import create_app
from ledgerline.extensions import db
from ledgerline.infrastructure.message_bus.consumer import RedisStreamConsumer
from ledgerline.infrastructure.message_bus.redis_streams_bus import decode_event
from ledgerline.infrastructure.projections.factory import build_projection_runner
from ledgerline.logging import correlation_id_var, get_logger

log = get_logger("worker.projections")
_running = True


def _stop(*_a):
    global _running
    _running = False


def main() -> None:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    app = create_app()
    with app.app_context():
        cfg = app.config
        container = app.extensions["container"]
        runner = build_projection_runner(cfg)
        consumer = RedisStreamConsumer(
            container.redis,
            stream=cfg["EVENT_STREAM"],
            group=cfg["PROJECTION_GROUP"],
            consumer_name=f"{socket.gethostname()}-{os.getpid()}",
        )
        consumer.ensure_group()

        def handle(_msg_id: str, fields: dict) -> None:
            correlation_id_var.set(fields.get("correlation_id") or None)
            event = decode_event(fields)
            try:
                runner.handle(db.session, event)
                db.session.commit()
            except Exception:
                db.session.rollback()
                raise

        log.info("projection_worker_started", group=cfg["PROJECTION_GROUP"])
        consumer.claim_stale(handle)  # recover crashed work first
        while _running:
            consumer.consume(handle, block_ms=5000, count=20)
            db.session.remove()
        log.info("projection_worker_stopped")


if __name__ == "__main__":
    main()
