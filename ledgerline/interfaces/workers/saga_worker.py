"""Transfer saga worker.

    python -m ledgerline.interfaces.workers.saga_worker

Runs in its OWN consumer group, so it sees every event independently of the
projection worker, but only acts on ``TransferDebited`` (it acks and ignores the
rest). For each debit it credits the destination or compensates with a refund,
all inside one unit of work. ``ConcurrencyError`` is left unacked so the message
is retried rather than wrongly compensated.
"""
from __future__ import annotations

import os
import signal
import socket

from ledgerline import create_app
from ledgerline.application.sagas.transfer_saga import TransferSaga
from ledgerline.domain.exceptions import ConcurrencyError
from ledgerline.extensions import db
from ledgerline.infrastructure.message_bus.consumer import RedisStreamConsumer
from ledgerline.infrastructure.message_bus.redis_streams_bus import decode_event
from ledgerline.logging import correlation_id_var, get_logger

log = get_logger("worker.saga")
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
        saga = TransferSaga()
        consumer = RedisStreamConsumer(
            container.redis,
            stream=cfg["EVENT_STREAM"],
            group=cfg["SAGA_GROUP"],
            consumer_name=f"saga-{socket.gethostname()}-{os.getpid()}",
        )
        consumer.ensure_group()

        def handle(_msg_id: str, fields: dict) -> None:
            if fields.get("event_type") != "TransferDebited":
                return  # ack & ignore everything else
            correlation_id_var.set(fields.get("correlation_id") or None)
            event = decode_event(fields).event
            uow = container.unit_of_work(db.session)
            try:
                with uow:
                    saga.on_transfer_debited(event, uow)
                    uow.commit()
            except ConcurrencyError:
                db.session.rollback()
                raise  # leave unacked → retried
            except Exception:
                db.session.rollback()
                raise

        log.info("saga_worker_started", group=cfg["SAGA_GROUP"])
        consumer.claim_stale(handle)
        while _running:
            consumer.consume(handle, block_ms=5000, count=20)
            db.session.remove()
        log.info("saga_worker_stopped")


if __name__ == "__main__":
    main()
